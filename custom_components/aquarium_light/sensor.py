"""Capteur de la luminosité calculée (0-255)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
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
    """Ajoute l'entité sensor."""
    async_add_entities([AquariumBrightnessSensor(entry.runtime_data, "calculated_brightness")])


class AquariumBrightnessSensor(AquariumLightEntity, SensorEntity):
    """Luminosité calculée par la courbe du profil actif."""

    _attr_icon = "mdi:brightness-6"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.brightness if self.coordinator.data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        if data is None:
            return None
        return {
            "profil_actif": data.profile,
            "valeur_exacte": data.exact,
            "point_precedent": data.previous_point,
            "point_suivant": data.next_point,
            "cycle_automatique": data.auto_enabled,
            "derniere_valeur_envoyee": data.last_sent,
            "lampe": self.coordinator.light_entity,
        }
