"""Coordinateur d'un aquarium : calcule les intensités et pilote ses lampes."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.light import LightEntityFeature
from homeassistant.const import ATTR_SUPPORTED_FEATURES, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MAINTENANCE_DURATION,
    CONF_MAINTENANCE_LEVEL,
    CONF_PROGRAMS,
    CONF_UPDATE_INTERVAL,
    DEFAULT_AUTO_ENABLED,
    DEFAULT_MAX_INTENSITY,
    DEFAULT_OPTIONS_BASE,
    DOMAIN,
    STORAGE_VERSION,
    SUBENTRY_LAMP,
)
from .engine import AquariumState, Engine, EngineResult, Lamp, LightCommand, lamp_from_subentry
from .moon import illumination, phase_key

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)

SEND_TIMEOUT = 10  # secondes par commande envoyée à une lampe


def subentry_snapshot(entry: ConfigEntry) -> dict[str, tuple[str, str, dict]]:
    """Lampes d'une entrée (type, titre, données) pour détecter un changement."""
    return {
        subentry_id: (sub.subentry_type, sub.title, dict(sub.data))
        for subentry_id, sub in entry.subentries.items()
    }


class AquariumCoordinator(DataUpdateCoordinator[EngineResult]):
    """Un coordinateur par aquarium (entrée de configuration)."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        options = entry.options
        self.update_seconds: int = int(
            options.get(CONF_UPDATE_INTERVAL, DEFAULT_OPTIONS_BASE[CONF_UPDATE_INTERVAL])
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=self.update_seconds),
        )
        self.programs: dict[str, dict[str, dict]] = dict(options[CONF_PROGRAMS])
        # ce qui a servi au chargement : l'écouteur de mises à jour décide s'il faut recharger
        self.loaded_options: dict[str, Any] = dict(options)
        self.loaded_subentries = subentry_snapshot(entry)
        self.loaded_title: str = entry.title
        self.engine = Engine(self.programs)
        self.lamps: list[Lamp] = [
            lamp_from_subentry(subentry_id, sub.title, sub.data)
            for subentry_id, sub in entry.subentries.items()
            if sub.subentry_type == SUBENTRY_LAMP
        ]
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )

        self.active_program: str = next(iter(self.programs))
        self.auto_enabled: bool = DEFAULT_AUTO_ENABLED
        self.max_intensity: float = DEFAULT_MAX_INTENSITY
        self.lamp_programs: dict[str, str | None] = {}
        self.maintenance_active = False
        self.maintenance_until: datetime | None = None
        self.maintenance_level: float = float(
            options.get(CONF_MAINTENANCE_LEVEL, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_LEVEL])
        )
        self.moon_phase: str = "new_moon"
        self.moon_illumination: float = 0.0

        self._last_sent: dict[str, LightCommand] = {}
        self._force = True
        self._unsub_maintenance: Callable[[], None] | None = None

    # ---------------------------------------------------------- persistance
    async def async_load(self) -> None:
        """Restaure l'état et l'adapte aux programmes et lampes actuels."""
        stored = await self._store.async_load() or {}
        active = stored.get("active_program", stored.get("active_profile"))
        self.active_program = active if active in self.programs else next(iter(self.programs))
        self.auto_enabled = bool(stored.get("auto_enabled", DEFAULT_AUTO_ENABLED))
        self.max_intensity = float(stored.get("max_intensity", DEFAULT_MAX_INTENSITY))
        lamp_ids = {lamp.lamp_id for lamp in self.lamps}
        self.lamp_programs = {
            lamp_id: program
            for lamp_id, program in (stored.get("lamp_programs") or {}).items()
            if lamp_id in lamp_ids and program in self.programs
        }
        self.maintenance_active = bool(stored.get("maintenance_active", False))
        until = stored.get("maintenance_until")
        self.maintenance_until = dt_util.parse_datetime(until) if until else None
        if "maintenance_level" in stored:
            self.maintenance_level = float(stored["maintenance_level"])
        if self.maintenance_active and self.maintenance_until is not None:
            if self.maintenance_until <= dt_util.utcnow():
                self._clear_maintenance()
            else:
                self._schedule_maintenance_end()
        await self._async_save()

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "active_program": self.active_program,
                "auto_enabled": self.auto_enabled,
                "max_intensity": self.max_intensity,
                "lamp_programs": self.lamp_programs,
                "maintenance_active": self.maintenance_active,
                "maintenance_until": self.maintenance_until.isoformat()
                if self.maintenance_until
                else None,
                "maintenance_level": self.maintenance_level,
            }
        )

    async def _async_changed(self) -> None:
        self._force = True
        await self._async_save()
        await self.async_refresh()

    # -------------------------------------------------------------- actions
    async def async_set_program(self, name: str) -> None:
        """Change le programme actif de l'aquarium."""
        if name not in self.programs:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_program",
                translation_placeholders={"program": name},
            )
        self.active_program = name
        await self._async_changed()

    async def async_set_lamp_program(self, lamp_id: str, name: str | None) -> None:
        """Programme propre à une lampe, ou None pour suivre l'aquarium."""
        if name is not None and name not in self.programs:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_program",
                translation_placeholders={"program": name},
            )
        if name is None:
            self.lamp_programs.pop(lamp_id, None)
        else:
            self.lamp_programs[lamp_id] = name
        await self._async_changed()

    async def async_set_auto(self, enabled: bool) -> None:
        """Active ou désactive le cycle automatique."""
        self.auto_enabled = enabled
        await self._async_changed()

    async def async_set_max_intensity(self, value: float) -> None:
        """Coefficient global de l'aquarium, de 0 à 100 %."""
        self.max_intensity = max(0.0, min(100.0, float(value)))
        await self._async_changed()

    async def async_rename_program(self, old: str, new: str) -> None:
        """Reporte un renommage de programme sur l'état stocké (avant rechargement)."""
        if self.active_program == old:
            self.active_program = new
        self.lamp_programs = {
            lamp_id: (new if program == old else program)
            for lamp_id, program in self.lamp_programs.items()
        }
        await self._async_save()

    # ---------------------------------------------------------- maintenance
    async def async_start_maintenance(
        self, duration_min: int | None = None, level: float | None = None
    ) -> None:
        """Lumière fixe pour l'entretien, avec retour automatique après `duration_min`."""
        options = self.config_entry.options
        if duration_min is None:
            duration_min = int(
                options.get(CONF_MAINTENANCE_DURATION, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_DURATION])
            )
        if level is None:
            level = float(
                options.get(CONF_MAINTENANCE_LEVEL, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_LEVEL])
            )
        self._cancel_maintenance_timer()
        self.maintenance_active = True
        self.maintenance_level = max(0.0, min(100.0, float(level)))
        self.maintenance_until = (
            dt_util.utcnow() + timedelta(minutes=duration_min) if duration_min > 0 else None
        )
        if self.maintenance_until is not None:
            self._schedule_maintenance_end()
        await self._async_changed()

    async def async_stop_maintenance(self) -> None:
        """Fin de la maintenance : retour à la courbe si le cycle est actif."""
        self._clear_maintenance()
        await self._async_changed()

    def _clear_maintenance(self) -> None:
        self._cancel_maintenance_timer()
        self.maintenance_active = False
        self.maintenance_until = None

    def _schedule_maintenance_end(self) -> None:
        self._cancel_maintenance_timer()
        self._unsub_maintenance = async_track_point_in_utc_time(
            self.hass, self._async_maintenance_timeout, self.maintenance_until
        )

    async def _async_maintenance_timeout(self, _now: datetime) -> None:
        self._unsub_maintenance = None
        await self.async_stop_maintenance()

    def _cancel_maintenance_timer(self) -> None:
        if self._unsub_maintenance is not None:
            self._unsub_maintenance()
            self._unsub_maintenance = None

    async def async_shutdown(self) -> None:
        """Annule le minuteur de maintenance."""
        self._cancel_maintenance_timer()
        await super().async_shutdown()

    # --------------------------------------------------------------- calcul
    async def _async_update_data(self) -> EngineResult:
        utc_now = dt_util.utcnow()
        if (
            self.maintenance_active
            and self.maintenance_until is not None
            and self.maintenance_until <= utc_now
        ):
            self._clear_maintenance()
            self._force = True
            await self._async_save()

        now = dt_util.as_local(utc_now)
        seconds = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1_000_000
        self.moon_illumination = illumination(utc_now)
        self.moon_phase = phase_key(utc_now)
        state = AquariumState(
            active_program=self.active_program,
            lamp_programs=self.lamp_programs,
            max_intensity=self.max_intensity,
            maintenance_level=self.maintenance_level if self.maintenance_active else None,
            illumination=self.moon_illumination,
        )
        result = self.engine.compute(self.lamps, state, seconds, self.auto_enabled)
        if self.auto_enabled or self.maintenance_active:
            await self._async_send(result)
        return result

    async def _async_send(self, result: EngineResult) -> None:
        """Envoie les commandes qui ont changé, sans spammer les lampes."""
        force = self._force
        for entity_id, command in result.commands.items():
            state = self.hass.states.get(entity_id)
            if state is None or state.state == STATE_UNAVAILABLE:
                self._last_sent.pop(entity_id, None)
                continue
            if not force and self._last_sent.get(entity_id) == command:
                continue
            data = dict(command.data)
            features = state.attributes.get(ATTR_SUPPORTED_FEATURES, 0) or 0
            if (
                command.service == "turn_on"
                and not self.maintenance_active
                and features & LightEntityFeature.TRANSITION
            ):
                data["transition"] = self.update_seconds
            try:
                async with asyncio.timeout(SEND_TIMEOUT):
                    await self.hass.services.async_call("light", command.service, data, blocking=True)
            except (HomeAssistantError, TimeoutError) as err:
                _LOGGER.warning("Échec de light.%s sur %s : %s", command.service, entity_id, err)
                continue
            except Exception:  # noqa: BLE001 - une intégration tierce ne doit pas bloquer les autres lampes
                _LOGGER.exception("Erreur inattendue de light.%s sur %s", command.service, entity_id)
                continue
            self._last_sent[entity_id] = command
        self._force = False
