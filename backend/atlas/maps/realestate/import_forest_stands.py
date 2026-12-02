"""VMD forest register stand attributes (CC0), keyed by cadastral parcel.

PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.realestate.import_forest_stands
Reads the five regional archives that ``import_context_forest`` already retains
(no download here) and writes a new attribute-only database, additive to the
geometry snapshot: species, age, height, diameter and basal area of the first
storey for every stand, plus the register's own parcel designation. The served
``forest.sqlite`` map snapshot is never touched.
"""

import json
import math
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import shapefile

from ...core.paths import RUNTIME
from ..cache import file_sha256, staging_file
from ..vector.import_forest import (
    CATALOG,
    REGIONS,
    archive_path,
    extracted,
    source_updated,
    source_url,
    stem_code,
)

PATH = RUNTIME / "forest-stands/stands.sqlite"
FIELDS = (
    [
        "objectid",
        "kadastrs",
        "kvart",
        "nog",
        "anog",
        "nog_plat",
        "expl_mezs",
        "zkat",
        "mt",
        "izc",
        "gtf",
    ]
    + ["saimn_d_ie", "plant_audz"]
    + [f"{name}1{slot}" for slot in range(5) for name in ("s", "a", "h", "d", "g", "n")]
)
SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE stands(objectid TEXT PRIMARY KEY,parcel TEXT NOT NULL,block TEXT,stand TEXT,area_ha REAL,
 forest_ha REAL,category TEXT,forest_type TEXT,origin TEXT,inventory_year INTEGER,restriction TEXT,
 plantation INTEGER,trees TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX stands_parcel ON stands(parcel);
"""


def number(value):
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def trees(record):
    """First-storey species: [[code, age, height m, diameter cm, basal area m2/ha, stems]]."""
    result = []
    for slot in range(5):
        code = (record[f"s1{slot}"] or "").strip()
        if not code or code == "0":
            continue
        values = [number(record[f"{name}1{slot}"]) or 0 for name in ("a", "h", "d", "g", "n")]
        result.append([code, *values])
    return result


def region_rows(region, path):
    with extracted(region, path) as (folder, stems):
        for stem in stems:
            expected = ((folder / (stem + ".shx")).stat().st_size - 100) // 8
            with open(folder / (stem + ".dbf"), "rb") as dbf:
                reader = shapefile.Reader(dbf=dbf, encoding="utf-8")
                names = {f[0] for f in reader.fields[1:]}
                if not set(FIELDS).issubset(names):
                    raise ValueError("Forest register schema changed")
                if reader.numRecords != expected:
                    raise ValueError("Attribute and geometry counts differ")
                count = 0
                for record in reader.iterRecords(fields=FIELDS):
                    record = record.as_dict()
                    parcel = (record["kadastrs"] or "").strip()
                    if not record["objectid"].isdigit():
                        raise ValueError("Invalid forest object identity")
                    yield (
                        record["objectid"],
                        parcel if re.fullmatch(r"\d{11}", parcel) else "",
                        record["kvart"],
                        record["nog"]
                        + (f".{record['anog']}" if record["anog"] not in ("", "0", None) else ""),
                        number(record["nog_plat"]),
                        number(record["expl_mezs"]),
                        record["zkat"],
                        record["mt"],
                        record["izc"],
                        int(record["gtf"]) if number(record["gtf"]) else None,
                        str(int(record["saimn_d_ie"]))
                        if number(record["saimn_d_ie"]) and record["saimn_d_ie"] < 6
                        else None,
                        1 if (record["plant_audz"] or "0") not in ("0", "") else 0,
                        json.dumps(trees(record), separators=(",", ":")),
                    )
                    count += 1
                if count != expected:
                    raise ValueError("Incomplete forest attribute import")
            print(region, stem_code(stem), count, flush=True)


def build(path=PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = staging_file(path.parent, "stands-stage-")
    db = sqlite3.connect(stage)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.executescript(SCHEMA)
        sources = {}
        for region in REGIONS:
            archive = archive_path(region)
            if not archive.is_file():
                raise FileNotFoundError(f"Run atlas.maps.vector.import_forest first: {archive}")
            sources[region] = {
                "url": source_url(region),
                "sha256": file_sha256(archive),
            }
            db.executemany(
                "INSERT INTO stands VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                region_rows(region, archive),
            )
            db.commit()
        count, linked = db.execute("SELECT count(*),sum(parcel<>'') FROM stands").fetchone()
        meta = {
            "licence": "CC0-1.0",
            "publisher": "Valsts meža dienests (VMD) · Meža valsts reģistrs",
            "catalogUrl": CATALOG,
            "sourceUpdated": source_updated(),
            "importedAt": datetime.now(UTC).isoformat(),
            "standCount": count,
            "linkedStandCount": linked,
            "regions": sources,
        }
        db.executemany(
            "INSERT INTO metadata VALUES(?,?)",
            [("complete", "true"), ("meta", json.dumps(meta, ensure_ascii=False))],
        )
        db.commit()
        db.execute("PRAGMA optimize")
        db.close()
        stage.replace(path)
        return meta
    except Exception:
        db.close()
        stage.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
