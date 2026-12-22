"""Entité de base partagée par les plateformes."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AquariumLightCoordinator


class AquariumLightEntity(CoordinatorEntity[AquariumLightCoordinator]):
    """Entité rattachée à l'appareil « Aquarium Light Controller »."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AquariumLightCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Aquarium Light Controller",
            model="Contrôleur de cycle lumineux",
            sw_version="1.0.0",
            entry_type=DeviceEntryType.SERVICE,
        )
