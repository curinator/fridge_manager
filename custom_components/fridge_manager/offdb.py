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
import threading
import unicodedata
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timezone
from typing import Any

CSV_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
USER_AGENT = "FridgeManager/0.1.0"  # OFF demande « app/version (contact/URL) » : à compléter avec l'URL du dépôt
MIN_FREE_BYTES = 1_000_000_000
_COLUMNS = ("code", "product_name", "brands", "quantity", "categories_tags", "countries_tags", "image_small_url", "generic_name", "unique_scans_n", "stores")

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


def _to_int(value: str) -> int:
    try:
        return int(float(value))
    except ValueError:
        return 0


def _subcategory(tags: str) -> str:
    """Catégorie OFF la plus précise (dernier tag, sans préfixe de langue) pour distinguer des produits de même nom."""
    last = next((t for t in reversed((tags or "").split(",")) if t.strip()), "")
    label = last.split(":", 1)[-1].replace("-", " ").strip()
    return label[:1].upper() + label[1:]


def _init_db(con: sqlite3.Connection) -> None:
    con.execute("create table p(code text primary key, name text, brand text, qty text, cat text, img text, generic text, scans integer, stores text)")
    # rk : score de tri (popularité, fiche complète) dans une table étroite de même rowid que p, pour trier sans lire les grosses lignes de p
    con.execute("create table rk(score integer)")
    con.execute(
        "create virtual table s using fts5(name, brand, generic, content='p', content_rowid='rowid', prefix='2 3', tokenize='unicode61 remove_diacritics 2')"
    )


# Fiche incomplète (marque, photo ou quantité manquante) : importée seulement si au moins POPULAR_MIN scans (≈ 1 500 fiches sur 1,2 M)
POPULAR_MIN_SCANS = 20


def build_from_lines(lines: Iterable[str], db_path: str, progress: Callable[[str, int], None] | None = None) -> int:
    """Construit la base depuis un CSV tabulé (en-tête inclus) ; remplace db_path atomiquement. Retourne le nombre de produits.
    progress(phase, retenus) est appelé pendant la lecture ("download") puis avant l'indexation ("index")."""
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
        i_code, i_name, i_brand, i_qty, i_cat, i_country, i_img, i_generic, i_scans, i_stores = ix
        batch: list[tuple[str, ...]] = []
        for row in reader:
            try:
                if "en:france" not in row[i_country] or not row[i_name] or not row[i_code]:
                    continue
                scans = _to_int(row[i_scans])
                if scans < POPULAR_MIN_SCANS and not (row[i_brand] and row[i_qty] and row[i_img]):
                    continue
                batch.append((row[i_code], row[i_name], row[i_brand], row[i_qty], row[i_cat], row[i_img], row[i_generic], scans, row[i_stores].split(",")[0].strip()))
            except IndexError:  # ligne tronquée
                continue
            if len(batch) >= 5000:
                con.executemany("insert or ignore into p values(?,?,?,?,?,?,?,?,?)", batch)
                batch.clear()
                if progress:
                    progress("download", con.execute("select max(rowid) from p").fetchone()[0] or 0)
        con.executemany("insert or ignore into p values(?,?,?,?,?,?,?,?,?)", batch)
        if progress:
            progress("index", con.execute("select max(rowid) from p").fetchone()[0] or 0)
        con.execute("insert into s(rowid, name, brand, generic) select rowid, name, brand, generic from p")
        con.execute("insert into rk(rowid, score) select rowid, min(coalesce(scans, 0), 1000000) * 8 + (brand != '') * 2 + (img != '') + (qty != '') from p")
        count = con.execute("select count(*) from p").fetchone()[0]
        con.commit()
    except BaseException:
        con.close()
        os.remove(tmp)
        raise
    con.close()
    os.replace(tmp, db_path)
    _close_shared()  # libère l'ancien inode (~300 Mo) ; la prochaine recherche rouvre la nouvelle base
    return count


class _Counting:
    """Enveloppe de flux qui compte les octets compressés lus (pour la progression du téléchargement)."""

    def __init__(self, raw: Any) -> None:
        self.raw, self.read_bytes = raw, 0

    def read(self, n: int = -1) -> bytes:
        data = self.raw.read(n)
        self.read_bytes += len(data)
        return data


def _download_lines(url: str, counter: list[Any]) -> Iterator[str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        src = _Counting(resp)
        counter[:] = [src, int(resp.headers.get("Content-Length") or 0)]
        with gzip.GzipFile(fileobj=src) as gz:
            yield from io.TextIOWrapper(gz, encoding="utf-8", errors="replace", newline="\n")


def build_db(db_path: str, url: str = CSV_URL, progress: Callable[[str, float | None, int], None] | None = None) -> int:
    """Télécharge en flux (rien d'autre que la base n'est écrit sur disque) et construit la base. Bloquant : exécuter dans un thread."""
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    if shutil.disk_usage(os.path.dirname(db_path) or ".").free < MIN_FREE_BYTES:
        raise OSError("espace disque insuffisant (>= 1 Go libre requis)")
    counter: list[Any] = []

    def cb(phase: str, kept: int) -> None:  # fraction = octets lus / taille du fichier (None si le serveur ne l'indique pas)
        if progress:
            frac = counter[0].read_bytes / counter[1] if counter and counter[1] else None
            progress(phase, None if phase == "index" else frac, kept)

    return build_from_lines(_download_lines(url, counter), db_path, cb)


# Connexion lecture seule partagée : rouvrir à chaque frappe perd le cache de pages (~1 s sur volume lent contre ~10 ms à chaud).
# check_same_thread=False : l'executor HA change de thread ; _lock sérialise ouverture, requête et fermeture.
_lock = threading.Lock()
_conn: tuple[sqlite3.Connection, str, int] | None = None  # (connexion, chemin, inode)


def _close_shared() -> None:
    global _conn
    with _lock:
        if _conn:
            _conn[0].close()
            _conn = None


def _query(db_path: str, sql: str, params: tuple) -> list[tuple]:
    global _conn
    with _lock:
        ino = os.stat(db_path).st_ino  # change après os.replace : sinon la connexion lirait l'ancien fichier
        if _conn and _conn[1:] != (db_path, ino):
            _conn[0].close()
            _conn = None
        if not _conn:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
            con.execute("pragma cache_size=-32768")
            _conn = (con, db_path, ino)
        return _conn[0].execute(sql, params).fetchall()


def _hit(c: str, n: str, brand: str, q: str, t: str, i: str, g: str, st: str) -> dict[str, Any]:
    return {
        "code": c, "name": n, "brand": brand, "quantity": q, "quantities": [q.strip()] if q.strip() else [],
        "category": category_from_tags(t), "image": i,
        "generic": g if g.strip().lower() != n.strip().lower() else "", "store": st, "subcategory": _subcategory(t),
    }


def lookup(db_path: str, code: str) -> dict[str, Any] | None:
    """Produit d'un code-barres exact (EAN/UPC), même forme qu'un résultat de `search`."""
    if not re.fullmatch(r"\d{8,14}", code) or not os.path.exists(db_path):
        return None
    rows = _query(db_path, "select code, name, brand, qty, cat, img, generic, stores from p where code = ?", (code,))
    if not rows:
        return None
    c, n, b, q, t, i, g, st = rows[0]
    return _hit(c, n, b.split(",")[0].strip(), q, t, i, g, st)


def search(db_path: str, query: str, limit: int = 20) -> list[dict[str, Any]]:
    tokens = [t for t in re.findall(r"\w+", query.lower()) if len(t) >= 2][:6]  # 1 caractère = scan de toute la base (~600 ms)
    if not tokens or not os.path.exists(db_path):
        return []
    match = " ".join(f'"{t}"*' for t in tokens)  # tokens alphanumériques uniquement : pas d'injection FTS
    cap = max(1, min(limit, 50))
    # tri sur la table étroite rk (popularité, fiche complète), puis lecture de p pour les seuls candidats.
    # shortcut: pas de tri bm25 (`rank`) : il coûte 4 s sur disque lent (volume Docker macOS) contre ~1 s ici ; à rétablir si la pertinence pèse plus que la popularité.
    rows = _query(
        db_path,
        "select p.code, p.name, p.brand, p.qty, p.cat, p.img, p.generic, p.scans, p.stores from "
        "(select s.rowid as rid, rk.score as sc from s join rk on rk.rowid = s.rowid where s match ? "
        "order by rk.score desc limit ?) t join p on p.rowid = t.rid order by t.sc desc",
        (match, cap * 20),  # sur-échantillonnage : les doublons sont regroupés ci-dessous
    )
    # Les tokens trouvés dans le nom/la marque passent avant ceux trouvés seulement dans le nom générique (tri stable : popularité conservée à égalité)
    norm = lambda x: unicodedata.normalize("NFD", x).encode("ascii", "ignore").decode().casefold()
    toks = [norm(t) for t in tokens]
    def named(r: tuple) -> int:
        words = re.findall(r"\w+", norm(f"{r[1]} {r[2]}"))
        return sum(any(w.startswith(t) for w in words) for t in toks)
    rows.sort(key=lambda r: -named(r))
    rel: dict[tuple[str, str], int] = {}
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for c, n, b, q, t, i, g, _scans, st in rows:
        brand = b.split(",")[0].strip()
        key = (n.strip().lower(), brand.lower())  # même nom et même marque, quantités différentes : une seule ligne
        if key in out:
            qs = out[key]["quantities"]
            if q.strip() and q.strip() not in qs and len(qs) < 3:
                qs.append(q.strip())
            continue
        if len(out) >= cap:
            continue
        rel[key] = named((c, n, b))
        out[key] = _hit(c, n, brand, q, t, i, g, st)
    # Pertinence (tokens trouvés dans le nom/la marque) d'abord, puis ordre alphabétique (sans accents ni casse)
    return [r for _, r in sorted(out.items(), key=lambda kv: (-rel[kv[0]], norm(kv[1]["name"])))]


def status(db_path: str) -> dict[str, Any]:
    if not os.path.exists(db_path):
        return {"state": "missing", "count": 0, "updated": None}
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            # max(rowid) = nombre de produits (table sans suppression) ; count(*) prenait ~18 s à froid sur 1,2 M de lignes
            count = con.execute("select coalesce(max(rowid), 0) from p").fetchone()[0]
        finally:
            con.close()
    except sqlite3.DatabaseError as err:  # fichier vide ou corrompu : ne doit pas empêcher l'intégration de démarrer
        return {"state": "missing", "count": 0, "updated": None, "error": str(err)}
    updated = datetime.fromtimestamp(os.path.getmtime(db_path), timezone.utc).isoformat()
    return {"state": "ready", "count": count, "updated": updated}
