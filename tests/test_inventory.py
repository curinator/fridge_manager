import importlib.util
import json
import pathlib
import unittest
from datetime import date

# Charge inventory.py par chemin : le package importerait Home Assistant.
_p = pathlib.Path(__file__).parent.parent / "custom_components/fridge_manager/inventory.py"
_s = importlib.util.spec_from_file_location("inventory", _p)
inv_mod = importlib.util.module_from_spec(_s)
_s.loader.exec_module(inv_mod)
Inventory, InventoryError = inv_mod.Inventory, inv_mod.InventoryError

D = date(2026, 12, 15)


class InventoryTest(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory()
        self.f1 = self.inv.data["freezers"][0]["id"]

    def test_default_freezer_created(self):
        self.assertEqual(len(self.inv.data["freezers"]), 1)

    def test_expiry_from_category_duration(self):
        i = self.inv.add_item(name="steak", frozen_on=D, category="viande")
        self.assertEqual(self.inv.item(i)["expires_on"], "2027-06-13")  # +180 j (vérifié à la main)

    def test_set_duration_does_not_recompute_existing(self):
        i = self.inv.add_item(name="steak", frozen_on=D, category="viande")
        self.inv.set_category_duration("viande", 30)
        self.assertEqual(self.inv.item(i)["expires_on"], "2027-06-13")
        j = self.inv.add_item(name="steak2", frozen_on=D, category="viande")
        self.assertEqual(self.inv.item(j)["expires_on"], "2027-01-14")

    def test_default_duration_not_stored(self):
        self.inv.set_category_duration("viande", 30)
        self.inv.set_category_duration("viande", 180)
        self.assertEqual(self.inv.data["durations"], {})

    def test_location_must_belong_to_freezer(self):
        f2 = self.inv.add_freezer("Garage")
        l2 = self.inv.add_location(f2, "tiroir 1")
        with self.assertRaises(InventoryError):
            self.inv.add_item(name="x", frozen_on=D, freezer_id=self.f1, location_id=l2)

    def test_move_clears_or_validates_location(self):
        f2 = self.inv.add_freezer("Garage")
        l2 = self.inv.add_location(f2, "t")
        i = self.inv.add_item(name="x", frozen_on=D)
        self.inv.move_item(i, f2, l2)
        self.assertEqual(self.inv.item(i)["location_id"], l2)
        self.inv.move_item(i, self.f1)
        self.assertIsNone(self.inv.item(i)["location_id"])
        with self.assertRaises(InventoryError):
            self.inv.move_item(i, self.f1, l2)

    def test_unit_default_custom_and_update(self):
        i = self.inv.add_item(name="x", frozen_on=D)
        self.assertEqual(self.inv.item(i)["unit"], "unité")
        j = self.inv.add_item(name="y", frozen_on=D, unit=" paquet ")
        self.assertEqual(self.inv.item(j)["unit"], "paquet")
        self.inv.update_item(j, unit="portion")
        self.assertEqual(self.inv.item(j)["unit"], "portion")
        self.inv.update_item(j, unit=" ")
        self.assertEqual(self.inv.item(j)["unit"], "unité")

    def test_history_logs_add_consume_remove(self):
        i = self.inv.add_item(name="x", frozen_on=D, qty=2, unit="paquet")
        self.inv.consume_item(i)
        self.inv.consume_item(i)  # à 0 : le produit disparaît, un seul événement « consumed » (pas de « removed »)
        j = self.inv.add_item(name="y", frozen_on=D)
        self.inv.remove_item(j)
        self.assertEqual([e["event"] for e in self.inv.history()], ["removed", "added", "consumed", "consumed", "added"])
        last = self.inv.history()[3]
        self.assertEqual((last["name"], last["qty"], last["unit"]), ("x", 1, "paquet"))

    def test_undo_consume_partial_keeps_current_state(self):
        i = self.inv.add_item(name="x", frozen_on=D, qty=3)
        _, ev = self.inv.consume_item(i)
        self.inv.update_item(i, name="y")
        self.inv.undo_consume(ev)
        self.assertEqual((self.inv.item(i)["name"], self.inv.item(i)["qty"]), ("y", 3))
        self.assertNotIn("consumed", [e["event"] for e in self.inv.history()])
        with self.assertRaises(InventoryError):  # double annulation
            self.inv.undo_consume(ev)

    def test_undo_consume_recreates_emptied_item_with_same_id(self):
        f2 = self.inv.add_freezer("Garage")
        l2 = self.inv.add_location(f2, "t")
        i = self.inv.add_item(name="x", frozen_on=D, freezer_id=f2, location_id=l2, unit="paquet")
        _, ev = self.inv.consume_item(i)
        self.assertEqual(self.inv.data["items"], [])
        self.inv.remove_location(l2)
        self.inv.undo_consume(ev)
        it = self.inv.item(i)
        self.assertEqual((it["qty"], it["unit"], it["freezer_id"], it["location_id"]), (1, "paquet", f2, None))
        self.assertNotIn("item", [k for e in self.inv.history() for k in e])

    def test_undo_consume_refused_cases(self):
        with self.assertRaises(InventoryError):
            self.inv.undo_consume("inconnu")
        i = self.inv.add_item(name="x", frozen_on=D, qty=2)
        _, ev = self.inv.consume_item(i)
        self.inv.remove_item(i)  # supprimé après une consommation partielle : pas de résurrection
        with self.assertRaises(InventoryError):
            self.inv.undo_consume(ev)
        f2 = self.inv.add_freezer("Garage")
        j = self.inv.add_item(name="y", frozen_on=D, freezer_id=f2)
        _, ev2 = self.inv.consume_item(j)
        self.inv.remove_freezer(f2)
        with self.assertRaises(InventoryError):
            self.inv.undo_consume(ev2)

    def test_adjusted_logged_only_when_qty_changes(self):
        i = self.inv.add_item(name="x", frozen_on=D, qty=2)
        self.inv.update_item(i, name="y", qty=2)
        self.assertEqual([e["event"] for e in self.inv.history()], ["added"])
        self.inv.update_item(i, qty=5)
        self.inv.update_item(i, qty=4)
        self.assertEqual([e["qty"] for e in self.inv.history()[:2]], [-1, 3])

    def test_add_favorite_dedupes_by_name_and_brand(self):
        a = self.inv.add_favorite(name="Cordons bleus", brand="Picard")
        self.assertEqual(self.inv.add_favorite(name=" cordons BLEUS ", brand="picard"), a)
        b = self.inv.add_favorite(name="Cordons bleus", brand="Autre")
        self.assertNotEqual(a, b)
        self.assertEqual(len(self.inv.data["favorites"]), 2)

    def test_history_is_capped(self):
        old = inv_mod.HISTORY_MAX
        inv_mod.HISTORY_MAX = 3
        try:
            for n in range(5):
                self.inv.add_item(name=f"p{n}", frozen_on=D)
        finally:
            inv_mod.HISTORY_MAX = old
        self.assertEqual([e["name"] for e in self.inv.history()], ["p4", "p3", "p2"])

    def test_consume(self):
        i = self.inv.add_item(name="x", frozen_on=D, qty=2)
        self.assertEqual(self.inv.consume_item(i)[0], 1)
        with self.assertRaises(InventoryError):
            self.inv.consume_item(i, 2)
        self.assertEqual(self.inv.consume_item(i)[0], 0)
        self.assertEqual(self.inv.data["items"], [])

    def test_remove_freezer_rules(self):
        with self.assertRaises(InventoryError):
            self.inv.remove_freezer(self.f1)  # dernier
        f2 = self.inv.add_freezer("Garage")
        l2 = self.inv.add_location(f2, "t")
        i = self.inv.add_item(name="x", frozen_on=D, freezer_id=f2)
        with self.assertRaises(InventoryError):
            self.inv.remove_freezer(f2)  # produits
        self.inv.remove_item(i)
        self.inv.remove_freezer(f2)
        self.assertEqual(self.inv.data["locations"], [])  # cascade

    def test_remove_location_items_become_unplaced_or_move(self):
        f2 = self.inv.add_freezer("Garage")
        l1 = self.inv.add_location(self.f1, "a")
        l2 = self.inv.add_location(f2, "b")
        i = self.inv.add_item(name="x", frozen_on=D, location_id=l1)
        self.inv.remove_location(l1)
        self.assertIsNone(self.inv.item(i)["location_id"])
        l3 = self.inv.add_location(self.f1, "c")
        self.inv.move_item(i, self.f1, l3)
        with self.assertRaises(InventoryError):
            self.inv.remove_location(l3, move_to_location_id=l3)  # même tiroir : refusé
        with self.assertRaises(InventoryError):
            self.inv.remove_location(l3, self.f1, l2)  # tiroir d'un autre congélateur
        self.inv.remove_location(l3, f2, l2)
        it = self.inv.item(i)
        self.assertEqual((it["freezer_id"], it["location_id"]), (f2, l2))

    def test_remove_freezer_moves_items(self):
        f2 = self.inv.add_freezer("Garage")
        l2 = self.inv.add_location(f2, "t")
        i = self.inv.add_item(name="x", frozen_on=D, freezer_id=f2, location_id=l2)
        with self.assertRaises(InventoryError):
            self.inv.remove_freezer(f2, f2)
        with self.assertRaises(InventoryError):
            self.inv.remove_freezer(f2, self.f1, l2)  # tiroir qui n'appartient pas à la destination
        self.inv.remove_freezer(f2, self.f1)
        it = self.inv.item(i)
        self.assertEqual((it["freezer_id"], it["location_id"]), (self.f1, None))
        self.assertEqual(self.inv.data["locations"], [])

    def test_reorder(self):
        f2 = self.inv.add_freezer("Garage")
        a, b = self.inv.add_location(self.f1, "a"), self.inv.add_location(self.f1, "b")
        c = self.inv.add_location(f2, "c")
        self.inv.reorder_freezers([f2, self.f1])
        self.assertEqual([f["id"] for f in self.inv.data["freezers"]], [f2, self.f1])
        self.inv.reorder_locations(self.f1, [b, a])
        self.assertEqual([l["id"] for l in self.inv.data["locations"]], [b, a, c])
        for bad in ([a], [a, b, c], [a, a]):
            with self.assertRaises(InventoryError):
                self.inv.reorder_locations(self.f1, bad)
        with self.assertRaises(InventoryError):
            self.inv.reorder_freezers([f2])

    def test_validation(self):
        for kw in ({"name": " "}, {"qty": 0}, {"qty": True}, {"category": "zzz"}, {"freezer_id": "nope"}):
            with self.assertRaises(InventoryError):
                self.inv.add_item(**{"name": "x", "frozen_on": D, **kw})
        with self.assertRaises(InventoryError):
            self.inv.add_item(name="x", frozen_on="pas-une-date")
        with self.assertRaises(InventoryError):
            self.inv.update_item(self.inv.add_item(name="x", frozen_on=D), bogus=1)

    def test_stats(self):
        self.inv.add_item(name="perime", frozen_on=D, expires_on=date(2026, 12, 14))
        self.inv.add_item(name="bientot", frozen_on=D, expires_on=date(2026, 12, 20))
        self.inv.add_item(name="limite", frozen_on=D, expires_on=date(2026, 12, 22))
        self.inv.add_item(name="loin", frozen_on=D, expires_on=date(2027, 1, 1))
        s = self.inv.stats(D, 7)
        self.assertEqual((s["total"], s["soon"], s["expired"]), (4, 2, 1))
        self.assertEqual(s["freezers"][0]["soon"], 2)

    def test_roundtrip_json(self):
        import json

        self.inv.add_item(name="x", frozen_on=D)
        again = Inventory(json.loads(json.dumps(self.inv.data)))
        self.assertEqual(again.data, self.inv.data)

    # --- réfrigérateurs ---
    def test_kind_default_and_validation(self):
        self.assertEqual(self.inv.kind_of(self.f1), "freezer")
        self.assertEqual(self.inv.kind_of(self.inv.add_freezer("Frigo", "fridge")), "fridge")
        with self.assertRaises(InventoryError):
            self.inv.add_freezer("X", "cave")
        del self.inv.data["freezers"][0]["kind"]  # anciennes données sans kind
        self.assertEqual(self.inv.kind_of(self.f1), "freezer")

    def test_durations_have_same_categories(self):
        self.assertEqual(set(inv_mod.DEFAULT_DURATIONS_FRIDGE), set(inv_mod.DEFAULT_DURATIONS))

    def test_fridge_duration_and_override(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        i = self.inv.add_item(name="steak", frozen_on=D, category="viande", freezer_id=fr)
        self.assertEqual(self.inv.item(i)["expires_on"], "2026-12-18")  # 3 j au frigo (180 j au congélateur)
        self.inv.set_category_duration("viande", 5, "fridge")
        self.assertEqual(self.inv.duration("viande", "fridge"), 5)
        self.assertEqual(self.inv.duration("viande"), 180)  # le congélateur est intact
        self.inv.set_category_duration("viande", 3, "fridge")  # défaut du frigo (et non du congélateur) : surcharge effacée
        self.assertEqual(self.inv.data["durations_fridge"], {})

    def test_update_freezer_kind_rules(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        self.inv.update_freezer(fr, kind="freezer")  # vide : autorisé, nom inchangé
        self.assertEqual((self.inv.freezer(fr)["kind"], self.inv.freezer(fr)["name"]), ("freezer", "Frigo"))
        self.inv.add_item(name="x", frozen_on=D, freezer_id=fr)
        with self.assertRaises(InventoryError):
            self.inv.update_freezer(fr, kind="fridge")
        self.inv.update_freezer(fr, kind="freezer", name="Cave")  # même type : pas d'erreur
        with self.assertRaises(InventoryError):
            self.inv.update_freezer(fr)

    def test_move_freezer_to_fridge_shortens_expiry(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        long_ = self.inv.add_item(name="steak", frozen_on=D, category="viande")
        short = self.inv.add_item(name="glace", frozen_on=D, category="glaces", expires_on="2026-12-16")
        for i in (long_, short):
            self.inv.move_item(i, fr, today=D)
        self.assertEqual(self.inv.item(long_)["expires_on"], "2026-12-17")  # aujourd'hui + 2 j
        self.assertEqual(self.inv.item(short)["expires_on"], "2026-12-16")  # déjà plus court : conservée
        self.assertEqual(self.inv.item(long_)["frozen_on"], "2026-12-15")

    def test_move_fridge_to_freezer_restarts_from_today(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        i = self.inv.add_item(name="steak", frozen_on=date(2026, 12, 1), category="viande", freezer_id=fr)
        self.inv.move_item(i, self.f1, today=D)
        it = self.inv.item(i)
        self.assertEqual((it["frozen_on"], it["expires_on"]), ("2026-12-15", "2027-06-13"))  # + 180 j

    def test_same_kind_move_keeps_dates(self):
        f2 = self.inv.add_freezer("Congélateur 2")
        i = self.inv.add_item(name="steak", frozen_on=D, category="viande")
        before = dict(self.inv.item(i))
        self.inv.move_item(i, f2, today=date(2030, 1, 1))
        self.assertEqual((self.inv.item(i)["frozen_on"], self.inv.item(i)["expires_on"]), (before["frozen_on"], before["expires_on"]))

    def test_remove_freezer_and_location_recompute_across_kinds(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        a = self.inv.add_item(name="a", frozen_on=D, category="viande")
        self.inv.remove_freezer(self.f1, move_to_freezer_id=fr, today=D)
        self.assertEqual(self.inv.item(a)["expires_on"], "2026-12-17")
        f2 = self.inv.add_freezer("Congélateur 2")
        loc = self.inv.add_location(fr, "Étagère")
        b = self.inv.add_item(name="b", frozen_on=D, category="viande", freezer_id=fr, location_id=loc, expires_on="2026-12-20")
        self.inv.remove_location(loc, move_to_freezer_id=f2, today=D)
        self.assertEqual((self.inv.item(b)["frozen_on"], self.inv.item(b)["expires_on"]), ("2026-12-15", "2027-06-13"))

    def test_move_partial_splits_line(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        i = self.inv.add_item(name="steaks", frozen_on=D, category="viande", qty=3, brand="B", image="img")
        new = self.inv.move_item(i, fr, today=D, qty=1)
        self.assertNotEqual(new, i)
        self.assertEqual((self.inv.item(i)["qty"], self.inv.item(i)["freezer_id"], self.inv.item(i)["expires_on"]), (2, self.f1, "2027-06-13"))
        moved = self.inv.item(new)
        self.assertEqual((moved["qty"], moved["freezer_id"], moved["expires_on"], moved["brand"], moved["image"]), (1, fr, "2026-12-17", "B", "img"))
        self.assertEqual(len(self.inv.data["items"]), 2)

    def test_move_qty_rules(self):
        f2 = self.inv.add_freezer("Congélateur 2")
        i = self.inv.add_item(name="x", frozen_on=D, qty=2)
        self.assertEqual(self.inv.move_item(i, f2, qty=2), i)  # quantité entière : la ligne bouge, même id
        self.assertEqual((self.inv.item(i)["freezer_id"], len(self.inv.data["items"])), (f2, 1))
        for bad in (0, 3, True, "1"):
            with self.assertRaises(InventoryError):
                self.inv.move_item(i, self.f1, qty=bad)
        with self.assertRaises(InventoryError):
            self.inv.move_item(i, f2, qty=1)  # déjà à cet emplacement : une séparation ne changerait rien

    def test_identical_lines_are_merged_on_add(self):
        a = self.inv.add_item(name="steak", frozen_on=D, category="viande", qty=2)
        b = self.inv.add_item(name="steak", frozen_on=D, category="viande", qty=3)
        self.assertEqual(b, a)  # l'id conservé est celui de la ligne existante
        self.assertEqual((len(self.inv.data["items"]), self.inv.item(a)["qty"]), (1, 5))
        self.assertEqual([e["item_id"] for e in self.inv.history()], [a, a])  # le journal pointe vers la ligne conservée
        self.inv.add_item(name="steak", frozen_on=D, category="viande", expires_on="2027-01-01")  # autre expiration : ligne distincte
        self.inv.add_item(name="steak", frozen_on=D, category="viande", brand="X")
        self.assertEqual(len(self.inv.data["items"]), 3)

    def test_partial_move_back_merges(self):
        f2 = self.inv.add_freezer("Congélateur 2")
        i = self.inv.add_item(name="x", frozen_on=D, qty=3)
        part = self.inv.move_item(i, f2, qty=1)
        self.assertEqual(self.inv.move_item(part, self.f1), i)  # retour : fusion dans la ligne d'origine
        self.assertEqual([(x["id"], x["qty"]) for x in self.inv.data["items"]], [(i, 3)])

    def test_undo_recreated_line_merges_into_twin(self):
        f2 = self.inv.add_freezer("Congélateur 2")
        i = self.inv.add_item(name="x", frozen_on=D, qty=3)
        p = self.inv.move_item(i, f2, qty=1)
        _, ev = self.inv.consume_item(p, 1)  # la ligne p est vidée donc supprimée
        p2 = self.inv.move_item(i, f2, qty=1)  # une nouvelle ligne identique à p existe
        self.inv.undo_consume(ev)  # p est recréée puis fusionnée dans p2
        self.assertEqual([(x["id"], x["qty"], x["freezer_id"]) for x in self.inv.data["items"]], [(i, 1, self.f1), (p2, 2, f2)])

    def test_remove_freezer_merges_moved_lines(self):
        f2 = self.inv.add_freezer("Congélateur 2")
        self.inv.add_item(name="x", frozen_on=D, qty=1, freezer_id=f2)
        self.inv.add_item(name="x", frozen_on=D, qty=2)
        self.inv.remove_freezer(self.f1, move_to_freezer_id=f2)
        self.assertEqual([(i["qty"], i["freezer_id"]) for i in self.inv.data["items"]], [(3, f2)])

    def test_existing_duplicates_merged_on_load(self):
        a = self.inv.add_item(name="x", frozen_on=D, qty=1)
        self.inv.data["items"].append({**self.inv.item(a), "id": "dup", "qty": 4})
        inv2 = Inventory(json.loads(json.dumps(self.inv.data)))
        self.assertEqual([(i["id"], i["qty"]) for i in inv2.data["items"]], [("dup", 5)])

    def test_merge_tolerates_old_items_without_optional_fields(self):
        a = self.inv.add_item(name="x", frozen_on=D, qty=1)
        old = {k: v for k, v in self.inv.item(a).items() if k not in ("unit", "brand", "image")}  # ancien format
        self.inv.data["items"].append({**old, "id": "old", "qty": 2})
        inv2 = Inventory(json.loads(json.dumps(self.inv.data)))  # ne doit pas lever KeyError
        self.assertEqual([i["qty"] for i in inv2.data["items"]], [3])

    def test_thawed_flag_and_merge(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        i = self.inv.add_item(name="x", frozen_on=D, qty=1)
        self.assertFalse(self.inv.item(i).get("thawed"))
        self.inv.move_item(i, fr, today=D)
        self.assertTrue(self.inv.item(i)["thawed"])
        self.inv.move_item(i, self.f1, today=D)  # recongélation : le drapeau reste
        it = self.inv.item(i)
        self.assertTrue(it["thawed"])
        self.inv.add_item(name="x", frozen_on=D, qty=1, expires_on=it["expires_on"])  # jamais décongelé : ne fusionne pas
        self.assertEqual(len(self.inv.data["items"]), 2)

    def test_stats_threshold_by_kind(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        self.inv.add_item(name="f5", frozen_on=D, expires_on="2026-12-20")  # congélateur, dans 5 j, seuil 7 : bientôt
        self.inv.add_item(name="r3", frozen_on=D, expires_on="2026-12-18", freezer_id=fr)  # frigo, dans 3 j : pas encore
        self.inv.add_item(name="r2", frozen_on=D, expires_on="2026-12-17", freezer_id=fr)  # frigo, dans 2 j : bientôt
        st = self.inv.stats(D, 7)
        self.assertEqual((st["total"], st["soon"], st["expired"]), (3, 2, 0))
        self.assertEqual([(f["kind"], f["soon"]) for f in st["freezers"]], [("freezer", 1), ("fridge", 1)])

    def test_roundtrip_keeps_fridge_data(self):
        fr = self.inv.add_freezer("Frigo", "fridge")
        self.inv.set_category_duration("viande", 5, "fridge")
        inv2 = Inventory(json.loads(json.dumps(self.inv.data)))
        self.assertEqual((inv2.kind_of(fr), inv2.duration("viande", "fridge")), ("fridge", 5))


    # --- unités entamées (left, en quarts) ---
    def _lines(self):
        return sorted(((x["qty"], x.get("left")) for x in self.inv.data["items"]), key=lambda t: (t[0], t[1] or 0))

    def test_portion_on_single_unit_keeps_id(self):
        i = self.inv.add_item(name="pois", frozen_on=D, qty=1)
        self.inv.consume_item(i, portion=1)
        self.assertEqual((self.inv.item(i)["qty"], self.inv.item(i)["left"]), (1, 3))
        self.assertEqual(self.inv.history()[0]["portion"], 1)

    def test_portion_on_many_units_splits_line(self):
        i = self.inv.add_item(name="pois", frozen_on=D, qty=3)
        rest, ev = self.inv.consume_item(i, portion=2)
        self.assertEqual(rest, 2)
        self.assertEqual(self._lines(), [(1, 2), (2, None)])
        ev_item = self.inv.history()[0]["item_id"]
        self.assertNotEqual(ev_item, i)  # l'événement vise la ligne entamée
        self.assertEqual(self.inv.item(ev_item)["left"], 2)

    def test_portions_until_empty_removes_line_and_logs_portion(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        self.inv.consume_item(i, portion=3)
        self.inv.consume_item(i, portion=1)
        self.assertEqual(self.inv.data["items"], [])
        self.assertEqual([e.get("portion") for e in self.inv.history()[:2]], [1, 3])

    def test_portion_refused_cases(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        for bad in (0, 4, True, 1.5):
            with self.assertRaises(InventoryError):
                self.inv.consume_item(i, portion=bad)
        with self.assertRaises(InventoryError):
            self.inv.consume_item(i, amount=2, portion=1)
        self.inv.consume_item(i, portion=3)  # reste 1/4
        with self.assertRaises(InventoryError):
            self.inv.consume_item(i, portion=2)
        with self.assertRaises(InventoryError):
            self.inv.consume_item(i, amount=2)

    def test_amount_one_on_started_line_finishes_it(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        self.inv.consume_item(i, portion=1)
        rest, _ = self.inv.consume_item(i)
        self.assertEqual(rest, 0)
        self.assertEqual(self.inv.history()[0]["portion"], 3)  # le reste réellement consommé, pas « 1 sachet »

    def test_started_lines_never_merge(self):
        a = self.inv.add_item(name="pois", frozen_on=D, qty=2)
        self.inv.consume_item(a, portion=1)
        self.inv.consume_item(a, portion=1)
        self.assertEqual(sum(1 for x in self.inv.data["items"] if x.get("left") == 3), 2)
        self.assertEqual(len(self.inv.data["items"]), 2)
        self.inv.add_item(name="pois", frozen_on=D, qty=1)  # une unité pleine ne rejoint pas une entamée
        self.assertEqual(self._lines(), [(1, None), (1, 3), (1, 3)])

    def test_started_lines_not_merged_on_load(self):
        a = self.inv.add_item(name="pois", frozen_on=D, qty=1, left=2)
        self.inv.data["items"].append({**self.inv.item(a), "id": "dup"})
        inv2 = Inventory(json.loads(json.dumps(self.inv.data)))
        self.assertEqual(len(inv2.data["items"]), 2)

    def test_undo_portion_merges_back_into_origin(self):
        i = self.inv.add_item(name="pois", frozen_on=D, qty=3)
        _, ev = self.inv.consume_item(i, portion=1)
        self.inv.undo_consume(ev)
        self.assertEqual([(x["id"], x["qty"], x.get("left")) for x in self.inv.data["items"]], [(i, 3, None)])
        self.assertEqual([e["event"] for e in self.inv.history()], ["added"])

    def test_undo_portion_on_same_line_restores_left(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        _, e1 = self.inv.consume_item(i, portion=1)
        _, e2 = self.inv.consume_item(i, portion=2)
        self.inv.undo_consume(e2)
        self.assertEqual(self.inv.item(i)["left"], 3)
        self.inv.undo_consume(e1)
        self.assertNotIn("left", self.inv.item(i))

    def test_undo_finish_recreates_started_line_in_reverse_order(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        _, e1 = self.inv.consume_item(i, portion=1)
        _, e2 = self.inv.consume_item(i)  # finit les 3/4 restants
        self.assertEqual(self.inv.data["items"], [])
        self.inv.undo_consume(e2)
        self.assertEqual((self.inv.item(i)["qty"], self.inv.item(i)["left"]), (1, 3))
        self.inv.undo_consume(e1)
        self.assertEqual((self.inv.item(i)["qty"], self.inv.item(i).get("left")), (1, None))

    def test_undo_portion_refused_when_it_would_overfill(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        _, ev = self.inv.consume_item(i, portion=1)
        self.inv.item(i)["left"] = 4  # état incohérent forgé : « 4 quarts » alors que 1 a été pris
        with self.assertRaises(InventoryError):
            self.inv.undo_consume(ev)

    def test_started_line_quantity_locked(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        self.inv.consume_item(i, portion=1)
        with self.assertRaises(InventoryError):
            self.inv.update_item(i, qty=2)
        self.inv.update_item(i, qty=1, name="petits pois")  # qty 1 : accepté (le panneau l'envoie toujours)
        with self.assertRaises(InventoryError):
            self.inv.add_item(name="x", frozen_on=D, qty=2, left=2)
        with self.assertRaises(InventoryError):
            self.inv.add_item(name="x", frozen_on=D, left=4)

    def test_update_left_adjusts_and_logs(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        self.inv.consume_item(i, portion=3)  # reste 1/4
        self.inv.update_item(i, qty=1, left=3)
        self.assertEqual(self.inv.item(i)["left"], 3)
        self.assertEqual((self.inv.history()[0]["event"], self.inv.history()[0]["portion"]), ("adjusted", 2))
        self.inv.update_item(i, left=3)  # inchangé : pas d'événement
        self.assertEqual(self.inv.history()[0]["event"], "adjusted")
        self.assertEqual(len([e for e in self.inv.history() if e["event"] == "adjusted"]), 1)
        for bad in (0, 4, True):
            with self.assertRaises(InventoryError):
                self.inv.update_item(i, left=bad)
        j = self.inv.add_item(name="pois", frozen_on=D, qty=2)
        with self.assertRaises(InventoryError):
            self.inv.update_item(j, left=2)  # une ligne de plusieurs unités ne peut pas être entamée par édition

    def test_remove_started_and_readd_keeps_fraction(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        self.inv.consume_item(i, portion=1)
        self.inv.remove_item(i)
        self.assertEqual(self.inv.history()[0]["portion"], 3)
        j = self.inv.add_item(name="pois", frozen_on=D, left=3)  # annulation d'une suppression côté panneau
        self.assertEqual(self.inv.item(j)["left"], 3)

    def test_move_started_line_keeps_left(self):
        f2 = self.inv.add_freezer("Congélateur 2")
        i = self.inv.add_item(name="pois", frozen_on=D, qty=2)
        _, _ = self.inv.consume_item(i, portion=1)
        p = self.inv.history()[0]["item_id"]
        self.assertEqual(self.inv.move_item(p, f2), p)
        self.assertEqual(self.inv.item(p)["left"], 3)

    def test_roundtrip_keeps_left(self):
        i = self.inv.add_item(name="pois", frozen_on=D)
        self.inv.consume_item(i, portion=2)
        inv2 = Inventory(json.loads(json.dumps(self.inv.data)))
        self.assertEqual(inv2.item(i)["left"], 2)


class VersionTest(unittest.TestCase):
    def test_const_version_matches_manifest(self):
        import json, re
        base = pathlib.Path(__file__).parent.parent / "custom_components/fridge_manager"
        const = re.search(r'VERSION = "([^"]+)"', (base / "const.py").read_text()).group(1)
        self.assertEqual(const, json.loads((base / "manifest.json").read_text())["version"])


if __name__ == "__main__":
    unittest.main()
