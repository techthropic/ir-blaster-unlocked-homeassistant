# SPDX-License-Identifier: GPL-3.0-or-later
"""Base de las entidades y alta de las que dependen de lo que crea el usuario."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, signal_update
from .manager import Manager


class IREntity(Entity):
    """Entidad del puente."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: Manager, key: str) -> None:
        self.manager = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, manager.entry.entry_id)},
            name=manager.entry.title,
            model=manager.bridge.status.get("aparato"),
            sw_version=manager.bridge.status.get("firmware"),
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, signal_update(self.manager.entry.entry_id), self._updated)
        )

    @callback
    def _updated(self) -> None:
        self.async_write_ha_state()


@callback
def track_items(
    hass: HomeAssistant,
    manager: Manager,
    platform: str,
    prefix: str,
    ids: Callable[[], Iterable[str]],
    create: Callable[[str], Entity],
    add: Callable[[list[Entity]], None],
) -> None:
    """Crea una entidad por cada elemento y quita del registro la de los que se borran."""
    known: set[str] = set()
    entry_id = manager.entry.entry_id
    start = f"{entry_id}_{prefix}_"

    @callback
    def sync() -> None:
        current = set(ids())
        if new := current - known:
            add([create(i) for i in ids() if i in new])
        known.clear()
        known.update(current)
        registry = er.async_get(hass)
        for entry in er.async_entries_for_config_entry(registry, entry_id):
            if entry.domain == platform and entry.unique_id.startswith(start):
                if entry.unique_id.removeprefix(start) not in current:
                    registry.async_remove(entry.entity_id)
                    if platform == "remote" and entry.device_id:
                        dr.async_get(hass).async_remove_device(entry.device_id)

    sync()
    manager.entry.async_on_unload(async_dispatcher_connect(hass, signal_update(entry_id), sync))
