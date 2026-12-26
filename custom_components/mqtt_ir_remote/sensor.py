# SPDX-License-Identifier: GPL-3.0-or-later
"""Sesión, pilas y último corte del aparato."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfElectricPotential
from homeassistant.util import dt as dt_util

from .entity import IREntity

SESSIONS = {"conectando": "connecting", "lista": "ready", "descanso": "idle", "perdida": "lost"}


class Session(IREntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(SESSIONS.values())
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "session"

    @property
    def available(self) -> bool:
        return self.manager.bridge.online

    @property
    def native_value(self) -> str | None:
        return SESSIONS.get(self.manager.bridge.status.get("sesion"))


class Battery(IREntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "battery"

    @property
    def available(self) -> bool:
        return self.manager.bridge.online

    @property
    def native_value(self) -> float | None:
        value = self.manager.bridge.status.get("bateria_v")
        return value if isinstance(value, int | float) else None


class LastCut(IREntity, SensorEntity):
    """Cuándo se cortó la conexión con el aparato. El motivo va en un atributo, tal como lo dice el puente."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "last_cut"

    @property
    def native_value(self):
        cut = self.manager.last_cut
        return dt_util.parse_datetime(cut["at"]) if cut and cut["at"] else None

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        cut = self.manager.last_cut
        return {"reason": cut["reason"]} if cut else None


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    async_add_entities([Session(manager, "session"), Battery(manager, "battery"), LastCut(manager, "last_cut")])
