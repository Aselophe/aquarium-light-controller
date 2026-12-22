"""Capteurs : phase et fin de maintenance de l'aquarium, intensité de chaque canal."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MOON_ROLE
from .curve import format_time
from .engine import PHASES, Lamp
from .entity import channel_unique_id
from .entity import AquariumEntity, LampEntity
from .labels import label

if TYPE_CHECKING:
    from . import AquariumConfigEntry
    from .coordinator import AquariumCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AquariumPhaseSensor(coordinator, "phase"),
            AquariumMaintenanceEndSensor(coordinator, "maintenance_end"),
        ]
    )
    for lamp in coordinator.lamps:
        async_add_entities(
            [ChannelIntensitySensor(coordinator, lamp, index) for index in range(len(lamp.channels))],
            config_subentry_id=lamp.lamp_id,
        )


class AquariumPhaseSensor(AquariumEntity, SensorEntity):
    """Moment de la journée : nuit, lever, jour, sieste, coucher, maintenance, arrêt."""

    _attr_icon = "mdi:weather-sunset"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(PHASES)

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.phase if self.coordinator.data else None


class AquariumMaintenanceEndSensor(AquariumEntity, SensorEntity):
    """Heure de fin de la maintenance en cours."""

    _attr_icon = "mdi:timer-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        if not self.coordinator.maintenance_active:
            return None
        return self.coordinator.maintenance_until


def _point(point: tuple[int, float]) -> str:
    return f"{format_time(point[0])} → {point[1]:.1f} %"


class ChannelIntensitySensor(LampEntity, SensorEntity):
    """Intensité calculée d'un canal, en %."""

    _attr_icon = "mdi:brightness-6"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: AquariumCoordinator, lamp: Lamp, index: int) -> None:
        super().__init__(coordinator, lamp, "channel_intensity")
        self.index = index
        self.channel = lamp.channels[index]
        self._attr_unique_id = channel_unique_id(lamp, self.channel)
        self._attr_translation_placeholders = {"role": label(coordinator.hass, self.channel.role)}

    @property
    def native_value(self) -> float | None:
        value = self.channel_value(self.index)
        return round(value.value, 1) if value else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        value = self.channel_value(self.index)
        if value is None:
            return None
        attrs: dict[str, Any] = {
            "role": self.channel.role,
            "entity_id": self.channel.entity_id,
            "composante": self.channel.component,
            "programme": value.program,
            "valeur_courbe": round(value.curve.value, 1) if value.curve else None,
            "point_precedent": _point(value.curve.previous) if value.curve else None,
            "point_suivant": _point(value.curve.next) if value.curve else None,
        }
        if self.channel.role == MOON_ROLE:
            attrs["phase_lune"] = self.coordinator.moon_phase
            attrs["eclairement_lune"] = round(self.coordinator.moon_illumination * 100)
        return attrs
