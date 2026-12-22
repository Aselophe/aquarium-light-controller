"""Livraison de la carte graphique : fichiers statiques + module ajouté au frontend."""

from __future__ import annotations

from pathlib import Path

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import Event, HomeAssistant

from .const import DOMAIN, VERSION

FRONTEND_URL = "/aquarium_light/frontend"
CARD_URL = f"{FRONTEND_URL}/aquarium-light-card.js?v={VERSION}"
_FRONTEND_DIR = Path(__file__).parent / "frontend"
_REGISTERED = "frontend_registered"


async def async_register_frontend(hass: HomeAssistant) -> bool:
    """Sert la carte et l'ajoute au frontend. Renvoie True si l'enregistrement a eu lieu."""
    data = hass.data.setdefault(DOMAIN, {})
    if data.get(_REGISTERED) or hass.http is None or "frontend" not in hass.config.components:
        return False
    from homeassistant.components import frontend
    from homeassistant.components.http import StaticPathConfig

    await hass.http.async_register_static_paths(
        [StaticPathConfig(FRONTEND_URL, str(_FRONTEND_DIR), cache_headers=False)]
    )
    frontend.add_extra_js_url(hass, CARD_URL)
    data[_REGISTERED] = True
    return True


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Enregistre la carte maintenant, ou au démarrage si le frontend n'est pas encore chargé."""
    if await async_register_frontend(hass):
        return

    async def _on_started(_event: Event) -> None:
        await async_register_frontend(hass)

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_started)
