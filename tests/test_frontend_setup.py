from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.aquarium_light.frontend_setup import CARD_URL, async_register_frontend


async def test_frontend_not_loaded_is_noop(hass):
    assert await async_register_frontend(hass) is False


async def test_frontend_registers_static_and_module(hass):
    hass.config.components.add("frontend")
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    with patch("homeassistant.components.frontend.add_extra_js_url") as add:
        assert await async_register_frontend(hass) is True
        assert await async_register_frontend(hass) is False
    ((cfg,),) = hass.http.async_register_static_paths.call_args.args
    assert cfg.url_path == "/aquarium_light/frontend" and cfg.path.endswith("aquarium_light/frontend")
    assert cfg.cache_headers is False
    add.assert_called_once_with(hass, "/aquarium_light/frontend/aquarium-light-card.js?v=2.2.0")
    assert CARD_URL == "/aquarium_light/frontend/aquarium-light-card.js?v=2.2.0"
