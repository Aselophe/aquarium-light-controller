"""Services de l'intégration : maintenance et programme d'un aquarium."""

from __future__ import annotations

from typing import TYPE_CHECKING

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import AquariumCoordinator

ATTR_AQUARIUM = "aquarium"

_BASE = {vol.Required(ATTR_AQUARIUM): cv.string}

START_SCHEMA = vol.Schema(
    {
        **_BASE,
        vol.Optional("duration_min"): vol.All(vol.Coerce(int), vol.Range(min=0, max=1440)),
        vol.Optional("level"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    }
)
STOP_SCHEMA = vol.Schema(_BASE)
PROGRAM_SCHEMA = vol.Schema({**_BASE, vol.Required("program"): cv.string})


def _coordinator(hass: HomeAssistant, call: ServiceCall) -> AquariumCoordinator:
    entry_id = call.data[ATTR_AQUARIUM]
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="aquarium_not_loaded",
            translation_placeholders={"aquarium": entry_id},
        )
    return entry.runtime_data


def async_register_services(hass: HomeAssistant) -> None:
    """Enregistre les services (une seule fois pour l'intégration)."""

    async def start_maintenance(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_start_maintenance(
            duration_min=call.data.get("duration_min"), level=call.data.get("level")
        )

    async def stop_maintenance(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_stop_maintenance()

    async def set_program(call: ServiceCall) -> None:
        await _coordinator(hass, call).async_set_program(call.data["program"])

    hass.services.async_register(DOMAIN, "start_maintenance", start_maintenance, schema=START_SCHEMA)
    hass.services.async_register(DOMAIN, "stop_maintenance", stop_maintenance, schema=STOP_SCHEMA)
    hass.services.async_register(DOMAIN, "set_program", set_program, schema=PROGRAM_SCHEMA)
