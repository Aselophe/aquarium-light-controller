import pytest

from custom_components.aquarium_light.curve import evaluate, parse_time
from custom_components.aquarium_light.migration import migrate_v1
from custom_components.aquarium_light.program import compile_program

OLD = {"Normal": {"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0},
       "Entretien": {"00:00": 255, "23:59": 255},
       "Anti-algues": {"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0}}


def old_exact(profile, s):
    """Ancienne interpolation v1, recopiée ici comme référence."""
    pts = sorted((parse_time(t), v) for t, v in profile.items())
    if s < pts[0][0] or s >= pts[-1][0]:
        return pts[-1][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= s < b:
            return va + (vb - va) * (s - a) / (b - a)


def test_migrate_values_match_v1():
    opts, title, lamp = migrate_v1({"light_entity": "light.aquarium_lampe"}, {"profiles": OLD}, "Lampe aquarium")
    assert list(opts["programs"]) == ["Normal", "Anti-algues"] and opts["water_type"] == "freshwater"
    assert opts["maintenance_level"] == 100 and opts["maintenance_duration"] == 60 and opts["update_interval"] == 30
    assert title == "Lampe aquarium"
    assert lamp == {"modes": {"light.aquarium_lampe": "brightness"},
                    "channels": [{"entity_id": "light.aquarium_lampe", "component": "brightness", "role": "white",
                                  "scale": 100, "offset_min": 0}]}
    for name in ("Normal", "Anti-algues"):
        c = compile_program(opts["programs"][name])["white"]
        for minute in range(0, 1440, 7):
            assert evaluate(c, minute * 60).value == pytest.approx(old_exact(OLD[name], minute * 60) / 2.55, abs=0.5)


def test_migrate_without_options_and_light_override():
    opts, _, lamp = migrate_v1({"light_entity": "light.a"}, {"light_entity": "light.b"}, "B")
    assert list(opts["programs"]) == ["Normal", "Anti-algues"] and lamp["modes"] == {"light.b": "brightness"}


def test_only_entretien_is_kept():
    opts, _, _ = migrate_v1({"light_entity": "light.a"}, {"profiles": {"Entretien": {"00:00": 255}}}, "A")
    assert list(opts["programs"]) == ["Entretien"]
    assert opts["programs"]["Entretien"]["white"]["points"] == {"00:00": 100.0}
