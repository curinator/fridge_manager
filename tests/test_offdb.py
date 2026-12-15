import importlib.util
import os
import pathlib
import tempfile
import unittest

_p = pathlib.Path(__file__).parent.parent / "custom_components/fridge_manager/offdb.py"
_s = importlib.util.spec_from_file_location("offdb", _p)
offdb = importlib.util.module_from_spec(_s)
_s.loader.exec_module(offdb)

HEADER = ["code", "product_name", "brands", "quantity", "categories_tags", "countries_tags", "image_small_url", "extra"]


def tsv(*rows):
    return ["\t".join(r) + "\n" for r in (HEADER, *rows)]


ROWS = [
    ["1", "Épinards hachés", "Picard,Autre", "600 g", "en:frozen-foods,en:vegetables", "en:france,en:belgium", "http://i/1.jpg", ""],
    ["2", "Cordon bleu de dinde", "Marque", "2x100g", "en:meals,en:turkey", "en:france", "", ""],
    ["3", "Spinach", "UK", "", "en:vegetables", "en:united-kingdom", "", ""],  # hors France
    ["4", "", "NoName", "", "", "en:france", "", ""],  # sans nom
    ["1", "Doublon", "X", "", "", "en:france", "", ""],  # code en double ignoré
    ["5", "Glace vanille", "Ben", "500 ml", "en:ice-creams", "en:france", "", ""],
    ["6", "Court"],  # ligne tronquée
]


class OffDbTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "off.db")
        self.count = offdb.build_from_lines(tsv(*ROWS), self.db)

    def tearDown(self):
        self.dir.cleanup()

    def test_filter_and_dedup(self):
        self.assertEqual(self.count, 3)
        self.assertFalse(os.path.exists(self.db + ".tmp"))

    def test_search_ignores_accents_and_prefix(self):
        r = offdb.search(self.db, "epinard")
        self.assertEqual([x["name"] for x in r], ["Épinards hachés"])
        self.assertEqual(r[0]["category"], "legumes")
        self.assertEqual(r[0]["brand"], "Picard")

    def test_search_brand_and_multi_token(self):
        self.assertEqual(len(offdb.search(self.db, "dinde marque")), 1)

    def test_category_mapping(self):
        self.assertEqual(offdb.search(self.db, "cordon")[0]["category"], "volaille")
        self.assertEqual(offdb.search(self.db, "glace")[0]["category"], "glaces")
        self.assertEqual(offdb.category_from_tags(""), "autre")
        veg = "en:plant-based-foods,en:fruits-and-vegetables-based-foods,en:vegetables-based-foods,en:frozen-foods,en:vegetables,en:frozen-vegetables"
        fruit = "en:plant-based-foods,en:fruits-and-vegetables-based-foods,en:fruits-based-foods,en:fruits,en:apples,en:fresh-fruits"
        chicken = "en:meats-and-their-products,en:meats,en:chicken-and-its-products,en:poultries,en:chickens"
        self.assertEqual(offdb.category_from_tags(veg), "legumes")
        self.assertEqual(offdb.category_from_tags(fruit), "fruits")
        self.assertEqual(offdb.category_from_tags(chicken), "volaille")

    def test_hostile_query(self):
        self.assertEqual(offdb.search(self.db, "a"), [])
        for q in ['"', "*", "a OR b NEAR(c)", "name:x", "   ", ""]:
            offdb.search(self.db, q)  # ne doit pas lever

    def test_missing_db(self):
        self.assertEqual(offdb.search(os.path.join(self.dir.name, "nope.db"), "x"), [])
        self.assertEqual(offdb.status(os.path.join(self.dir.name, "nope.db"))["state"], "missing")

    def test_status(self):
        st = offdb.status(self.db)
        self.assertEqual((st["state"], st["count"]), ("ready", 3))

    def test_failed_build_keeps_previous_db(self):
        with self.assertRaises(ValueError):
            offdb.build_from_lines(["pas\tle\tbon\tentete\n"], self.db)  # colonnes manquantes
        self.assertEqual(offdb.status(self.db)["count"], 3)
        self.assertFalse(os.path.exists(self.db + ".tmp"))


if __name__ == "__main__":
    unittest.main()
