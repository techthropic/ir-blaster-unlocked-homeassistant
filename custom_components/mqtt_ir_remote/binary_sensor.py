# SPDX-License-Identifier: GPL-3.0-or-later
"""Si el puente está conectado al broker."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory

from .entity import IREntity


class Online(IREntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "online"

    @property
    def is_on(self) -> bool:
        return self.manager.bridge.online


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([Online(entry.runtime_data, "online")])
