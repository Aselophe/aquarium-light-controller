"""Moteur d'éclairage : lampes, canaux, intensités et commandes à envoyer.

Python pur, sans dépendance à Home Assistant.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any, Literal

from .curve import CompiledCurve, CurveValue, evaluate, parse_time
from .program import MOON_ROLE, compile_program, main_role

COMPONENTS: dict[str, tuple[str, ...]] = {
    "brightness": ("brightness",),
    "rgb": ("r", "g", "b"),
    "rgbw": ("r", "g", "b", "w"),
    "rgbww": ("r", "g", "b", "cw", "ww"),
}

PHASES: tuple[str, ...] = ("night", "sunrise", "day", "siesta", "sunset", "maintenance", "off")


@dataclass(frozen=True)
class Channel:
    """Un canal : une composante d'une entité `light`, qui suit la courbe d'un rôle."""

    entity_id: str
    component: str
    role: str
    scale: float
    offset_min: int


@dataclass(frozen=True)
class Lamp:
    """Une lampe (sous-entrée) : ses entités et leur mode, et ses canaux."""

    lamp_id: str
    name: str
    modes: Mapping[str, str]
    channels: tuple[Channel, ...]


@dataclass(frozen=True)
class AquariumState:
    """État courant d'un aquarium utile au calcul."""

    active_program: str
    lamp_programs: Mapping[str, str | None]
    max_intensity: float
    maintenance_level: float | None  # None hors maintenance
    illumination: float  # éclairement de la lune, 0 à 1


@dataclass(frozen=True)
class LightCommand:
    """Appel de service `light.<service>` à envoyer."""

    entity_id: str
    service: Literal["turn_on", "turn_off"]
    data: Mapping[str, Any]


@dataclass(frozen=True)
class ChannelValue:
    """Intensité calculée d'un canal."""

    lamp_id: str
    index: int
    channel: Channel
    program: str
    value: float
    curve: CurveValue | None


@dataclass(frozen=True)
class EngineResult:
    """Résultat d'un calcul : valeurs par canal, commandes par entité, phase de l'aquarium."""

    channels: tuple[ChannelValue, ...]
    commands: dict[str, LightCommand]
    phase: str


def lamp_from_subentry(subentry_id: str, title: str, data: Mapping) -> Lamp:
    """Construit une Lampe à partir des données d'une sous-entrée `lamp`."""
    return Lamp(
        lamp_id=subentry_id,
        name=title,
        modes=dict(data["modes"]),
        channels=tuple(
            Channel(
                entity_id=c["entity_id"],
                component=c["component"],
                role=c["role"],
                scale=float(c.get("scale", 100)),
                offset_min=int(c.get("offset_min", 0)),
            )
            for c in data["channels"]
        ),
    )


def to_255(percent: float) -> int:
    """% → 0-255, arrondi au plus proche."""
    return max(0, min(255, math.floor(percent * 255 / 100 + 0.5)))


def build_command(entity_id: str, mode: str, values: Mapping[str, float]) -> LightCommand:
    """Commande pour une entité à partir des % de ses composantes."""
    if mode == "brightness":
        brightness = to_255(values.get("brightness", 0))
        if brightness == 0:
            return LightCommand(entity_id, "turn_off", {"entity_id": entity_id})
        return LightCommand(entity_id, "turn_on", {"entity_id": entity_id, "brightness": brightness})

    comps = [to_255(values.get(c, 0)) for c in COMPONENTS[mode]]
    peak = max(comps)
    if peak == 0:
        return LightCommand(entity_id, "turn_off", {"entity_id": entity_id})
    # couleur normalisée à 255 et intensité via brightness : beaucoup
    # d'intégrations normalisent la couleur et ignoreraient un RGB faible
    color = tuple(math.floor(c * 255 / peak + 0.5) for c in comps)
    return LightCommand(
        entity_id,
        "turn_on",
        {"entity_id": entity_id, f"{mode}_color": color, "brightness": peak},
    )


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


class Engine:
    """Calcule les intensités et les commandes d'un aquarium pour un ensemble de programmes."""

    def __init__(self, programs: dict[str, dict[str, dict]]) -> None:
        self._programs = programs
        self._compiled: dict[str, dict[str, CompiledCurve]] = {
            name: compile_program(program) for name, program in programs.items()
        }

    # ------------------------------------------------------------ programmes
    def _aquarium_program(self, state: AquariumState) -> str:
        if state.active_program in self._programs:
            return state.active_program
        return next(iter(self._programs))

    def _lamp_program(self, lamp: Lamp, state: AquariumState) -> str:
        override = state.lamp_programs.get(lamp.lamp_id)
        if override in self._programs:
            return override
        return self._aquarium_program(state)

    # --------------------------------------------------------------- canaux
    def _channel_value(
        self, program: str, channel: Channel, state: AquariumState, seconds: float
    ) -> tuple[float, CurveValue | None]:
        curve = self._compiled[program].get(channel.role)
        cv = evaluate(curve, seconds - channel.offset_min * 60) if curve else None
        if state.maintenance_level is not None:
            # maintenance : lumière fixe sur tous les canaux sauf la lune
            return (0.0 if channel.role == MOON_ROLE else _clamp(state.maintenance_level)), cv
        if cv is None:
            return 0.0, None

        factor = channel.scale / 100 * state.max_intensity / 100
        raw = self._programs[program][channel.role]
        if raw["mode"] == "night":
            if raw.get("follow_phase", True):
                base = raw["min_level"] + (raw["level"] - raw["min_level"]) * state.illumination
            else:
                base = raw["level"]
            return _clamp(cv.value / 100 * base * factor), cv
        return _clamp(cv.value * factor), cv

    def compute(
        self, lamps: Sequence[Lamp], state: AquariumState, seconds: float, auto_enabled: bool
    ) -> EngineResult:
        """Calcule toutes les valeurs de canaux et une commande par entité."""
        channels: list[ChannelValue] = []
        targets: dict[str, dict[str, float]] = {}
        modes: dict[str, str] = {}
        for lamp in lamps:
            program = self._lamp_program(lamp, state)
            for index, channel in enumerate(lamp.channels):
                value, cv = self._channel_value(program, channel, state, seconds)
                channels.append(ChannelValue(lamp.lamp_id, index, channel, program, value, cv))
                comps = targets.setdefault(channel.entity_id, {})
                comps[channel.component] = max(comps.get(channel.component, 0.0), value)
                modes[channel.entity_id] = lamp.modes.get(channel.entity_id, "brightness")

        commands = {
            entity_id: build_command(entity_id, modes[entity_id], comps)
            for entity_id, comps in targets.items()
        }
        return EngineResult(tuple(channels), commands, self._phase(state, seconds, auto_enabled))

    # ---------------------------------------------------------------- phase
    def _phase(self, state: AquariumState, seconds: float, auto_enabled: bool) -> str:
        if state.maintenance_level is not None:
            return "maintenance"
        if not auto_enabled:
            return "off"
        program = self._aquarium_program(state)
        role = main_role(self._programs[program])
        cv = evaluate(self._compiled[program][role], seconds)
        if cv.value == 0:
            return "night"
        raw = self._programs[program][role]
        if raw["mode"] == "simple":
            return _simple_phase(raw, seconds)
        if cv.next[1] > cv.previous[1]:
            return "sunrise"
        if cv.next[1] < cv.previous[1]:
            return "sunset"
        return "day"


def _simple_phase(raw: dict, seconds: float) -> str:
    day_seconds = 86400
    sunrise = parse_time(raw["sunrise"])
    pos = (seconds - sunrise) % day_seconds
    length = (parse_time(raw["sunset"]) - sunrise) % day_seconds
    ramp = raw["ramp_min"] * 60
    if pos < ramp:
        return "sunrise"
    if pos >= length - ramp:
        return "sunset"
    siesta = raw.get("siesta")
    if siesta:
        start = (parse_time(siesta["start"]) - sunrise) % day_seconds
        end = (parse_time(siesta["end"]) - sunrise) % day_seconds
        if start <= pos < end:
            return "siesta"
    return "day"
