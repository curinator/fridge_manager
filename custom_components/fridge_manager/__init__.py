"""Fridge Manager : inventaire de congélateurs."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .panel import async_register_panel, async_remove_panel
from .services import async_register_services
from .store import Manager
from .websocket_api import async_register_websocket

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register_services(hass)  # services hors entrée, cf. règle action-setup
    async_register_websocket(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    manager = Manager(hass)
    await manager.async_load()
    hass.data[DOMAIN] = manager
    await async_register_panel(hass)

    @callback
    def _daily_off_check(_now) -> None:
        # Mise à jour automatique seulement si une base existe déjà et date de plus de 7 jours.
        if manager.off_is_stale():
            hass.async_create_background_task(manager.async_refresh_off(), f"{DOMAIN}_refresh_off")

    entry.async_on_unload(async_track_time_change(hass, _daily_off_check, hour=3, minute=30, second=0))
    # Les statuts dépendent de la date : renvoyer l'état (panneau, capteurs) après minuit, heure locale HA.
    entry.async_on_unload(async_track_time_change(hass, lambda _now: manager._notify(), hour=0, minute=0, second=5))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await hass.data[DOMAIN].async_flush()  # sinon l'écriture différée peut être perdue
        hass.data.pop(DOMAIN, None)
        async_remove_panel(hass)
    return ok


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    hass.data[DOMAIN]._notify()  # le seuil est relu à chaque calcul : pas de rechargement
