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
