"""Logique métier pure (sans dépendance Home Assistant, testable seule)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

# Durées de conservation par défaut au congélateur, en jours (modifiables par l'utilisateur).
DEFAULT_DURATIONS: dict[str, int] = {
    "viande": 180,
    "volaille": 270,
    "poisson": 90,
    "legumes": 300,
    "fruits": 300,
    "plats_cuisines": 90,
    "pain": 90,
    "produits_laitiers": 90,
    "glaces": 60,
    "autre": 90,
}
DEFAULT_CATEGORY = "autre"
DEFAULT_FREEZER_NAME = "Congélateur"


class InventoryError(ValueError):
    """Erreur de validation métier."""


def _new_id() -> str:
    return uuid.uuid4().hex


def _to_date(value: Any, field: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise InventoryError(f"{field}: date invalide ({value!r})") from None


def _clean_name(value: Any, field: str = "name") -> str:
    name = str(value or "").strip()
    if not name:
        raise InventoryError(f"{field}: valeur vide")
    return name


def _check_qty(value: Any, field: str = "qty") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InventoryError(f"{field}: entier >= 1 attendu")
    return value


class Inventory:
    """Congélateurs, tiroirs, produits, favoris, durées. `data` est sérialisable en JSON."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        d = data or {}
        self.data: dict[str, Any] = {
            "freezers": d.get("freezers", []),
            "locations": d.get("locations", []),
            "items": d.get("items", []),
            "durations": d.get("durations", {}),  # uniquement les écarts aux défauts
            "favorites": d.get("favorites", []),
        }
        if not self.data["freezers"]:
            self.add_freezer(DEFAULT_FREEZER_NAME)

    # --- lookups ---
    def _find(self, key: str, obj_id: str, label: str) -> dict[str, Any]:
        for obj in self.data[key]:
            if obj["id"] == obj_id:
                return obj
        raise InventoryError(f"{label} inconnu: {obj_id}")

    def freezer(self, freezer_id: str) -> dict[str, Any]:
        return self._find("freezers", freezer_id, "congélateur")

    def location(self, location_id: str) -> dict[str, Any]:
        return self._find("locations", location_id, "tiroir")

    def item(self, item_id: str) -> dict[str, Any]:
        return self._find("items", item_id, "produit")

    def _check_location(self, freezer_id: str, location_id: str | None) -> None:
        if location_id and self.location(location_id)["freezer_id"] != freezer_id:
            raise InventoryError("le tiroir n'appartient pas à ce congélateur")

    def _check_category(self, category: str) -> str:
        if category not in DEFAULT_DURATIONS:
            raise InventoryError(f"catégorie inconnue: {category}")
        return category

    # --- congélateurs ---
    def add_freezer(self, name: str) -> str:
        fid = _new_id()
        self.data["freezers"].append({"id": fid, "name": _clean_name(name)})
        return fid

    def update_freezer(self, freezer_id: str, name: str) -> None:
        self.freezer(freezer_id)["name"] = _clean_name(name)

    def remove_freezer(self, freezer_id: str) -> None:
        self.freezer(freezer_id)
        if len(self.data["freezers"]) == 1:
            raise InventoryError("impossible de supprimer le dernier congélateur")
        if any(i["freezer_id"] == freezer_id for i in self.data["items"]):
            raise InventoryError("le congélateur contient encore des produits")
        self.data["freezers"] = [f for f in self.data["freezers"] if f["id"] != freezer_id]
        self.data["locations"] = [l for l in self.data["locations"] if l["freezer_id"] != freezer_id]

    # --- tiroirs ---
    def add_location(self, freezer_id: str, name: str) -> str:
        self.freezer(freezer_id)
        lid = _new_id()
        self.data["locations"].append({"id": lid, "freezer_id": freezer_id, "name": _clean_name(name)})
        return lid

    def update_location(self, location_id: str, name: str) -> None:
        self.location(location_id)["name"] = _clean_name(name)

    def remove_location(self, location_id: str) -> None:
        self.location(location_id)
        if any(i["location_id"] == location_id for i in self.data["items"]):
            raise InventoryError("le tiroir contient encore des produits")
        self.data["locations"] = [l for l in self.data["locations"] if l["id"] != location_id]

    # --- durées ---
    def duration(self, category: str) -> int:
        return self.data["durations"].get(category, DEFAULT_DURATIONS[self._check_category(category)])

    def set_category_duration(self, category: str, days: int) -> None:
        self._check_category(category)
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 3650:
            raise InventoryError("days: entier entre 1 et 3650 attendu")
        if days == DEFAULT_DURATIONS[category]:
            self.data["durations"].pop(category, None)
        else:
            self.data["durations"][category] = days

    # --- produits ---
    def add_item(
        self,
        *,
        name: str,
        frozen_on: date | str,
        freezer_id: str | None = None,
        location_id: str | None = None,
        category: str = DEFAULT_CATEGORY,
        qty: int = 1,
        expires_on: date | str | None = None,
        brand: str = "",
        image: str = "",
    ) -> str:
        name = _clean_name(name)
        fid = freezer_id or self.data["freezers"][0]["id"]
        self.freezer(fid)
        self._check_location(fid, location_id)
        self._check_category(category)
        _check_qty(qty)
        frozen = _to_date(frozen_on, "frozen_on")
        expires = _to_date(expires_on, "expires_on") if expires_on else frozen + timedelta(days=self.duration(category))
        iid = _new_id()
        self.data["items"].append(
            {
                "id": iid,
                "name": name,
                "brand": str(brand).strip(),
                "image": str(image).strip(),
                "category": category,
                "qty": qty,
                "frozen_on": frozen.isoformat(),
                "expires_on": expires.isoformat(),
                "freezer_id": fid,
                "location_id": location_id or None,
            }
        )
        return iid

    def update_item(self, item_id: str, **fields: Any) -> None:
        item = self.item(item_id)
        new = dict(item)
        for key, value in fields.items():
            if value is None:
                continue
            if key == "name":
                new[key] = _clean_name(value)
            elif key in ("brand", "image"):
                new[key] = str(value).strip()
            elif key == "category":
                new[key] = self._check_category(value)
            elif key == "qty":
                new[key] = _check_qty(value)
            elif key in ("frozen_on", "expires_on"):
                new[key] = _to_date(value, key).isoformat()
            elif key == "location_id":
                self._check_location(item["freezer_id"], value)
                new[key] = value or None
            else:
                raise InventoryError(f"champ inconnu: {key}")
        item.update(new)

    def move_item(self, item_id: str, freezer_id: str, location_id: str | None = None) -> None:
        item = self.item(item_id)
        self.freezer(freezer_id)
        self._check_location(freezer_id, location_id)
        item["freezer_id"] = freezer_id
        item["location_id"] = location_id or None

    def consume_item(self, item_id: str, amount: int = 1) -> int:
        """Décrémente la quantité ; supprime le produit à 0. Retourne la quantité restante."""
        item = self.item(item_id)
        _check_qty(amount, "amount")
        if amount > item["qty"]:
            raise InventoryError(f"quantité insuffisante ({item['qty']} restant)")
        item["qty"] -= amount
        if item["qty"] == 0:
            self.remove_item(item_id)
        return item["qty"]

    def remove_item(self, item_id: str) -> None:
        self.item(item_id)
        self.data["items"] = [i for i in self.data["items"] if i["id"] != item_id]

    # --- favoris ---
    def add_favorite(self, *, name: str, category: str = DEFAULT_CATEGORY, brand: str = "", image: str = "") -> str:
        fav = {
            "id": _new_id(),
            "name": _clean_name(name),
            "brand": str(brand).strip(),
            "image": str(image).strip(),
            "category": self._check_category(category),
        }
        self.data["favorites"].append(fav)
        return fav["id"]

    def remove_favorite(self, favorite_id: str) -> None:
        self._find("favorites", favorite_id, "favori")
        self.data["favorites"] = [f for f in self.data["favorites"] if f["id"] != favorite_id]

    # --- statistiques ---
    def stats(self, today: date, threshold_days: int) -> dict[str, Any]:
        """Compte les produits (lignes, pas les quantités). `soon` exclut les périmés."""
        limit = today + timedelta(days=threshold_days)
        per: dict[str, dict[str, int]] = {f["id"]: {"total": 0, "soon": 0, "expired": 0} for f in self.data["freezers"]}
        for it in self.data["items"]:
            exp = date.fromisoformat(it["expires_on"])
            c = per[it["freezer_id"]]
            c["total"] += 1
            if exp < today:
                c["expired"] += 1
            elif exp <= limit:
                c["soon"] += 1
        total = {k: sum(c[k] for c in per.values()) for k in ("total", "soon", "expired")}
        total["freezers"] = [{"id": f["id"], "name": f["name"], **per[f["id"]]} for f in self.data["freezers"]]
        return total
