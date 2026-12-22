"""Config flow et options flow de l'intégration Aquarium Light Controller."""

from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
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
    TextSelectorConfig,
    TimeSelector,
)

from .const import (
    CONF_LIGHT_ENTITY,
    CONF_POINT_BRIGHTNESS,
    CONF_POINT_TIME,
    CONF_PROFILE_NAME,
    CONF_PROFILES,
    CONF_PROFILES_JSON,
    DEFAULT_PROFILES,
    DOMAIN,
)
from .curve import ProfileError, format_time, parse_time, validate_profiles

LIGHT_SELECTOR = EntitySelector(EntitySelectorConfig(domain="light"))


def _light_title(hass, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    name = state.name if state else entity_id
    return f"Aquarium – {name}"


class AquariumLightConfigFlow(ConfigFlow, domain=DOMAIN):
    """Étape initiale : choix de la lampe à piloter."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            light = user_input[CONF_LIGHT_ENTITY]
            await self.async_set_unique_id(light)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=_light_title(self.hass, light),
                data={CONF_LIGHT_ENTITY: light},
                options={CONF_PROFILES: deepcopy(DEFAULT_PROFILES)},
            )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_LIGHT_ENTITY): LIGHT_SELECTOR}),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AquariumLightOptionsFlow()


class AquariumLightOptionsFlow(OptionsFlow):
    """Édition des profils et de la lampe depuis l'interface."""

    @property
    def _profiles(self) -> dict[str, dict[str, int]]:
        return self.config_entry.options.get(CONF_PROFILES) or DEFAULT_PROFILES

    def _save(self, **changes: Any) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=["edit_json", "add_point", "remove_point", "light"],
        )

    # ------------------------------------------------ édition JSON complète
    async def async_step_edit_json(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        detail = ""
        text = json.dumps(self._profiles, indent=2, ensure_ascii=False)

        if user_input is not None:
            text = user_input[CONF_PROFILES_JSON]
            try:
                profiles = validate_profiles(json.loads(text))
            except json.JSONDecodeError as err:
                errors["base"] = "invalid_json"
                detail = f"ligne {err.lineno}, colonne {err.colno}"
            except ProfileError as err:
                errors["base"] = err.code
                detail = err.detail
            else:
                return self._save(**{CONF_PROFILES: profiles})

        schema = vol.Schema(
            {
                vol.Required(CONF_PROFILES_JSON): TextSelector(
                    TextSelectorConfig(multiline=True)
                )
            }
        )
        return self.async_show_form(
            step_id="edit_json",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_PROFILES_JSON: text}
            ),
            errors=errors,
            description_placeholders={"detail": detail},
        )

    # ------------------------------------------- ajout / modification point
    async def async_step_add_point(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        detail = ""

        if user_input is not None:
            name = str(user_input[CONF_PROFILE_NAME]).strip()
            try:
                if not name:
                    raise ProfileError("invalid_name", "")
                time_key = format_time(parse_time(user_input[CONF_POINT_TIME]))
                profiles = deepcopy(self._profiles)
                profiles.setdefault(name, {})[time_key] = int(
                    user_input[CONF_POINT_BRIGHTNESS]
                )
                profiles = validate_profiles(profiles)
            except ProfileError as err:
                errors["base"] = err.code
                detail = err.detail
            else:
                return self._save(**{CONF_PROFILES: profiles})

        schema = vol.Schema(
            {
                vol.Required(CONF_PROFILE_NAME): SelectSelector(
                    SelectSelectorConfig(
                        options=list(self._profiles),
                        custom_value=True,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(CONF_POINT_TIME): TimeSelector(),
                vol.Required(CONF_POINT_BRIGHTNESS, default=128): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=255, step=1, mode=NumberSelectorMode.SLIDER
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="add_point",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
            description_placeholders={"detail": detail},
        )

    # ------------------------------------------------- suppression de point
    async def async_step_remove_point(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        profiles = self._profiles
        choices = [
            f"{name}|{time_key}" for name, points in profiles.items() for time_key in points
        ]

        if user_input is not None:
            new_profiles = deepcopy(profiles)
            for choice in user_input["points"]:
                name, time_key = choice.split("|", 1)
                new_profiles.get(name, {}).pop(time_key, None)
            # un profil vidé de tous ses points est supprimé
            new_profiles = {n: p for n, p in new_profiles.items() if p}
            if not new_profiles:
                errors["base"] = "no_profile"
            else:
                return self._save(**{CONF_PROFILES: new_profiles})

        schema = vol.Schema(
            {
                vol.Required("points", default=[]): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            {
                                "value": c,
                                "label": (
                                    f"{c.split('|')[0]} — {c.split('|')[1]} → "
                                    f"{profiles[c.split('|')[0]][c.split('|')[1]]}"
                                ),
                            }
                            for c in choices
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="remove_point",
            data_schema=schema,
            errors=errors,
            description_placeholders={"detail": ""},
        )

    # ------------------------------------------------------- lampe cible
    async def async_step_light(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = self.config_entry.options.get(
            CONF_LIGHT_ENTITY, self.config_entry.data[CONF_LIGHT_ENTITY]
        )

        if user_input is not None:
            light = user_input[CONF_LIGHT_ENTITY]
            taken = any(
                e.unique_id == light and e.entry_id != self.config_entry.entry_id
                for e in self.hass.config_entries.async_entries(DOMAIN)
            )
            if taken:
                errors["base"] = "already_configured"
            else:
                self.hass.config_entries.async_update_entry(
                    self.config_entry, unique_id=light
                )
                return self._save(**{CONF_LIGHT_ENTITY: light})

        return self.async_show_form(
            step_id="light",
            data_schema=vol.Schema(
                {vol.Required(CONF_LIGHT_ENTITY, default=current): LIGHT_SELECTOR}
            ),
            errors=errors,
            description_placeholders={"detail": ""},
        )
