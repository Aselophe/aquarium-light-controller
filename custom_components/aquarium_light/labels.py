"""Libellés courts traduits (fr / en) là où Home Assistant n'offre pas de traduction :
modèle d'appareil, nom de rôle dans un nom d'entité, composante dans un formulaire."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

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
        "brightness": "luminosité",
        "r": "rouge",
        "g": "vert",
        "b": "bleu",
        "w": "blanc",
        "cw": "blanc froid",
        "ww": "blanc chaud",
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
        "brightness": "brightness",
        "r": "red",
        "g": "green",
        "b": "blue",
        "w": "white",
        "cw": "cold white",
        "ww": "warm white",
    },
}


def label(hass: HomeAssistant, key: str) -> str:
    """Libellé dans la langue de Home Assistant (fr, sinon en) ; une clé inconnue est rendue telle quelle."""
    language = (hass.config.language or "en").split("-")[0]
    return _LABELS.get(language, _LABELS["en"]).get(key, key)
