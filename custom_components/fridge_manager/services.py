"""Services HA : seul chemin d'écriture de l'inventaire."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .inventory import DEFAULT_CATEGORY, DEFAULT_DURATIONS, KINDS, Inventory, InventoryError

_ID = cv.string
_CATEGORY = vol.In(list(DEFAULT_DURATIONS))
_KIND = vol.In(list(KINDS))
_QTY = vol.All(vol.Coerce(int), vol.Range(min=1))

# nom -> (schéma, fonction(inventory, data) -> dict|None ; un dict est renvoyé comme réponse du service)
_Fn = Callable[[Inventory, dict[str, Any]], dict[str, Any] | None]


def _add_item(inv: Inventory, d: dict[str, Any]) -> dict[str, Any]:
    d = dict(d)
    d.setdefault("frozen_on", dt_util.now().date())
    return {"id": inv.add_item(**d)}


def _update_item(inv: Inventory, d: dict[str, Any]) -> None:
    d = dict(d)
    inv.update_item(d.pop("item_id"), **d)


def _consume(inv: Inventory, d: dict[str, Any]) -> dict[str, Any]:
    remaining, event_id = inv.consume_item(d["item_id"], d["amount"])
    return {"remaining": remaining, "event_id": event_id}


def _open_item(inv: Inventory, d: dict[str, Any]) -> dict[str, Any]:
    item_id, event_id = inv.open_item(d["item_id"], d["days"], d["qty"], today=dt_util.now().date())
    return {"id": item_id, "event_id": event_id}


def _move_item(inv: Inventory, d: dict[str, Any]) -> dict[str, Any]:
    # date locale HA, pas celle du serveur ; l'id est celui de la ligne déplacée (nouveau si la ligne a été séparée)
    return {"id": inv.move_item(d["item_id"], d["freezer_id"], d.get("location_id"), today=dt_util.now().date(), qty=d.get("qty"))}


SERVICES: dict[str, tuple[vol.Schema, _Fn]] = {
    "add_item": (
        vol.Schema(
            {
                vol.Required("name"): cv.string,
                vol.Optional("freezer_id"): _ID,
                vol.Optional("location_id"): _ID,
                vol.Optional("category", default=DEFAULT_CATEGORY): _CATEGORY,
                vol.Optional("qty", default=1): _QTY,
                vol.Optional("unit"): cv.string,
                vol.Optional("frozen_on"): cv.date,
                vol.Optional("expires_on"): cv.date,
                vol.Optional("brand"): cv.string,
                vol.Optional("image"): cv.string,
            }
        ),
        _add_item,
    ),
    "update_item": (
        vol.Schema(
            {
                vol.Required("item_id"): _ID,
                vol.Optional("name"): cv.string,
                vol.Optional("location_id"): _ID,
                vol.Optional("category"): _CATEGORY,
                vol.Optional("qty"): _QTY,
                vol.Optional("unit"): cv.string,
                vol.Optional("frozen_on"): cv.date,
                vol.Optional("expires_on"): cv.date,
                vol.Optional("brand"): cv.string,
                vol.Optional("image"): cv.string,
            }
        ),
        _update_item,
    ),
    "consume_item": (
        vol.Schema({vol.Required("item_id"): _ID, vol.Optional("amount", default=1): _QTY}),
        _consume,
    ),
    "open_item": (
        vol.Schema({vol.Required("item_id"): _ID, vol.Required("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)), vol.Optional("qty", default=1): _QTY}),
        _open_item,
    ),
    "undo_open": (vol.Schema({vol.Required("event_id"): _ID}), lambda inv, d: inv.undo_open(d["event_id"])),
    "undo_consume": (vol.Schema({vol.Required("event_id"): _ID}), lambda inv, d: inv.undo_consume(d["event_id"])),
    "remove_item": (vol.Schema({vol.Required("item_id"): _ID}), lambda inv, d: inv.remove_item(d["item_id"])),
    "move_item": (
        vol.Schema({vol.Required("item_id"): _ID, vol.Required("freezer_id"): _ID, vol.Optional("location_id"): _ID, vol.Optional("qty"): _QTY}),
        _move_item,
    ),
    "add_freezer": (
        vol.Schema({vol.Required("name"): cv.string, vol.Optional("kind"): _KIND}),
        lambda inv, d: {"id": inv.add_freezer(**d)},
    ),
    "update_freezer": (
        vol.Schema({vol.Required("freezer_id"): _ID, vol.Optional("name"): cv.string, vol.Optional("kind"): _KIND}),
        lambda inv, d: inv.update_freezer(**d),
    ),
    "remove_freezer": (
        vol.Schema({vol.Required("freezer_id"): _ID, vol.Optional("move_to_freezer_id"): _ID, vol.Optional("move_to_location_id"): _ID}),
        lambda inv, d: inv.remove_freezer(**d, today=dt_util.now().date()),
    ),
    "reorder_freezers": (vol.Schema({vol.Required("ids"): [_ID]}), lambda inv, d: inv.reorder_freezers(d["ids"])),
    "reorder_locations": (
        vol.Schema({vol.Required("freezer_id"): _ID, vol.Required("ids"): [_ID]}),
        lambda inv, d: inv.reorder_locations(d["freezer_id"], d["ids"]),
    ),
    "add_location": (
        vol.Schema({vol.Required("freezer_id"): _ID, vol.Required("name"): cv.string}),
        lambda inv, d: {"id": inv.add_location(d["freezer_id"], d["name"])},
    ),
    "update_location": (
        vol.Schema({vol.Required("location_id"): _ID, vol.Required("name"): cv.string}),
        lambda inv, d: inv.update_location(d["location_id"], d["name"]),
    ),
    "remove_location": (
        vol.Schema({vol.Required("location_id"): _ID, vol.Optional("move_to_freezer_id"): _ID, vol.Optional("move_to_location_id"): _ID}),
        lambda inv, d: inv.remove_location(**d, today=dt_util.now().date()),
    ),
    "set_category_duration": (
        vol.Schema({vol.Required("category"): _CATEGORY, vol.Required("days"): vol.Coerce(int), vol.Optional("kind"): _KIND}),
        lambda inv, d: inv.set_category_duration(**d),
    ),
    "add_favorite": (
        vol.Schema(
            {
                vol.Required("name"): cv.string,
                vol.Optional("category", default=DEFAULT_CATEGORY): _CATEGORY,
                vol.Optional("brand"): cv.string,
                vol.Optional("image"): cv.string,
            }
        ),
        lambda inv, d: {"id": inv.add_favorite(**d)},
    ),
    "remove_favorite": (vol.Schema({vol.Required("favorite_id"): _ID}), lambda inv, d: inv.remove_favorite(d["favorite_id"])),
}


def async_register_services(hass: HomeAssistant) -> None:
    async def refresh_off(call: ServiceCall) -> None:
        manager = hass.data.get(DOMAIN)
        if manager is None:
            raise ServiceValidationError("Fridge Manager n'est pas chargé")
        hass.async_create_background_task(manager.async_refresh_off(), f"{DOMAIN}_refresh_off")  # ne bloque pas l'appel

    hass.services.async_register(DOMAIN, "refresh_off_db", refresh_off, schema=vol.Schema({}))

    def make_handler(fn: _Fn):
        async def handler(call: ServiceCall) -> dict[str, Any] | None:
            manager = hass.data.get(DOMAIN)
            if manager is None:
                raise ServiceValidationError("Fridge Manager n'est pas chargé")
            try:
                result = fn(manager.inventory, dict(call.data))
            except InventoryError as err:
                raise ServiceValidationError(str(err)) from err
            manager.changed()
            return result if result is not None else {}  # return_response exige un dict, jamais None

        return handler

    for name, (schema, fn) in SERVICES.items():
        hass.services.async_register(
            DOMAIN, name, make_handler(fn), schema=schema, supports_response=SupportsResponse.OPTIONAL
        )
