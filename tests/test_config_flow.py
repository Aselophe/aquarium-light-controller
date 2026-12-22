from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.aquarium_light.const import DOMAIN

from .common import set_clock, setup_aquarium

CH = {"scale": 100, "offset_min": 0}


async def _start(hass, name="Bac salon", water="freshwater"):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(r["flow_id"], {"name": name, "water_type": water})


async def test_create_aquarium_with_rgbw_lamp(hass, freezer):
    await set_clock(hass, freezer, "2026-12-22 15:00:00")
    hass.states.async_set("light.c", "on", {"supported_color_modes": ["rgbw"], "friendly_name": "Rampe"})
    r = await _start(hass)
    assert r["step_id"] == "lamp"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "Rampe", "lights": ["light.c"]})
    for i, role in enumerate(["red", "none", "blue", "white"]):
        assert r["step_id"] == "channel" and r["description_placeholders"]["index"] == f"{i + 1}/4"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"role": role, **CH})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["title"] == "Bac salon"
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    (sub,) = entry.subentries.values()
    assert sub.title == "Rampe" and sub.subentry_type == "lamp"
    assert sub.data["modes"] == {"light.c": "rgbw"}
    assert [(c["component"], c["role"]) for c in sub.data["channels"]] == [("r", "red"), ("b", "blue"), ("w", "white")]
    assert list(entry.options["programs"]) == ["Normal", "Anti-algues"] and entry.options["water_type"] == "freshwater"
    assert entry.options["update_interval"] == 30


async def test_channel_defaults_and_saltwater(hass, freezer):
    await set_clock(hass, freezer, "2026-12-22 15:00:00")
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["brightness"]})
    hass.states.async_set("light.c", "on", {"supported_color_modes": ["hs", "color_temp"]})
    r = await _start(hass, water="saltwater")
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "Duo", "lights": ["light.a", "light.c"]})
    schema = r["data_schema"].schema
    default = next(k for k in schema if k == "role").default()
    assert default == "white"                                   # brightness → white
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"role": "actinic", "scale": 80, "offset_min": 15})
    assert r["description_placeholders"]["component"] == "red"
    for role in ["none", "none", "blue"]:
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"role": role, **CH})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    (sub,) = entry.subentries.values()
    assert sub.data["modes"] == {"light.a": "brightness", "light.c": "rgb"}
    assert sub.data["channels"][0] == {"entity_id": "light.a", "component": "brightness", "role": "actinic",
                                       "scale": 80, "offset_min": 15}
    assert list(entry.options["programs"]) == ["Récif", "Acclimatation douce"]


async def test_custom_role(hass, freezer):
    await set_clock(hass, freezer, "2026-12-22 15:00:00")
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["brightness"]})
    r = await _start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "L", "lights": ["light.a"]})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"role": " violet ", **CH})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert next(iter(entry.subentries.values())).data["channels"][0]["role"] == "violet"


async def test_lamp_unavailable_rejected(hass, freezer):
    await set_clock(hass, freezer, "2026-12-22 15:00:00")
    hass.states.async_set("light.x", "unavailable")
    r = await _start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "X", "lights": ["light.x"]})
    assert r["step_id"] == "lamp" and r["errors"] == {"base": "light_unavailable"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "X", "lights": ["light.absent"]})
    assert r["errors"] == {"base": "light_unavailable"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "X", "lights": []})
    assert r["errors"] == {"base": "no_light"}


async def test_light_in_use_across_aquariums(hass, freezer):
    await setup_aquarium(hass, freezer)
    r = await _start(hass, name="Bac 2")
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "A", "lights": ["light.a"]})
    assert r["errors"] == {"base": "light_in_use"}


async def test_all_channels_none(hass, freezer):
    await set_clock(hass, freezer, "2026-12-22 15:00:00")
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["brightness"]})
    r = await _start(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"lamp_name": "L", "lights": ["light.a"]})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"role": "none", **CH})
    assert r["step_id"] == "channel" and r["errors"] == {"base": "no_channel"}
    assert r["description_placeholders"]["index"] == "1/1"


async def test_add_and_reconfigure_lamp_subentry(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer)
    hass.states.async_set("light.b", "on", {"supported_color_modes": ["brightness"]})
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "lamp"), context={"source": config_entries.SOURCE_USER})
    assert r["step_id"] == "lamp"
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"lamp_name": "B", "lights": ["light.b"]})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"role": "white", **CH})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(entry.subentries) == 2 and len(entry.runtime_data.lamps) == 2
    assert any(c.data["entity_id"] == "light.b" for c in on)

    first = next(s for s in entry.subentries.values() if s.title == "Lampe")
    r = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "lamp"), context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": first.subentry_id})
    assert r["step_id"] == "lamp"
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"lamp_name": "Lampe", "lights": ["light.a"]})
    assert r["errors"] is None or r["errors"] == {}
    assert next(k for k in r["data_schema"].schema if k == "role").default() == "white"
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"role": "white", "scale": 50, "offset_min": 0})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.subentries[first.subentry_id].data["channels"][0]["scale"] == 50
    assert [c.data for c in on if c.data["entity_id"] == "light.a"][-1] == {"entity_id": "light.a", "brightness": 102}
