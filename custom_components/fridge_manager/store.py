"""Persistance de l'inventaire (Store HA) et notification des changements."""
from __future__ import annotations

import copy
import os
import logging
import time
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from . import offdb
from .const import OFF_DB_FILE, OFF_MAX_AGE_DAYS, SIGNAL_UPDATED, STORAGE_KEY, STORAGE_VERSION
from .inventory import Inventory

_LOGGER = logging.getLogger(__name__)


class _Store(Store[dict[str, Any]]):
    async def _async_migrate_func(self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]) -> dict[str, Any]:
        # Aucune migration à ce jour ; ajouter ici les étapes quand STORAGE_VERSION augmente.
        return old_data


class Manager:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = _Store(hass, STORAGE_VERSION, STORAGE_KEY, atomic_writes=True)
        self.inventory = Inventory()
        # Dossier média (/media sur HA OS), pas /config : les sauvegardes HA ne peuvent exclure qu'un dossier de base entier
        media = next(iter(hass.config.media_dirs.values()), hass.config.path("media"))
        self.off_path = os.path.join(media, "fridge_manager", OFF_DB_FILE)
        self.off: dict[str, Any] = {"state": "missing", "count": 0, "updated": None, "error": None}

    async def async_load(self) -> None:
        self.inventory = Inventory(await self._store.async_load())
        self._store.async_delay_save(self._snapshot, 1)  # persiste le congélateur par défaut
        self.off = {**self.off, **await self.hass.async_add_executor_job(offdb.status, self.off_path)}

    def _snapshot(self) -> dict[str, Any]:
        # Copie : selon la version de HA, data_func peut être appelé hors boucle d'événements.
        return copy.deepcopy(self.inventory.data)

    def changed(self) -> None:
        self._store.async_delay_save(self._snapshot, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    def _notify(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def async_refresh_off(self) -> None:
        """Reconstruit la base OFF (long : téléchargement en flux de ~1,6 Go). Sans effet si déjà en cours."""
        if self.off["state"] == "building":
            return
        self.off = {**self.off, "state": "building", "error": None, "progress": {"phase": "download", "fraction": 0, "kept": 0}}
        self._notify()
        last = 0.0

        def progress(phase: str, fraction: float | None, kept: int) -> None:  # appelé depuis le thread de construction
            nonlocal last
            if phase == "download" and time.monotonic() - last < 1:
                return
            last = time.monotonic()
            self.hass.loop.call_soon_threadsafe(self._set_progress, {"phase": phase, "fraction": fraction, "kept": kept})

        try:
            await self.hass.async_add_executor_job(offdb.build_db, self.off_path, offdb.CSV_URL, progress)
            self.off = {**await self.hass.async_add_executor_job(offdb.status, self.off_path), "error": None}
        except Exception as err:  # noqa: BLE001 : l'ancienne base (si elle existe) reste utilisable
            _LOGGER.error("Échec de la mise à jour de la base Open Food Facts: %s", err)
            prev = await self.hass.async_add_executor_job(offdb.status, self.off_path)
            self.off = {**prev, "error": str(err)}
        self._notify()

    def _set_progress(self, progress: dict[str, Any]) -> None:
        if self.off["state"] == "building":  # un message tardif ne doit pas rouvrir un état terminé
            self.off = {**self.off, "progress": progress}
            self._notify()

    async def async_search_off(self, query: str) -> list[dict[str, Any]]:
        return await self.hass.async_add_executor_job(offdb.search, self.off_path, query)

    def off_is_stale(self) -> bool:
        """Vrai si la base existe mais date de plus de OFF_MAX_AGE_DAYS (le premier téléchargement reste manuel)."""
        return self.off["state"] == "ready" and time.time() - self._mtime() > OFF_MAX_AGE_DAYS * 86400

    def _mtime(self) -> float:
        return datetime.fromisoformat(self.off["updated"]).timestamp()
