# SPDX-License-Identifier: GPL-3.0-or-later
"""Un control remoto de HA por equipo: remote.turn_on, remote.turn_off y remote.send_command."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import ATTR_DELAY_SECS, ATTR_NUM_REPEATS, RemoteEntity
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event

from .bridge import BridgeError
from .const import DOMAIN
from .entity import IREntity, track_items
from .manager import Manager


def _via(manager: Manager) -> dict[str, Any]:
    """Cuelga el equipo del puente. HA cambió «via_device» por «via_device_id»; se usa el que esta versión tenga."""
    if "via_device_id" in DeviceInfo.__annotations__:
        return {"via_device_id": manager.bridge_device_id}
    return {"via_device": (DOMAIN, manager.entry.entry_id)}


class DeviceRemote(IREntity, RemoteEntity):
    _attr_name = None

    def __init__(self, manager: Manager, device_id: str) -> None:
        super().__init__(manager, f"device_{device_id}")
        self._id = device_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{manager.entry.entry_id}_{device_id}")},
            name=manager.devices[device_id]["name"],
            **_via(manager),
        )
        self._watched: str | None = None
        self._unwatch = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._watch()

    async def async_will_remove_from_hass(self) -> None:
        if self._unwatch:
            self._unwatch()

    @callback
    def _watch(self) -> None:
        """Sigue a la entidad que dice el estado real, si el equipo tiene una."""
        entity = self.manager.devices[self._id]["state_entity"]
        if entity == self._watched:
            return
        if self._unwatch:
            self._unwatch()
            self._unwatch = None
        self._watched = entity
        if entity:
            self._unwatch = async_track_state_change_event(self.hass, [entity], self._real_changed)

    @callback
    def _real_changed(self, _event) -> None:
        self.manager.changed()

    @callback
    def _updated(self) -> None:
        if self._id in self.manager.devices:
            self._watch()
            super()._updated()

    @property
    def available(self) -> bool:
        return self.manager.bridge.online and self._id in self.manager.devices

    @property
    def is_on(self) -> bool | None:
        return self.manager.state(self._id)["power"]

    @property
    def assumed_state(self) -> bool:
        return not self.manager.state(self._id)["power_real"]

    async def _power(self, on: bool) -> None:
        try:
            if not await self.manager.power(self._id, on):
                raise HomeAssistantError("Solo tiene la tecla de alternar y no se sabe si está encendido")
        except BridgeError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._power(False)

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        delay = kwargs.get(ATTR_DELAY_SECS, 0.4)
        first = True
        try:
            for _ in range(kwargs.get(ATTR_NUM_REPEATS, 1)):
                for key in command:
                    if not first:
                        await asyncio.sleep(delay)
                    first = False
                    await self.manager.press(self._id, key)
        except BridgeError as err:
            raise HomeAssistantError(str(err)) from err


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    track_items(
        hass, manager, "remote", "device", lambda: manager.devices, lambda i: DeviceRemote(manager, i), async_add_entities
    )
