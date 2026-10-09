"""Ranked address search over the local VZD address snapshot.

Build from backend after an address import:
    .venv/bin/python -m atlas.address_search_index
The index is derived only from active building/land addresses (type 108) and is
published atomically next to, never inside, the address snapshot.

Ranking: the exact house number first, then korpuss, letter suffixes and other
number matches; more query words matched at word starts (city/novads words count
anywhere in the query); then Rīga and larger places by address count.
"""

import json
import os
import re
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .address_context import BUILDING_RESOURCE
from .address_register import open_snapshot
from .domain import search_text

INDEX = (
    Path(__file__).resolve().parents[2] / ".runtime" / "address-search" / "index.sqlite"
)
SCHEMA_VERSION = 1
CANDIDATES = 5000
_HOUSE = re.compile(r"^(.*\S)\s+(\d+[^\W\d_]?(?:/\d+[^\W\d_]?)?(?:\s+k-\d+)?)$")
# Without an address index, these keep the source fallback close to the local
# ranking: the largest Latvian cities by population, Rīga first.
LARGE_PLACES = (
    "Rīga",
    "Daugavpils",
    "Liepāja",
    "Jelgava",
    "Jūrmala",
    "Ventspils",
    "Rēzekne",
    "Valmiera",
    "Jēkabpils",
    "Ogre",
)


class IndexUnavailable(Exception):
    pass


def words(value):
    return re.findall(r"[^\W_]+", search_text(value))


def parts(label):
    """'Krišjāņa Valdemāra iela 5A, Rīga, LV-1010' -> ('Krišjāņa Valdemāra iela', '5A', ['Rīga'])."""
    components = [part.strip() for part in label.split(",") if part.strip()]
    if components and re.fullmatch(r"LV-\d{4}", components[-1]):
        components.pop()
    first, places = (components[0] if components else ""), components[1:]
    match = None if first.startswith('"') else _HOUSE.match(first)
    return (match.group(1), match.group(2), places) if match else (first, "", places)


def rank(label, tokens, prior):
    street, house, places = parts(label)
    street_words, place_words, house_words = (
        words(street),
        words(" ".join(places)),
        words(house),
    )
    numbers = [token for token in tokens if any(c.isdigit() for c in token)]
    number = 0
    if numbers:
        wanted = numbers[0]
        if house_words and house_words[0] == wanted:
            # "5" is exact; "5 k-1" is exact only when the korpuss was typed.
            number = 0 if all(word in tokens for word in house_words) else 1
        elif house_words and re.fullmatch(
            re.escape(wanted) + r"[^\W\d_]+", house_words[0]
        ):
            number = 2
        else:
            number = 3 if wanted in house_words else 4
    street_hits = place_hits = exact = 0
    for token in tokens:
        if token in numbers:
            continue
        if any(word.startswith(token) for word in street_words):
            street_hits += 1
        elif any(word.startswith(token) for word in place_words):
            place_hits += 1
        exact += token in street_words or token in place_words
    return (number, -(street_hits + place_hits), -place_hits, -exact, prior)


def fallback_prior(label):
    places = parts(label)[2]
    place = places[0] if places else ""
    return LARGE_PLACES.index(place) if place in LARGE_PLACES else len(LARGE_PLACES)


def _natural(value):
    return [
        int(part) if part.isdigit() else part
        for part in re.split(r"(\d+)", search_text(value))
    ]


def build(destination=INDEX):
    with open_snapshot() as (snapshot, metadata):
        rows = []
        for (raw,) in snapshot.execute(
            "SELECT data FROM addresses WHERE resource=?", (BUILDING_RESOURCE,)
        ):
            row = json.loads(raw)
            if (
                row.get("STATUSS") != "EKS"
                or row.get("DAT_BEIG")
                or str(row.get("TIPS_CD")) != "108"
                or not re.fullmatch(r"\d{9}", str(row.get("KODS")))
                or not str(row.get("STD") or "").strip()
            ):
                continue
            rows.append(row)
    sizes = Counter((parts(row["STD"])[2] or [""])[0] for row in rows)

    def prior(row):
        street, house, places = parts(row["STD"])
        place = (places or [""])[0]
        return (
            place != "Rīga",
            -sizes[place],
            search_text(place),
            _natural(street),
            _natural(house),
            row["KODS"],
        )

    rows.sort(key=prior)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix="index-", suffix=".sqlite.tmp", dir=destination.parent
    )
    os.close(fd)
    staging = Path(name)
    try:
        with closing(sqlite3.connect(staging)) as db:
            db.executescript("""
                CREATE TABLE entries(id INTEGER PRIMARY KEY, code TEXT NOT NULL, label TEXT NOT NULL,
                                     modified TEXT, lat TEXT, lng TEXT);
                CREATE VIRTUAL TABLE terms USING fts5(text, content='', tokenize='unicode61 remove_diacritics 2');
                CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            db.executemany(
                "INSERT INTO entries VALUES (?,?,?,?,?,?)",
                (
                    (
                        i,
                        row["KODS"],
                        row["STD"].strip(),
                        row.get("DAT_MOD"),
                        row.get("DD_N"),
                        row.get("DD_E"),
                    )
                    for i, row in enumerate(rows, 1)
                ),
            )
            db.executemany(
                "INSERT INTO terms(rowid,text) VALUES (?,?)",
                ((i, " ".join(words(row["STD"]))) for i, row in enumerate(rows, 1)),
            )
            db.execute("INSERT INTO terms(terms) VALUES ('optimize')")
            info = {
                "schema_version": SCHEMA_VERSION,
                "built_at": datetime.now(timezone.utc).isoformat(),
                "snapshot_imported_at": metadata.get("imported_at"),
                "entries": len(rows),
            }
            db.execute("INSERT INTO metadata VALUES (?,?)", ("index", json.dumps(info)))
            db.commit()
        os.chmod(staging, 0o644)
        staging.replace(destination)
        return info
    finally:
        staging.unlink(missing_ok=True)


def search(tokens, limit, matches, path=INDEX):
    """Ranked rows shaped like VZD source records, plus whether more matched."""
    try:
        db = sqlite3.connect(
            Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=2
        )
    except sqlite3.Error as error:
        raise IndexUnavailable("Address search index unavailable") from error
    with closing(db):
        try:
            row = db.execute("SELECT value FROM metadata WHERE key='index'").fetchone()
            info = json.loads(row[0]) if row else {}
            if info.get("schema_version") != SCHEMA_VERSION:
                raise IndexUnavailable("Address search index unavailable")
            # Tokens contain only letters/digits; quoting keeps them literal.
            query = " ".join(f'"{token}"*' for token in tokens)
            found = db.execute(
                """SELECT e.id,e.code,e.label,e.modified,e.lat,e.lng FROM terms t
                JOIN entries e ON e.id=t.rowid WHERE terms MATCH ? ORDER BY t.rowid LIMIT ?""",
                (query, CANDIDATES),
            ).fetchall()
        except sqlite3.Error as error:
            raise IndexUnavailable("Address search index unavailable") from error
    capped = len(found) == CANDIDATES
    found = [item for item in found if matches(item[2], tokens)]
    found.sort(key=lambda item: rank(item[2], tokens, item[0]))
    rows = [
        {
            "KODS": code,
            "TIPS_CD": "108",
            "STATUSS": "EKS",
            "STD": label,
            "DAT_MOD": modified,
            "DAT_BEIG": "",
            "DD_N": lat,
            "DD_E": lng,
        }
        for _, code, label, modified, lat, lng in found[:limit]
    ]
    return rows, capped or len(found) > limit, info


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
