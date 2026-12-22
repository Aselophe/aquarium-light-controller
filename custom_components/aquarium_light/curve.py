"""Courbes d'intensité (en %) : validation, compilation, évaluation.

Python pur, sans dépendance à Home Assistant.

Trois modes de courbe :
- ``simple`` : lever, coucher, durée de rampe, pic, sieste facultative ;
- ``points`` : points « HH:MM » → % saisis à la main ;
- ``night``  : lumière de nuit allumée entre le coucher et le lever de la
  courbe principale du programme (enveloppe 0-100, le niveau réel est
  appliqué par le moteur).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Literal

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")

SECONDS_PER_DAY = 86400
MINUTES_PER_DAY = 1440

Shape = Literal["linear", "smooth"]
Wrap = Literal["hold", "cyclic"]


class ProfileError(ValueError):
    """Programme ou courbe invalide. `code` correspond à une clé de traduction d'erreur."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def parse_time(value: str) -> int:
    """Convertit "HH:MM" (ou "HH:MM:SS", secondes ignorées) en secondes depuis minuit."""
    match = _TIME_RE.match(str(value).strip())
    if match is None:
        raise ProfileError("invalid_time", str(value))
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60


def format_time(seconds: int) -> str:
    """Secondes depuis minuit -> "HH:MM"."""
    seconds = int(seconds) % SECONDS_PER_DAY
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}"


def smooth(ratio: float) -> float:
    """Transition en S (sinusoïde) : 0 → 0, 0,5 → 0,5, 1 → 1."""
    return 0.5 - 0.5 * math.cos(math.pi * ratio)


@dataclass(frozen=True, slots=True)
class CompiledCurve:
    """Courbe prête à évaluer : points triés (secondes, %)."""

    points: tuple[tuple[int, float], ...]
    shape: Shape
    wrap: Wrap


@dataclass(frozen=True, slots=True)
class CurveValue:
    """Valeur d'une courbe à un instant, avec le point précédent et le suivant."""

    value: float
    previous: tuple[int, float]
    next: tuple[int, float]


# --------------------------------------------------------------- validation
def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return float(value)


def _intensity(value: Any, where: str, code: str = "invalid_intensity") -> float:
    number = _number(value)
    if number is None or not 0 <= number <= 100:
        raise ProfileError(code, where)
    return round(number, 1)


def _integer(value: Any, where: str, code: str, low: int, high: int | None = None) -> int:
    number = _number(value)
    if number is None or not number.is_integer():
        raise ProfileError(code, where)
    number = int(number)
    if number < low or (high is not None and number > high):
        raise ProfileError(code, where)
    return number


def _validate_simple(curve: dict, where: str) -> dict:
    sunrise = parse_time(curve.get("sunrise", ""))
    sunset = parse_time(curve.get("sunset", ""))
    ramp_min = _integer(curve.get("ramp_min"), where, "invalid_ramp", 1)
    peak = _intensity(curve.get("peak"), where)
    if peak <= 0:
        raise ProfileError("invalid_intensity", where)
    day = (sunset - sunrise) % SECONDS_PER_DAY
    ramp = ramp_min * 60
    if day == 0 or 2 * ramp > day:
        raise ProfileError("invalid_ramp", where)

    siesta = curve.get("siesta")
    normalized_siesta = None
    if siesta is not None:
        if not isinstance(siesta, dict):
            raise ProfileError("invalid_siesta", where)
        try:
            start = parse_time(siesta.get("start", ""))
            end = parse_time(siesta.get("end", ""))
        except ProfileError as err:
            raise ProfileError("invalid_siesta", where) from err
        level = _number(siesta.get("level"))
        pos_start = (start - sunrise) % SECONDS_PER_DAY
        pos_end = (end - sunrise) % SECONDS_PER_DAY
        if (
            level is None
            or not 0 <= level < peak
            or not ramp <= pos_start < pos_end <= day - ramp
            or pos_end - pos_start < ramp
        ):
            raise ProfileError("invalid_siesta", where)
        normalized_siesta = {
            "start": format_time(start),
            "end": format_time(end),
            "level": round(level, 1),
        }

    return {
        "mode": "simple",
        "sunrise": format_time(sunrise),
        "sunset": format_time(sunset),
        "ramp_min": ramp_min,
        "peak": peak,
        "siesta": normalized_siesta,
    }


def _validate_points(curve: dict, where: str) -> dict:
    points = curve.get("points")
    if not isinstance(points, dict):
        raise ProfileError("invalid_structure", where)
    if not points:
        raise ProfileError("empty_profile", where)
    parsed: dict[int, float] = {}
    for raw_time, raw_value in points.items():
        seconds = parse_time(raw_time)
        if seconds in parsed:
            raise ProfileError("duplicate_time", f"{where} / {format_time(seconds)}")
        parsed[seconds] = _intensity(raw_value, f"{where} / {raw_time}")
    interpolation = curve.get("interpolation", "linear")
    if interpolation not in ("linear", "smooth"):
        raise ProfileError("invalid_mode", where)
    wrap = curve.get("wrap", "hold")
    if wrap not in ("hold", "cyclic"):
        raise ProfileError("invalid_mode", where)
    normalized = {
        "mode": "points",
        "points": {format_time(s): parsed[s] for s in sorted(parsed)},
        "interpolation": interpolation,
    }
    if wrap == "cyclic":
        # entre le dernier moment et le premier, la lumière passe aussi minuit en douceur
        normalized["wrap"] = "cyclic"
    return normalized


def _validate_night(curve: dict, where: str) -> dict:
    level = _intensity(curve.get("level"), where)
    min_level = _intensity(curve.get("min_level", 0), where)
    if min_level > level:
        raise ProfileError("invalid_intensity", where)
    follow_phase = curve.get("follow_phase", True)
    if not isinstance(follow_phase, bool):
        raise ProfileError("invalid_structure", where)
    ramp_min = _integer(curve.get("ramp_min", 30), where, "invalid_ramp", 0, 240)
    return {
        "mode": "night",
        "level": level,
        "min_level": min_level,
        "follow_phase": follow_phase,
        "ramp_min": ramp_min,
    }


_VALIDATORS = {
    "simple": _validate_simple,
    "points": _validate_points,
    "night": _validate_night,
}


def validate_curve(curve: Any, where: str) -> dict:
    """Valide une courbe et la renvoie normalisée."""
    if not isinstance(curve, dict):
        raise ProfileError("invalid_structure", where)
    validator = _VALIDATORS.get(curve.get("mode"))
    if validator is None:
        raise ProfileError("invalid_mode", where)
    return validator(curve, where)


# -------------------------------------------------------------- compilation
def _sorted_points(points: dict[int, float]) -> tuple[tuple[int, float], ...]:
    return tuple(sorted((s % SECONDS_PER_DAY, v) for s, v in points.items()))


def compile_curve(curve: dict) -> CompiledCurve:
    """Compile une courbe validée de mode `simple` ou `points`."""
    mode = curve["mode"]
    if mode == "points":
        return CompiledCurve(
            points=tuple(sorted((parse_time(t), float(v)) for t, v in curve["points"].items())),
            shape=curve.get("interpolation", "linear"),
            wrap=curve.get("wrap", "hold"),
        )
    if mode != "simple":
        raise ProfileError("invalid_mode", mode)

    sunrise = parse_time(curve["sunrise"])
    sunset = parse_time(curve["sunset"])
    day = (sunset - sunrise) % SECONDS_PER_DAY
    ramp = curve["ramp_min"] * 60
    peak = float(curve["peak"])
    # positions dans la journée (depuis le lever), puis conversion en heure
    timeline: dict[int, float] = {0: 0.0, ramp: peak}
    siesta = curve.get("siesta")
    if siesta:
        start = (parse_time(siesta["start"]) - sunrise) % SECONDS_PER_DAY
        end = (parse_time(siesta["end"]) - sunrise) % SECONDS_PER_DAY
        level = float(siesta["level"])
        half = curve["ramp_min"] // 2 * 60  # minute entière : les moments restent en HH:MM
        timeline.update({start: peak, start + half: level, end - half: level, end: peak})
    timeline.update({day - ramp: peak, day: 0.0})
    return CompiledCurve(
        points=_sorted_points({sunrise + pos: v for pos, v in timeline.items()}),
        shape="smooth",
        wrap="cyclic",
    )


def to_points(curve: dict) -> dict:
    """Courbe validée -> même courbe en « moments de la journée » (mode points).

    Une courbe `simple` devient ses points à transition douce, reliés aussi
    par-dessus minuit (`wrap: cyclic`) : la lumière est identique à chaque instant. Les courbes `points` et `night` sont rendues telles quelles.
    """
    if curve["mode"] != "simple":
        return curve
    compiled = compile_curve(curve)
    return {
        "mode": "points",
        "points": {format_time(seconds): round(value, 1) for seconds, value in compiled.points},
        "interpolation": "smooth",
        "wrap": "cyclic",
    }


def compile_night(curve: dict, window: tuple[int, int] | None) -> CompiledCurve:
    """Compile une courbe `night` : enveloppe 0-100 sur la fenêtre de nuit."""
    if window is None:
        return CompiledCurve(points=((0, 0.0),), shape="linear", wrap="hold")
    start, end = window
    length = (end - start) % SECONDS_PER_DAY
    ramp = int(min(max(curve.get("ramp_min", 30) * 60, 60), length / 2))
    return CompiledCurve(
        points=_sorted_points(
            {start: 0.0, start + ramp: 100.0, end - ramp: 100.0, end: 0.0}
        ),
        shape="smooth",
        wrap="cyclic",
    )


# --------------------------------------------------------------- évaluation
def _interpolate(
    curve: CompiledCurve,
    previous: tuple[int, float],
    following: tuple[int, float],
    elapsed: float,
    span: float,
) -> CurveValue:
    ratio = elapsed / span if span else 0.0
    if curve.shape == "smooth":
        ratio = smooth(ratio)
    value = previous[1] + (following[1] - previous[1]) * ratio
    return CurveValue(value, previous, following)


def evaluate(curve: CompiledCurve, seconds: float) -> CurveValue:
    """Valeur de la courbe à `seconds` depuis minuit (modulo 24 h)."""
    points = curve.points
    seconds = seconds % SECONDS_PER_DAY
    first, last = points[0], points[-1]
    if len(points) == 1:
        return CurveValue(first[1], first, first)

    for previous, following in zip(points, points[1:]):
        if previous[0] <= seconds < following[0]:
            return _interpolate(
                curve, previous, following, seconds - previous[0], following[0] - previous[0]
            )

    # entre le dernier point de la journée et le premier
    if curve.wrap == "hold":
        return CurveValue(last[1], last, first)
    span = (first[0] - last[0]) % SECONDS_PER_DAY or SECONDS_PER_DAY
    elapsed = (seconds - last[0]) % SECONDS_PER_DAY
    return _interpolate(curve, last, first, elapsed, span)


def night_window(curve: CompiledCurve) -> tuple[int, int] | None:
    """Plus longue période cyclique où la courbe vaut 0, à la minute près.

    Renvoie (première minute à 0, dernière minute à 0) en secondes, ou None si
    la courbe ne s'éteint jamais ou est toujours éteinte.
    """
    dark = [evaluate(curve, m * 60).value == 0 for m in range(MINUTES_PER_DAY)]
    if all(dark) or not any(dark):
        return None
    best_start, best_length = 0, 0
    for minute in range(MINUTES_PER_DAY):
        if dark[minute] and not dark[minute - 1]:
            length = 0
            while dark[(minute + length) % MINUTES_PER_DAY]:
                length += 1
            if length > best_length:
                best_start, best_length = minute, length
    end = (best_start + best_length - 1) % MINUTES_PER_DAY
    return best_start * 60, end * 60
