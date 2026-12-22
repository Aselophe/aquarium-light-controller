from custom_components.aquarium_light.program import default_programs, sample_program


def test_sample_simple_and_moon():
    s = sample_program(default_programs("freshwater")["Normal"], illumination=0.5)
    assert list(s) == ["white", "red", "blue", "moon"]
    w = s["white"]
    assert len(w) == 289 and w[0] == [0, 0.0] and w[-1] == [1440, 0.0]
    assert w[180] == [900, 80.0]
    assert w[126] == [630, 40.0]
    assert s["moon"][276] == [1380, 1.5]
    assert s["moon"][180] == [900, 0.0]


def test_sample_moon_fixed_level():
    p = default_programs("freshwater")["Normal"]
    p["moon"] = {**p["moon"], "follow_phase": False}
    assert sample_program(p, illumination=0.0)["moon"][276] == [1380, 3.0]
