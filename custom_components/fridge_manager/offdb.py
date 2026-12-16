"""Base Open Food Facts locale (SQLite FTS5), sans dépendance Home Assistant.

Données © Open Food Facts contributors, licence ODbL (https://world.openfoodfacts.org/legal).
"""
from __future__ import annotations

import csv
import gzip
import io
import os
import re
import shutil
import sqlite3
import unicodedata
import urllib.request
from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
from typing import Any

CSV_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
USER_AGENT = "FridgeManager/0.1.0"  # OFF demande « app/version (contact/URL) » : à compléter avec l'URL du dépôt
MIN_FREE_BYTES = 1_000_000_000
_COLUMNS = ("code", "product_name", "brands", "quantity", "categories_tags", "countries_tags", "image_small_url")

# Premier motif trouvé gagne : du plus spécifique au plus général (sous-chaînes des tags OFF).
_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("glaces", ("ice-cream", "sorbet", "glace")),
    ("volaille", ("poultr", "chicken", "turkey", "poulet", "dinde", "duck")),
    ("poisson", ("fish", "seafood", "salmon", "tuna", "poisson", "shrimp", "crustac")),
    ("viande", ("meat", "beef", "pork", "veal", "lamb", "viande", "sausage", "ham", "boeuf", "porc")),
    ("plats_cuisines", ("meals", "prepared", "pizza", "lasagn", "plats-prepares", "soups", "soupe", "ready-meal")),
    ("pain", ("bread", "pain", "baguette", "viennoiserie", "pastr")),
    ("produits_laitiers", ("dairies", "dairy", "cheese", "yogurt", "milk", "fromage", "lait", "cream", "butter")),
    ("fruits", ("fruit", "berries", "berry")),
    ("legumes", ("vegetable", "legume", "potato", "spinach", "peas", "beans")),
)


def category_from_tags(tags: str) -> str:
    # Le tag composite « fruits-and-vegetables-based-foods » est commun aux fruits ET aux légumes : on l'ignore.
    t = (tags or "").lower().replace("fruits-and-vegetables-based-foods", "")
    for category, needles in _CATEGORY_RULES:
        if any(n in t for n in needles):
            return category
    return "autre"


def _init_db(con: sqlite3.Connection) -> None:
    con.execute("create table p(code text primary key, name text, brand text, qty text, cat text, img text)")
    con.execute(
        "create virtual table s using fts5(name, brand, content='p', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2')"
    )


def build_from_lines(lines: Iterable[str], db_path: str) -> int:
    """Construit la base depuis un CSV tabulé (en-tête inclus) ; remplace db_path atomiquement. Retourne le nombre de produits."""
    csv.field_size_limit(10**9)
    tmp = db_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    try:
        # Fichier jetable, remplacé atomiquement à la fin : pas de journal ni de fsync (gros gain sur eMMC / volumes montés).
        con.execute("pragma journal_mode=off")
        con.execute("pragma synchronous=off")
        con.execute("pragma cache_size=-65536")
        _init_db(con)
        reader = csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = next(reader)
        ix = [header.index(c) for c in _COLUMNS]
        i_code, i_name, i_brand, i_qty, i_cat, i_country, i_img = ix
        batch: list[tuple[str, ...]] = []
        for row in reader:
            try:
                if "en:france" not in row[i_country] or not row[i_name] or not row[i_code]:
                    continue
                batch.append((row[i_code], row[i_name], row[i_brand], row[i_qty], row[i_cat], row[i_img]))
            except IndexError:  # ligne tronquée
                continue
            if len(batch) >= 5000:
                con.executemany("insert or ignore into p values(?,?,?,?,?,?)", batch)
                batch.clear()
        con.executemany("insert or ignore into p values(?,?,?,?,?,?)", batch)
        con.execute("insert into s(rowid, name, brand) select rowid, name, brand from p")
        count = con.execute("select count(*) from p").fetchone()[0]
        con.commit()
    except BaseException:
        con.close()
        os.remove(tmp)
        raise
    con.close()
    os.replace(tmp, db_path)
    return count


def _download_lines(url: str) -> Iterator[str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp, gzip.GzipFile(fileobj=resp) as gz:
        yield from io.TextIOWrapper(gz, encoding="utf-8", errors="replace", newline="\n")


def build_db(db_path: str, url: str = CSV_URL) -> int:
    """Télécharge en flux (rien d'autre que la base n'est écrit sur disque) et construit la base. Bloquant : exécuter dans un thread."""
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    if shutil.disk_usage(os.path.dirname(db_path) or ".").free < MIN_FREE_BYTES:
        raise OSError("espace disque insuffisant (>= 1 Go libre requis)")
    return build_from_lines(_download_lines(url), db_path)


def search(db_path: str, query: str, limit: int = 20) -> list[dict[str, Any]]:
    tokens = [t for t in re.findall(r"\w+", query.lower()) if len(t) >= 2][:6]  # 1 caractère = scan de toute la base (~600 ms)
    if not tokens or not os.path.exists(db_path):
        return []
    match = " ".join(f'"{t}"*' for t in tokens)  # tokens alphanumériques uniquement : pas d'injection FTS
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "select p.code, p.name, p.brand, p.qty, p.cat, p.img from s join p on p.rowid = s.rowid "
            "where s match ? order by rank limit ?",
            (match, max(1, min(limit, 50)) * 10),  # sur-échantillonnage : les doublons sont retirés ci-dessous
        ).fetchall()
    finally:
        con.close()
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for c, n, b, q, t, i in rows:
        brand = b.split(",")[0].strip()
        key = (n.strip().lower(), brand.lower(), q.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        out.append({"code": c, "name": n, "brand": brand, "quantity": q, "category": category_from_tags(t), "image": i})
        if len(out) >= max(1, min(limit, 50)):
            break
    # Tri alphabétique (sans accents ni casse) appliqué après la sélection par pertinence (rank)
    out.sort(key=lambda r: unicodedata.normalize("NFD", r["name"]).encode("ascii", "ignore").decode().casefold())
    return out


def status(db_path: str) -> dict[str, Any]:
    if not os.path.exists(db_path):
        return {"state": "missing", "count": 0, "updated": None}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        # max(rowid) = nombre de produits (table sans suppression) ; count(*) prenait ~18 s à froid sur 1,2 M de lignes
        count = con.execute("select coalesce(max(rowid), 0) from p").fetchone()[0]
    finally:
        con.close()
    updated = datetime.fromtimestamp(os.path.getmtime(db_path), timezone.utc).isoformat()
    return {"state": "ready", "count": count, "updated": updated}
