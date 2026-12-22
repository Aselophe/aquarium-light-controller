from datetime import datetime, timedelta, timezone

import pytest

from custom_components.aquarium_light.moon import (
    REFERENCE_NEW_MOON,
    SYNODIC_MONTH,
    illumination,
    moon_age,
    phase_key,
)

UTC = timezone.utc


def test_known_full_moon():
    d = datetime(2024, 1, 25, 17, 54, tzinfo=UTC)
    assert illumination(d) > 0.99 and phase_key(d) == "full_moon"


def test_known_new_moon():
    d = datetime(2025, 1, 29, 12, 36, tzinfo=UTC)
    assert illumination(d) < 0.01 and phase_key(d) == "new_moon"


def test_quarter_and_naive():
    d = REFERENCE_NEW_MOON + timedelta(days=SYNODIC_MONTH / 4)
    assert illumination(d) == pytest.approx(0.5) and phase_key(d) == "first_quarter"
    with pytest.raises(ValueError):
        illumination(datetime(2024, 1, 1))


def test_age_range():
    assert 0 <= moon_age(REFERENCE_NEW_MOON - timedelta(days=1)) < SYNODIC_MONTH
