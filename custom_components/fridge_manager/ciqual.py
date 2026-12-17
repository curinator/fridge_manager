"""Aliments frais (fruits, légumes) de la table Ciqual, sans dépendance Home Assistant.

Données © Anses, Table Ciqual 2025, licence CC BY 4.0. Fichier généré par tools/build_ciqual.py.
"""
from __future__ import annotations

import functools
import json
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote
from typing import Any

PATH = Path(__file__).parent / "ciqual.json"


def _norm(text: str) -> str:
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().casefold()


@functools.cache
def _load(path: Path) -> list[tuple[dict[str, str], list[str]]]:
    return [(e, re.findall(r"\w+", _norm(e["name"]))) for e in json.loads(path.read_text(encoding="utf-8"))]


def _emoji_image(emoji: str) -> str:
    """Emoji rendu par la police du système, sous forme d'image SVG data: (aucun fichier tiers embarqué)."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text x="50" y="52" font-size="80" text-anchor="middle" dominant-baseline="central">{emoji}</text></svg>'
    return "data:image/svg+xml," + quote(svg)


def search(query: str, limit: int = 5, path: Path = PATH) -> list[dict[str, Any]]:
    """Même forme de résultat que offdb.search. Chaque mot de la requête doit préfixer un mot du nom."""
    toks = [t for t in re.findall(r"\w+", _norm(query)) if len(t) >= 2][:6]
    if not toks:
        return []
    hits = [
        (not words[0].startswith(toks[0]), len(e["name"]), _norm(e["name"]), e)  # nom commençant par la requête, puis le plus court
        for e, words in _load(path)
        if all(any(w.startswith(t) for w in words) for t in toks)
    ]
    hits.sort(key=lambda h: h[:3])
    return [
        {
            "code": f"ciqual:{e['code']}", "name": e["name"], "brand": "", "quantity": "", "quantities": [],
            "category": e["category"], "image": _emoji_image(e["emoji"]) if e.get("emoji") else "", "generic": "", "store": "", "subcategory": "Table Ciqual",
        }
        for *_, e in hits[:limit]
    ]


def search_with(query: str, off_search: Callable[[str], list[dict[str, Any]]], ciqual_only: bool = False) -> list[dict[str, Any]]:
    """Ciqual d'abord, puis la recherche OFF fournie (sauf `ciqual_only`)."""
    return search(query) + ([] if ciqual_only else off_search(query))
