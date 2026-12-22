import pytest

from custom_components.aquarium_light.engine import (
    AquariumState,
    Channel,
    Engine,
    Lamp,
    LightCommand,
    build_command,
    lamp_from_subentry,
)
from custom_components.aquarium_light.program import default_programs

W = Channel("light.a", "brightness", "white", 100, 0)


def lamp(*chs, modes=None, lid="L1"):
    return Lamp(lid, "Lampe", modes or {"light.a": "brightness"}, tuple(chs))


def st(**kw):
    return AquariumState(**({"active_program": "Normal", "lamp_programs": {}, "max_intensity": 100,
                             "maintenance_level": None, "illumination": 1.0} | kw))


E = Engine(default_programs("freshwater"))


def test_single_channel_brightness():
    r = E.compute([lamp(W)], st(), 15 * 3600, True)
    assert r.commands["light.a"] == LightCommand("light.a", "turn_on", {"entity_id": "light.a", "brightness": 204})
    assert r.phase == "day"


def test_scale_max_offset():
    ch = Channel("light.a", "brightness", "white", 50, 30)
    r = E.compute([lamp(ch)], st(max_intensity=50), 10.5 * 3600, True)
    assert r.commands["light.a"].service == "turn_off"
    r = E.compute([lamp(ch)], st(max_intensity=50), 15 * 3600, True)
    assert r.channels[0].value == pytest.approx(20)


def test_rgbw_normalised():
    chs = [Channel("light.c", "r", "red", 100, 0), Channel("light.c", "b", "blue", 100, 0), Channel("light.c", "w", "white", 100, 0)]
    r = E.compute([lamp(*chs, modes={"light.c": "rgbw"})], st(), 15 * 3600, True)
    assert r.commands["light.c"].data == {"entity_id": "light.c", "rgbw_color": (128, 0, 64, 255), "brightness": 204}


def test_moon_phase_and_conflict_max():
    chs = [Channel("light.c", "b", "blue", 100, 0), Channel("light.c", "b", "moon", 100, 0)]
    night = E.compute([lamp(*chs, modes={"light.c": "rgb"})], st(illumination=0.5), 23 * 3600, True)
    assert night.channels[1].value == pytest.approx(1.5)
    assert night.commands["light.c"].data["brightness"] == 4
    new_moon = E.compute([lamp(*chs, modes={"light.c": "rgb"})], st(illumination=0.0), 23 * 3600, True)
    assert new_moon.commands["light.c"].service == "turn_off"


def test_maintenance():
    m = Channel("light.m", "brightness", "moon", 100, 0)
    r = E.compute([lamp(W, m, modes={"light.a": "brightness", "light.m": "brightness"})],
                  st(maintenance_level=100, max_intensity=10), 23 * 3600, False)
    assert r.commands["light.a"].data["brightness"] == 255 and r.commands["light.m"].service == "turn_off"
    assert r.phase == "maintenance"


def test_lamp_program_override_and_fallback():
    r = E.compute([lamp(W)], st(lamp_programs={"L1": "Anti-algues"}), 14 * 3600, True)
    assert r.channels[0].program == "Anti-algues" and r.channels[0].value == pytest.approx(20)
    r = E.compute([lamp(W)], st(lamp_programs={"L1": "Supprimé"}, active_program="Absent"), 15 * 3600, True)
    assert r.channels[0].program == "Normal"


def test_missing_role_is_zero_and_phases():
    uv = Channel("light.a", "brightness", "uv", 100, 0)
    r = E.compute([lamp(uv)], st(), 15 * 3600, True)
    assert r.commands["light.a"].service == "turn_off" and r.channels[0].curve is None
    assert E.compute([lamp(W)], st(), 10.5 * 3600, True).phase == "sunrise"
    assert E.compute([lamp(W)], st(), 19.5 * 3600, True).phase == "sunset"
    assert E.compute([lamp(W)], st(), 23 * 3600, True).phase == "night"
    assert E.compute([lamp(W)], st(), 15 * 3600, False).phase == "off"
    assert E.compute([lamp(W)], st(active_program="Anti-algues"), 14 * 3600, True).phase == "siesta"


def test_points_phase():
    e = Engine({"P": {"white": {"mode": "points", "points": {"10:00": 10, "12:00": 50, "14:00": 50, "16:00": 0}, "interpolation": "linear"}}})
    s = st(active_program="P")
    assert e.compute([lamp(W)], s, 11 * 3600, True).phase == "sunrise"
    assert e.compute([lamp(W)], s, 13 * 3600, True).phase == "day"
    assert e.compute([lamp(W)], s, 15 * 3600, True).phase == "sunset"
    assert e.compute([lamp(W)], s, 20 * 3600, True).phase == "night"


def test_build_command_off_and_rgbww():
    assert build_command("light.x", "brightness", {"brightness": 0.1}) == LightCommand("light.x", "turn_off", {"entity_id": "light.x"})
    c = build_command("light.x", "rgbww", {"cw": 50, "ww": 25})
    assert c.data == {"entity_id": "light.x", "rgbww_color": (0, 0, 0, 255, 128), "brightness": 128}


def test_lamp_from_subentry():
    data = {"modes": {"light.a": "brightness"},
            "channels": [{"entity_id": "light.a", "component": "brightness", "role": "white", "scale": 100, "offset_min": 0}]}
    assert lamp_from_subentry("S1", "Lampe", data) == Lamp("S1", "Lampe", {"light.a": "brightness"}, (W,))


def test_maintenance_lights_role_missing_from_program():
    uv = Channel("light.a", "brightness", "uv", 100, 0)
    r = E.compute([lamp(uv)], st(maintenance_level=50), 23 * 3600, True)
    assert r.commands["light.a"].data["brightness"] == 128
