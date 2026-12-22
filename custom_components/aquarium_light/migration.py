"""Conversion d'une entrée version 1 (une lampe, profils 0-255) en version 2.

Python pur, sans dépendance à Home Assistant.
"""

from __future__ import annotations

from collections.abc import Mapping

from .const import CONF_PROGRAMS, CONF_WATER_TYPE, DEFAULT_OPTIONS_BASE
from .program import validate_programs

V1_LIGHT_ENTITY = "light_entity"
V1_PROFILES = "profiles"
V1_MAINTENANCE_PROFILE = "Entretien"
V1_DEFAULT_PROFILES: dict[str, dict[str, int]] = {
    "Normal": {"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0},
    "Entretien": {"00:00": 255, "23:59": 255},
    "Anti-algues": {"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0},
}


def _program(points: Mapping[str, int]) -> dict[str, dict]:
    return {
        "white": {
            "mode": "points",
            "points": {t: round(v * 100 / 255, 1) for t, v in points.items()},
            "interpolation": "linear",
        }
    }


def migrate_v1(data: Mapping, options: Mapping, light_name: str) -> tuple[dict, str, dict]:
    """Renvoie (options v2, titre de la lampe, données de la sous-entrée lampe)."""
    profiles = dict(options.get(V1_PROFILES) or V1_DEFAULT_PROFILES)
    if len(profiles) > 1:
        profiles.pop(V1_MAINTENANCE_PROFILE, None)  # remplacé par le switch Maintenance

    light = options.get(V1_LIGHT_ENTITY, data[V1_LIGHT_ENTITY])
    new_options = {
        CONF_PROGRAMS: validate_programs({name: _program(p) for name, p in profiles.items()}),
        CONF_WATER_TYPE: "freshwater",
        **DEFAULT_OPTIONS_BASE,
    }
    lamp = {
        "modes": {light: "brightness"},
        "channels": [
            {"entity_id": light, "component": "brightness", "role": "white", "scale": 100, "offset_min": 0}
        ],
    }
    return new_options, light_name, lamp
