import pytest

from custom_components.aquarium_light.curve import ProfileError, evaluate
from custom_components.aquarium_light.program import (
    compile_program,
    default_programs,
    main_role,
    validate_programs,
)


@pytest.mark.parametrize("wt", ["freshwater", "saltwater"])
def test_presets_are_valid(wt):
    progs = default_programs(wt)
    assert validate_programs(progs) == progs
    for p in progs.values():
        compile_program(p)


def test_preset_names():
    assert list(default_programs("freshwater")) == ["Normal", "Anti-algues"]
    assert list(default_programs("saltwater")) == ["Récif", "Acclimatation douce"]
    assert default_programs("saltwater")["Acclimatation douce"]["blue"]["peak"] == 45
    with pytest.raises(ValueError):
        default_programs("lave")


def test_presets_are_independent_copies():
    a = default_programs("freshwater")
    a["Normal"]["white"]["peak"] = 1
    assert default_programs("freshwater")["Normal"]["white"]["peak"] == 80


def test_main_role():
    assert main_role(default_programs("saltwater")["Récif"]) == "white"
    assert main_role({"blue": {"mode": "points", "points": {"10:00": 5}}, "moon": {"mode": "night", "level": 3}}) == "blue"


def test_moon_follows_main_window():
    c = compile_program(default_programs("freshwater")["Normal"])
    assert evaluate(c["moon"], 23 * 3600).value == 100 and evaluate(c["moon"], 12 * 3600).value == 0


def test_validate_strips_names():
    assert list(validate_programs({" A ": {"white": {"mode": "points", "points": {"10:00": 1}}}})) == ["A"]


@pytest.mark.parametrize("data,code", [
    ({}, "no_profile"),
    ([], "invalid_structure"),
    ({" ": {"white": {"mode": "points", "points": {"10:00": 1}}}}, "invalid_name"),
    ({"A": {"white": {"mode": "points", "points": {"10:00": 1}}}, "A ": {"white": {"mode": "points", "points": {"10:00": 1}}}}, "invalid_name"),
    ({"A": {}}, "empty_profile"),
    ({"A": {" ": {"mode": "points", "points": {"10:00": 1}}}}, "invalid_name"),
    ({"A": {"moon": {"mode": "night", "level": 3}}}, "no_main_curve"),
])
def test_validate_programs_rejects(data, code):
    with pytest.raises(ProfileError) as err:
        validate_programs(data)
    assert err.value.code == code
