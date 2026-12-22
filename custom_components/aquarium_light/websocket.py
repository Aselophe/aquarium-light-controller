"""Commandes websocket utilisées par la carte graphique."""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MAINTENANCE_DURATION,
    CONF_MAINTENANCE_LEVEL,
    CONF_PROGRAMS,
    DEFAULT_OPTIONS_BASE,
    DOMAIN,
)
from .curve import ProfileError, to_points
from .program import MOON_ROLE, sample_program, validate_programs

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
    options = coordinator.config_entry.options
    channels = coordinator.data.channels if coordinator.data else ()
    result: dict[str, Any] = {
        "entry_id": coordinator.config_entry.entry_id,
        "title": coordinator.config_entry.title,
        # la carte règle tout en « moments de la journée » : conversion exacte, rien n'est enregistré
        "programs": {
            name: {role: to_points(curve) for role, curve in program.items()}
            for name, program in coordinator.programs.items()
        },
        "lamps": [
            {"lamp_id": lamp.lamp_id, "name": lamp.name, "program": coordinator.lamp_programs.get(lamp.lamp_id)}
            for lamp in coordinator.lamps
        ],
        "max_intensity": coordinator.max_intensity,
        "maintenance_level": options.get(CONF_MAINTENANCE_LEVEL, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_LEVEL]),
        "maintenance_duration": options.get(
            CONF_MAINTENANCE_DURATION, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_DURATION]
        ),
        "level_now": round(
            max((value.value for value in channels if value.channel.role != MOON_ROLE), default=0.0), 1
        ),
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


def _store_programs(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict, coordinator: AquariumCoordinator,
    programs: dict,
) -> bool:
    """Valide puis enregistre l'ensemble des programmes (l'aquarium se recharge)."""
    try:
        validated = validate_programs(programs)
    except ProfileError as err:
        connection.send_error(msg["id"], err.code, err.detail)
        return False
    entry = coordinator.config_entry
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_PROGRAMS: validated})
    return True


def _clean_name(raw: str) -> str:
    return str(raw).strip()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/settings",
        vol.Required("entry_id"): str,
        vol.Optional("auto_enabled"): bool,
        vol.Optional("max_intensity"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("maintenance_level"): vol.All(vol.Coerce(float), vol.Range(min=1, max=100)),
        vol.Optional("maintenance_duration"): vol.All(vol.Coerce(int), vol.Range(min=0, max=1440)),
    }
)
@websocket_api.async_response
async def ws_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Allumage automatique, puissance générale, niveau et durée du nettoyage."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    if "auto_enabled" in msg:
        await coordinator.async_set_auto(msg["auto_enabled"])
    if "max_intensity" in msg:
        await coordinator.async_set_max_intensity(msg["max_intensity"])
    changes = {key: msg[key] for key in (CONF_MAINTENANCE_LEVEL, CONF_MAINTENANCE_DURATION) if key in msg}
    entry = coordinator.config_entry
    if any(entry.options.get(key) != value for key, value in changes.items()):
        hass.config_entries.async_update_entry(entry, options={**entry.options, **changes})
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/program_create",
        vol.Required("entry_id"): str,
        vol.Required("name"): str,
        vol.Optional("copy_from"): str,
    }
)
@websocket_api.async_response
async def ws_program_create(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Nouveau programme, copie d'un programme existant (par défaut le programme actif)."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    programs = dict(coordinator.config_entry.options[CONF_PROGRAMS])
    name = _clean_name(msg["name"])
    if not name or name in programs:
        connection.send_error(msg["id"], "invalid_name", name)
        return
    source = msg.get("copy_from")
    programs[name] = deepcopy(programs[source if source in programs else coordinator.active_program])
    if _store_programs(hass, connection, msg, coordinator, programs):
        connection.send_result(msg["id"], {"ok": True, "name": name})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/program_rename",
        vol.Required("entry_id"): str,
        vol.Required("old"): str,
        vol.Required("new"): str,
    }
)
@websocket_api.async_response
async def ws_program_rename(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Renomme un programme ; le programme actif et ceux des lampes suivent."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    programs = dict(coordinator.config_entry.options[CONF_PROGRAMS])
    old, new = msg["old"], _clean_name(msg["new"])
    if old not in programs:
        connection.send_error(msg["id"], "unknown_program", old)
        return
    if not new or (new in programs and new != old):
        connection.send_error(msg["id"], "invalid_name", new)
        return
    renamed = {(new if name == old else name): program for name, program in programs.items()}
    try:
        validate_programs(renamed)
    except ProfileError as err:
        connection.send_error(msg["id"], err.code, err.detail)
        return
    await coordinator.async_rename_program(old, new)
    if _store_programs(hass, connection, msg, coordinator, renamed):
        connection.send_result(msg["id"], {"ok": True, "name": new})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/program_delete",
        vol.Required("entry_id"): str,
        vol.Required("name"): str,
    }
)
@websocket_api.async_response
async def ws_program_delete(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Supprime un programme (jamais le dernier) ; le programme actif passe au suivant."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    programs = dict(coordinator.config_entry.options[CONF_PROGRAMS])
    name = msg["name"]
    if name not in programs:
        connection.send_error(msg["id"], "unknown_program", name)
        return
    if len(programs) <= 1:
        connection.send_error(msg["id"], "last_program", name)
        return
    programs.pop(name)
    if coordinator.active_program == name:
        await coordinator.async_set_program(next(iter(programs)))
    if _store_programs(hass, connection, msg, coordinator, programs):
        connection.send_result(msg["id"], {"ok": True})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "aquarium_light/lamp_program",
        vol.Required("entry_id"): str,
        vol.Required("lamp_id"): str,
        vol.Required("program"): vol.Any(None, str),
    }
)
@websocket_api.async_response
async def ws_lamp_program(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Programme propre à une lampe, ou None pour suivre celui de l'aquarium."""
    coordinator = _coordinator(hass, msg["entry_id"])
    if coordinator is None:
        _not_loaded(connection, msg)
        return
    if msg["lamp_id"] not in {lamp.lamp_id for lamp in coordinator.lamps}:
        connection.send_error(msg["id"], "unknown_lamp", msg["lamp_id"])
        return
    if msg["program"] is not None and msg["program"] not in coordinator.programs:
        connection.send_error(msg["id"], "unknown_program", msg["program"])
        return
    await coordinator.async_set_lamp_program(msg["lamp_id"], msg["program"])
    connection.send_result(msg["id"], {"ok": True})


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Enregistre les commandes de la carte."""
    for command in (
        ws_list, ws_get, ws_preview, ws_save, ws_settings,
        ws_program_create, ws_program_rename, ws_program_delete, ws_lamp_program,
    ):
        websocket_api.async_register_command(hass, command)
