from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.aquarium_light.const import DOMAIN

from .common import set_clock, setup_aquarium, tick

OLD = {"Normal": {"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0},
       "Entretien": {"00:00": 255, "23:59": 255},
       "Anti-algues": {"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0}}


async def test_sends_once_then_only_on_change(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 10:30:00")
    assert on[-1].data == {"entity_id": "light.a", "brightness": 102}
    n = len(on)
    await entry.runtime_data.async_refresh()
    assert len(on) == n
    await tick(hass, freezer, 60)
    assert len(on) == n + 1


async def test_turn_off_sent_once_at_night(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    assert len(off) == 1 and len(on) == 0
    await tick(hass, freezer, 60)
    assert len(off) == 1


async def test_transition_when_supported(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-12-22 10:30:00",
        lights={"light.a": {"supported_color_modes": ["brightness"], "supported_features": 32}})
    assert on[-1].data["transition"] == 30


async def test_missing_light_entity_is_skipped(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    hass.states.async_remove("light.a")
    n = len(on)
    await tick(hass, freezer, 60)
    assert len(on) == n and entry.runtime_data.last_update_success
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["brightness"]})
    await tick(hass, freezer, 30)
    assert len(on) == n + 1


async def test_unavailable_light_is_resent_on_return(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    hass.states.async_set("light.a", "unavailable")
    n = len(on)
    await tick(hass, freezer, 60)
    assert len(on) == n
    hass.states.async_set("light.a", "off", {"supported_color_modes": ["brightness"]})
    await tick(hass, freezer, 30)
    assert len(on) == n + 1


async def test_deleted_program_falls_back(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    c = entry.runtime_data
    await c.async_set_program("Anti-algues")
    await c.async_set_lamp_program(c.lamps[0].lamp_id, "Anti-algues")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "programs": {"Normal": entry.options["programs"]["Normal"]}})
    await hass.async_block_till_done()
    c = entry.runtime_data
    assert c.active_program == "Normal" and c.data.channels[0].program == "Normal"
    assert c.lamp_programs == {}


async def test_program_and_auto_are_persisted(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    await entry.runtime_data.async_set_program("Anti-algues")
    await entry.runtime_data.async_set_auto(False)
    await entry.runtime_data.async_set_max_intensity(50)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    c = entry.runtime_data
    assert (c.active_program, c.auto_enabled, c.max_intensity) == ("Anti-algues", False, 50)


async def test_dst_day(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-03-29 01:59:00")
    await tick(hass, freezer, 120)
    assert entry.runtime_data.last_update_success


async def test_maintenance_timer_and_restart(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    c = entry.runtime_data
    await c.async_start_maintenance(duration_min=60)
    assert on[-1].data == {"entity_id": "light.a", "brightness": 255}
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.maintenance_active
    n_off = len(off)
    await tick(hass, freezer, 3601)
    assert not entry.runtime_data.maintenance_active
    assert len(off) == n_off + 1 and off[-1].data == {"entity_id": "light.a"}


async def test_maintenance_expired_during_downtime(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    await entry.runtime_data.async_start_maintenance(duration_min=10)
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(3600)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert not entry.runtime_data.maintenance_active


async def test_maintenance_with_auto_off_leaves_light(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    c = entry.runtime_data
    await c.async_set_auto(False)
    n_off = len(off)
    await c.async_start_maintenance(duration_min=0)
    assert on[-1].data["brightness"] == 255 and c.maintenance_until is None
    await c.async_stop_maintenance()
    assert len(off) == n_off


async def test_migration_v1(hass, freezer, hass_storage):
    await set_clock(hass, freezer, "2026-12-22 16:00:00")
    hass.states.async_set("light.a", "on", {"friendly_name": "Lampe aquarium", "supported_color_modes": ["brightness"]})
    on = async_mock_service(hass, "light", "turn_on")
    async_mock_service(hass, "light", "turn_off")
    entry = MockConfigEntry(domain=DOMAIN, version=1, title="Aquarium – Lampe aquarium", unique_id="light.a",
                            data={"light_entity": "light.a"}, options={"profiles": OLD})
    entry.add_to_hass(hass)
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1, "minor_version": 1, "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {"active_profile": "Anti-algues", "auto_enabled": True}}
    reg = er.async_get(hass)
    reg.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_calculated_brightness", config_entry=entry)
    old_select = reg.async_get_or_create("select", DOMAIN, f"{entry.entry_id}_active_profile", config_entry=entry,
                                         suggested_object_id="aquarium_profil").entity_id
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.version == 2 and entry.unique_id is None and entry.data == {}
    (sub,) = entry.subentries.values()
    assert sub.subentry_type == "lamp" and sub.title == "Lampe aquarium"
    assert list(entry.options["programs"]) == ["Normal", "Anti-algues"]
    assert entry.runtime_data.active_program == "Anti-algues"
    assert reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_calculated_brightness") is None
    assert reg.async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_active_profile") == old_select
    assert hass.states.get(old_select).state == "Anti-algues"
    # 16:00 avec Anti-algues : 1/255 → 0,4 % au point de départ
    assert on[-1].data == {"entity_id": "light.a", "brightness": 1}


async def test_one_failing_lamp_does_not_block_others(hass, freezer):
    from .common import white_lamp
    entry, on, _ = await setup_aquarium(
        hass, freezer, lights={"light.a": {"supported_color_modes": ["brightness"]}, "light.b": {"supported_color_modes": ["brightness"]}},
        lamps=[white_lamp("light.a", "A"), white_lamp("light.b", "B")])
    received = []

    async def turn_on(call):
        if call.data["entity_id"] == "light.a":
            raise RuntimeError("intégration tierce en panne")
        received.append(call.data)

    hass.services.async_register("light", "turn_on", turn_on)
    await entry.runtime_data.async_set_max_intensity(50)
    assert received == [{"entity_id": "light.b", "brightness": 102}]
    assert entry.runtime_data.last_update_success
