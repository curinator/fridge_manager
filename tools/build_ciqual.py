"""Régénère custom_components/fridge_manager/ciqual.json : fruits et légumes frais de la table Ciqual.

Usage : python3 tools/build_ciqual.py [alim.xml]   (sans argument : télécharge la version épinglée sur Zenodo)
Données © Anses, Table Ciqual 2025, licence CC BY 4.0 (https://zenodo.org/records/17550133).
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

URL = "https://zenodo.org/api/records/17550133/files/alim_2025_11_03.xml/content"
OUT = Path(__file__).parent.parent / "custom_components/fridge_manager/ciqual.json"
CATEGORY = {"0201": "legumes", "0202": "legumes", "0203": "legumes", "0204": "fruits"}  # sous-groupes Ciqual
RAW = re.compile(r"\b(cru|crue|crus|crues)\b", re.I)  # produit frais : le libellé Ciqual dit « cru »
SKIP = re.compile(r"surgel|appert|séch|jus|compote|confit|prélev|purée|conserve|sirop|déshydrat|tapioca|cuit|bouilli|sauté|poêlé|rôti|frit|grillé|étuvé", re.I)
# Premier motif trouvé gagne (du plus spécifique au plus général). Emoji Unicode <= 13 pour s'afficher sur les appareils anciens.
EMOJI = tuple(
    (re.compile(rf"\b({pat})\b", re.I), e)  # \b final : « poire » ne doit pas attraper « poireau »
    for pat, e in (
        ("salade de fruits", ""), ("pomme de terre", "🥔"), ("patate", "🥔"), ("pomme granny", "🍏"), ("pomme", "🍎"), ("tomate", "🍅"), ("poivron", "🫑"),
        ("piment", "🌶️"), ("champignon", "🍄"), ("courgette|concombre", "🥒"), ("potimarron|potiron|citrouille|courge", "🎃"),
        ("chou romanesco|brocoli", "🥦"), ("chou|laitue|salade|épinard|blette|bette|roquette|mâche|endive|chicorée|scarole|batavia|cresson|oseille|pourpier|pissenlit", "🥬"),
        ("oignon|échalote", "🧅"), ("carotte", "🥕"), ("aubergine", "🍆"), ("avocat", "🥑"), ("haricot|pois|fève|graine germée", "🌱"),
        ("orange|clémentine|mandarine|kumquat|pomelo|pamplemousse", "🍊"), ("citron", "🍋"), ("banane", "🍌"), ("pastèque", "🍉"),
        ("raisin", "🍇"), ("fraise", "🍓"), ("myrtille", "🫐"), ("melon", "🍈"), ("cerise|griotte|ceriser", "🍒"),
        ("pêche|nectarine|brugnon|abricot", "🍑"), ("mangue", "🥭"), ("ananas", "🍍"), ("kiwi", "🥝"), ("poire", "🍐"),
    )
)


def emoji_for(name: str) -> str:
    return next((e for rx, e in EMOJI if rx.search(name)), "")


def build(xml_path: str) -> list[dict[str, str]]:
    text = lambda e, k: (e.findtext(k) or "").strip()
    out: dict[str, dict[str, str]] = {}
    for e in ET.parse(xml_path).getroot():
        cat, full = CATEGORY.get(text(e, "alim_ssgrp_code")), text(e, "alim_nom_fr")
        if not cat or not RAW.search(full) or SKIP.search(full):
            continue
        name = re.sub(r"\s*\([^)]{25,}\)", "", full.split(",")[0]).strip()  # « Pomme, chair et peau, crue » -> « Pomme »
        if RAW.search(name):  # « Fruit cru (aliment moyen) » : pas de nom exploitable
            continue
        row = {"code": text(e, "alim_code"), "name": name, "category": cat}
        if em := emoji_for(name):
            row["emoji"] = em
        out.setdefault(name.casefold(), row)  # première variante gagne
    return sorted(out.values(), key=lambda x: x["name"].casefold())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        src = sys.argv[1] if len(sys.argv) > 1 else urllib.request.urlretrieve(URL, f"{tmp}/alim.xml")[0]
        rows = build(src)
    OUT.write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n", encoding="utf-8")
    print(f"{len(rows)} aliments -> {OUT}")
