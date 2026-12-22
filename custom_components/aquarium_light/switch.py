"""Interrupteur « Cycle automatique »."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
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
    """Ajoute l'entité switch."""
    async_add_entities([AquariumAutoSwitch(entry.runtime_data, "auto_cycle")])


class AquariumAutoSwitch(AquariumLightEntity, SwitchEntity):
    """Active ou désactive le pilotage automatique de la lampe."""

    _attr_icon = "mdi:fishbowl-outline"

    @property
    def is_on(self) -> bool:
        return self.coordinator.auto_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_auto(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_auto(False)
