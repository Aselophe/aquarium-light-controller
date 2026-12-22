"""Constantes de l'intégration Aquarium Light Controller (Python pur, sans Home Assistant)."""

from __future__ import annotations

from typing import Final

from .program import MOON_ROLE, ROLES, WATER_TYPES

DOMAIN: Final = "aquarium_light"
VERSION: Final = "2.2.0"

CONF_PROGRAMS: Final = "programs"
CONF_WATER_TYPE: Final = "water_type"
CONF_MAINTENANCE_LEVEL: Final = "maintenance_level"
CONF_MAINTENANCE_DURATION: Final = "maintenance_duration"
CONF_UPDATE_INTERVAL: Final = "update_interval"

SUBENTRY_LAMP: Final = "lamp"

STORAGE_VERSION: Final = 1

DEFAULT_AUTO_ENABLED: Final = True
DEFAULT_MAX_INTENSITY: Final = 100.0

DEFAULT_OPTIONS_BASE: Final[dict[str, int]] = {
    CONF_MAINTENANCE_LEVEL: 100,
    CONF_MAINTENANCE_DURATION: 60,
    CONF_UPDATE_INTERVAL: 30,
}

__all__ = ["MOON_ROLE", "ROLES", "WATER_TYPES"]
