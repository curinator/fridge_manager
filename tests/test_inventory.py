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

    def test_consume(self):
        i = self.inv.add_item(name="x", frozen_on=D, qty=2)
        self.assertEqual(self.inv.consume_item(i), 1)
        with self.assertRaises(InventoryError):
            self.inv.consume_item(i, 2)
        self.assertEqual(self.inv.consume_item(i), 0)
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

    def test_remove_location_with_items_refused(self):
        l = self.inv.add_location(self.f1, "t")
        self.inv.add_item(name="x", frozen_on=D, location_id=l)
        with self.assertRaises(InventoryError):
            self.inv.remove_location(l)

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
