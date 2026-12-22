import json

import pytest
from pytest_homeassistant_custom_component.common import CLIENT_ID

from .common import setup_aquarium


@pytest.fixture
def ws_client(hass, hass_ws_client, hass_admin_user):
    """Client websocket dont le jeton est créé après le réglage de l'horloge simulée."""

    async def _create():
        refresh = await hass.auth.async_create_refresh_token(hass_admin_user, CLIENT_ID)
        return await hass_ws_client(hass, hass.auth.async_create_access_token(refresh))

    return _create

PROG = {"white": {"mode": "simple", "sunrise": "09:00", "sunset": "21:00", "ramp_min": 60, "peak": 50}}


async def test_list_and_get(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    await ws.send_json({"id": 1, "type": "aquarium_light/list"})
    r = await ws.receive_json()
    assert r["success"] and r["result"] == {"aquariums": [{"entry_id": entry.entry_id, "title": "Bac salon"}]}
    await ws.send_json({"id": 2, "type": "aquarium_light/get", "entry_id": entry.entry_id})
    r = (await ws.receive_json())["result"]
    assert r["active_program"] == "Normal" and r["roles_in_use"] == ["white"] and r["now_minute"] == 900
    assert r["phase"] == "day" and r["maintenance"] == {"active": False, "until": None}
    assert r["auto_enabled"] is True and r["title"] == "Bac salon" and r["entry_id"] == entry.entry_id
    assert r["moon"]["phase"] == "full_moon" and r["moon"]["illumination"] >= 95
    assert r["samples"]["white"][180] == [900, 80.0] and set(r["programs"]) == {"Normal", "Anti-algues"}


async def test_get_unknown_entry(hass, freezer, ws_client):
    await setup_aquarium(hass, freezer)
    ws = await ws_client()
    await ws.send_json({"id": 1, "type": "aquarium_light/get", "entry_id": "nope"})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "not_loaded"


async def test_preview_valid_and_invalid(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    await ws.send_json({"id": 1, "type": "aquarium_light/preview", "entry_id": entry.entry_id, "program": PROG})
    r = await ws.receive_json()
    assert r["result"]["samples"]["white"][180] == [900, 50.0]
    assert entry.options["programs"]["Normal"]["white"]["peak"] == 80
    bad = {"white": {**PROG["white"], "sunset": "09:00"}}
    await ws.send_json({"id": 2, "type": "aquarium_light/preview", "entry_id": entry.entry_id, "program": bad})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "invalid_ramp"


async def test_save_reloads_and_drives_lamp(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    prog = {**entry.options["programs"]["Normal"], **PROG}
    await ws.send_json({"id": 1, "type": "aquarium_light/save", "entry_id": entry.entry_id, "name": "Normal", "program": prog})
    assert (await ws.receive_json())["result"] == {"ok": True}
    await hass.async_block_till_done()
    assert entry.options["programs"]["Normal"]["white"]["peak"] == 50.0 and on[-1].data["brightness"] == 128


async def test_save_unknown_program(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    before = json.dumps(entry.options["programs"])
    ws = await ws_client()
    await ws.send_json({"id": 1, "type": "aquarium_light/save", "entry_id": entry.entry_id, "name": "Supprimé", "program": PROG})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "unknown_program"
    assert json.dumps(entry.options["programs"]) == before


async def test_save_invalid_program(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    bad = {"white": {**PROG["white"], "peak": 0}}
    await ws.send_json({"id": 1, "type": "aquarium_light/save", "entry_id": entry.entry_id, "name": "Normal", "program": bad})
    r = await ws.receive_json()
    assert not r["success"] and r["error"]["code"] == "invalid_intensity"


async def _ask(ws, payload, _counter=[100]):
    _counter[0] += 1
    await ws.send_json({"id": _counter[0], **payload})
    return await ws.receive_json()


async def test_get_shows_moments_and_settings(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    r = (await _ask(ws, {"type": "aquarium_light/get", "entry_id": entry.entry_id}))["result"]
    white = r["programs"]["Normal"]["white"]
    assert white["mode"] == "points" and white["interpolation"] == "smooth"
    assert white["points"] == {"10:00": 0.0, "11:00": 80.0, "19:00": 80.0, "20:00": 0.0}
    assert r["programs"]["Normal"]["moon"]["mode"] == "night"
    assert entry.options["programs"]["Normal"]["white"]["mode"] == "simple"  # rien n'est enregistré
    lamp_id = next(iter(entry.subentries))
    assert r["lamps"] == [{"lamp_id": lamp_id, "name": "Lampe", "program": None}]
    assert r["max_intensity"] == 100.0 and r["level_now"] == 80.0
    assert r["maintenance_level"] == 100 and r["maintenance_duration"] == 60


async def test_settings_updates_state_and_options(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    r = await _ask(ws, {"type": "aquarium_light/settings", "entry_id": entry.entry_id, "auto_enabled": False,
                        "max_intensity": 50, "maintenance_level": 70, "maintenance_duration": 15})
    assert r["success"], r
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert coordinator.auto_enabled is False and coordinator.max_intensity == 50.0
    assert entry.options["maintenance_level"] == 70.0 and entry.options["maintenance_duration"] == 15
    r = await _ask(ws, {"type": "aquarium_light/settings", "entry_id": entry.entry_id, "max_intensity": 150})
    assert not r["success"]


async def test_settings_without_maintenance_keeps_options(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    before = dict(entry.options)
    ws = await ws_client()
    r = await _ask(ws, {"type": "aquarium_light/settings", "entry_id": entry.entry_id, "max_intensity": 40})
    assert r["success"]
    await hass.async_block_till_done()
    assert entry.options == before and entry.runtime_data.max_intensity == 40.0


async def test_program_create_rename_delete(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    eid = entry.entry_id
    r = await _ask(ws, {"type": "aquarium_light/program_create", "entry_id": eid, "name": " Été ", "copy_from": "Normal"})
    assert r["success"], r
    await hass.async_block_till_done()
    assert entry.options["programs"]["Été"] == entry.options["programs"]["Normal"]
    r = await _ask(ws, {"type": "aquarium_light/program_create", "entry_id": eid, "name": "Été"})
    assert r["error"]["code"] == "invalid_name"
    r = await _ask(ws, {"type": "aquarium_light/program_create", "entry_id": eid, "name": "  "})
    assert r["error"]["code"] == "invalid_name"
    r = await _ask(ws, {"type": "aquarium_light/program_rename", "entry_id": eid, "old": "Été", "new": "Normal"})
    assert r["error"]["code"] == "invalid_name"
    r = await _ask(ws, {"type": "aquarium_light/program_rename", "entry_id": eid, "old": "Absent", "new": "X"})
    assert r["error"]["code"] == "unknown_program"
    r = await _ask(ws, {"type": "aquarium_light/program_rename", "entry_id": eid, "old": "Été", "new": "Hiver"})
    assert r["success"], r
    await hass.async_block_till_done()
    assert "Hiver" in entry.options["programs"] and "Été" not in entry.options["programs"]
    r = await _ask(ws, {"type": "aquarium_light/program_delete", "entry_id": eid, "name": "Absent"})
    assert r["error"]["code"] == "unknown_program"
    for name in ("Hiver", "Anti-algues"):
        r = await _ask(ws, {"type": "aquarium_light/program_delete", "entry_id": eid, "name": name})
        assert r["success"], r
        await hass.async_block_till_done()
    r = await _ask(ws, {"type": "aquarium_light/program_delete", "entry_id": eid, "name": "Normal"})
    assert r["error"]["code"] == "last_program"
    assert list(entry.options["programs"]) == ["Normal"]


async def test_rename_active_program_keeps_it_active(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    r = await _ask(ws, {"type": "aquarium_light/program_rename", "entry_id": entry.entry_id, "old": "Normal", "new": "Jour"})
    assert r["success"], r
    await hass.async_block_till_done()
    assert entry.runtime_data.active_program == "Jour"


async def test_delete_active_program_switches(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    r = await _ask(ws, {"type": "aquarium_light/program_delete", "entry_id": entry.entry_id, "name": "Normal"})
    assert r["success"], r
    await hass.async_block_till_done()
    assert entry.runtime_data.active_program == "Anti-algues"


async def test_lamp_program(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    ws = await ws_client()
    lamp_id = next(iter(entry.subentries))
    eid = entry.entry_id
    r = await _ask(ws, {"type": "aquarium_light/lamp_program", "entry_id": eid, "lamp_id": lamp_id, "program": "Anti-algues"})
    assert r["success"], r
    assert entry.runtime_data.lamp_programs == {lamp_id: "Anti-algues"}
    r = await _ask(ws, {"type": "aquarium_light/lamp_program", "entry_id": eid, "lamp_id": "nope", "program": None})
    assert r["error"]["code"] == "unknown_lamp"
    r = await _ask(ws, {"type": "aquarium_light/lamp_program", "entry_id": eid, "lamp_id": lamp_id, "program": "Absent"})
    assert r["error"]["code"] == "unknown_program"
    r = await _ask(ws, {"type": "aquarium_light/lamp_program", "entry_id": eid, "lamp_id": lamp_id, "program": None})
    assert r["success"] and entry.runtime_data.lamp_programs == {}


async def test_writes_need_admin(hass, freezer, hass_ws_client, hass_read_only_user):
    entry, on, _ = await setup_aquarium(hass, freezer)
    refresh = await hass.auth.async_create_refresh_token(hass_read_only_user, CLIENT_ID)
    ws = await hass_ws_client(hass, hass.auth.async_create_access_token(refresh))
    for payload in (
        {"type": "aquarium_light/settings", "max_intensity": 10},
        {"type": "aquarium_light/program_create", "name": "X"},
        {"type": "aquarium_light/program_rename", "old": "Normal", "new": "X"},
        {"type": "aquarium_light/program_delete", "name": "Normal"},
        {"type": "aquarium_light/lamp_program", "lamp_id": "x", "program": None},
        {"type": "aquarium_light/save", "name": "Normal", "program": PROG},
        {"type": "aquarium_light/preview", "program": PROG},
    ):
        r = await _ask(ws, {**payload, "entry_id": entry.entry_id})
        assert r["error"]["code"] == "unauthorized", payload
    assert list(entry.options["programs"]) == ["Normal", "Anti-algues"]


async def test_maintenance_settings_do_not_reload(hass, freezer, ws_client):
    entry, on, _ = await setup_aquarium(hass, freezer)
    coordinator = entry.runtime_data
    ws = await ws_client()
    r = await _ask(ws, {"type": "aquarium_light/settings", "entry_id": entry.entry_id, "maintenance_level": 40, "maintenance_duration": 5})
    assert r["success"]
    await hass.async_block_till_done()
    assert entry.runtime_data is coordinator
    assert entry.options["maintenance_level"] == 40.0
    await coordinator.async_start_maintenance()
    assert coordinator.maintenance_level == 40.0
