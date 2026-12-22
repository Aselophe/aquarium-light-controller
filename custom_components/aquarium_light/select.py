"""Sélecteurs : programme de l'aquarium et programme de chaque lampe."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import AquariumEntity, LampEntity

if TYPE_CHECKING:
    from . import AquariumConfigEntry

FOLLOW = "follow"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les sélecteurs."""
    coordinator = entry.runtime_data
    async_add_entities([AquariumProgramSelect(coordinator, "active_profile")])
    for lamp in coordinator.lamps:
        async_add_entities(
            [LampProgramSelect(coordinator, lamp, "lamp_program")],
            config_subentry_id=lamp.lamp_id,
        )


class AquariumProgramSelect(AquariumEntity, SelectEntity):
    """Programme actif de l'aquarium."""

    _attr_icon = "mdi:chart-bell-curve"

    @property
    def options(self) -> list[str]:
        return list(self.coordinator.programs)

    @property
    def current_option(self) -> str | None:
        return self.coordinator.active_program

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_program(option)


class LampProgramSelect(LampEntity, SelectEntity):
    """Programme propre à une lampe, ou « suivre l'aquarium »."""

    _attr_icon = "mdi:chart-bell-curve-cumulative"

    @property
    def options(self) -> list[str]:
        return [FOLLOW, *self.coordinator.programs]

    @property
    def current_option(self) -> str | None:
        return self.coordinator.lamp_programs.get(self.lamp.lamp_id) or FOLLOW

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_lamp_program(
            self.lamp.lamp_id, None if option == FOLLOW else option
        )
