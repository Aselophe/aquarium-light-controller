"""Validation des profils et interpolation des courbes (Python pur, sans dépendance HA)."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")

SECONDS_PER_DAY = 86400


class ProfileError(ValueError):
    """Profil invalide. `code` correspond à une clé de traduction `options.error`."""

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
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}"


def _parse_brightness(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProfileError("invalid_brightness", where)
    if isinstance(value, float):
        if not value.is_integer():
            raise ProfileError("invalid_brightness", where)
        value = int(value)
    if not 0 <= value <= 255:
        raise ProfileError("invalid_brightness", where)
    return value


def validate_profile(name: str, points: Any) -> dict[str, int]:
    """Valide un profil et le renvoie normalisé (heures "HH:MM" triées)."""
    if not isinstance(points, dict):
        raise ProfileError("invalid_structure", name)
    if not points:
        raise ProfileError("empty_profile", name)
    parsed: dict[int, int] = {}
    for raw_time, raw_value in points.items():
        seconds = parse_time(raw_time)
        if seconds in parsed:
            raise ProfileError("duplicate_time", f"{name} / {format_time(seconds)}")
        parsed[seconds] = _parse_brightness(raw_value, f"{name} / {raw_time}")
    return {format_time(s): parsed[s] for s in sorted(parsed)}


def validate_profiles(data: Any) -> dict[str, dict[str, int]]:
    """Valide l'ensemble des profils {nom: {"HH:MM": 0-255}}."""
    if not isinstance(data, dict):
        raise ProfileError("invalid_structure", "{}")
    if not data:
        raise ProfileError("no_profile")
    result: dict[str, dict[str, int]] = {}
    for raw_name, points in data.items():
        name = str(raw_name).strip()
        if not name:
            raise ProfileError("invalid_name", repr(raw_name))
        if name in result:
            raise ProfileError("invalid_name", name)
        result[name] = validate_profile(name, points)
    return result


def profile_points(profile: dict[str, int]) -> list[tuple[int, int]]:
    """Profil (déjà validé) -> liste triée de (secondes, luminosité)."""
    return sorted((parse_time(t), int(v)) for t, v in profile.items())


@dataclass(frozen=True, slots=True)
class CurveResult:
    """Résultat d'un calcul de courbe."""

    exact: float  # valeur interpolée non arrondie
    brightness: int  # valeur arrondie 0-255
    previous: tuple[int, int]  # point (secondes, valeur) précédent
    next: tuple[int, int]  # point (secondes, valeur) suivant


def compute(points: list[tuple[int, int]], seconds: float) -> CurveResult:
    """Interpolation linéaire à la seconde près entre le point précédent et le suivant.

    Entre le dernier point de la journée et le premier (la "nuit"), la valeur du
    dernier point est maintenue : un profil qui finit à 0 reste éteint jusqu'au
    premier point du lendemain.
    """
    if not points:
        raise ProfileError("empty_profile")
    seconds = seconds % SECONDS_PER_DAY
    first, last = points[0], points[-1]

    if len(points) == 1 or seconds < first[0] or seconds >= last[0]:
        exact = float(last[1])
        previous, following = last, first
    else:
        previous, following = first, last
        for i in range(len(points) - 1):
            if points[i][0] <= seconds < points[i + 1][0]:
                previous, following = points[i], points[i + 1]
                break
        span = following[0] - previous[0]
        ratio = (seconds - previous[0]) / span
        exact = previous[1] + (following[1] - previous[1]) * ratio

    brightness = max(0, min(255, math.floor(exact + 0.5)))
    return CurveResult(exact, brightness, previous, following)
