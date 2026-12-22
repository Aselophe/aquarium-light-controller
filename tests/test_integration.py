import json
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import async_mock_service, async_fire_time_changed
from datetime import timedelta

DOMAIN = "aquarium_light"
LIGHT = "light.aquarium_lampe"

async def _setup(hass, freezer, when="2026-12-22 16:00:00"):
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(f"{when}+01:00")
    hass.states.async_set(LIGHT, "on", {"friendly_name": "Lampe aquarium"})
    on = async_mock_service(hass, "light", "turn_on")
    off = async_mock_service(hass, "light", "turn_off")
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"light_entity": LIGHT})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r
    assert r["title"] == "Aquarium – Lampe aquarium"
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    return entry, on, off

def ent(hass, domain):
    ids = [s.entity_id for s in hass.states.async_all(domain) if s.entity_id != LIGHT]
    assert len(ids) == 1, ids
    return hass.states.get(ids[0])

async def test_cycle(hass, freezer):
    entry, on, off = await _setup(hass, freezer)
    sensor, select, switch = ent(hass, "sensor"), ent(hass, "select"), ent(hass, "switch")
    print(sensor.entity_id, select.entity_id, switch.entity_id)
    assert sensor.state == "77"
    assert select.state == "Normal" and select.attributes["options"] == ["Normal", "Entretien", "Anti-algues"]
    assert switch.state == "on"
    assert len(on) == 1 and on[0].data == {"entity_id": LIGHT, "brightness": 77}

    # +10 s : 77.17 -> 77, pas de nouvel envoi
    freezer.tick(timedelta(seconds=10)); await entry.runtime_data.async_refresh()
    assert len(on) == 1
    # +30 s via le timer : 77.x -> 78 => envoi
    freezer.tick(timedelta(seconds=30)); async_fire_time_changed(hass); await hass.async_block_till_done()
    assert ent(hass, "sensor").state == "78" and len(on) == 2 and on[-1].data["brightness"] == 78

    # changement de profil -> envoi forcé
    await hass.services.async_call("select", "select_option", {"entity_id": select.entity_id, "option": "Entretien"}, blocking=True)
    assert on[-1].data["brightness"] == 255 and ent(hass, "sensor").state == "255"
    n = len(on)
    await hass.services.async_call("select", "select_option", {"entity_id": select.entity_id, "option": "Anti-algues"}, blocking=True)
    assert len(on) == n + 1 and on[-1].data["brightness"] == 2  # 16:00:40 -> 1.73
    # switch off -> plus d'envoi
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch.entity_id}, blocking=True)
    n = len(on)
    freezer.tick(timedelta(minutes=30)); async_fire_time_changed(hass); await hass.async_block_till_done()
    assert len(on) == n and ent(hass, "switch").state == "off"
    # switch on -> envoi immédiat
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch.entity_id}, blocking=True)
    assert len(on) == n + 1

async def test_turn_off_once(hass, freezer):
    entry, on, off = await _setup(hass, freezer, "2026-12-22 23:00:00")
    assert ent(hass, "sensor").state == "0" and len(off) == 1 and len(on) == 0
    freezer.tick(timedelta(seconds=30)); async_fire_time_changed(hass); await hass.async_block_till_done()
    assert len(off) == 1  # pas de spam

async def test_unavailable_light(hass, freezer):
    entry, on, off = await _setup(hass, freezer)
    hass.states.async_set(LIGHT, "unavailable")
    freezer.tick(timedelta(minutes=5)); async_fire_time_changed(hass); await hass.async_block_till_done()
    assert len(on) == 1
    hass.states.async_set(LIGHT, "off")
    freezer.tick(timedelta(seconds=30)); async_fire_time_changed(hass); await hass.async_block_till_done()
    assert len(on) == 2

async def test_options(hass, freezer):
    entry, on, off = await _setup(hass, freezer)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "edit_json"})
    assert r["step_id"] == "edit_json"
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"profiles_json": "{pas du json"})
    assert r["errors"] == {"base": "invalid_json"}, r
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"profiles_json": '{"Nuit": {"10:00": 999}}'})
    assert r["errors"] == {"base": "invalid_brightness"}
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"profiles_json": json.dumps({"Lune": {"8:00": 10, "20:00": 10}, "Entretien": {"00:00": 255}})})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["profiles"]["Lune"] == {"08:00": 10, "20:00": 10}
    assert entry.options["light_entity"] if "light_entity" in entry.options else True
    s = ent(hass, "select")
    assert s.state == "Lune" and s.attributes["options"] == ["Lune", "Entretien"]  # Normal supprimé -> repli
    assert on[-1].data["brightness"] == 10

    # ajout d'un point dans un nouveau profil
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "add_point"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"profile_name": " Test ", "point_time": "07:30:00", "point_brightness": 42.0})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["profiles"]["Test"] == {"07:30": 42}

    # suppression
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "remove_point"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"points": ["Test|07:30", "Lune|08:00"]})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert "Test" not in entry.options["profiles"] and entry.options["profiles"]["Lune"] == {"20:00": 10}

    # changement de lampe
    hass.states.async_set("light.autre", "on")
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "light"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"light_entity": "light.autre"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert on[-1].data["entity_id"] == "light.autre" and entry.unique_id == "light.autre"

    # reload : le profil actif est conservé
    await hass.config_entries.async_reload(entry.entry_id); await hass.async_block_till_done()
    assert ent(hass, "select").state == "Lune"

async def test_duplicate(hass, freezer):
    await _setup(hass, freezer)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"light_entity": LIGHT})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"
