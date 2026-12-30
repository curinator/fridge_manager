import importlib.util
import os
import pathlib
import tempfile
import unittest

_p = pathlib.Path(__file__).parent.parent / "custom_components/fridge_manager/offdb.py"
_s = importlib.util.spec_from_file_location("offdb", _p)
offdb = importlib.util.module_from_spec(_s)
_s.loader.exec_module(offdb)

HEADER = ["code", "product_name", "brands", "quantity", "categories_tags", "countries_tags", "image_small_url", "generic_name", "unique_scans_n", "stores", "extra"]


def tsv(*rows):
    return ["\t".join(r) + "\n" for r in (HEADER, *rows)]


ROWS = [
    ["1", "Épinards hachés", "Picard,Autre", "600 g", "en:frozen-foods,en:vegetables", "en:france,en:belgium", "http://i/1.jpg", "Épinards surgelés", "120", "Picard,Auchan", ""],
    ["2", "Cordon bleu de dinde", "Marque", "2x100g", "en:meals,en:turkey", "en:france", "http://i/2.jpg", "", "", "", ""],
    ["3", "Spinach", "UK", "", "en:vegetables", "en:united-kingdom", "", "", "", "", ""],  # hors France
    ["4", "", "NoName", "", "", "en:france", "", "", "", "", ""],  # sans nom
    ["1", "Doublon", "X", "", "", "en:france", "", "", "", "", ""],  # code en double ignoré
    ["5", "Glace vanille", "Ben", "500 ml", "en:ice-creams", "en:france", "", "", "30", "", ""],  # incomplète mais populaire
    ["6", "Court"],  # ligne tronquée
]


class OffDbTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "off.db")
        self.count = offdb.build_from_lines(tsv(*ROWS), self.db)

    def tearDown(self):
        offdb._close_shared()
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

    def test_search_after_rebuild_sees_new_data(self):
        self.assertTrue(offdb.search(self.db, "épinards"))  # ouvre la connexion partagée
        offdb.build_from_lines(tsv(["9", "Yaourt nature", "Danone", "4x125g", "en:dairies", "en:france", "http://i/9.jpg", "", "50", "", ""]), self.db)
        self.assertEqual(offdb.search(self.db, "épinards"), [])
        self.assertEqual([r["name"] for r in offdb.search(self.db, "yaourt")], ["Yaourt nature"])

    def test_name_match_before_generic_match(self):
        rows = [
            ["1", "Croque Campagne", "Herta", "200 g", "", "en:france", "i", "Croque au jambon", "500", "", ""],
            ["2", "Jambon blanc", "Herta", "140 g", "", "en:france", "i", "", "10", "", ""],
        ]
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "o.db")
            offdb.build_from_lines(tsv(*rows), db)
            self.assertEqual(offdb.search(db, "jambon herta", limit=1)[0]["name"], "Jambon blanc")
            self.assertEqual([r["name"] for r in offdb.search(db, "jambon herta")], ["Jambon blanc", "Croque Campagne"])  # pertinence avant l'alphabet
            offdb._close_shared()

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




class OffDbRankingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "off.db")

    def tearDown(self):
        self.dir.cleanup()

    def build(self, *rows):
        return offdb.build_from_lines(tsv(*rows), self.db)

    def row(self, code, name, brand="", qty="", scans="", img="", cat="en:meats,en:hams,en:cooked-hams", generic="", stores=""):
        return [code, name, brand, qty, cat, "en:france", img, generic, scans, stores, ""]

    def test_popular_before_complete(self):
        self.build(
            self.row("1", "Jambon blanc", "Herta", "4 tranches", img="http://i/1.jpg"),  # complète
            self.row("2", "Jambon de Paris", "Fleury Michon", "", scans="900"),  # incomplète mais populaire
            self.row("3", "Jambon sec", "Aoste", "", scans="25"),  # moins populaire
        )
        # la sélection (limit) suit popularité > complétude ; l'affichage est ensuite alphabétique
        self.assertEqual([r["code"] for r in offdb.search(self.db, "jambon", limit=2)], ["2", "3"])  # la complète (scans 0) passe après les deux populaires
        self.assertEqual([r["code"] for r in offdb.search(self.db, "jambon")], ["1", "2", "3"])

    def test_import_filters_incomplete_unless_popular(self):
        n = self.build(
            self.row("1", "Complet", "M", "1 kg", img="http://i/1.jpg"),
            self.row("2", "Sans photo", "M", "1 kg"),
            self.row("3", "Sans marque", "", "1 kg", img="http://i/3.jpg"),
            self.row("4", "Sans quantité", "M", "", img="http://i/4.jpg"),
            self.row("5", "Populaire", "", "", scans=str(offdb.POPULAR_MIN_SCANS)),
            self.row("6", "Presque populaire", "", "", scans=str(offdb.POPULAR_MIN_SCANS - 1)),
        )
        self.assertEqual(n, 2)

    def test_progress_callback(self):
        calls = []
        offdb.build_from_lines(tsv(self.row("1", "Jambon", "H", "1 kg", img="http://i/1.jpg")), self.db, lambda ph, k: calls.append((ph, k)))
        self.assertEqual(calls, [("index", 1)])

    def test_same_name_and_brand_merged_with_quantities(self):
        i = "http://i/x.jpg"
        self.build(
            self.row("1", "Jambon", "Herta", "120 g", img=i),
            self.row("2", "jambon", "Herta", "240 g", img=i),
            self.row("3", "Jambon", "Herta", "120 g", img=i),
            self.row("4", "Jambon", "Autre", "1 kg", img=i),
        )
        r = {(x["brand"]): x for x in offdb.search(self.db, "jambon")}
        self.assertEqual(len(r), 2)
        self.assertEqual(sorted(r["Herta"]["quantities"]), ["120 g", "240 g"])

    def test_extra_fields(self):
        self.build(self.row("1", "Jambon", "Herta", "1 kg", img="http://i/1.jpg", generic="Jambon blanc supérieur", stores="Carrefour,Auchan", cat="fr:viandes,fr:jambons-blancs"))
        r = offdb.search(self.db, "jambon")[0]
        self.assertEqual((r["generic"], r["store"], r["subcategory"]), ("Jambon blanc supérieur", "Carrefour", "Jambons blancs"))
        self.assertEqual(len(offdb.search(self.db, "superieur")), 1)  # generic_name indexé

    def test_status_empty_file(self):
        open(self.db, "wb").close()
        self.assertEqual(offdb.status(self.db)["state"], "missing")


class OffLookupTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.dir.name, "off.db")
        offdb.build_from_lines(tsv(["3017620422003", "Pâte à tartiner", "Nutella,Ferrero", "400 g", "en:spreads", "en:france", "http://i/n.jpg", "", "500", "", ""]), self.db)

    def tearDown(self):
        offdb._close_shared()
        self.dir.cleanup()

    def test_lookup_known_code(self):
        r = offdb.lookup(self.db, "3017620422003")
        self.assertEqual((r["name"], r["brand"], r["code"]), ("Pâte à tartiner", "Nutella", "3017620422003"))
        self.assertEqual(r, offdb.search(self.db, "tartiner")[0])

    def test_lookup_unknown_invalid_or_missing_db(self):
        self.assertIsNone(offdb.lookup(self.db, "3017620422004"))
        self.assertIsNone(offdb.lookup(self.db, "1' or '1'='1"))
        self.assertIsNone(offdb.lookup(self.db, "123"))
        self.assertIsNone(offdb.lookup(os.path.join(self.dir.name, "none.db"), "3017620422003"))


if __name__ == "__main__":
    unittest.main()
