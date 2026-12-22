"""Formulaires : création d'un aquarium, lampes (sous-entrées) et options."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_PROGRAMS,
    CONF_WATER_TYPE,
    DEFAULT_OPTIONS_BASE,
    DOMAIN,
    SUBENTRY_LAMP,
    WATER_TYPES,
)
from .lamp_flow import LampFlowMixin
from .program import default_programs

WATER_SELECTOR = SelectSelector(
    SelectSelectorConfig(options=list(WATER_TYPES), mode=SelectSelectorMode.LIST, translation_key="water_type")
)


class AquariumConfigFlow(LampFlowMixin, ConfigFlow, domain=DOMAIN):
    """Création d'un aquarium et de sa première lampe."""

    VERSION = 2

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_LAMP: LampSubentryFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get("name", "")).strip()
            if not name:
                errors["base"] = "invalid_name"
            else:
                self._aquarium_name = name
                self._water_type = user_input.get(CONF_WATER_TYPE, "freshwater")
                return await self.async_step_lamp()
        schema = vol.Schema(
            {
                vol.Required("name"): TextSelector(),
                vol.Required(CONF_WATER_TYPE, default="freshwater"): WATER_SELECTOR,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def _async_lamp_done(self, title: str, data: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._aquarium_name,
            data={},
            options={
                CONF_PROGRAMS: default_programs(self._water_type),
                CONF_WATER_TYPE: self._water_type,
                **DEFAULT_OPTIONS_BASE,
            },
            subentries=[{"subentry_type": SUBENTRY_LAMP, "title": title, "data": data, "unique_id": None}],
        )


class LampSubentryFlow(LampFlowMixin, ConfigSubentryFlow):
    """Ajout ou reconfiguration d'une lampe d'un aquarium."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self.async_step_lamp()

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        self._existing = dict(subentry.data)
        self._exclude_lamp_id = subentry.subentry_id
        self._lamp_default_name = subentry.title
        return await self.async_step_lamp()

    async def _async_lamp_done(self, title: str, data: dict[str, Any]) -> SubentryFlowResult:
        if self.source == "reconfigure":
            return self.async_update_and_abort(
                self._get_entry(), self._get_reconfigure_subentry(), title=title, data=data
            )
        return self.async_create_entry(title=title, data=data)
