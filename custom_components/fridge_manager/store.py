"""Persistance de l'inventaire (Store HA) et notification des changements."""
from __future__ import annotations

import copy
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import SIGNAL_UPDATED, STORAGE_KEY, STORAGE_VERSION
from .inventory import Inventory


class _Store(Store[dict[str, Any]]):
    async def _async_migrate_func(self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]) -> dict[str, Any]:
        # Aucune migration à ce jour ; ajouter ici les étapes quand STORAGE_VERSION augmente.
        return old_data


class Manager:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = _Store(hass, STORAGE_VERSION, STORAGE_KEY, atomic_writes=True)
        self.inventory = Inventory()

    async def async_load(self) -> None:
        self.inventory = Inventory(await self._store.async_load())
        self._store.async_delay_save(self._snapshot, 1)  # persiste le congélateur par défaut

    def _snapshot(self) -> dict[str, Any]:
        # Copie : selon la version de HA, data_func peut être appelé hors boucle d'événements.
        return copy.deepcopy(self.inventory.data)

    def changed(self) -> None:
        self._store.async_delay_save(self._snapshot, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
