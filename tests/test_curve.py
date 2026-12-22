import math

import pytest

from custom_components.aquarium_light.curve import (
    ProfileError,
    compile_curve,
    compile_night,
    evaluate,
    night_window,
    validate_curve,
)


def test_simple_shape():
    c = compile_curve(validate_curve({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80}, "t"))
    assert c.shape == "smooth" and c.wrap == "cyclic"
    assert evaluate(c, 9.5 * 3600).value == 0
    assert evaluate(c, 10.5 * 3600).value == pytest.approx(40)
    assert evaluate(c, 10.25 * 3600).value == pytest.approx(80 * (0.5 - 0.5 * math.cos(math.pi / 4)))
    assert evaluate(c, 15 * 3600).value == 80
    assert evaluate(c, 19.5 * 3600).value == pytest.approx(40)
    assert evaluate(c, 21 * 3600).value == 0


def test_simple_siesta():
    c = compile_curve(validate_curve({"mode": "simple", "sunrise": "11:00", "sunset": "17:00", "ramp_min": 60, "peak": 60,
                                      "siesta": {"start": "13:00", "end": "15:00", "level": 20}}, "t"))
    assert evaluate(c, 13 * 3600).value == 60
    assert evaluate(c, 13.25 * 3600).value == pytest.approx(40)
    assert evaluate(c, 14 * 3600).value == 20
    assert evaluate(c, 15 * 3600).value == 60


def test_simple_crosses_midnight():
    c = compile_curve(validate_curve({"mode": "simple", "sunrise": "14:00", "sunset": "01:00", "ramp_min": 60, "peak": 50}, "t"))
    assert evaluate(c, 0.25 * 3600).value > 0 and evaluate(c, 23 * 3600).value == 50 and evaluate(c, 2 * 3600).value == 0


def test_points_hold_and_smooth():
    raw = {"mode": "points", "points": {"22:00": 0, "15:00": 0.4, "17:00": 60}}
    v = validate_curve(raw, "t")
    assert list(v["points"]) == ["15:00", "17:00", "22:00"] and v["interpolation"] == "linear"
    c = compile_curve(v)
    assert c.wrap == "hold"
    assert evaluate(c, 16 * 3600).value == pytest.approx(30.2)
    assert evaluate(c, 23 * 3600).value == 0 and evaluate(c, 10 * 3600).value == 0
    s = compile_curve(validate_curve({**raw, "interpolation": "smooth"}, "t"))
    assert evaluate(s, 15.5 * 3600).value < evaluate(c, 15.5 * 3600).value


def test_night_window_and_night_curve():
    day = compile_curve(validate_curve({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80}, "t"))
    assert night_window(day) == (20 * 3600, 10 * 3600)
    n = compile_night(validate_curve({"mode": "night", "level": 3}, "t"), night_window(day))
    assert evaluate(n, 23 * 3600).value == 100 and evaluate(n, 15 * 3600).value == 0
    assert evaluate(n, 20.25 * 3600).value == pytest.approx(50)
    assert evaluate(compile_night(validate_curve({"mode": "night", "level": 3}, "t"), None), 0).value == 0
    always = compile_curve(validate_curve({"mode": "points", "points": {"00:00": 100}}, "t"))
    assert night_window(always) is None


def test_night_defaults():
    assert validate_curve({"mode": "night", "level": 3}, "t") == {
        "mode": "night", "level": 3.0, "min_level": 0.0, "follow_phase": True, "ramp_min": 30}


@pytest.mark.parametrize("curve,code", [
    ({"mode": "simple", "sunrise": "10:00", "sunset": "10:00", "ramp_min": 30, "peak": 80}, "invalid_ramp"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "11:00", "ramp_min": 31, "peak": 80}, "invalid_ramp"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 0}, "invalid_intensity"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80,
      "siesta": {"start": "10:30", "end": "14:00", "level": 20}}, "invalid_siesta"),
    ({"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80,
      "siesta": {"start": "13:00", "end": "15:00", "level": 90}}, "invalid_siesta"),
    ({"mode": "points", "points": {"10:00": 101}}, "invalid_intensity"),
    ({"mode": "points", "points": {}}, "empty_profile"),
    ({"mode": "points", "points": {"10:00": 1, "10:00:30": 2}}, "duplicate_time"),
    ({"mode": "laser"}, "invalid_mode"),
    ([1, 2], "invalid_structure"),
])
def test_validate_simple_rejects(curve, code):
    with pytest.raises(ProfileError) as err:
        validate_curve(curve, "t")
    assert err.value.code == code


# ------------------------------------------------------------ to_points
import pytest as _pytest

from custom_components.aquarium_light.curve import to_points


@_pytest.mark.parametrize(
    "raw",
    [
        {"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80},
        {"mode": "simple", "sunrise": "20:00", "sunset": "02:00", "ramp_min": 45, "peak": 55.5},
        {"mode": "simple", "sunrise": "11:00", "sunset": "17:00", "ramp_min": 60, "peak": 60,
         "siesta": {"start": "13:00", "end": "15:00", "level": 20}},
        {"mode": "simple", "sunrise": "23:30", "sunset": "10:00", "ramp_min": 60, "peak": 80},
        {"mode": "simple", "sunrise": "14:00", "sunset": "00:30", "ramp_min": 60, "peak": 80},
        {"mode": "simple", "sunrise": "09:00", "sunset": "19:00", "ramp_min": 61, "peak": 70,
         "siesta": {"start": "12:00", "end": "14:30", "level": 10}},
    ],
)
def test_to_points_is_exact(raw):
    simple = validate_curve(raw, "t")
    points = to_points(simple)
    assert points["mode"] == "points" and points["interpolation"] == "smooth"
    assert validate_curve(points, "t") == points
    a, b = compile_curve(simple), compile_curve(points)
    for minute in range(0, 1440):
        assert evaluate(a, minute * 60).value == _pytest.approx(evaluate(b, minute * 60).value, abs=1e-9)


def test_to_points_keeps_points_and_night():
    pts = validate_curve({"mode": "points", "points": {"15:00": 1, "22:00": 0}}, "t")
    night = validate_curve({"mode": "night", "level": 5}, "t")
    assert to_points(pts) == pts and to_points(night) == night


def test_points_cyclic_wrap_is_validated_and_compiled():
    c = validate_curve({"mode": "points", "points": {"01:00": 80, "23:00": 0}, "wrap": "cyclic"}, "t")
    assert c["wrap"] == "cyclic"
    assert evaluate(compile_curve(c), 0).value == pytest.approx(40)
    hold = validate_curve({"mode": "points", "points": {"01:00": 80, "23:00": 0}}, "t")
    assert "wrap" not in hold and evaluate(compile_curve(hold), 0).value == 0
    with pytest.raises(ProfileError):
        validate_curve({"mode": "points", "points": {"01:00": 80}, "wrap": "loop"}, "t")
