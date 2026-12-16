import importlib.util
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


class VersionTest(unittest.TestCase):
    def test_const_version_matches_manifest(self):
        import json, re
        base = pathlib.Path(__file__).parent.parent / "custom_components/fridge_manager"
        const = re.search(r'VERSION = "([^"]+)"', (base / "const.py").read_text()).group(1)
        self.assertEqual(const, json.loads((base / "manifest.json").read_text())["version"])


if __name__ == "__main__":
    unittest.main()
