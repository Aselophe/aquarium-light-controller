"""Formulaires : création d'un aquarium, lampes (sous-entrées) et options."""

from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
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
    CONF_MAINTENANCE_DURATION,
    CONF_MAINTENANCE_LEVEL,
    CONF_PROGRAMS,
    CONF_UPDATE_INTERVAL,
    CONF_WATER_TYPE,
    DEFAULT_OPTIONS_BASE,
    DOMAIN,
    SUBENTRY_LAMP,
    WATER_TYPES,
)
from .curve import ProfileError, to_points, validate_curve
from .lamp_flow import NONE_ROLE, ROLE_SELECTOR, LampFlowMixin
from .program import default_programs, validate_programs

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

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AquariumOptionsFlow()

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


# ---------------------------------------------------------------- options
def _program_selector(programs: dict) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(options=list(programs), mode=SelectSelectorMode.DROPDOWN))


def _hms(value: str) -> str:
    return f"{value}:00" if value and value.count(":") == 1 else value


CURVE_MODES = ("simple", "points", "night", "delete")
_DEFAULT_SIMPLE = {"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80.0, "siesta": None}
_DEFAULT_NIGHT = {"mode": "night", "level": 3.0, "min_level": 0.0, "follow_phase": True, "ramp_min": 30}


def _percent(min_value: float = 0) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=min_value, max=100, step=0.1, unit_of_measurement="%", mode=NumberSelectorMode.BOX)
    )


def _minutes(min_value: int, max_value: int) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=min_value, max=max_value, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX)
    )


class AquariumOptionsFlow(OptionsFlow):
    """Programmes, courbes, maintenance et réglages d'un aquarium."""

    def __init__(self) -> None:
        self._program: str = ""
        self._role: str = ""

    @property
    def _programs(self) -> dict[str, dict[str, dict]]:
        return deepcopy(dict(self.config_entry.options[CONF_PROGRAMS]))

    def _save(self, **changes: Any) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    def _save_programs(self, programs: dict) -> tuple[ConfigFlowResult | None, dict[str, str]]:
        """Valide puis enregistre ; en cas d'erreur, renvoie le code à afficher."""
        try:
            validated = validate_programs(programs)
        except ProfileError as err:
            return None, {"base": err.code}
        return self._save(**{CONF_PROGRAMS: validated}), {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "edit_curve",
                "add_program",
                "rename_program",
                "delete_program",
                "maintenance",
                "settings",
                "edit_json",
            ],
        )

    # ------------------------------------------------------------ programmes
    async def async_step_add_program(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        programs = self._programs
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get("name", "")).strip()
            source = user_input.get("copy_from")
            if not name or name in programs:
                errors["base"] = "invalid_name"
            else:
                programs[name] = deepcopy(programs[source]) if source in programs else {"white": dict(_DEFAULT_SIMPLE)}
                result, errors = self._save_programs(programs)
                if result:
                    return result
        schema = vol.Schema(
            {
                vol.Required("name"): TextSelector(),
                vol.Optional("copy_from"): _program_selector(programs),
            }
        )
        return self.async_show_form(step_id="add_program", data_schema=schema, errors=errors)

    async def async_step_rename_program(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        programs = self._programs
        errors: dict[str, str] = {}
        if user_input is not None:
            old = user_input["program"]
            new = str(user_input.get("new_name", "")).strip()
            if old not in programs or not new or (new in programs and new != old):
                errors["base"] = "invalid_name"
            else:
                renamed = {(new if name == old else name): program for name, program in programs.items()}
                try:
                    validated = validate_programs(renamed)
                except ProfileError as err:
                    errors["base"] = err.code
                else:
                    await self.config_entry.runtime_data.async_rename_program(old, new)
                    return self._save(**{CONF_PROGRAMS: validated})
        schema = vol.Schema(
            {
                vol.Required("program"): _program_selector(programs),
                vol.Required("new_name"): TextSelector(),
            }
        )
        return self.async_show_form(step_id="rename_program", data_schema=schema, errors=errors)

    async def async_step_delete_program(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        programs = self._programs
        errors: dict[str, str] = {}
        if user_input is not None:
            if len(programs) <= 1:
                errors["base"] = "last_program"
            else:
                programs.pop(user_input["program"], None)
                result, errors = self._save_programs(programs)
                if result:
                    return result
        schema = vol.Schema({vol.Required("program"): _program_selector(programs)})
        return self.async_show_form(step_id="delete_program", data_schema=schema, errors=errors)

    # --------------------------------------------------------------- courbes
    async def async_step_edit_curve(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        programs = self._programs
        errors: dict[str, str] = {}
        if user_input is not None:
            self._program = user_input["program"]
            self._role = str(user_input.get("role", "")).strip()
            mode = user_input["mode"]
            if self._program not in programs or not self._role or self._role == NONE_ROLE:
                errors["base"] = "invalid_name"
            elif mode == "delete":
                programs[self._program].pop(self._role, None)
                result, errors = self._save_programs(programs)
                if result:
                    return result
            else:
                return await getattr(self, f"async_step_curve_{mode}")()
        schema = vol.Schema(
            {
                vol.Required("program"): _program_selector(programs),
                vol.Required("role", default="white"): ROLE_SELECTOR,
                vol.Required("mode", default="simple"): SelectSelector(
                    SelectSelectorConfig(options=list(CURVE_MODES), mode=SelectSelectorMode.LIST, translation_key="curve_mode")
                ),
            }
        )
        return self.async_show_form(step_id="edit_curve", data_schema=schema, errors=errors)

    def _current(self, mode: str, default: dict) -> dict:
        curve = self._programs.get(self._program, {}).get(self._role)
        if curve and mode == "points" and curve.get("mode") == "simple":
            return to_points(curve)  # même lumière, en moments de la journée
        return curve if curve and curve.get("mode") == mode else default

    def _save_curve(self, curve: dict) -> tuple[ConfigFlowResult | None, dict[str, str]]:
        programs = self._programs
        try:
            programs[self._program][self._role] = validate_curve(curve, f"{self._program} / {self._role}")
        except ProfileError as err:
            return None, {"base": err.code}
        return self._save_programs(programs)

    async def async_step_curve_simple(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            curve: dict[str, Any] = {
                "mode": "simple",
                "sunrise": user_input["sunrise"],
                "sunset": user_input["sunset"],
                "ramp_min": user_input["ramp_min"],
                "peak": user_input["peak"],
                "siesta": None,
            }
            if user_input.get("siesta"):
                curve["siesta"] = {
                    "start": user_input.get("siesta_start", ""),
                    "end": user_input.get("siesta_end", ""),
                    "level": user_input.get("siesta_level"),
                }
            result, errors = self._save_curve(curve)
            if result:
                return result
        current = self._current("simple", _DEFAULT_SIMPLE)
        siesta = current.get("siesta") or {}
        suggested = user_input or {
            "sunrise": _hms(current["sunrise"]),
            "sunset": _hms(current["sunset"]),
            "ramp_min": current["ramp_min"],
            "peak": current["peak"],
            "siesta": bool(siesta),
            "siesta_start": _hms(siesta.get("start", "13:00")),
            "siesta_end": _hms(siesta.get("end", "15:00")),
            "siesta_level": siesta.get("level", 20),
        }
        schema = vol.Schema(
            {
                vol.Required("sunrise"): TimeSelector(),
                vol.Required("sunset"): TimeSelector(),
                vol.Required("ramp_min"): _minutes(1, 720),
                vol.Required("peak"): _percent(0.1),
                vol.Required("siesta"): BooleanSelector(),
                vol.Optional("siesta_start"): TimeSelector(),
                vol.Optional("siesta_end"): TimeSelector(),
                vol.Optional("siesta_level"): _percent(),
            }
        )
        return self.async_show_form(
            step_id="curve_simple",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders={"program": self._program, "role": self._role},
        )

    async def async_step_curve_points(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                points = json.loads(user_input["points_json"])
            except ValueError:
                errors["base"] = "invalid_json"
            else:
                wrap = self._current("points", {}).get("wrap", "hold")
                result, errors = self._save_curve(
                    {"mode": "points", "points": points, "interpolation": user_input.get("interpolation", "linear"), "wrap": wrap}
                )
                if result:
                    return result
        current = self._current("points", {"points": {"10:00": 0, "12:00": 80, "18:00": 80, "20:00": 0}, "interpolation": "linear"})
        suggested = user_input or {
            "points_json": json.dumps(current["points"], ensure_ascii=False),
            "interpolation": current["interpolation"],
        }
        schema = vol.Schema(
            {
                vol.Required("points_json"): TextSelector(TextSelectorConfig(multiline=True)),
                vol.Required("interpolation"): SelectSelector(
                    SelectSelectorConfig(options=["linear", "smooth"], mode=SelectSelectorMode.LIST, translation_key="interpolation")
                ),
            }
        )
        return self.async_show_form(
            step_id="curve_points",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders={"program": self._program, "role": self._role},
        )

    async def async_step_curve_night(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            result, errors = self._save_curve({"mode": "night", **user_input})
            if result:
                return result
        current = self._current("night", _DEFAULT_NIGHT)
        suggested = user_input or {k: current[k] for k in ("level", "min_level", "follow_phase", "ramp_min")}
        schema = vol.Schema(
            {
                vol.Required("level"): _percent(),
                vol.Required("min_level"): _percent(),
                vol.Required("follow_phase"): BooleanSelector(),
                vol.Required("ramp_min"): _minutes(0, 240),
            }
        )
        return self.async_show_form(
            step_id="curve_night",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
            description_placeholders={"program": self._program, "role": self._role},
        )

    async def async_step_edit_json(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                programs = json.loads(user_input["programs_json"])
            except ValueError:
                errors["base"] = "invalid_json"
            else:
                result, errors = self._save_programs(programs)
                if result:
                    return result
        suggested = user_input or {"programs_json": json.dumps(self._programs, ensure_ascii=False, indent=2)}
        schema = vol.Schema({vol.Required("programs_json"): TextSelector(TextSelectorConfig(multiline=True))})
        return self.async_show_form(
            step_id="edit_json",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    # -------------------------------------------------------- maintenance
    async def async_step_maintenance(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(
                **{
                    CONF_MAINTENANCE_LEVEL: float(user_input[CONF_MAINTENANCE_LEVEL]),
                    CONF_MAINTENANCE_DURATION: int(user_input[CONF_MAINTENANCE_DURATION]),
                }
            )
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_MAINTENANCE_LEVEL): _percent(1),
                vol.Required(CONF_MAINTENANCE_DURATION): _minutes(0, 1440),
            }
        )
        suggested = {
            CONF_MAINTENANCE_LEVEL: options.get(CONF_MAINTENANCE_LEVEL, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_LEVEL]),
            CONF_MAINTENANCE_DURATION: options.get(CONF_MAINTENANCE_DURATION, DEFAULT_OPTIONS_BASE[CONF_MAINTENANCE_DURATION]),
        }
        return self.async_show_form(step_id="maintenance", data_schema=self.add_suggested_values_to_schema(schema, suggested))

    # ------------------------------------------------------------- réglages
    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            water_type = user_input[CONF_WATER_TYPE]
            changes: dict[str, Any] = {
                CONF_WATER_TYPE: water_type,
                CONF_UPDATE_INTERVAL: int(user_input[CONF_UPDATE_INTERVAL]),
            }
            if user_input.get("reset_programs"):
                changes[CONF_PROGRAMS] = default_programs(water_type)
            return self._save(**changes)
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_WATER_TYPE): WATER_SELECTOR,
                vol.Required(CONF_UPDATE_INTERVAL): NumberSelector(
                    NumberSelectorConfig(min=5, max=60, step=1, unit_of_measurement="s", mode=NumberSelectorMode.BOX)
                ),
                vol.Required("reset_programs", default=False): BooleanSelector(),
            }
        )
        suggested = {
            CONF_WATER_TYPE: options.get(CONF_WATER_TYPE, "freshwater"),
            CONF_UPDATE_INTERVAL: options.get(CONF_UPDATE_INTERVAL, DEFAULT_OPTIONS_BASE[CONF_UPDATE_INTERVAL]),
        }
        return self.async_show_form(step_id="settings", data_schema=self.add_suggested_values_to_schema(schema, suggested))
