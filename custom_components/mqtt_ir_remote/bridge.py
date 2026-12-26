# SPDX-License-Identifier: GPL-3.0-or-later
"""El puente: publica órdenes por MQTT y espera su resultado. No sabe qué aparato hay detrás."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import itertools
import json
import logging
import time
from typing import Any

from homeassistant.components import mqtt
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import EXPIRE_MS, V1_CAPABILITIES

_LOGGER = logging.getLogger(__name__)


class BridgeError(Exception):
    """La orden no se cumplió. «code» es estable y la tarjeta lo traduce; «detail» es lo que dijo el puente."""

    def __init__(self, code: str, detail: str = "", result: dict | None = None) -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.result = result or {}


class Bridge:
    """Una conexión con un puente que cumple el contrato."""

    def __init__(self, hass: HomeAssistant, base_topic: str, on_change: Callable[[str], None]) -> None:
        self.hass = hass
        self.base = base_topic.rstrip("/")
        self._on_change = on_change
        self._pending: dict[str, asyncio.Future] = {}
        self._counter = itertools.count(1)
        self._unsubs: list[Callable[[], None]] = []
        self.online = False
        self.status: dict[str, Any] = {}
        self.status_retained = False
        self.captures: list[str] | None = None
        self.settings: dict[str, Any] | None = None
        self.last_result: dict[str, Any] | None = None

    async def async_start(self) -> None:
        for name, handler in (
            ("resultado", self._result),
            ("disponible", self._availability),
            ("estado", self._status),
            ("capturas", self._captures),
            ("ajustes", self._settings),
        ):
            self._unsubs.append(await mqtt.async_subscribe(self.hass, f"{self.base}/{name}", handler, 1))
        self._unsubs.append(mqtt.async_subscribe_connection_status(self.hass, self._broker))

    @callback
    def stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._fail_pending("offline")

    # ---------- lo que anuncia ----------

    @property
    def capabilities(self) -> list[str]:
        caps = self.status.get("capacidades")
        if isinstance(caps, list):
            return [c for c in caps if isinstance(c, str)]
        return list(V1_CAPABILITIES)

    def can(self, action: str) -> bool:
        return action in self.capabilities

    @property
    def max_hold_ms(self) -> int:
        value = self.status.get("max_mantener_ms")
        return value if isinstance(value, int) and value > 0 else 6000

    # ---------- mensajes ----------

    @staticmethod
    def _json(msg: mqtt.ReceiveMessage, kind: type) -> Any:
        try:
            data = json.loads(msg.payload)
        except (ValueError, TypeError):
            data = None
        if not isinstance(data, kind):
            _LOGGER.warning("Mensaje no válido en %s", msg.topic)
            return None
        return data

    @callback
    def _result(self, msg: mqtt.ReceiveMessage) -> None:
        if (data := self._json(msg, dict)) is None:
            return
        future = self._pending.pop(str(data.get("id")), None)
        if future is None:  # la respuesta de otro cliente del mismo puente
            return
        self.last_result = {"ok": data.get("ok") is True, "error": data.get("error")}
        if not future.done():
            future.set_result(data)
        self._on_change("result")

    @callback
    def _broker(self, connected: bool) -> None:
        """Sin broker no hay puente. Al volver, «disponible» llega solo porque es retenido."""
        if not connected:
            self._set_online(False)

    @callback
    def _availability(self, msg: mqtt.ReceiveMessage) -> None:
        self._set_online(msg.payload == "online")

    @callback
    def _set_online(self, online: bool) -> None:
        if online == self.online:
            return
        self.online = online
        if not online:
            self._fail_pending("offline")
        self._on_change("availability")

    @callback
    def _status(self, msg: mqtt.ReceiveMessage) -> None:
        if (data := self._json(msg, dict)) is not None and data != self.status:
            self.status = data
            self.status_retained = msg.retain
            self._on_change("status")

    @callback
    def _captures(self, msg: mqtt.ReceiveMessage) -> None:
        if (data := self._json(msg, list)) is not None:
            self.captures = [c for c in data if isinstance(c, str)]
            self._on_change("captures")

    @callback
    def _settings(self, msg: mqtt.ReceiveMessage) -> None:
        if (data := self._json(msg, dict)) is not None:
            self.settings = data
            self._on_change("settings")

    @callback
    def _fail_pending(self, code: str) -> None:
        for future in self._pending.values():
            if not future.done():
                future.set_exception(BridgeError(code))
        self._pending.clear()

    # ---------- órdenes ----------

    async def send(self, action: str, *, timeout: float = 10, **fields: Any) -> dict[str, Any]:
        """Manda una orden y devuelve su resultado. Lanza BridgeError si falla, vence o el puente no la ofrece."""
        if not self.can(action):
            raise BridgeError("unsupported", action)
        if not self.online:
            raise BridgeError("offline")
        # El puente ignora sin contestar un id repetido: reloj + contador
        order_id = f"mir-{int(time.time() * 1000):x}-{next(self._counter):x}"
        future: asyncio.Future = self.hass.loop.create_future()
        self._pending[order_id] = future
        try:
            await mqtt.async_publish(
                self.hass,
                f"{self.base}/orden",
                json.dumps({"id": order_id, "accion": action, **fields}, ensure_ascii=False, separators=(",", ":")),
                qos=1,
                retain=False,
            )
            async with asyncio.timeout(timeout):
                result = await future
        except TimeoutError as err:
            raise BridgeError("timeout") from err
        except HomeAssistantError as err:  # el broker se cayó justo al publicar
            raise BridgeError("offline", str(err)) from err
        finally:
            self._pending.pop(order_id, None)
        if result.get("ok") is not True:
            detail = str(result.get("error") or "")
            raise BridgeError("cancelled" if detail == "cancelada" else "rejected", detail, result)
        return result

    async def send_timed(self, action: str, *, expire_ms: int = EXPIRE_MS, extra: float = 6, **fields: Any) -> dict:
        """Como send, para las órdenes con plazo: espera ese plazo y lo que tarde en ejecutarse."""
        return await self.send(action, timeout=expire_ms / 1000 + extra, vence_ms=expire_ms, **fields)
