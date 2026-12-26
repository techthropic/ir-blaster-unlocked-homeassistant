# SPDX-License-Identifier: GPL-3.0-or-later
"""MQTT IR Remote: control remoto universal para cualquier puente infrarrojo que cumpla el contrato MQTT."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, mqtt
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .catalog import Catalog
from .const import DOMAIN, PLATFORMS, STORAGE_VERSION, VERSION
from .manager import Manager

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD_URL = f"/{DOMAIN}/mqtt-ir-remote-card.js"

type IRConfigEntry = ConfigEntry[Manager]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Lo común a todos los puentes: catálogo, tarjeta y comandos de la interfaz."""
    hass.data[DOMAIN] = {"catalog": await hass.async_add_executor_job(Catalog)}
    card = Path(__file__).parent / "frontend" / "mqtt-ir-remote-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), False)])
    # La versión y la fecha en la dirección evitan que el navegador use una copia vieja
    stamp = int((await hass.async_add_executor_job(card.stat)).st_mtime)
    frontend.add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}-{stamp}")
    websocket.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: IRConfigEntry) -> bool:
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("MQTT no está disponible")
    manager = Manager(hass, entry)
    await manager.async_start()
    entry.runtime_data = manager
    # Antes que las plataformas: los equipos cuelgan de este dispositivo
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}, name=entry.title
    )
    manager.bridge_device_id = device.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_options_changed))
    return True


async def _options_changed(hass: HomeAssistant, entry: IRConfigEntry) -> None:
    entry.runtime_data.start_backup()


async def async_unload_entry(hass: HomeAssistant, entry: IRConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
