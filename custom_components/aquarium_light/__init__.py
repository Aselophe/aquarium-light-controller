"""Intégration Aquarium Light Controller."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from typing import TYPE_CHECKING

from homeassistant.const import Platform

from .const import DOMAIN, STORAGE_VERSION

PLATFORMS = [Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

if TYPE_CHECKING:
    from .coordinator import AquariumLightCoordinator

type AquariumLightConfigEntry = ConfigEntry["AquariumLightCoordinator"]


async def async_setup_entry(hass: HomeAssistant, entry: AquariumLightConfigEntry) -> bool:
    """Configure l'intégration à partir d'une entrée de configuration."""
    from .coordinator import AquariumLightCoordinator  # import paresseux : modules purs testables seuls

    coordinator = AquariumLightCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: AquariumLightConfigEntry
) -> None:
    """Options modifiées : mise à jour à chaud, sans recharger l'intégration."""
    await entry.runtime_data.async_options_updated()


async def async_unload_entry(hass: HomeAssistant, entry: AquariumLightConfigEntry) -> bool:
    """Décharge l'intégration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: AquariumLightConfigEntry) -> None:
    """Supprime les données persistées quand l'intégration est supprimée."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
