"""Intensité maximale de l'aquarium."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AquariumEntity

if TYPE_CHECKING:
    from . import AquariumConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute l'entité number."""
    async_add_entities([AquariumMaxIntensity(entry.runtime_data, "max_intensity")])


class AquariumMaxIntensity(AquariumEntity, NumberEntity):
    """Coefficient global appliqué à tous les canaux de l'aquarium."""

    _attr_icon = "mdi:brightness-percent"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float:
        return self.coordinator.max_intensity

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_max_intensity(value)
