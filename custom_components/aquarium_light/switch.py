"""Interrupteurs : cycle automatique et maintenance."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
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
    """Ajoute les interrupteurs."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AquariumAutoSwitch(coordinator, "auto_cycle"),
            AquariumMaintenanceSwitch(coordinator, "maintenance"),
        ]
    )


class AquariumAutoSwitch(AquariumEntity, SwitchEntity):
    """Active ou désactive le pilotage automatique des lampes."""

    _attr_icon = "mdi:fishbowl-outline"

    @property
    def is_on(self) -> bool:
        return self.coordinator.auto_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_auto(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_auto(False)


class AquariumMaintenanceSwitch(AquariumEntity, SwitchEntity):
    """Lumière fixe pour l'entretien, avec retour automatique."""

    _attr_icon = "mdi:wrench"

    @property
    def is_on(self) -> bool:
        return self.coordinator.maintenance_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        until = self.coordinator.maintenance_until
        return {"fin": until.isoformat() if until else None}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_start_maintenance()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_stop_maintenance()
