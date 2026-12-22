"""Programmes d'éclairage : un programme = une courbe par rôle de canal.

Python pur, sans dépendance à Home Assistant.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .curve import (
    CompiledCurve,
    ProfileError,
    compile_curve,
    compile_night,
    evaluate,
    night_window,
    validate_curve,
)

ROLES: tuple[str, ...] = ("white", "blue", "actinic", "red", "green", "uv", "moon")
MAIN_ROLE = "white"
MOON_ROLE = "moon"
WATER_TYPES: tuple[str, ...] = ("freshwater", "saltwater")


def _name(raw: Any, where: str) -> str:
    name = str(raw).strip() if isinstance(raw, str) else ""
    if not name:
        raise ProfileError("invalid_name", where or repr(raw))
    return name


def _validate_program(name: str, program: Any) -> dict[str, dict]:
    if not isinstance(program, dict):
        raise ProfileError("invalid_structure", name)
    if not program:
        raise ProfileError("empty_profile", name)
    result: dict[str, dict] = {}
    for raw_role, curve in program.items():
        role = _name(raw_role, f"{name} / {raw_role!r}")
        if role in result:
            raise ProfileError("invalid_name", f"{name} / {role}")
        result[role] = validate_curve(curve, f"{name} / {role}")
    if main_role(result) is None:
        raise ProfileError("no_main_curve", name)
    return result


def validate_programs(data: Any) -> dict[str, dict[str, dict]]:
    """Valide l'ensemble des programmes {nom: {rôle: courbe}} et le renvoie normalisé."""
    if not isinstance(data, dict):
        raise ProfileError("invalid_structure", "{}")
    if not data:
        raise ProfileError("no_profile")
    result: dict[str, dict[str, dict]] = {}
    for raw_name, program in data.items():
        name = _name(raw_name, repr(raw_name))
        if name in result:
            raise ProfileError("invalid_name", name)
        result[name] = _validate_program(name, program)
    return result


def main_role(program: dict[str, dict]) -> str | None:
    """Rôle qui définit le jour : `white`, sinon le premier rôle qui n'est pas une courbe de nuit."""
    day_roles = [role for role, curve in program.items() if curve.get("mode") != "night"]
    if not day_roles:
        return None
    return MAIN_ROLE if MAIN_ROLE in day_roles else day_roles[0]


def compile_program(program: dict[str, dict]) -> dict[str, CompiledCurve]:
    """Compile toutes les courbes d'un programme validé."""
    compiled = {
        role: compile_curve(curve)
        for role, curve in program.items()
        if curve["mode"] != "night"
    }
    main = main_role(program)
    window = night_window(compiled[main]) if main is not None else None
    for role, curve in program.items():
        if curve["mode"] == "night":
            compiled[role] = compile_night(curve, window)
    return {role: compiled[role] for role in program}


# ------------------------------------------------------------- préréglages
def _simple(sunrise: str, sunset: str, ramp_min: int, peak: float, siesta: dict | None = None) -> dict:
    return {
        "mode": "simple",
        "sunrise": sunrise,
        "sunset": sunset,
        "ramp_min": ramp_min,
        "peak": float(peak),
        "siesta": siesta,
    }


def _moon(level: float = 3) -> dict:
    return {"mode": "night", "level": float(level), "min_level": 0.0, "follow_phase": True, "ramp_min": 30}


def _reef(factor: float) -> dict[str, dict]:
    return {
        "blue": _simple("09:00", "21:00", 90, 90 * factor),
        "actinic": _simple("09:00", "21:00", 90, 90 * factor),
        "white": _simple("11:00", "19:00", 90, 60 * factor),
        "uv": _simple("11:00", "19:00", 60, 30 * factor),
        "moon": _moon(),
    }


_PRESETS: dict[str, dict[str, dict[str, dict]]] = {
    "freshwater": {
        "Normal": {
            "white": _simple("10:00", "20:00", 60, 80),
            "red": _simple("10:00", "20:00", 60, 40),
            "blue": _simple("10:00", "20:00", 60, 20),
            "moon": _moon(),
        },
        "Anti-algues": {
            "white": _simple("11:00", "17:00", 60, 60, {"start": "13:00", "end": "15:00", "level": 20.0}),
            "moon": _moon(),
        },
    },
    "saltwater": {
        "Récif": _reef(1),
        "Acclimatation douce": _reef(0.5),
    },
}


def default_programs(water_type: str) -> dict[str, dict[str, dict]]:
    """Programmes de départ pour un type d'eau (copie indépendante)."""
    if water_type not in _PRESETS:
        raise ValueError(f"type d'eau inconnu : {water_type}")
    return deepcopy(_PRESETS[water_type])


# ------------------------------------------------------------ échantillons
def sample_program(
    program: dict[str, dict], illumination: float, step_min: int = 5
) -> dict[str, list[list[float]]]:
    """Courbes d'un programme validé, échantillonnées de 0 à 1440 min (pour la carte).

    Pour une courbe de nuit, la valeur est l'intensité réellement visée :
    enveloppe × niveau, modulé par la phase de la lune si `follow_phase`.
    """
    compiled = compile_program(program)
    samples: dict[str, list[list[float]]] = {}
    for role, curve in compiled.items():
        raw = program[role]
        factor = 1.0
        if raw["mode"] == "night":
            base = (
                raw["min_level"] + (raw["level"] - raw["min_level"]) * illumination
                if raw.get("follow_phase", True)
                else raw["level"]
            )
            factor = base / 100
        samples[role] = [
            [minute, round(evaluate(curve, minute * 60).value * factor, 1) + 0.0]
            for minute in range(0, 1441, step_min)
        ]
    return samples
