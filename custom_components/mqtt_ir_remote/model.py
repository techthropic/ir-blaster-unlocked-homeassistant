# SPDX-License-Identifier: GPL-3.0-or-later
"""Validación de lo que el usuario crea: equipos, páginas, favoritos, gestos y acciones."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from .const import SLOTS_PER_PAGE

ID = vol.All(str, vol.Match(r"^[a-z0-9_-]{1,32}$"))
NAME = vol.All(str, vol.Strip, vol.Length(min=1, max=40))
LABEL = vol.All(str, vol.Length(max=40))
KEY = vol.All(str, vol.Match(r"^[A-Za-z0-9_+\-]{1,20}$"))
CAPTURE = vol.All(str, vol.Match(r"^[a-z0-9-]{1,15}$"))
CAPTURE_DATA = vol.All(str, vol.Match(r"^(?:[0-9A-Fa-f]{2}){1,400}$"))
CODE = vol.All(str, vol.Match(r"^(?:[A-Z][0-9]{4}|[0-9A-Fa-f]{4})$"))
ICON = vol.All(str, vol.Match(r"^(?:[a-z0-9]+:[a-z0-9-]+)?$"), vol.Length(max=60))
COLOR = vol.All(str, vol.Match(r"^(?:#[0-9a-fA-F]{6})?$"))
ENTITY = vol.All(str, vol.Match(r"^[a-z0-9_]+\.[a-z0-9_]+$"))
SERVICE = vol.All(str, vol.Match(r"^[a-z0-9_]+\.[a-z0-9_]+$"))
PANEL = vol.In(["numpad", "arrows", "gestures", "favorites"])
GESTURE = vol.In(["up", "down", "left", "right", "tap", "double_tap"])


def _key_or_panel(value: dict[str, Any]) -> dict[str, Any]:
    if bool(value.get("key")) == bool(value.get("panel")):
        raise vol.Invalid("un botón lleva una tecla o un panel, no ambos")
    return value


BUTTON = vol.All(
    vol.Schema(
        {
            vol.Optional("device_id"): ID,  # solo en las pantallas de una acción
            vol.Optional("key"): KEY,
            vol.Optional("panel"): PANEL,
            vol.Optional("name", default=""): LABEL,
            vol.Optional("icon", default=""): ICON,
            vol.Optional("color", default=""): COLOR,
            vol.Optional("continuous", default=False): bool,
        }
    ),
    _key_or_panel,
)

PAGE = vol.Schema(
    {
        vol.Optional("name", default=""): LABEL,
        vol.Required("slots"): vol.All(
            [vol.Any(None, BUTTON)], vol.Length(min=SLOTS_PER_PAGE, max=SLOTS_PER_PAGE)
        ),
    }
)

KEY_REF = vol.Schema({vol.Optional("device_id"): ID, vol.Required("key"): KEY})
GESTURES = vol.Schema({vol.Optional(GESTURE): KEY_REF})

FAVORITE = vol.Schema(
    {
        vol.Required("id"): ID,
        vol.Required("name"): NAME,
        vol.Optional("icon", default=""): ICON,
        vol.Optional("color", default=""): COLOR,
        # el punto es el delimitador de los canales digitales (7.1)
        vol.Required("digits"): vol.All(str, vol.Match(r"^[0-9]{1,5}(?:\.[0-9]{1,3})?$")),
        vol.Optional("enter", default=False): bool,
    }
)

DEVICE = vol.Schema(
    {
        vol.Required("id"): ID,
        vol.Optional("rev", default=0): int,  # sube con cada cambio: quien guarda un borrador viejo recibe un conflicto
        vol.Required("name"): NAME,
        vol.Optional("type", default="T"): vol.All(str, vol.Match(r"^[A-Z]$")),
        vol.Optional("icon", default="mdi:television"): ICON,
        vol.Optional("color", default=""): COLOR,
        vol.Optional("code", default=None): vol.Any(None, CODE),
        # tecla -> captura. Reemplaza la tecla del código, o agrega una que no existe en él
        vol.Optional("learned", default=dict): vol.Schema({KEY: CAPTURE}),
        # nombre visible de las teclas agregadas por el usuario
        vol.Optional("key_names", default=dict): vol.Schema({KEY: LABEL}),
        vol.Optional("delimiter", default=None): vol.Any(None, KEY),
        vol.Optional("state_entity", default=None): vol.Any(None, ENTITY),
        vol.Optional("pages", default=list): vol.All([PAGE], vol.Length(max=12)),
        vol.Optional("favorites", default=list): vol.All([FAVORITE], vol.Length(max=36)),
        vol.Optional("gestures", default=dict): GESTURES,
    }
)

STEP = vol.Any(
    vol.Schema({vol.Required("type"): "key", vol.Required("device_id"): ID, vol.Required("key"): KEY}),
    vol.Schema(
        {vol.Required("type"): "wait", vol.Required("seconds"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=60))}
    ),
    vol.Schema({vol.Required("type"): "favorite", vol.Required("device_id"): ID, vol.Required("favorite_id"): ID}),
    vol.Schema(
        {vol.Required("type"): "service", vol.Required("service"): SERVICE, vol.Optional("entity_id"): vol.Any(None, ENTITY)}
    ),
)

ACTION = vol.Schema(
    {
        vol.Required("id"): ID,
        vol.Optional("rev", default=0): int,
        vol.Required("name"): NAME,
        vol.Optional("icon", default="mdi:play-circle"): ICON,
        vol.Optional("color", default=""): COLOR,
        vol.Optional("devices", default=list): vol.All(
            [vol.Schema({vol.Required("device_id"): ID, vol.Required("power"): bool})], vol.Length(max=16)
        ),
        vol.Optional("wait", default=0): vol.All(vol.Coerce(float), vol.Range(min=0, max=60)),
        vol.Optional("steps", default=list): vol.All([STEP], vol.Length(max=40)),
        vol.Optional("pages", default=list): vol.All([PAGE], vol.Length(max=12)),
        vol.Optional("gestures", default=dict): GESTURES,
    }
)

EXPORT = vol.Schema(
    {
        vol.Required("devices"): vol.All([DEVICE], vol.Length(max=64)),
        vol.Optional("actions", default=list): vol.All([ACTION], vol.Length(max=64)),
        vol.Optional("captures", default=dict): vol.Schema({CAPTURE: CAPTURE_DATA}),
    },
    extra=vol.REMOVE_EXTRA,
)


def check_references(devices: dict[str, dict], actions: list[dict]) -> None:
    """Una acción solo puede nombrar equipos y favoritos que existen."""
    for action in actions:
        used = [d["device_id"] for d in action["devices"]]
        used += [s["device_id"] for s in action["steps"] if "device_id" in s]
        used += [b["device_id"] for p in action["pages"] for b in p["slots"] if b and "device_id" in b]
        used += [g["device_id"] for g in action["gestures"].values() if "device_id" in g]
        if missing := set(used) - set(devices):
            raise vol.Invalid(f"la acción «{action['name']}» usa un equipo que no existe: {', '.join(sorted(missing))}")
        for step in action["steps"]:
            if step["type"] == "favorite" and not any(
                f["id"] == step["favorite_id"] for f in devices[step["device_id"]]["favorites"]
            ):
                raise vol.Invalid(f"la acción «{action['name']}» usa un favorito que no existe")
        for slot in (b for p in action["pages"] for b in p["slots"] if b):
            if "device_id" not in slot:
                raise vol.Invalid(f"un botón de «{action['name']}» no dice de qué equipo es")


def slug(text: str) -> str:
    """Identificador corto a partir de un nombre."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:20] or "x"
