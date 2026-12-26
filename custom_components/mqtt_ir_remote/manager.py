# SPDX-License-Identifier: GPL-3.0-or-later
"""La lógica: equipos, teclas, acciones, favoritos, aprendizaje y estado supuesto."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .bridge import Bridge, BridgeError
from .const import (
    CAPTURE_PREFIX,
    CONF_BACKUP,
    CONF_BASE_TOPIC,
    DOMAIN,
    HOLD_CAP_MS,
    KEY_ALIASES,
    KEY_EFFECTS,
    LEARN_EXPIRE_MS,
    SEQUENCE_GAP_MS,
    SEQUENCE_MAX,
    STORAGE_VERSION,
    signal_update,
)
from .model import ACTION, DEVICE, EXPORT, check_references

_LOGGER = logging.getLogger(__name__)


class Manager:
    """Todo lo de una entrada de configuración."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}", atomic_writes=True)
        self.bridge = Bridge(hass, entry.data[CONF_BASE_TOPIC], self._bridge_changed)
        self.bridge_device_id: str | None = None  # el del registro de dispositivos de HA
        self.devices: dict[str, dict] = {}
        self.actions: dict[str, dict] = {}
        self.captures: dict[str, str] = {}  # respaldo: nombre -> datos en hexadecimal
        self.assumed: dict[str, dict] = {}
        self.last_cut: dict[str, Any] | None = None  # motivo, número y hora del último corte con el aparato
        self.running: dict[str, Any] | None = None
        self.learning: dict[str, str] | None = None
        self._run_task: asyncio.Task | None = None
        self._backup_task: asyncio.Task | None = None
        self._edit_lock = asyncio.Lock()
        self._listeners: set[Callable[[bool], None]] = set()

    # ---------- arranque ----------

    async def async_start(self) -> None:
        if data := await self.store.async_load():
            self.devices = {d["id"]: DEVICE(d) for d in data.get("devices", [])}
            self.actions = {a["id"]: ACTION(a) for a in data.get("actions", [])}
            self.captures = data.get("captures", {})
            self.assumed = data.get("assumed", {})
            self.last_cut = data.get("last_cut")
        await self.bridge.async_start()

    async def async_stop(self) -> None:
        for task in (self._run_task, self._backup_task):
            if task:
                task.cancel()
        self.bridge.stop()
        # La tarjeta sigue conectada a HA, pero este Manager ya no: que se suscriba al siguiente
        for listener in list(self._listeners):
            listener(True)
        self._listeners.clear()
        await self.store.async_save(self._data())

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "devices": list(self.devices.values()),
            "actions": list(self.actions.values()),
            "captures": self.captures,
            "assumed": self.assumed,
            "last_cut": self.last_cut,
        }

    @callback
    def subscribe(self, listener: Callable[[bool], None]) -> Callable[[], None]:
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def changed(self) -> None:
        async_dispatcher_send(self.hass, signal_update(self.entry.entry_id))
        for listener in list(self._listeners):
            listener(False)

    @callback
    def _bridge_changed(self, what: str) -> None:
        if what in ("captures", "availability"):
            self.start_backup()
        elif what == "status":
            self._note_cut()
        self.changed()

    @callback
    def _note_cut(self) -> None:
        """El puente dice por qué se cortó, pero no cuándo: la hora se pone al verlo cambiar en vivo."""
        cut, old = self.bridge.status.get("ultimo_corte"), self.last_cut
        if not isinstance(cut, dict) or not isinstance(cut.get("motivo"), str):
            if old and old["number"] is not None:  # el puente arrancó de nuevo y su cuenta también
                self.last_cut = {**old, "number": None}
                self.store.async_delay_save(self._data, 5)
            return
        if old and (old["reason"], old["number"]) == (cut["motivo"], cut.get("numero")):
            return
        # Un mensaje retenido cuenta algo que pasó sin que Home Assistant lo viera: la hora no se sabe
        at = None if self.bridge.status_retained else dt_util.utcnow().isoformat()
        self.last_cut = {"reason": cut["motivo"], "number": cut.get("numero"), "at": at}
        self.store.async_delay_save(self._data, 5)

    @callback
    def snapshot(self) -> dict[str, Any]:
        """Lo que la tarjeta necesita para dibujarse."""
        b = self.bridge
        return {
            "entry_id": self.entry.entry_id,
            "title": self.entry.title,
            "bridge": {
                "online": b.online,
                "status": b.status,
                "capabilities": b.capabilities,
                "max_hold_ms": b.max_hold_ms,
                "captures": b.captures or [],
                "settings": b.settings,
                "last_result": b.last_result,
            },
            "devices": list(self.devices.values()),
            "actions": list(self.actions.values()),
            "backup": sorted(self.captures),
            "last_cut": self.last_cut,
            "state": {d: self.state(d) for d in self.devices},
            "running": self.running,
            "learning": self.learning,
        }

    # ---------- estado: real si hay una entidad que lo diga, si no, supuesto ----------

    @callback
    def real_power(self, device_id: str) -> bool | None:
        entity = self.devices[device_id].get("state_entity")
        state = self.hass.states.get(entity) if entity else None
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return state.state not in (STATE_OFF, "standby")

    @callback
    def state(self, device_id: str) -> dict[str, Any]:
        assumed = self.assumed.get(device_id, {})
        real = self.real_power(device_id)
        return {
            "power": assumed.get("power") if real is None else real,
            "power_real": real is not None,
            "mute": assumed.get("mute"),
            "input": assumed.get("input"),
        }

    @callback
    def set_assumed(self, device_id: str, **values: Any) -> None:
        self._device(device_id)
        self.assumed.setdefault(device_id, {}).update(values)
        self.store.async_delay_save(self._data, 5)
        self.changed()

    @callback
    def _apply_effect(self, device_id: str, key: str) -> None:
        effect = KEY_EFFECTS.get(KEY_ALIASES.get(key.upper(), key))
        if effect is None:
            return
        field, value = effect
        if value == "toggle":
            current = self.state(device_id).get(field)
            if current is None:  # alternar algo desconocido sigue siendo desconocido
                return
            value = not current
        self.set_assumed(device_id, **{field: value})

    # ---------- emitir ----------

    def _device(self, device_id: str) -> dict:
        if (device := self.devices.get(device_id)) is None:
            raise BridgeError("unknown_device", device_id)
        return device

    def _resolve(self, device_id: str, key: str) -> dict[str, str]:
        """Qué se le manda al puente por una tecla: la captura aprendida gana sobre el código."""
        device = self._device(device_id)
        if capture := device["learned"].get(key):
            return {"captura": capture}
        if device["code"] and not key.startswith("x-"):
            return {"equipo": device["code"], "tecla": key}
        raise BridgeError("not_learned", key)

    async def press(self, device_id: str, key: str, count: int = 1) -> None:
        target = self._resolve(device_id, key)
        if "captura" in target:
            for _ in range(count):
                await self.bridge.send_timed("emitir_captura", **target)
        else:
            await self.bridge.send_timed("emitir", veces=count, **target)
        self._apply_effect(device_id, key)

    async def hold(self, device_id: str, key: str) -> str:
        """Un tramo de emisión continua. La tarjeta pide el siguiente mientras siga presionado: si se cae, para sola."""
        target = self._resolve(device_id, key)
        try:
            result = await self.bridge.send_timed(
                "mantener", expire_ms=2000, tope_ms=min(HOLD_CAP_MS, self.bridge.max_hold_ms), **target
            )
        except BridgeError as err:
            if "captura" in target and err.code == "rejected" and not err.result.get("fin"):
                raise BridgeError("cannot_hold", err.detail) from err  # la tarjeta sigue con repeticiones
            raise
        return str(result.get("fin", ""))

    async def release(self) -> None:
        await self.bridge.send("soltar", timeout=5)

    async def test_code(self, code: str, key: str) -> None:
        """Asistente: prueba una tecla de un código, sostenida si el puente puede (algunos equipos piden un encendido largo)."""
        target = {"equipo": code, "tecla": key}
        if self.bridge.can("mantener"):
            await self.bridge.send_timed("mantener", tope_ms=1500, **target)
        else:
            await self.bridge.send_timed("emitir", veces=3, **target)

    async def favorite(self, device_id: str, favorite_id: str) -> None:
        device = self._device(device_id)
        favorite = next((f for f in device["favorites"] if f["id"] == favorite_id), None)
        if favorite is None:
            raise BridgeError("unknown_favorite", favorite_id)
        keys = []
        for char in favorite["digits"]:
            if char == ".":
                if not device["delimiter"]:
                    raise BridgeError("no_delimiter")
                char = device["delimiter"]
            keys.append(char)
        if favorite["enter"]:
            keys.append("ok")
        targets = [self._resolve(device_id, k) for k in keys]
        # La secuencia del puente impide que otra orden se meta entre dos dígitos; solo sirve si todas son del código
        if self.bridge.can("secuencia") and len(keys) <= SEQUENCE_MAX and all("tecla" in t for t in targets):
            await self.bridge.send_timed(
                "secuencia", extra=30, equipo=device["code"], teclas=keys, pausa_ms=SEQUENCE_GAP_MS
            )
            return
        for i, key in enumerate(keys):
            if i:
                await asyncio.sleep(SEQUENCE_GAP_MS / 1000)
            await self.press(device_id, key)

    # ---------- encender y apagar ----------

    def _has(self, device_id: str, key: str) -> bool:
        try:
            self._resolve(device_id, key)
        except BridgeError:
            return False
        return True

    async def power(self, device_id: str, on: bool) -> bool:
        """Deja el equipo encendido o apagado. False si solo tiene «alternar» y no se sabe cómo está: no adivina."""
        device = self._device(device_id)
        direct = "encender" if on else "apagar"
        # Solo se usa la tecla directa si se sabe que existe: el puente no avisa cuando un código no la trae
        catalog = self.hass.data[DOMAIN]["catalog"]
        if direct in device["learned"] or (device["code"] and catalog.has_key(device["code"], direct)):
            await self.press(device_id, direct)
            return True
        current = self.state(device_id)["power"]
        if current is None:
            return False
        if current != on:
            await self.press(device_id, "power")
        return True

    # ---------- acciones ----------

    async def start_action(self, action_id: str) -> None:
        if (action := self.actions.get(action_id)) is None:
            raise BridgeError("unknown_action", action_id)
        if self._run_task and not self._run_task.done():
            raise BridgeError("busy")
        if not self.bridge.online:
            raise BridgeError("offline")
        self.running = {"action_id": action_id, "step": 0, "status": "running", "error": None, "skipped": []}
        self._run_task = self.entry.async_create_background_task(
            self.hass, self._run(action), f"{DOMAIN} {action['name']}"
        )
        self.changed()

    async def wait_action(self) -> dict[str, Any] | None:
        """Espera a que termine la acción en curso (para los botones de HA)."""
        if self._run_task:
            await asyncio.wait([self._run_task])
        return self.running

    async def cancel_action(self) -> None:
        if self._run_task and not self._run_task.done():
            self._run_task.cancel()

    async def _run(self, action: dict) -> None:
        run = self.running
        assert run is not None
        try:
            for item in action["devices"]:
                if item["device_id"] in self.devices and not await self.power(item["device_id"], item["power"]):
                    run["skipped"].append(item["device_id"])
                    self.changed()
            if action["wait"]:
                await asyncio.sleep(action["wait"])
            for i, step in enumerate(action["steps"], 1):
                run["step"] = i
                self.changed()
                if step["type"] == "key":
                    await self.press(step["device_id"], step["key"])
                elif step["type"] == "wait":
                    await asyncio.sleep(step["seconds"])
                elif step["type"] == "favorite":
                    await self.favorite(step["device_id"], step["favorite_id"])
                else:
                    domain, service = step["service"].split(".", 1)
                    data = {"entity_id": step["entity_id"]} if step.get("entity_id") else {}
                    await self.hass.services.async_call(domain, service, data, blocking=True)
            run["status"] = "done"
        except asyncio.CancelledError:
            run["status"] = "cancelled"
            raise
        except BridgeError as err:
            run.update(status="failed", error={"code": err.code, "detail": err.detail})
        except Exception as err:  # un servicio de HA puede fallar de cualquier forma; la acción lo muestra
            _LOGGER.warning("La acción «%s» falló: %s", action["name"], err)
            run.update(status="failed", error={"code": "service_failed", "detail": str(err)})
        finally:
            self.changed()

    # ---------- edición ----------

    async def _commit(self, devices: dict | None = None, actions: dict | None = None) -> None:
        """Valida el conjunto completo antes de reemplazar lo que hay, y guarda ya."""
        new_devices = self.devices if devices is None else devices
        new_actions = self.actions if actions is None else actions
        check_references(new_devices, list(new_actions.values()))
        self.devices, self.actions = new_devices, new_actions
        for gone in set(self.assumed) - set(self.devices):
            del self.assumed[gone]
        await self.store.async_save(self._data())
        self.changed()

    @staticmethod
    def _next_rev(new: dict, old: dict | None) -> None:
        """Rechaza lo editado sobre una versión que ya no es la guardada, y numera la nueva."""
        if new["rev"] != (old["rev"] if old else 0):
            raise BridgeError("conflict", new["name"])
        new["rev"] += 1

    async def save_device(self, device: dict) -> dict[str, int]:
        async with self._edit_lock:
            device = DEVICE(device)
            old = self.devices.get(device["id"])
            self._next_rev(device, old)
            await self._commit(devices={**self.devices, device["id"]: device})
            if old:
                await self._drop_unused(set(old["learned"].values()))
            return {"rev": device["rev"]}

    async def delete_device(self, device_id: str) -> None:
        async with self._edit_lock:
            old = self._device(device_id)
            await self._commit(devices={k: v for k, v in self.devices.items() if k != device_id})
            await self._drop_unused(set(old["learned"].values()))

    async def save_action(self, action: dict) -> dict[str, int]:
        async with self._edit_lock:
            action = ACTION(action)
            self._next_rev(action, self.actions.get(action["id"]))
            await self._commit(actions={**self.actions, action["id"]: action})
            return {"rev": action["rev"]}

    async def delete_action(self, action_id: str) -> None:
        async with self._edit_lock:
            await self._commit(actions={k: v for k, v in self.actions.items() if k != action_id})

    async def reorder(self, kind: str, ids: list[str]) -> None:
        async with self._edit_lock:
            current = self.devices if kind == "devices" else self.actions
            if sorted(ids) != sorted(current):
                raise vol.Invalid("la lista no coincide con lo guardado")
            await self._commit(**{kind: {i: current[i] for i in ids}})

    # ---------- capturas ----------

    def _capture_in_use(self, name: str) -> bool:
        return any(name in d["learned"].values() for d in self.devices.values())

    async def _drop_unused(self, names: set[str]) -> None:
        """Borra del puente las capturas propias que ya nadie usa. Las de otros clientes no se tocan.

        La copia de Home Assistant se queda: solo se quita a mano, desde Configuración.
        """
        for name in names:
            if not name.startswith(CAPTURE_PREFIX) or self._capture_in_use(name):
                continue
            try:
                await self.bridge.send("borrar_captura", captura=name)
            except BridgeError as err:
                _LOGGER.debug("No se borró la captura %s: %s", name, err)  # se ve en Configuración
        self.changed()

    async def learn(self, device_id: str, key: str, name: str | None = None) -> str:
        """Aprende la tecla de un control y la deja puesta en el equipo. La anterior se conserva si algo falla."""
        self._device(device_id)
        if self.learning:
            raise BridgeError("busy")
        capture = CAPTURE_PREFIX + secrets.token_hex(5)
        self.learning = {"device_id": device_id, "key": key}
        self.changed()
        try:
            result = await self.bridge.send_timed("aprender", expire_ms=LEARN_EXPIRE_MS, extra=40, captura=capture)
        finally:
            self.learning = None
            self.changed()
        if isinstance(data := result.get("datos"), str):
            self.captures[capture] = data
        async with self._edit_lock:
            if (device := self.devices.get(device_id)) is None:  # lo borraron mientras escuchaba
                await self._drop_unused({capture})
                raise BridgeError("unknown_device", device_id)
            old = device["learned"].get(key)
            names = {**device["key_names"], **({key: name} if name else {})}
            new = DEVICE({**device, "rev": device["rev"] + 1, "learned": {**device["learned"], key: capture}, "key_names": names})
            await self._commit(devices={**self.devices, device_id: new})
            if old:
                await self._drop_unused({old})
        return capture

    async def cancel_learn(self) -> None:
        await self.bridge.send("cancelar", timeout=5)

    async def delete_capture(self, name: str) -> None:
        if self._capture_in_use(name):
            raise BridgeError("in_use", name)
        if name in (self.bridge.captures or []):
            await self.bridge.send("borrar_captura", captura=name)
        self.captures.pop(name, None)
        await self.store.async_save(self._data())
        self.changed()

    async def restore_captures(self) -> dict[str, int]:
        """Vuelve a cargar en el puente las que le falten: las que usa algún equipo y las que no creó esta integración."""
        done = failed = 0
        for name, data in list(self.captures.items()):
            if name in (self.bridge.captures or []):
                continue
            if name.startswith(CAPTURE_PREFIX) and not self._capture_in_use(name):
                continue
            try:
                await self.bridge.send("guardar_captura", captura=name, datos=data)
                done += 1
            except BridgeError as err:
                if err.code == "offline":
                    raise
                failed += 1
        return {"restored": done, "failed": failed}

    @callback
    def start_backup(self) -> None:
        if not self.entry.options.get(CONF_BACKUP, True) or not self.bridge.online:
            return
        if self._backup_task and not self._backup_task.done():
            return
        if set(self.bridge.captures or []) - set(self.captures):
            self._backup_task = self.entry.async_create_background_task(
                self.hass, self._backup(), f"{DOMAIN} respaldo"
            )

    async def _backup(self) -> None:
        """Copia en HA los datos de las capturas que la placa tiene y HA no."""
        await asyncio.sleep(2)  # deja pasar el aprendizaje, que ya trae sus datos
        for name in sorted(set(self.bridge.captures or []) - set(self.captures)):
            try:
                result = await self.bridge.send("leer_captura", captura=name)
            except BridgeError as err:
                _LOGGER.debug("Sin respaldo de %s: %s", name, err)
                if err.code == "offline":
                    return
                continue
            if isinstance(data := result.get("datos"), str):
                self.captures[name] = data
        await self.store.async_save(self._data())
        self.changed()

    # ---------- ajustes del aparato ----------

    async def read_settings(self) -> None:
        await self.bridge.send("leer_ajustes", timeout=30)

    async def write_settings(self, values: dict[str, Any]) -> None:
        await self.bridge.send("escribir_ajustes", timeout=30, **values)

    # ---------- llevar y traer ----------

    @callback
    def export(self) -> dict[str, Any]:
        return {k: v for k, v in self._data().items() if k != "assumed"}

    async def import_(self, data: dict[str, Any]) -> None:
        """Reemplaza equipos y acciones; las capturas se suman a las que hay."""
        data = EXPORT(data)
        async with self._edit_lock:
            self.captures = {**self.captures, **data["captures"]}
            for kind, current in (("devices", self.devices), ("actions", self.actions)):
                for item in data[kind]:  # un borrador abierto sobre lo anterior debe dar conflicto
                    item["rev"] = current.get(item["id"], {"rev": 0})["rev"] + 1
            await self._commit(
                devices={d["id"]: d for d in data["devices"]}, actions={a["id"]: a for a in data["actions"]}
            )
