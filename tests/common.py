"""Aides de test : lampes simulées et création d'un aquarium."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.aquarium_light.const import DEFAULT_OPTIONS_BASE, DOMAIN
from custom_components.aquarium_light.program import default_programs

PARIS = ZoneInfo("Europe/Paris")


def white_lamp(entity_id: str = "light.a", title: str = "Lampe") -> dict:
    return {
        "title": title,
        "data": {
            "modes": {entity_id: "brightness"},
            "channels": [
                {"entity_id": entity_id, "component": "brightness", "role": "white", "scale": 100, "offset_min": 0}
            ],
        },
    }


async def set_clock(hass, freezer, when: str) -> None:
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime.fromisoformat(when).replace(tzinfo=PARIS))


async def setup_aquarium(
    hass,
    freezer,
    *,
    when: str = "2026-12-22 15:00:00",
    lights: dict[str, dict] | None = None,
    lamps: list[dict] | None = None,
    options: dict | None = None,
    title: str = "Bac salon",
):
    """Crée un aquarium chargé. Renvoie (entrée, appels turn_on, appels turn_off)."""
    await set_clock(hass, freezer, when)
    for entity_id, attrs in (lights or {"light.a": {"supported_color_modes": ["brightness"]}}).items():
        hass.states.async_set(entity_id, "on", attrs)
    on = async_mock_service(hass, "light", "turn_on")
    off = async_mock_service(hass, "light", "turn_off")
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title=title,
        data={},
        options=options or {"programs": default_programs("freshwater"), "water_type": "freshwater", **DEFAULT_OPTIONS_BASE},
        subentries_data=[
            {"subentry_type": "lamp", "title": lamp["title"], "data": lamp["data"], "unique_id": None}
            for lamp in (lamps if lamps is not None else [white_lamp()])
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, on, off


async def tick(hass, freezer, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
