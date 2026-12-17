import importlib.util
import pathlib
import tempfile
import unittest

_root = pathlib.Path(__file__).parent.parent


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, _root / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ciqual = _load("ciqual", "custom_components/fridge_manager/ciqual.py")
build = _load("build_ciqual", "tools/build_ciqual.py")

XML = """<TABLE>
{}
</TABLE>"""
ALIM = "<ALIM><alim_code> {} </alim_code><alim_nom_fr> {} </alim_nom_fr><alim_ssgrp_code> {} </alim_ssgrp_code></ALIM>"


class CiqualTest(unittest.TestCase):
    def test_search_accents_prefix_and_rank(self):
        names = [r["name"] for r in ciqual.search("pomme", limit=50)]
        self.assertEqual(names[0], "Pomme")  # nom le plus court en premier
        self.assertIn("Pomme de terre", names)
        r = ciqual.search("epinard")
        self.assertEqual((r[0]["name"], r[0]["category"]), ("Épinard", "legumes"))
        self.assertEqual(ciqual.search("pomme terre")[0]["name"], "Pomme de terre")

    def test_short_or_empty_query_and_limit(self):
        self.assertEqual(ciqual.search(""), [])
        self.assertEqual(ciqual.search("p"), [])
        self.assertLessEqual(len(ciqual.search("ch", limit=3)), 3)

    def test_shape_matches_off_results(self):
        r = ciqual.search("fraise")[0]
        self.assertEqual({"code", "name", "brand", "quantity", "quantities", "category", "image", "generic", "store", "subcategory"}, set(r))
        self.assertEqual(r["category"], "fruits")

    def test_emoji_image(self):
        img = ciqual.search("tomate cer")[0]["image"]
        self.assertTrue(img.startswith("data:image/svg+xml,%3Csvg"))
        self.assertIn("%F0%9F%8D%85", img)  # 🍅
        self.assertEqual(ciqual.search("artichaut")[0]["image"], "")  # pas d'emoji : l'icône de catégorie prend le relais
        self.assertEqual(build.emoji_for("Salade de fruits"), "")
        self.assertEqual(build.emoji_for("Salade verte"), "🥬")
        self.assertEqual(build.emoji_for("Poireau"), "")  # pas la poire
        self.assertEqual(build.emoji_for("Poire Williams"), "🍐")
        self.assertEqual(build.emoji_for("Pomme de terre"), "🥔")
        self.assertEqual(build.emoji_for("Pomme Granny Smith"), "🍏")

    def test_search_with_skips_off_when_ciqual_only(self):
        calls = []
        off = lambda q: calls.append(q) or [{"name": "OFF"}]
        self.assertEqual([r["name"] for r in ciqual.search_with("fraise", off)][-1], "OFF")
        self.assertEqual(calls, ["fraise"])
        self.assertNotIn("OFF", [r["name"] for r in ciqual.search_with("fraise", off, ciqual_only=True)])
        self.assertEqual(calls, ["fraise"])  # OFF non appelé

    def test_categories_known(self):
        inv = _load("inventory", "custom_components/fridge_manager/inventory.py")
        for e, _ in ciqual._load(ciqual.PATH):
            self.assertIn(e["category"], inv.DEFAULT_DURATIONS)

    def test_build_keeps_raw_produce_only(self):
        rows = [
            ALIM.format(1, "Courgette, chair et peau, crue", "0201"),
            ALIM.format(2, "Courgette, cuite", "0201"),
            ALIM.format(3, "Courgette, chair et peau, surgelée, crue", "0201"),
            ALIM.format(4, "Pomme, chair et peau, crue", "0204"),
            ALIM.format(5, "Pomme Gala, chair sans peau, crue", "0204"),
            ALIM.format(6, "Fruit cru (aliment moyen)", "0204"),
            ALIM.format(7, "Poulet, cru", "0402"),  # hors fruits et légumes
        ]
        with tempfile.TemporaryDirectory() as tmp:
            xml = pathlib.Path(tmp) / "alim.xml"
            xml.write_text(XML.format("\n".join(rows)), encoding="utf-8")
            out = build.build(str(xml))
        self.assertEqual([(o["name"], o["category"]) for o in out], [("Courgette", "legumes"), ("Pomme", "fruits"), ("Pomme Gala", "fruits")])


if __name__ == "__main__":
    unittest.main()
