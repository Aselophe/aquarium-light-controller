"""Constantes de l'intégration Aquarium Light Controller."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "aquarium_light"

PLATFORMS: Final = [Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

CONF_LIGHT_ENTITY: Final = "light_entity"
CONF_PROFILES: Final = "profiles"

# Champs des formulaires de l'OptionsFlow
CONF_PROFILES_JSON: Final = "profiles_json"
CONF_PROFILE_NAME: Final = "profile_name"
CONF_POINT_TIME: Final = "point_time"
CONF_POINT_BRIGHTNESS: Final = "point_brightness"

UPDATE_INTERVAL: Final = timedelta(seconds=30)

STORAGE_VERSION: Final = 1

DEFAULT_PROFILE: Final = "Normal"
DEFAULT_AUTO_ENABLED: Final = True

DEFAULT_PROFILES: Final[dict[str, dict[str, int]]] = {
    "Normal": {"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0},
    "Entretien": {"00:00": 255, "23:59": 255},
    "Anti-algues": {"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0},
}

# ---------------------------------------------------------------- version 2
from .program import MOON_ROLE, ROLES, WATER_TYPES  # noqa: E402  (réexport)

CONF_PROGRAMS: Final = "programs"
CONF_WATER_TYPE: Final = "water_type"
CONF_MAINTENANCE_LEVEL: Final = "maintenance_level"
CONF_MAINTENANCE_DURATION: Final = "maintenance_duration"
CONF_UPDATE_INTERVAL: Final = "update_interval"

SUBENTRY_LAMP: Final = "lamp"

DEFAULT_OPTIONS_BASE: Final[dict[str, int]] = {
    CONF_MAINTENANCE_LEVEL: 100,
    CONF_MAINTENANCE_DURATION: 60,
    CONF_UPDATE_INTERVAL: 30,
}

__all__ = ["MOON_ROLE", "ROLES", "WATER_TYPES"]
