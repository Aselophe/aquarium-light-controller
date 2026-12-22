"""Formulaires de lampe partagés par la création d'aquarium et les sous-entrées « lampe »."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import DOMAIN, ROLES, SUBENTRY_LAMP
from .engine import COMPONENTS
from .labels import label

NONE_ROLE = "none"

_DEFAULT_ROLES = {"brightness": "white", "r": "red", "g": "green", "b": "blue", "w": "white", "cw": "white", "ww": "white"}

ROLE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[*ROLES, NONE_ROLE],
        custom_value=True,
        mode=SelectSelectorMode.DROPDOWN,
        translation_key="role",
    )
)
SCALE_SELECTOR = NumberSelector(
    NumberSelectorConfig(min=1, max=100, step=1, unit_of_measurement="%", mode=NumberSelectorMode.BOX)
)
OFFSET_SELECTOR = NumberSelector(
    NumberSelectorConfig(min=-240, max=240, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX)
)


def detect_mode(state: State) -> str:
    """Mode de pilotage d'une entité `light` d'après ses modes couleur."""
    modes = set(state.attributes.get("supported_color_modes") or [])
    if "rgbww" in modes:
        return "rgbww"
    if "rgbw" in modes:
        return "rgbw"
    if modes & {"rgb", "hs", "xy"}:
        return "rgb"
    return "brightness"


def channel_slots(modes: dict[str, str]) -> list[tuple[str, str]]:
    """(entité, composante) dans l'ordre des entités puis des composantes."""
    return [(entity_id, comp) for entity_id, mode in modes.items() for comp in COMPONENTS[mode]]


def default_role(component: str) -> str:
    """Rôle proposé par défaut pour une composante."""
    return _DEFAULT_ROLES.get(component, "white")


def validate_lamp_entities(
    hass: HomeAssistant, entity_ids: list[str], exclude_lamp_id: str | None
) -> str | None:
    """Code d'erreur, ou None si les entités peuvent former une lampe."""
    if not entity_ids:
        return "no_light"
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            return "light_unavailable"
    wanted = set(entity_ids)
    for entry in hass.config_entries.async_entries(DOMAIN):
        for subentry_id, sub in entry.subentries.items():
            if sub.subentry_type != SUBENTRY_LAMP or subentry_id == exclude_lamp_id:
                continue
            if wanted & set(sub.data.get("modes", {})):
                return "light_in_use"
    return None


class LampFlowMixin:
    """Étapes `lamp` (nom, entités) puis `channel` (une par composante)."""

    hass: HomeAssistant
    _existing: dict[str, Any] | None = None
    _exclude_lamp_id: str | None = None
    _lamp_default_name: str = ""

    async def _async_lamp_done(self, title: str, data: dict[str, Any]) -> Any:
        raise NotImplementedError

    async def async_step_lamp(self, user_input: dict[str, Any] | None = None) -> Any:
        """Nom de la lampe et entités `light` qui la composent."""
        errors: dict[str, str] = {}
        if user_input is not None:
            lights = list(user_input.get("lights") or [])
            error = validate_lamp_entities(self.hass, lights, self._exclude_lamp_id)
            if error:
                errors["base"] = error
            else:
                self._lamp_title = str(user_input.get("lamp_name", "")).strip() or label(self.hass, "lamp")
                self._lamp_modes = {e: detect_mode(self.hass.states.get(e)) for e in lights}
                self._slots = channel_slots(self._lamp_modes)
                self._slot_index = 0
                self._channels: list[dict[str, Any]] = []
                return await self.async_step_channel()

        suggested = user_input or {
            "lamp_name": self._lamp_default_name or label(self.hass, "lamp"),
            "lights": list((self._existing or {}).get("modes", {})),
        }
        schema = vol.Schema(
            {
                vol.Required("lamp_name", default=suggested.get("lamp_name", "")): TextSelector(),
                vol.Required("lights", default=suggested.get("lights", [])): EntitySelector(
                    EntitySelectorConfig(domain="light", multiple=True)
                ),
            }
        )
        return self.async_show_form(step_id="lamp", data_schema=schema, errors=errors)

    def _channel_defaults(self, entity_id: str, component: str) -> dict[str, Any]:
        existing = self._existing or {}
        for channel in existing.get("channels", []):
            if channel["entity_id"] == entity_id and channel["component"] == component:
                return {"role": channel["role"], "scale": channel["scale"], "offset_min": channel["offset_min"]}
        known = entity_id in existing.get("modes", {}) and existing["modes"][entity_id] == self._lamp_modes[entity_id]
        return {"role": NONE_ROLE if known else default_role(component), "scale": 100, "offset_min": 0}

    async def async_step_channel(self, user_input: dict[str, Any] | None = None) -> Any:
        """Rôle, coefficient et décalage d'une composante."""
        errors: dict[str, str] = {}
        if user_input is not None:
            entity_id, component = self._slots[self._slot_index]
            role = str(user_input.get("role", "")).strip()
            if role and role != NONE_ROLE:
                self._channels.append(
                    {
                        "entity_id": entity_id,
                        "component": component,
                        "role": role,
                        "scale": float(user_input.get("scale", 100)),
                        "offset_min": int(user_input.get("offset_min", 0)),
                    }
                )
            self._slot_index += 1
            if self._slot_index >= len(self._slots):
                if self._channels:
                    return await self._async_lamp_done(
                        self._lamp_title, {"modes": self._lamp_modes, "channels": self._channels}
                    )
                errors["base"] = "no_channel"
                self._slot_index = 0

        entity_id, component = self._slots[self._slot_index]
        defaults = self._channel_defaults(entity_id, component)
        state = self.hass.states.get(entity_id)
        schema = vol.Schema(
            {
                vol.Required("role", default=defaults["role"]): ROLE_SELECTOR,
                vol.Required("scale", default=defaults["scale"]): SCALE_SELECTOR,
                vol.Required("offset_min", default=defaults["offset_min"]): OFFSET_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="channel",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "index": f"{self._slot_index + 1}/{len(self._slots)}",
                "entity": state.name if state else entity_id,
                "component": label(self.hass, component),
            },
        )
