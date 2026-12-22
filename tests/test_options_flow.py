import json

import pytest
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.aquarium_light.const import DOMAIN

from .common import setup_aquarium


async def _menu(hass, entry, step):
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": step})


async def _conf(hass, r, data):
    return await hass.config_entries.options.async_configure(r["flow_id"], data)


def _select_state(hass, entry):
    return hass.states.get(er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_active_profile"))


async def test_edit_curve_simple(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Normal", "role": "white", "mode": "simple"})
    assert r["step_id"] == "curve_simple"
    r = await _conf(hass, r, {"sunrise": "09:00:00", "sunset": "21:00:00", "ramp_min": 60, "peak": 50, "siesta": False})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["programs"]["Normal"]["white"] == {
        "mode": "simple", "sunrise": "09:00", "sunset": "21:00", "ramp_min": 60, "peak": 50.0, "siesta": None}
    assert on[-1].data["brightness"] == 128


async def test_edit_curve_siesta_and_prefill(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Anti-algues", "role": "white", "mode": "simple"})
    suggested = {str(k): k.description.get("suggested_value") for k in r["data_schema"].schema if k.description}
    assert suggested["sunrise"] == "11:00:00" and suggested["siesta"] is True and suggested["siesta_level"] == 20
    r = await _conf(hass, r, {"sunrise": "11:00:00", "sunset": "17:00:00", "ramp_min": 60, "peak": 60, "siesta": True,
                              "siesta_start": "13:30:00", "siesta_end": "15:00:00", "siesta_level": 10})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["programs"]["Anti-algues"]["white"]["siesta"] == {"start": "13:30", "end": "15:00", "level": 10.0}


@pytest.mark.parametrize("form,code", [
    ({"sunrise": "10:00:00", "sunset": "10:00:00", "ramp_min": 60, "peak": 50, "siesta": False}, "invalid_ramp"),
    ({"sunrise": "10:00:00", "sunset": "20:00:00", "ramp_min": 60, "peak": 50, "siesta": True,
      "siesta_start": "10:10:00", "siesta_end": "12:00:00", "siesta_level": 10}, "invalid_siesta"),
    ({"sunrise": "10:00:00", "sunset": "20:00:00", "ramp_min": 60, "peak": 50, "siesta": True}, "invalid_siesta"),
])
async def test_edit_curve_simple_errors(hass, freezer, form, code):
    entry, on, _ = await setup_aquarium(hass, freezer)
    before = json.dumps(entry.options["programs"])
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Normal", "role": "white", "mode": "simple"})
    r = await _conf(hass, r, form)
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "curve_simple" and r["errors"] == {"base": code}
    assert json.dumps(entry.options["programs"]) == before


async def test_edit_curve_points_and_night(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Normal", "role": "uv", "mode": "points"})
    assert r["step_id"] == "curve_points"
    r = await _conf(hass, r, {"points_json": "{pas du json", "interpolation": "linear"})
    assert r["errors"] == {"base": "invalid_json"}
    r = await _conf(hass, r, {"points_json": '{"12:00": 101}', "interpolation": "linear"})
    assert r["errors"] == {"base": "invalid_intensity"}
    r = await _conf(hass, r, {"points_json": '{"12:00": 10, "8:00": 0}', "interpolation": "smooth"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["programs"]["Normal"]["uv"] == {"mode": "points", "points": {"08:00": 0.0, "12:00": 10.0}, "interpolation": "smooth"}
    await hass.async_block_till_done()
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Normal", "role": "moon", "mode": "night"})
    assert r["step_id"] == "curve_night"
    r = await _conf(hass, r, {"level": 5, "min_level": 1, "follow_phase": False, "ramp_min": 20})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["programs"]["Normal"]["moon"] == {"mode": "night", "level": 5.0, "min_level": 1.0, "follow_phase": False, "ramp_min": 20}


async def test_night_only_program_rejected(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    for role in ("white", "red"):
        r = await _menu(hass, entry, "edit_curve")
        r = await _conf(hass, r, {"program": "Normal", "role": role, "mode": "delete"})
        assert r["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Normal", "role": "blue", "mode": "delete"})
    assert r["step_id"] == "edit_curve" and r["errors"] == {"base": "no_main_curve"}
    assert list(entry.options["programs"]["Normal"]) == ["blue", "moon"]


async def test_programs_add_rename_delete(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "add_program")
    r = await _conf(hass, r, {"name": "Normal"})
    assert r["errors"] == {"base": "invalid_name"}
    r = await _conf(hass, r, {"name": " Vacances ", "copy_from": "Normal"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["programs"]["Vacances"] == entry.options["programs"]["Normal"]
    r = await _menu(hass, entry, "add_program")
    r = await _conf(hass, r, {"name": "Vide"})
    await hass.async_block_till_done()
    assert entry.options["programs"]["Vide"]["white"]["peak"] == 80

    await entry.runtime_data.async_set_program("Vacances")
    r = await _menu(hass, entry, "rename_program")
    r = await _conf(hass, r, {"program": "Vacances", "new_name": "Anti-algues"})
    assert r["errors"] == {"base": "invalid_name"}
    r = await _conf(hass, r, {"program": "Vacances", "new_name": "Congés"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert list(entry.options["programs"]) == ["Normal", "Anti-algues", "Congés", "Vide"]
    assert _select_state(hass, entry).state == "Congés"

    for name in ("Normal", "Anti-algues", "Vide"):
        r = await _menu(hass, entry, "delete_program")
        r = await _conf(hass, r, {"program": name})
        assert r["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
    r = await _menu(hass, entry, "delete_program")
    r = await _conf(hass, r, {"program": "Congés"})
    assert r["errors"] == {"base": "last_program"}


async def test_settings_and_maintenance(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "settings")
    r = await _conf(hass, r, {"water_type": "saltwater", "update_interval": 10, "reset_programs": True})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert list(entry.options["programs"]) == ["Récif", "Acclimatation douce"]
    assert entry.options["water_type"] == "saltwater" and entry.options["update_interval"] == 10
    assert entry.runtime_data.update_interval.total_seconds() == 10
    r = await _menu(hass, entry, "settings")
    r = await _conf(hass, r, {"water_type": "freshwater", "update_interval": 30, "reset_programs": False})
    await hass.async_block_till_done()
    assert list(entry.options["programs"]) == ["Récif", "Acclimatation douce"]

    r = await _menu(hass, entry, "maintenance")
    r = await _conf(hass, r, {"maintenance_level": 70, "maintenance_duration": 0})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    sw = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_maintenance")
    await hass.services.async_call("switch", "turn_on", {"entity_id": sw}, blocking=True)
    assert on[-1].data["brightness"] == 179
    end = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_maintenance_end")
    assert hass.states.get(end).state == "unknown"


async def test_edit_json(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "edit_json")
    key = next(iter(r["data_schema"].schema))
    assert json.loads(key.description["suggested_value"]) == entry.options["programs"]
    r = await _conf(hass, r, {"programs_json": "{pas du json"})
    assert r["errors"] == {"base": "invalid_json"}
    r = await _conf(hass, r, {"programs_json": '{"A": {"white": {"mode": "points", "points": {"10:00": 101}}}}'})
    assert r["errors"] == {"base": "invalid_intensity"}
    r = await _conf(hass, r, {"programs_json": '{"A": {"white": {"mode": "points", "points": {"10:00": 50}}}}'})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert list(entry.options["programs"]) == ["A"] and _select_state(hass, entry).state == "A"
    assert on[-1].data["brightness"] == 128


async def test_points_step_starts_from_the_current_curve(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    r = await _menu(hass, entry, "edit_curve")
    r = await _conf(hass, r, {"program": "Normal", "role": "white", "mode": "points"})
    schema = r["data_schema"].schema
    suggested = {str(k): k.description.get("suggested_value") for k in schema if k.description}
    assert json.loads(suggested["points_json"]) == {"10:00": 0.0, "11:00": 80.0, "19:00": 80.0, "20:00": 0.0}
    assert suggested["interpolation"] == "smooth"
    r = await _conf(hass, r, {"points_json": suggested["points_json"], "interpolation": "smooth"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["programs"]["Normal"]["white"]["wrap"] == "cyclic"
