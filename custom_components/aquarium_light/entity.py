"""Entités de base : appareil « aquarium » et appareils « lampe » rattachés."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_WATER_TYPE, DOMAIN
from .coordinator import AquariumCoordinator
from .engine import Channel, ChannelValue, Lamp
from .labels import label

MANUFACTURER = "Aquarium Light Controller"
VERSION = "2.0.0"

AQUARIUM_KEYS = ("active_profile", "auto_cycle", "maintenance", "max_intensity", "phase", "maintenance_end")
LAMP_KEYS = ("lamp_program",)


def channel_unique_id(lamp: Lamp, channel: Channel) -> str:
    """Identifiant stable d'un capteur de canal : entité + composante (uniques dans une lampe)."""
    return f"{lamp.lamp_id}_{channel.entity_id}_{channel.component}_intensity"


def expected_unique_ids(coordinator: AquariumCoordinator) -> set[str]:
    """Tous les unique_id que l'aquarium doit fournir avec sa configuration actuelle."""
    entry_id = coordinator.config_entry.entry_id
    ids = {f"{entry_id}_{key}" for key in AQUARIUM_KEYS}
    for lamp in coordinator.lamps:
        ids |= {f"{lamp.lamp_id}_{key}" for key in LAMP_KEYS}
        ids |= {channel_unique_id(lamp, channel) for channel in lamp.channels}
    return ids


class AquariumEntity(CoordinatorEntity[AquariumCoordinator]):
    """Entité de l'appareil « aquarium »."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AquariumCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=label(coordinator.hass, entry.options.get(CONF_WATER_TYPE, "freshwater")),
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )


class LampEntity(CoordinatorEntity[AquariumCoordinator]):
    """Entité d'un appareil « lampe », rattaché à son aquarium."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AquariumCoordinator, lamp: Lamp, key: str) -> None:
        super().__init__(coordinator)
        self.lamp = lamp
        self._attr_translation_key = key
        self._attr_unique_id = f"{lamp.lamp_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, lamp.lamp_id)},
            name=lamp.name,
            manufacturer=MANUFACTURER,
            model=label(coordinator.hass, "lamp"),
            sw_version=VERSION,
            via_device=(DOMAIN, coordinator.config_entry.entry_id),
            entry_type=DeviceEntryType.SERVICE,
        )

    def channel_value(self, index: int) -> ChannelValue | None:
        """Valeur calculée d'un canal de cette lampe."""
        if self.coordinator.data is None:
            return None
        for value in self.coordinator.data.channels:
            if value.lamp_id == self.lamp.lamp_id and value.index == index:
                return value
        return None
