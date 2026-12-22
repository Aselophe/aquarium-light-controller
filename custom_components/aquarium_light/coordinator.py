"""Coordinator : calcule la luminosité et pilote la lampe toutes les 30 secondes."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.const import ATTR_ENTITY_ID, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_LIGHT_ENTITY,
    CONF_PROFILES,
    DEFAULT_AUTO_ENABLED,
    DEFAULT_PROFILE,
    DEFAULT_PROFILES,
    DOMAIN,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)
from .curve import compute, format_time, profile_points

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AquariumLightData:
    """État calculé exposé aux entités."""

    brightness: int
    exact: float
    profile: str
    previous_point: str
    next_point: str
    auto_enabled: bool
    last_sent: int | None


class AquariumLightCoordinator(DataUpdateCoordinator[AquariumLightData]):
    """Calcule la courbe du profil actif et commande la lampe cible."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.active_profile: str = DEFAULT_PROFILE
        self.auto_enabled: bool = DEFAULT_AUTO_ENABLED
        self._last_sent: int | None = None  # dernière luminosité envoyée (0 = éteinte)
        self._force_send: bool = True  # renvoi forcé (démarrage, profil changé...)

    # --------------------------------------------------------------- config
    @property
    def profiles(self) -> dict[str, dict[str, int]]:
        """Profils définis dans les options."""
        return self.config_entry.options.get(CONF_PROFILES) or DEFAULT_PROFILES

    @property
    def light_entity(self) -> str:
        """Entité lampe pilotée (les options priment sur la config initiale)."""
        return self.config_entry.options.get(
            CONF_LIGHT_ENTITY, self.config_entry.data[CONF_LIGHT_ENTITY]
        )

    def _ensure_valid_profile(self) -> None:
        if self.active_profile not in self.profiles:
            fallback = (
                DEFAULT_PROFILE
                if DEFAULT_PROFILE in self.profiles
                else next(iter(self.profiles))
            )
            _LOGGER.info(
                "Profil « %s » introuvable, bascule sur « %s »",
                self.active_profile,
                fallback,
            )
            self.active_profile = fallback

    # ---------------------------------------------------------- persistance
    async def async_load(self) -> None:
        """Restaure le profil actif et l'état du cycle automatique."""
        stored = await self._store.async_load() or {}
        self.active_profile = stored.get("active_profile", DEFAULT_PROFILE)
        self.auto_enabled = stored.get("auto_enabled", DEFAULT_AUTO_ENABLED)
        self._ensure_valid_profile()

    async def _async_save(self) -> None:
        await self._store.async_save(
            {"active_profile": self.active_profile, "auto_enabled": self.auto_enabled}
        )

    # -------------------------------------------------------------- actions
    async def async_set_profile(self, profile: str) -> None:
        """Change le profil actif et applique immédiatement la nouvelle courbe."""
        if profile not in self.profiles:
            raise ServiceValidationError(f"Profil inconnu : {profile}")
        if profile != self.active_profile:
            self.active_profile = profile
            self._force_send = True
            await self._async_save()
        await self.async_refresh()

    async def async_set_auto(self, enabled: bool) -> None:
        """Active / désactive le cycle automatique."""
        self.auto_enabled = enabled
        if enabled:
            self._force_send = True
        await self._async_save()
        await self.async_refresh()

    async def async_options_updated(self) -> None:
        """Appelé quand les options (profils / lampe) ont été modifiées."""
        self._ensure_valid_profile()
        self._last_sent = None
        self._force_send = True
        await self._async_save()
        await self.async_refresh()

    # --------------------------------------------------------------- calcul
    async def _async_update_data(self) -> AquariumLightData:
        now = dt_util.now()
        seconds = (
            now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1_000_000
        )
        result = compute(profile_points(self.profiles[self.active_profile]), seconds)

        if self.auto_enabled:
            await self._async_apply(result.brightness)

        return AquariumLightData(
            brightness=result.brightness,
            exact=round(result.exact, 3),
            profile=self.active_profile,
            previous_point=f"{format_time(result.previous[0])} → {result.previous[1]}",
            next_point=f"{format_time(result.next[0])} → {result.next[1]}",
            auto_enabled=self.auto_enabled,
            last_sent=self._last_sent,
        )

    async def _async_apply(self, brightness: int) -> None:
        """Envoie la commande à la lampe, sans la spammer."""
        light = self.light_entity
        state = self.hass.states.get(light)
        if state is None or state.state == STATE_UNAVAILABLE:
            _LOGGER.debug("Lampe %s indisponible, commande reportée", light)
            return

        force = self._force_send or self._last_sent is None
        if brightness > 0:
            # n'envoie que si la valeur a bougé d'au moins 1 point (ou renvoi forcé)
            if not force and abs(brightness - self._last_sent) < 1:
                return
            service = "turn_on"
            data: dict[str, Any] = {ATTR_ENTITY_ID: light, "brightness": brightness}
        else:
            if not force and self._last_sent == 0:
                return
            service = "turn_off"
            data = {ATTR_ENTITY_ID: light}

        try:
            await self.hass.services.async_call("light", service, data, blocking=True)
        except HomeAssistantError as err:
            # _last_sent inchangé : nouvelle tentative au prochain cycle
            _LOGGER.warning("Échec de light.%s sur %s : %s", service, light, err)
            return

        _LOGGER.debug("light.%s envoyé à %s (luminosité %s)", service, light, brightness)
        self._last_sent = brightness
        self._force_send = False
