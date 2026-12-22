"""Intégration Aquarium Light Controller."""

from __future__ import annotations

from types import MappingProxyType
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.storage import Store

from .const import (
    CONF_MAINTENANCE_DURATION,
    CONF_MAINTENANCE_LEVEL,
    DOMAIN,
    STORAGE_VERSION,
    SUBENTRY_LAMP,
)
from .frontend_setup import async_setup_frontend
from .services import async_register_services
from .websocket import async_register_websocket

if TYPE_CHECKING:
    from .coordinator import AquariumCoordinator

PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

type AquariumConfigEntry = ConfigEntry["AquariumCoordinator"]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Enregistre les services de l'intégration."""
    async_register_services(hass)
    async_register_websocket(hass)
    await async_setup_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AquariumConfigEntry) -> bool:
    """Configure un aquarium."""
    from .coordinator import AquariumCoordinator  # import paresseux : modules purs testables seuls

    coordinator = AquariumCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(coordinator.async_shutdown)
    # abonné permanent : les lampes sont pilotées même si toutes les entités sont désactivées
    entry.async_on_unload(coordinator.async_add_listener(lambda: None))

    _async_remove_stale_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


def _async_remove_stale_entities(hass: HomeAssistant, entry: AquariumConfigEntry) -> None:
    """Supprime les entités d'anciens canaux ou lampes (après une reconfiguration)."""
    from .entity import expected_unique_ids

    expected = expected_unique_ids(entry.runtime_data)
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.unique_id not in expected:
            registry.async_remove(reg_entry.entity_id)


_NO_RELOAD_OPTIONS = (CONF_MAINTENANCE_LEVEL, CONF_MAINTENANCE_DURATION)


def _without(options: Mapping[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: value for key, value in options.items() if key not in keys}


async def _async_update_listener(hass: HomeAssistant, entry: AquariumConfigEntry) -> None:
    """Options ou lampes modifiées : rechargement de l'aquarium.

    Le niveau et la durée du nettoyage sont lus au moment de l'allumer : les
    changer seuls ne recharge pas l'aquarium (pas de coupure pendant un enregistrement).
    """
    from .coordinator import subentry_snapshot

    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is not None:
        before = coordinator.loaded_options
        if _without(before, _NO_RELOAD_OPTIONS) == _without(entry.options, _NO_RELOAD_OPTIONS) and (
            coordinator.loaded_subentries == subentry_snapshot(entry)
            and coordinator.loaded_title == entry.title
        ):
            coordinator.loaded_options = dict(entry.options)
            return
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: AquariumConfigEntry) -> bool:
    """Décharge un aquarium."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: AquariumConfigEntry) -> None:
    """Supprime l'état stocké quand l'aquarium est supprimé."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 (une lampe, profils 0-255) → version 2 (aquarium + sous-entrée lampe)."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        from .migration import V1_LIGHT_ENTITY, migrate_v1

        light = entry.options.get(V1_LIGHT_ENTITY, entry.data[V1_LIGHT_ENTITY])
        state = hass.states.get(light)
        light_name = state.name if state is not None else "Lampe"
        options, title, lamp = migrate_v1(entry.data, entry.options, light_name)
        hass.config_entries.async_add_subentry(
            entry,
            ConfigSubentry(
                data=MappingProxyType(lamp),
                subentry_type=SUBENTRY_LAMP,
                title=title,
                unique_id=None,
            ),
        )
        hass.config_entries.async_update_entry(
            entry, data={}, options=options, version=2, unique_id=None
        )
        registry = er.async_get(hass)
        old_sensor = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_calculated_brightness"
        )
        if old_sensor is not None:
            registry.async_remove(old_sensor)
    return True
