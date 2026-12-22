"""Commandes websocket utilisées par la carte graphique."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import CONF_PROGRAMS, DOMAIN
from .curve import ProfileError
from .program import sample_program, validate_programs

if TYPE_CHECKING:
    from .coordinator import AquariumCoordinator


def _coordinator(hass: HomeAssistant, entry_id: str) -> AquariumCoordinator | None:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry.runtime_data


def _not_loaded(connection: websocket_api.ActiveConnection, msg: dict) -> None:
    connection.send_error(msg["id"], "not_loaded", f"Aquarium introuvable ou non chargé : {msg['entry_id']}")


@callback
@websocket_api.websocket_command({vol.Required("type"): "aquarium_light/list"})
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Aquariums chargés."""
    aquariums = [
        {"entry_id": entry.entry_id, "title": entry.title}
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    connection.send_result(msg["id"], {"aquariums": aquariums})


@callback
@websocket_api.websocket_command({vol.Required("type"): "aquarium_light/get", vol.Required("entry_id"): str})
def ws_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """État d'un aquarium et courbes échantillonnées du programme actif."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    now = dt_util.now()
    roles: list[str] = []
    for lamp in coordinator.lamps:
        for channel in lamp.channels:
            if channel.role not in roles:
                roles.append(channel.role)
    until = coordinator.maintenance_until
    result: dict[str, Any] = {
        "entry_id": coordinator.config_entry.entry_id,
        "title": coordinator.config_entry.title,
        "programs": coordinator.programs,
        "active_program": coordinator.active_program,
        "roles_in_use": roles,
        "phase": coordinator.data.phase if coordinator.data else None,
        "moon": {
            "phase": coordinator.moon_phase,
            "illumination": round(coordinator.moon_illumination * 100),
        },
        "maintenance": {
            "active": coordinator.maintenance_active,
            "until": until.isoformat() if coordinator.maintenance_active and until else None,
        },
        "auto_enabled": coordinator.auto_enabled,
        "now_minute": now.hour * 60 + now.minute,
        "samples": sample_program(
            coordinator.programs[coordinator.active_program], coordinator.moon_illumination
        ),
    }
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/preview",
        vol.Required("entry_id"): str,
        vol.Required("program"): dict,
    }
)
@websocket_api.async_response
async def ws_preview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Courbes d'un programme modifié, sans rien enregistrer."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    try:
        program = validate_programs({"_": msg["program"]})["_"]
    except ProfileError as err:
        connection.send_error(msg["id"], err.code, err.detail)
        return
    connection.send_result(
        msg["id"], {"samples": sample_program(program, coordinator.moon_illumination)}
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/save",
        vol.Required("entry_id"): str,
        vol.Required("name"): str,
        vol.Required("program"): dict,
    }
)
@websocket_api.async_response
async def ws_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Remplace un programme existant (l'aquarium se recharge ensuite)."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    entry = coordinator.config_entry
    programs = dict(entry.options[CONF_PROGRAMS])
    if msg["name"] not in programs:
        connection.send_error(msg["id"], "unknown_program", msg["name"])
        return
    programs[msg["name"]] = msg["program"]
    try:
        validated = validate_programs(programs)
    except ProfileError as err:
        connection.send_error(msg["id"], err.code, err.detail)
        return
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_PROGRAMS: validated})
    connection.send_result(msg["id"], {"ok": True})


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Enregistre les commandes de la carte."""
    for command in (ws_list, ws_get, ws_preview, ws_save):
        websocket_api.async_register_command(hass, command)
