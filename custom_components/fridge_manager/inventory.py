"""Logique métier pure (sans dépendance Home Assistant, testable seule)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

# Durées de conservation par défaut au congélateur, en jours (modifiables par l'utilisateur).
DEFAULT_DURATIONS: dict[str, int] = {
    "viande": 180,
    "volaille": 270,
    "poisson": 90,
    "legumes": 300,
    "fruits": 300,
    "plats_cuisines": 90,
    "pain": 120,
    "produits_laitiers": 90,
    "glaces": 60,
    "autre": 90,
}
# Durées par défaut au réfrigérateur, en jours : indicatives (non sourcées), la date de l'emballage prime (expires_on).
DEFAULT_DURATIONS_FRIDGE: dict[str, int] = {
    "viande": 3,
    "volaille": 2,
    "poisson": 1,
    "legumes": 7,
    "fruits": 7,
    "plats_cuisines": 3,
    "pain": 5,
    "produits_laitiers": 7,
    "glaces": 1,
    "autre": 3,
}
KINDS = ("freezer", "fridge")  # « freezer » désigne tout appareil (clés internes conservées) ; kind absent = congélateur
DEFAULT_KIND = "freezer"
THAW_DAYS = 2  # durée de conservation au frigo d'un produit sorti du congélateur
FRIDGE_THRESHOLD_DAYS = 2  # seuil « bientôt périmé » des frigos (celui des congélateurs est une option)
DEFAULT_CATEGORY = "autre"
DEFAULT_UNIT = "unité"
DEFAULT_FREEZER_NAME = "Congélateur"
TWIN_KEY = ("name", "brand", "category", "unit", "freezer_id", "location_id", "frozen_on", "expires_on", "thawed", "left")  # deux lignes égales sur ces champs sont fusionnées (sauf les lignes entamées : voir _merge_into_twin)
QUARTS = 4  # une unité pleine = 4 quarts ; `left` (1..3) = quarts restants d'une unité entamée, absent = pleine
HISTORY_MAX = 2000  # shortcut: journal borné aux 2000 derniers événements, à relever ou archiver si on veut un historique complet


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


def _clean_unit(value: Any) -> str:
    return str(value or "").strip()[:20] or DEFAULT_UNIT


def _check_qty(value: Any, field: str = "qty") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InventoryError(f"{field}: entier >= 1 attendu")
    return value


def _check_quarters(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value < QUARTS:
        raise InventoryError(f"{field}: entier entre 1 et {QUARTS - 1} (quarts) attendu")
    return value


def _twin_key(item: dict[str, Any]) -> tuple[str, ...]:
    # .get : d'anciens produits n'ont pas tous les champs (ex. unit), comme _log() le suppose déjà
    return tuple(item.get(k) or (DEFAULT_UNIT if k == "unit" else "") for k in TWIN_KEY)


class Inventory:
    """Congélateurs, tiroirs, produits, favoris, durées. `data` est sérialisable en JSON."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        d = data or {}
        self.data: dict[str, Any] = {
            "freezers": d.get("freezers", []),
            "locations": d.get("locations", []),
            "items": d.get("items", []),
            "durations": d.get("durations", {}),  # uniquement les écarts aux défauts (congélateur)
            "durations_fridge": d.get("durations_fridge", {}),
            "favorites": d.get("favorites", []),
            "history": d.get("history", []),  # journal des ajouts / consommations / suppressions
        }
        if not self.data["freezers"]:
            self.add_freezer(DEFAULT_FREEZER_NAME)
        for it in list(self.data["items"]):  # lignes déjà en double dans des données existantes
            self._merge_into_twin(it)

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

    def kind_of(self, freezer_id: str) -> str:
        return self.freezer(freezer_id).get("kind", DEFAULT_KIND)

    def _check_category(self, category: str) -> str:
        if category not in DEFAULT_DURATIONS:
            raise InventoryError(f"catégorie inconnue: {category}")
        return category

    # --- congélateurs ---
    def add_freezer(self, name: str, kind: str = DEFAULT_KIND) -> str:
        fid = _new_id()
        self.data["freezers"].append({"id": fid, "name": _clean_name(name), "kind": self._check_kind(kind)})
        return fid

    def update_freezer(self, freezer_id: str, name: str | None = None, kind: str | None = None) -> None:
        f = self.freezer(freezer_id)
        if name is None and kind is None:
            raise InventoryError("name ou kind attendu")
        if kind is not None and self._check_kind(kind) != f.get("kind", DEFAULT_KIND):
            if any(i["freezer_id"] == freezer_id for i in self.data["items"]):
                raise InventoryError("impossible de changer le type d'un appareil qui contient des produits")
            f["kind"] = kind
        if name is not None:
            f["name"] = _clean_name(name)

    def _check_kind(self, kind: str) -> str:
        if kind not in KINDS:
            raise InventoryError(f"type inconnu: {kind}")
        return kind

    def remove_freezer(
        self, freezer_id: str, move_to_freezer_id: str | None = None, move_to_location_id: str | None = None, today: date | None = None
    ) -> None:
        """Supprime le congélateur et ses tiroirs. S'il contient des produits, `move_to_freezer_id` est obligatoire."""
        self.freezer(freezer_id)
        if len(self.data["freezers"]) == 1:
            raise InventoryError("impossible de supprimer le dernier congélateur")
        moving = [i for i in self.data["items"] if i["freezer_id"] == freezer_id]
        if moving:
            if not move_to_freezer_id:
                raise InventoryError("le congélateur contient encore des produits")
            if move_to_freezer_id == freezer_id:
                raise InventoryError("la destination doit être un autre congélateur")
            self.freezer(move_to_freezer_id)
            self._check_location(move_to_freezer_id, move_to_location_id)
            for i in moving:
                self._relocate(i, move_to_freezer_id, move_to_location_id, today)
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

    def remove_location(
        self, location_id: str, move_to_freezer_id: str | None = None, move_to_location_id: str | None = None, today: date | None = None
    ) -> None:
        """Supprime le tiroir ; ses produits passent « sans tiroir », ou sont déplacés vers la destination donnée."""
        loc = self.location(location_id)
        target = move_to_freezer_id or (loc["freezer_id"] if move_to_location_id else None)
        if target:
            if move_to_location_id == location_id:
                raise InventoryError("la destination doit être un autre tiroir")
            self.freezer(target)
            self._check_location(target, move_to_location_id)
        for i in list(self.data["items"]):  # copie : la fusion retire des lignes
            if i["location_id"] == location_id:
                self._relocate(i, target or i["freezer_id"], move_to_location_id, today)
        self.data["locations"] = [l for l in self.data["locations"] if l["id"] != location_id]

    # --- ordre ---
    def reorder_freezers(self, ids: list[str]) -> None:
        by_id = {f["id"]: f for f in self.data["freezers"]}
        if sorted(ids) != sorted(by_id):
            raise InventoryError("ids: la liste doit contenir exactement tous les congélateurs")
        self.data["freezers"] = [by_id[i] for i in ids]

    def reorder_locations(self, freezer_id: str, ids: list[str]) -> None:
        self.freezer(freezer_id)
        by_id = {l["id"]: l for l in self.data["locations"] if l["freezer_id"] == freezer_id}
        if sorted(ids) != sorted(by_id):
            raise InventoryError("ids: la liste doit contenir exactement tous les tiroirs du congélateur")
        order = iter(ids)  # les tiroirs des autres congélateurs gardent leur place
        self.data["locations"] = [by_id[next(order)] if l["freezer_id"] == freezer_id else l for l in self.data["locations"]]

    # --- durées ---
    @staticmethod
    def _duration_tables(kind: str) -> tuple[str, dict[str, int]]:
        return ("durations_fridge", DEFAULT_DURATIONS_FRIDGE) if kind == "fridge" else ("durations", DEFAULT_DURATIONS)

    def duration(self, category: str, kind: str = DEFAULT_KIND) -> int:
        key, defaults = self._duration_tables(self._check_kind(kind))
        return self.data[key].get(category, defaults[self._check_category(category)])

    def set_category_duration(self, category: str, days: int, kind: str = DEFAULT_KIND) -> None:
        self._check_category(category)
        key, defaults = self._duration_tables(self._check_kind(kind))
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 3650:
            raise InventoryError("days: entier entre 1 et 3650 attendu")
        if days == defaults[category]:
            self.data[key].pop(category, None)
        else:
            self.data[key][category] = days

    # --- journal ---
    def _log(self, event: str, item: dict[str, Any], qty: int, portion: int | None = None) -> dict[str, Any]:
        """Ajoute un événement ; `qty` est signée pour `adjusted`. `portion` (quarts) : part d'une unité entamée.
        Retourne l'événement."""
        h = self.data["history"]
        ev = {
                "id": _new_id(),
                "item_id": item["id"],
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "event": event,  # added | consumed | removed | adjusted
                "name": item["name"],
                "brand": item.get("brand", ""),
                "qty": qty,
                "unit": item.get("unit", DEFAULT_UNIT),
                "freezer_id": item["freezer_id"],
        }
        if portion is not None:
            ev["portion"] = portion
        h.append(ev)
        del h[:-HISTORY_MAX]
        return ev

    def history(self, limit: int = 200) -> list[dict[str, Any]]:
        """Événements les plus récents d'abord."""
        return self.data["history"][::-1][: max(1, min(limit, HISTORY_MAX))]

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
        unit: str = DEFAULT_UNIT,
        expires_on: date | str | None = None,
        brand: str = "",
        image: str = "",
        left: int | None = None,
    ) -> str:
        name = _clean_name(name)
        fid = freezer_id or self.data["freezers"][0]["id"]
        self.freezer(fid)
        self._check_location(fid, location_id)
        self._check_category(category)
        _check_qty(qty)
        if left is not None:
            _check_quarters(left, "left")
            if qty != 1:
                raise InventoryError("left: une unité entamée a une quantité de 1")
        frozen = _to_date(frozen_on, "frozen_on")
        expires = _to_date(expires_on, "expires_on") if expires_on else frozen + timedelta(days=self.duration(category, self.kind_of(fid)))
        iid = _new_id()
        self.data["items"].append(
            {
                "id": iid,
                "name": name,
                "brand": str(brand).strip(),
                "image": str(image).strip(),
                "category": category,
                "qty": qty,
                "unit": _clean_unit(unit),
                "frozen_on": frozen.isoformat(),
                "expires_on": expires.isoformat(),
                "freezer_id": fid,
                "location_id": location_id or None,
            }
        )
        if left is not None:
            self.data["items"][-1]["left"] = left
        self._log("added", self.data["items"][-1], qty, left)
        return self._merge_into_twin(self.data["items"][-1])

    def update_item(self, item_id: str, **fields: Any) -> None:
        item = self.item(item_id)
        old_qty, old_left = item["qty"], item.get("left", QUARTS)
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
            elif key == "unit":
                new[key] = _clean_unit(value)
            elif key == "left":
                new[key] = _check_quarters(value, "left")
            elif key in ("frozen_on", "expires_on"):
                new[key] = _to_date(value, key).isoformat()
            elif key == "location_id":
                self._check_location(item["freezer_id"], value)
                new[key] = value or None
            else:
                raise InventoryError(f"champ inconnu: {key}")
        if new.get("left") and new["qty"] != 1:
            raise InventoryError("qty: une unité entamée a une quantité de 1")
        item.update(new)
        if item["qty"] != old_qty:
            self._log("adjusted", item, item["qty"] - old_qty)
        if item.get("left", QUARTS) != old_left:
            self._log("adjusted", item, 0, item["left"] - old_left)  # portion signée, en quarts

    def move_item(
        self, item_id: str, freezer_id: str, location_id: str | None = None, today: date | None = None, qty: int | None = None
    ) -> str:
        """Déplace le produit. Avec `qty` inférieure à la quantité, la ligne est séparée : `qty` unités partent dans une
        nouvelle ligne (même champs, nouvel id), le reste ne bouge pas. Retourne l'id de la ligne déplacée."""
        item = self.item(item_id)
        self.freezer(freezer_id)
        self._check_location(freezer_id, location_id)
        if qty is not None:
            _check_qty(qty)
            if qty > item["qty"]:
                raise InventoryError(f"quantité insuffisante ({item['qty']} restant)")
            if qty < item["qty"]:
                if (freezer_id, location_id or None) == (item["freezer_id"], item["location_id"]):
                    raise InventoryError("le produit est déjà à cet emplacement")
                part = {**item, "id": _new_id(), "qty": qty}
                item["qty"] -= qty
                self.data["items"].append(part)
                item = part
        return self._relocate(item, freezer_id, location_id, today)

    def _relocate(self, item: dict[str, Any], freezer_id: str, location_id: str | None, today: date | None) -> str:
        """Seul chemin de déplacement. Changement de type : congélateur -> frigo raccourcit l'expiration (décongélation),
        frigo -> congélateur repart d'aujourd'hui avec la durée de congélation."""
        old, new = self.kind_of(item["freezer_id"]), self.kind_of(freezer_id)
        if old != new:
            today = today or date.today()
            if new == "fridge":
                item["thawed"] = True  # le panneau avertit avant une recongélation
                item["expires_on"] = min(item["expires_on"], (today + timedelta(days=THAW_DAYS)).isoformat())  # dates ISO : l'ordre texte = l'ordre des dates
            else:
                item["frozen_on"] = today.isoformat()
                item["expires_on"] = (today + timedelta(days=self.duration(item["category"], new))).isoformat()
        item["freezer_id"], item["location_id"] = freezer_id, location_id or None
        return self._merge_into_twin(item)

    def _merge_into_twin(self, item: dict[str, Any]) -> str:
        """Si une autre ligne est identique (TWIN_KEY), y ajoute la quantité et supprime `item`, l'historique pointant
        alors vers la ligne conservée. Retourne l'id de la ligne qui subsiste."""
        if item.get("left"):
            return item["id"]  # deux unités entamées égales sur TWIN_KEY ne sont pas « 2 » unités : jamais fusionnées
        key = _twin_key(item)
        twin = next((o for o in self.data["items"] if o is not item and _twin_key(o) == key), None)
        if twin is None:
            return item["id"]
        twin["qty"] += item["qty"]
        self._drop(item["id"])
        for e in self.data["history"]:
            if e["item_id"] == item["id"]:
                e["item_id"] = twin["id"]
        return twin["id"]

    def consume_item(self, item_id: str, amount: int = 1, portion: int | None = None) -> tuple[int, str]:
        """Décrémente la quantité ; supprime le produit à 0. `portion` (1..3 quarts) consomme une part d'une unité :
        sur une ligne de plusieurs unités, une ligne d'une unité entamée est séparée. Sur une ligne entamée, `amount=1`
        consomme tout le reste. Retourne (quantité restante, id de l'événement) ; l'événement porte l'id de la ligne touchée."""
        item = self.item(item_id)
        if portion is not None:
            if amount != 1:
                raise InventoryError("portion et amount s'excluent")
            return self._consume_portion(item, _check_quarters(portion, "portion"))
        _check_qty(amount, "amount")
        if item.get("left"):
            if amount > 1:
                raise InventoryError("quantité insuffisante (1 restant)")
            return self._consume_portion(item, item["left"])
        if amount > item["qty"]:
            raise InventoryError(f"quantité insuffisante ({item['qty']} restant)")
        ev = self._log("consumed", item, amount)
        item["qty"] -= amount
        if item["qty"] == 0:
            ev["item"] = dict(item)  # copie pour pouvoir recréer le produit (seul cas où l'état courant ne suffit pas)
            self._drop(item_id)
        return item["qty"], ev["id"]

    def _consume_portion(self, item: dict[str, Any], portion: int) -> tuple[int, str]:
        left = item.get("left", QUARTS)
        if portion > left:
            raise InventoryError(f"part supérieure au reste ({left}/{QUARTS})")
        rest = item["qty"]
        if rest > 1:  # unité pleine prise dans une ligne de plusieurs : elle devient une ligne à part
            part = {**item, "id": _new_id(), "qty": 1}
            item["qty"] = rest = rest - 1
            self.data["items"].append(part)
            item = part
        ev = self._log("consumed", item, 1, portion)
        if portion == left:
            ev["item"] = {k: v for k, v in item.items() if k != "left"}  # recréée à l'annulation avec left = portion
            self._drop(item["id"])
            return 0, ev["id"]
        item["left"] = left - portion
        return rest, ev["id"]

    def undo_consume(self, event_id: str) -> None:
        """Annule une consommation : rend la quantité (au produit s'il existe, sinon en le recréant) et retire l'événement."""
        h = self.data["history"]
        ev = next((e for e in h if e["id"] == event_id and e["event"] == "consumed"), None)
        if ev is None:
            raise InventoryError("événement inconnu ou déjà annulé")
        portion = ev.get("portion")
        item = next((i for i in self.data["items"] if i["id"] == ev["item_id"]), None)
        if item is not None and portion:
            left = item.get("left", QUARTS) + portion
            if left > QUARTS:
                raise InventoryError("annulation impossible : l'unité est déjà pleine")
            if left == QUARTS:
                item.pop("left", None)
            else:
                item["left"] = left
            self._merge_into_twin(item)  # redevenue pleine : rejoint sa ligne d'origine
        elif item is not None:
            item["qty"] += ev["qty"]
        elif "item" in ev:
            snap = {**ev["item"], "qty": ev["qty"]}
            if portion:
                snap["left"] = portion
            if not any(f["id"] == snap["freezer_id"] for f in self.data["freezers"]):
                raise InventoryError("le congélateur du produit a été supprimé")
            if snap.get("location_id") and not any(l["id"] == snap["location_id"] for l in self.data["locations"]):
                snap["location_id"] = None
            self.data["items"].append(snap)
            self._merge_into_twin(snap)
        else:
            raise InventoryError("le produit a été supprimé entre-temps")
        h.remove(ev)

    def remove_item(self, item_id: str) -> None:
        item = self.item(item_id)
        self._log("removed", item, item["qty"], item.get("left"))
        self._drop(item_id)

    def _drop(self, item_id: str) -> None:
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
        for f in self.data["favorites"]:  # même nom et même marque (casse ignorée) : pas de doublon, on renvoie l'existant
            if (f["name"].casefold(), f["brand"].casefold()) == (fav["name"].casefold(), fav["brand"].casefold()):
                return f["id"]
        self.data["favorites"].append(fav)
        return fav["id"]

    def remove_favorite(self, favorite_id: str) -> None:
        self._find("favorites", favorite_id, "favori")
        self.data["favorites"] = [f for f in self.data["favorites"] if f["id"] != favorite_id]

    # --- statistiques ---
    def stats(self, today: date, threshold_days: int) -> dict[str, Any]:
        """Compte les produits (lignes, pas les quantités). `soon` exclut les périmés. Seuil `threshold_days` pour les
        congélateurs, FRIDGE_THRESHOLD_DAYS pour les frigos."""
        kinds = {f["id"]: f.get("kind", DEFAULT_KIND) for f in self.data["freezers"]}
        per: dict[str, dict[str, int]] = {fid: {"total": 0, "soon": 0, "expired": 0} for fid in kinds}
        for it in self.data["items"]:
            exp = date.fromisoformat(it["expires_on"])
            c = per[it["freezer_id"]]
            c["total"] += 1
            if exp < today:
                c["expired"] += 1
            elif exp <= today + timedelta(days=FRIDGE_THRESHOLD_DAYS if kinds[it["freezer_id"]] == "fridge" else threshold_days):
                c["soon"] += 1
        total = {k: sum(c[k] for c in per.values()) for k in ("total", "soon", "expired")}
        total["freezers"] = [{"id": f["id"], "name": f["name"], "kind": kinds[f["id"]], **per[f["id"]]} for f in self.data["freezers"]]
        return total
