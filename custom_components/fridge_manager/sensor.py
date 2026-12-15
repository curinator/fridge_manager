"""Capteurs globaux : total, bientôt périmés, périmés."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import CONF_THRESHOLD_DAYS, DEFAULT_THRESHOLD_DAYS, DOMAIN, SIGNAL_UPDATED
from .store import Manager

KEYS = ("total", "soon", "expired")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    manager: Manager = hass.data[DOMAIN]
    async_add_entities(FridgeSensor(manager, entry, key) for key in KEYS)


class FridgeSensor(SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = "produits"

    def __init__(self, manager: Manager, entry: ConfigEntry, key: str) -> None:
        self._manager = manager
        self._entry = entry
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="Fridge Manager")

    def _stats(self) -> dict[str, Any]:
        threshold = self._entry.options.get(CONF_THRESHOLD_DAYS, DEFAULT_THRESHOLD_DAYS)
        return self._manager.inventory.stats(dt_util.now().date(), threshold)

    @property
    def native_value(self) -> int:
        return self._stats()[self._key]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        # Compteurs par congélateur uniquement (pas de listes de produits : elles grossissent sans borne).
        return {"freezers": self._stats()["freezers"]} if self._key == "total" else None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self.async_write_ha_state))
        # Les statuts dépendent de la date : rafraîchir après minuit (heure locale HA).
        self.async_on_remove(async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=5))

    @callback
    def _midnight(self, _now: datetime) -> None:
        self.async_write_ha_state()
