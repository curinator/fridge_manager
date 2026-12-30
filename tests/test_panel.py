"""Test de rendu du panneau : chaque vue se rend sans exception, sans bouton icône anonyme ni glyphe texte.

Lance Chrome/Chromium headless sur tests/panel_harness.html ; ignoré si aucun navigateur n'est trouvé.
"""
import functools
import http.server
import json
import pathlib
import re
import shutil
import subprocess
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATES = ["google-chrome", "chromium", "chrome", "chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
CHROME = next((c for c in CANDIDATES if shutil.which(c) or pathlib.Path(c).exists()), None)


@unittest.skipUnless(CHROME, "Chrome/Chromium introuvable")
class PanelRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        handler = functools.partial(Quiet, directory=str(ROOT))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{cls.srv.server_address[1]}/tests/panel_harness.html"
        dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--virtual-time-budget=5000", "--dump-dom", url], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"RESULT(.*?)END", dom, re.S)
        if not m:
            raise AssertionError("le harnais n'a produit aucun résultat (erreur JS au chargement)")
        cls.res = {r["name"]: r for r in json.loads(m.group(1).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))}

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_toutes_les_vues_se_rendent(self):
        for r in self.res.values():
            self.assertTrue(r["ok"], f"{r['name']} : {r['err']}")
            self.assertFalse(r.get("empty"), f"{r['name']} : contenu vide")

    def test_boutons_icone_ont_un_nom_accessible(self):
        for r in self.res.values():
            self.assertEqual(r["noLabel"], 0, f"{r['name']} : bouton sans texte ni aria-label")

    def test_pas_de_glyphe_texte_pour_les_icones(self):
        for r in self.res.values():
            self.assertEqual(r.get("glyphs", 0), 0, f"{r['name']} : glyphe texte restant")

    def test_puces_bientot_et_perime_ont_une_icone(self):
        self.assertGreaterEqual(self.res["list"]["chipIcons"], 2)  # « dans 2 j » (frigo, seuil 3 j) et « périmé »

    def test_filtre_et_etats_vides(self):
        self.assertIn("Steak", self.res["list-filtre"]["text"])
        self.assertNotIn("Glace", self.res["list-filtre"]["text"])
        self.assertIn("Aucun résultat", self.res["list-sans-resultat"]["text"])
        self.assertTrue(self.res["list-vide"]["hasAction"], "état vide sans bouton d'ajout")


if __name__ == "__main__":
    unittest.main()
