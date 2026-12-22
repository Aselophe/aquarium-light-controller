"""Formulaires de configuration de l'intégration Aquarium Light Controller."""

from __future__ import annotations

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class AquariumConfigFlow(ConfigFlow, domain=DOMAIN):
    """Création d'un aquarium (complétée dans une tâche ultérieure)."""

    VERSION = 2
