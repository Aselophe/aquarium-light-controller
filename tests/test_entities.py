from datetime import timedelta

from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.aquarium_light.const import DOMAIN

from .common import setup_aquarium, tick


def eid(hass, domain, unique_id):
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)
    assert entity_id is not None, unique_id
    return entity_id


def state(hass, domain, unique_id):
    return hass.states.get(eid(hass, domain, unique_id))


async def test_aquarium_and_lamp_devices(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    dev = dr.async_get(hass)
    aq = dev.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    lamp_id = next(iter(entry.subentries))
    lamp = dev.async_get_device_by_identifier((DOMAIN, lamp_id), entry.entry_id)
    assert aq.name == "Bac salon" and lamp.name == "Lampe" and lamp.via_device_id == aq.id
    sel = state(hass, "select", f"{entry.entry_id}_active_profile")
    assert sel.state == "Normal" and sel.attributes["options"] == ["Normal", "Anti-algues"]
    sens = state(hass, "sensor", f"{lamp_id}_light.a_brightness_intensity")
    assert sens.state == "80.0" and sens.attributes["role"] == "white"
    assert sens.attributes["point_precedent"] == "11:00 → 80.0 %"
    assert sens.attributes["point_suivant"] == "19:00 → 80.0 %"
    assert state(hass, "sensor", f"{entry.entry_id}_phase").state == "day"
    assert state(hass, "switch", f"{entry.entry_id}_auto_cycle").state == "on"
    assert state(hass, "switch", f"{entry.entry_id}_maintenance").state == "off"
    assert state(hass, "number", f"{entry.entry_id}_max_intensity").state == "100.0"
    assert state(hass, "sensor", f"{entry.entry_id}_maintenance_end").state == "unknown"
    lamp_sel = state(hass, "select", f"{lamp_id}_lamp_program")
    assert lamp_sel.state == "follow" and lamp_sel.attributes["options"] == ["follow", "Normal", "Anti-algues"]


async def test_select_program(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-12-22 14:00:00")
    sel = eid(hass, "select", f"{entry.entry_id}_active_profile")
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "Anti-algues"}, blocking=True)
    assert on[-1].data["brightness"] == 51 and hass.states.get(sel).state == "Anti-algues"


async def test_maintenance_switch_and_number(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    sw = eid(hass, "switch", f"{entry.entry_id}_maintenance")
    await hass.services.async_call("switch", "turn_on", {"entity_id": sw}, blocking=True)
    assert on[-1].data["brightness"] == 255 and hass.states.get(sw).state == "on"
    end = state(hass, "sensor", f"{entry.entry_id}_maintenance_end").state
    assert dt_util.parse_datetime(end) == dt_util.utcnow().replace(microsecond=0) + timedelta(minutes=60)
    assert state(hass, "sensor", f"{entry.entry_id}_phase").state == "maintenance"
    await hass.services.async_call("switch", "turn_off", {"entity_id": sw}, blocking=True)
    assert on[-1].data["brightness"] == 204
    num = eid(hass, "number", f"{entry.entry_id}_max_intensity")
    await hass.services.async_call("number", "set_value", {"entity_id": num, "value": 50}, blocking=True)
    assert on[-1].data["brightness"] == 102 and hass.states.get(num).state == "50.0"


async def test_auto_switch_off_sets_phase_off(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    sw = eid(hass, "switch", f"{entry.entry_id}_auto_cycle")
    await hass.services.async_call("switch", "turn_off", {"entity_id": sw}, blocking=True)
    assert hass.states.get(sw).state == "off"
    assert state(hass, "sensor", f"{entry.entry_id}_phase").state == "off"


async def test_lamp_program_select(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-12-22 14:00:00")
    lamp_id = next(iter(entry.subentries))
    sel = eid(hass, "select", f"{lamp_id}_lamp_program")
    sens = eid(hass, "sensor", f"{lamp_id}_light.a_brightness_intensity")
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "Anti-algues"}, blocking=True)
    assert hass.states.get(sens).state == "20.0" and hass.states.get(sens).attributes["programme"] == "Anti-algues"
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "follow"}, blocking=True)
    assert hass.states.get(sens).state == "80.0" and hass.states.get(sel).state == "follow"


async def test_moon_sensor_attributes(hass, freezer):
    lamps = [{"title": "Lune", "data": {"modes": {"light.m": "brightness"}, "channels": [
        {"entity_id": "light.m", "component": "brightness", "role": "moon", "scale": 100, "offset_min": 0}]}}]
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00",
                                        lights={"light.m": {"supported_color_modes": ["brightness"]}}, lamps=lamps)
    lamp_id = next(iter(entry.subentries))
    sens = state(hass, "sensor", f"{lamp_id}_light.m_brightness_intensity")
    assert sens.attributes["phase_lune"] == "full_moon" and sens.attributes["eclairement_lune"] >= 95
    assert 2.8 <= float(sens.state) <= 3.0
    await tick(hass, freezer, 30)



async def test_reconfigured_lamp_has_no_stale_channel_sensors(hass, freezer):
    rgb = {"title": "Rampe", "data": {"modes": {"light.c": "rgb"}, "channels": [
        {"entity_id": "light.c", "component": c, "role": r, "scale": 100, "offset_min": 0}
        for c, r in (("r", "red"), ("g", "green"), ("b", "blue"))]}}
    entry, on, _ = await setup_aquarium(hass, freezer, lights={"light.c": {"supported_color_modes": ["rgb"]}}, lamps=[rgb])
    sub = next(iter(entry.subentries.values()))
    reg = er.async_get(hass)
    blue = eid(hass, "sensor", f"{sub.subentry_id}_light.c_b_intensity")
    data = {"modes": {"light.c": "rgb"}, "channels": [
        {"entity_id": "light.c", "component": "b", "role": "blue", "scale": 100, "offset_min": 0}]}
    hass.config_entries.async_update_subentry(entry, sub, data=data)
    await hass.async_block_till_done()
    sensors = [e for e in er.async_entries_for_config_entry(reg, entry.entry_id)
               if e.domain == "sensor" and e.unique_id.endswith("_intensity")]
    assert [e.entity_id for e in sensors] == [blue]
    assert hass.states.get(blue).attributes["role"] == "blue"
