"""Sélecteur du profil de courbe actif."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AquariumLightEntity

if TYPE_CHECKING:
    from . import AquariumLightConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumLightConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute l'entité select."""
    async_add_entities([AquariumProfileSelect(entry.runtime_data, "active_profile")])


class AquariumProfileSelect(AquariumLightEntity, SelectEntity):
    """Profil de courbe actif."""

    _attr_icon = "mdi:chart-bell-curve"

    @property
    def options(self) -> list[str]:
        return list(self.coordinator.profiles)

    @property
    def current_option(self) -> str | None:
        return self.coordinator.active_profile

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_profile(option)
