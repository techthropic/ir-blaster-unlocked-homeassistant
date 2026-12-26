# SPDX-License-Identifier: GPL-3.0-or-later
"""Constantes de MQTT IR Remote."""

DOMAIN = "mqtt_ir_remote"
VERSION = "0.1.0"
PLATFORMS = ["binary_sensor", "button", "remote", "sensor"]

CONF_BASE_TOPIC = "base_topic"
CONF_BACKUP = "backup_captures"

STORAGE_VERSION = 1

# Acciones que se suponen cuando el puente no anuncia «contrato» ni «capacidades»
V1_CAPABILITIES = [
    "emitir",
    "emitir_captura",
    "aprender",
    "cancelar",
    "guardar_captura",
    "leer_captura",
    "borrar_captura",
]

EXPIRE_MS = 15000  # despertar un puente a pilas puede tomar unos 10 s
LEARN_EXPIRE_MS = 60000
HOLD_CAP_MS = 1500  # tope de cada «mantener»; la tarjeta lo renueva mientras se presiona
SEQUENCE_MAX = 8
SEQUENCE_GAP_MS = 300
SLOTS_PER_PAGE = 9

# Capturas creadas por esta integración: solo estas se borran solas al quedar sin uso
CAPTURE_PREFIX = "k-"

# Lo que se supone que cambia en el equipo cuando el puente acepta la tecla
KEY_EFFECTS = {
    "power": ("power", "toggle"),
    "encender": ("power", True),
    "apagar": ("power", False),
    "silencio": ("mute", "toggle"),
    "hdmi1": ("input", "HDMI 1"),
    "hdmi2": ("input", "HDMI 2"),
    "hdmi3": ("input", "HDMI 3"),
    "hdmi4": ("input", "HDMI 4"),
}
# Las mismas teclas escritas por número, como las admite el contrato
KEY_ALIASES = {
    "01": "power",
    "02": "encender",
    "03": "apagar",
    "08": "silencio",
    "49": "hdmi1",
    "4A": "hdmi2",
    "4B": "hdmi3",
    "4C": "hdmi4",
}


def signal_update(entry_id: str) -> str:
    """Señal interna: algo cambió en esta entrada."""
    return f"{DOMAIN}_{entry_id}_update"
