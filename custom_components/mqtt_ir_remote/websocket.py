# SPDX-License-Identifier: GPL-3.0-or-later
"""Comandos de la tarjeta. Usar el control lo puede cualquiera; editar, aprender y ajustar, solo un administrador."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .bridge import BridgeError
from .const import DOMAIN
from .manager import Manager
from .model import CAPTURE, CODE, ID, KEY, LABEL

_LOGGER = logging.getLogger(__name__)
Handler = Callable[[Manager, dict[str, Any]], Awaitable[Any]]


def _manager(hass: HomeAssistant, entry_id: str | None) -> Manager:
    """La entrada pedida, o la única que haya."""
    loaded = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    for entry in loaded:
        if entry_id in (None, "", entry.entry_id):
            return entry.runtime_data
    raise BridgeError("no_entry")


def _command(hass: HomeAssistant, name: str, fields: dict, handler: Handler, admin: bool = False) -> None:
    """Registra un comando y traduce los errores a códigos que la tarjeta entiende."""

    async def run(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        try:
            result = await handler(_manager(hass, msg.get("entry_id")), msg)
        except BridgeError as err:
            connection.send_error(msg["id"], err.code, err.detail)
        except vol.Invalid as err:
            connection.send_error(msg["id"], "invalid", str(err))
        else:
            connection.send_result(msg["id"], result)

    func = websocket_api.async_response(run)
    if admin:
        func = websocket_api.require_admin(func)
    schema = {vol.Required("type"): f"{DOMAIN}/{name}", vol.Optional("entry_id"): vol.Any(None, str), **fields}
    websocket_api.async_register_command(hass, websocket_api.websocket_command(schema)(func))


@callback
def async_register(hass: HomeAssistant) -> None:
    device, key = {vol.Required("device_id"): ID}, {vol.Required("key"): KEY}

    def add(name: str, fields: dict, handler: Handler) -> None:
        _command(hass, name, fields, handler)

    def add_admin(name: str, fields: dict, handler: Handler) -> None:
        _command(hass, name, fields, handler, admin=True)

    websocket_api.async_register_command(hass, ws_subscribe)
    add("press", {**device, **key}, lambda m, d: m.press(d["device_id"], d["key"]))
    add("hold", {**device, **key}, lambda m, d: m.hold(d["device_id"], d["key"]))
    add("release", {}, lambda m, d: m.release())
    add("favorite", {**device, vol.Required("favorite_id"): ID}, lambda m, d: m.favorite(d["device_id"], d["favorite_id"]))
    add("power", {**device, vol.Required("on"): bool}, lambda m, d: m.power(d["device_id"], d["on"]))
    add("run_action", {vol.Required("action_id"): ID}, lambda m, d: m.start_action(d["action_id"]))
    add("cancel_action", {}, lambda m, d: m.cancel_action())
    add("assume", {**device, vol.Required("values"): ASSUMED}, _assume)
    add("catalog", {}, _catalog)

    add_admin("save_device", {vol.Required("device"): dict}, lambda m, d: m.save_device(d["device"]))
    add_admin("delete_device", device, lambda m, d: m.delete_device(d["device_id"]))
    add_admin("save_action", {vol.Required("action"): dict}, lambda m, d: m.save_action(d["action"]))
    add_admin("delete_action", {vol.Required("action_id"): ID}, lambda m, d: m.delete_action(d["action_id"]))
    add_admin(
        "reorder",
        {vol.Required("kind"): vol.In(["devices", "actions"]), vol.Required("ids"): [ID]},
        lambda m, d: m.reorder(d["kind"], d["ids"]),
    )
    add_admin(
        "learn", {**device, **key, vol.Optional("name"): LABEL}, lambda m, d: m.learn(d["device_id"], d["key"], d.get("name"))
    )
    add_admin("cancel_learn", {}, lambda m, d: m.cancel_learn())
    add_admin("test_code", {vol.Required("code"): CODE, **key}, lambda m, d: m.test_code(d["code"], d["key"]))
    add_admin("delete_capture", {vol.Required("capture"): CAPTURE}, lambda m, d: m.delete_capture(d["capture"]))
    add_admin("restore_captures", {}, lambda m, d: m.restore_captures())
    add_admin("read_settings", {}, lambda m, d: m.read_settings())
    add_admin("write_settings", {vol.Required("values"): SETTINGS}, lambda m, d: m.write_settings(d["values"]))
    add_admin("export", {}, _export)
    add_admin("import", {vol.Required("data"): dict}, lambda m, d: m.import_(d["data"]))


ASSUMED = vol.Schema(
    {
        vol.Optional("power"): vol.Any(None, bool),
        vol.Optional("mute"): vol.Any(None, bool),
        vol.Optional("input"): vol.Any(None, LABEL),
    }
)
# Solo lo que el contrato deja escribir
SETTINGS = vol.All(
    vol.Schema(
        {
            vol.Optional("autoapagado_min"): vol.All(int, vol.Range(min=120, max=1080)),
            vol.Optional("nombre"): vol.All(str, vol.Match(r"^[ -~]{1,20}$")),
        }
    ),
    vol.Length(min=1),
)


async def _assume(manager: Manager, msg: dict[str, Any]) -> None:
    manager.set_assumed(msg["device_id"], **msg["values"])


async def _catalog(manager: Manager, msg: dict[str, Any]) -> dict[str, Any]:
    return manager.hass.data[DOMAIN]["catalog"].as_dict()


async def _export(manager: Manager, msg: dict[str, Any]) -> dict[str, Any]:
    return manager.export()


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/subscribe", vol.Optional("entry_id"): vol.Any(None, str)}
)
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Manda el estado completo ahora y con cada cambio."""
    try:
        manager = _manager(hass, msg.get("entry_id"))
    except BridgeError as err:
        connection.send_error(msg["id"], err.code, err.detail)
        return

    @callback
    def send(gone: bool = False) -> None:
        connection.send_event(msg["id"], {"gone": True} if gone else manager.snapshot())

    connection.subscriptions[msg["id"]] = manager.subscribe(send)
    connection.send_result(msg["id"])
    send()
