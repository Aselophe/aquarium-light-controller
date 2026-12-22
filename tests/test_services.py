import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.aquarium_light.const import DOMAIN

from .common import setup_aquarium


async def test_services(hass, freezer):
    entry, on, off = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    await hass.services.async_call(DOMAIN, "start_maintenance", {"aquarium": entry.entry_id, "duration_min": 5, "level": 50}, blocking=True)
    assert on[-1].data["brightness"] == 128 and entry.runtime_data.maintenance_until is not None
    await hass.services.async_call(DOMAIN, "stop_maintenance", {"aquarium": entry.entry_id}, blocking=True)
    assert off[-1].data == {"entity_id": "light.a"} and not entry.runtime_data.maintenance_active
    await hass.services.async_call(DOMAIN, "set_program", {"aquarium": entry.entry_id, "program": "Anti-algues"}, blocking=True)
    assert entry.runtime_data.active_program == "Anti-algues"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_program", {"aquarium": entry.entry_id, "program": "Inconnu"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "stop_maintenance", {"aquarium": "nope"}, blocking=True)


async def test_start_maintenance_defaults(hass, freezer):
    entry, on, _ = await setup_aquarium(hass, freezer, when="2026-12-22 23:00:00")
    await hass.services.async_call(DOMAIN, "start_maintenance", {"aquarium": entry.entry_id}, blocking=True)
    assert on[-1].data["brightness"] == 255
