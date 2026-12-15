"""Enregistrement du panneau (sidebar)."""
from __future__ import annotations

import os
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, PANEL_URL_PATH, STATIC_URL, VERSION


async def async_register_panel(hass: HomeAssistant) -> None:
    panel_dir = Path(__file__).parent / "panel"
    mtime = int(await hass.async_add_executor_job(os.path.getmtime, panel_dir / "panel.js"))  # cache-busting à chaque changement du JS
    flag = f"{DOMAIN}_static"
    if not hass.data.get(flag):  # un chemin statique ne peut être enregistré qu'une fois
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(panel_dir), False)])
        hass.data[flag] = True
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="fridge-manager-panel",
        frontend_url_path=PANEL_URL_PATH,
        module_url=f"{STATIC_URL}/panel.js?v={VERSION}-{mtime}",
        sidebar_title="Congélateurs",
        sidebar_icon="mdi:fridge",
        require_admin=False,
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
