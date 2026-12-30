"""WebSocket en lecture seule : l'état complet est poussé à chaque changement."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from .const import CONF_THRESHOLD_DAYS, DEFAULT_THRESHOLD_DAYS, DOMAIN, SIGNAL_UPDATED
from .inventory import DEFAULT_DURATIONS, DEFAULT_DURATIONS_FRIDGE, FRIDGE_THRESHOLD_DAYS
from .store import Manager


def _payload(hass: HomeAssistant, manager: Manager) -> dict[str, Any]:
    inv = manager.inventory
    entries = hass.config_entries.async_entries(DOMAIN)
    threshold = entries[0].options.get(CONF_THRESHOLD_DAYS, DEFAULT_THRESHOLD_DAYS) if entries else DEFAULT_THRESHOLD_DAYS
    return {
        **{k: v for k, v in inv.data.items() if k != "history"},  # le journal a sa propre commande
        "durations": {c: inv.duration(c) for c in DEFAULT_DURATIONS},  # durées effectives
        "default_durations": DEFAULT_DURATIONS,
        "durations_fridge": {c: inv.duration(c, "fridge") for c in DEFAULT_DURATIONS},
        "default_durations_fridge": DEFAULT_DURATIONS_FRIDGE,
        "fridge_threshold_days": FRIDGE_THRESHOLD_DAYS,
        "threshold_days": threshold,
        "off": manager.off,
        "today": dt_util.now().date().isoformat(),
    }


def _manager(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> Manager | None:
    manager = hass.data.get(DOMAIN)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Fridge Manager n'est pas chargé")
    return manager


@websocket_api.websocket_command({vol.Required("type"): "fridge_manager/list"})
@callback
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (manager := _manager(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], _payload(hass, manager))


@websocket_api.websocket_command({vol.Required("type"): "fridge_manager/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (manager := _manager(hass, connection, msg)) is None:
        return

    @callback
    def push() -> None:
        if (m := hass.data.get(DOMAIN)) is not None:
            connection.send_message(websocket_api.event_message(msg["id"], _payload(hass, m)))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATED, push)
    connection.send_result(msg["id"])
    push()


@websocket_api.websocket_command({vol.Required("type"): "fridge_manager/search", vol.Required("query"): str, vol.Optional("ciqual_only", default=False): bool})
@websocket_api.async_response
async def ws_search(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (manager := _manager(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], await manager.async_search(msg["query"], msg["ciqual_only"]))


@websocket_api.websocket_command({vol.Required("type"): "fridge_manager/barcode", vol.Required("code"): str})
@websocket_api.async_response
async def ws_barcode(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (manager := _manager(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], {"hit": await manager.async_lookup(msg["code"])})


@websocket_api.websocket_command({vol.Required("type"): "fridge_manager/history", vol.Optional("limit", default=200): vol.All(int, vol.Range(min=1, max=2000))})
@callback
def ws_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (manager := _manager(hass, connection, msg)) is not None:
        connection.send_result(msg["id"], manager.inventory.history(msg["limit"]))


def async_register_websocket(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_list)
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_search)
    websocket_api.async_register_command(hass, ws_barcode)
    websocket_api.async_register_command(hass, ws_history)
