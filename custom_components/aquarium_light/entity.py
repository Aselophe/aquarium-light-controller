"""Entités de base : appareil « aquarium » et appareils « lampe » rattachés."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_WATER_TYPE, DOMAIN
from .coordinator import AquariumCoordinator
from .engine import ChannelValue, Lamp

MANUFACTURER = "Aquarium Light Controller"
VERSION = "2.0.0"

_LABELS = {
    "fr": {
        "freshwater": "Aquarium eau douce",
        "saltwater": "Aquarium eau de mer",
        "lamp": "Lampe",
        "white": "blanc",
        "blue": "bleu",
        "actinic": "actinique",
        "red": "rouge",
        "green": "vert",
        "uv": "UV",
        "moon": "lune",
    },
    "en": {
        "freshwater": "Freshwater aquarium",
        "saltwater": "Saltwater aquarium",
        "lamp": "Lamp",
        "white": "white",
        "blue": "blue",
        "actinic": "actinic",
        "red": "red",
        "green": "green",
        "uv": "UV",
        "moon": "moon",
    },
}


def label(coordinator: AquariumCoordinator, key: str) -> str:
    """Libellé dans la langue de Home Assistant (fr ou en) ; une clé inconnue est rendue telle quelle."""
    language = (coordinator.hass.config.language or "en").split("-")[0]
    return _LABELS.get(language, _LABELS["en"]).get(key, key)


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
            model=label(coordinator, entry.options.get(CONF_WATER_TYPE, "freshwater")),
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
            model=label(coordinator, "lamp"),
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
