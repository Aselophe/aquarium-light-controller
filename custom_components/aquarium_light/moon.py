"""Phase de la lune, calculée localement (Python pur, sans dépendance).

Précision d'environ une demi-journée : largement suffisante pour moduler
une lumière de nuit d'aquarium.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math

SYNODIC_MONTH = 29.530588853  # jours
REFERENCE_NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)

PHASE_KEYS = (
    "new_moon",
    "waxing_crescent",
    "first_quarter",
    "waxing_gibbous",
    "full_moon",
    "waning_gibbous",
    "last_quarter",
    "waning_crescent",
)


def moon_age(when: datetime) -> float:
    """Âge de la lune en jours depuis la dernière nouvelle lune, dans [0, SYNODIC_MONTH)."""
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError("when doit avoir un fuseau horaire")
    days = (when - REFERENCE_NEW_MOON).total_seconds() / 86400
    return days % SYNODIC_MONTH


def illumination(when: datetime) -> float:
    """Fraction éclairée du disque lunaire, de 0 (nouvelle lune) à 1 (pleine lune)."""
    return (1 - math.cos(2 * math.pi * moon_age(when) / SYNODIC_MONTH)) / 2


def phase_key(when: datetime) -> str:
    """Nom de la phase parmi PHASE_KEYS (clé de traduction)."""
    index = int(moon_age(when) / SYNODIC_MONTH * 8 + 0.5) % 8
    return PHASE_KEYS[index]
