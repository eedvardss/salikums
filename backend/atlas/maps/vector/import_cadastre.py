"""Import official VZD municipal SHP snapshots into isolated SQLite RTree store.

Run from repo: backend/.venv/bin/python -m atlas.maps.vector.import_cadastre --all
(PYTHONPATH=backend). Archives and databases stay in ignored .runtime.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen
from zipfile import ZipFile

import shapefile
from pyproj import Transformer
from shapely import make_valid, to_wkb
from shapely.geometry import shape
from shapely.ops import transform

from ...core.lks import latvia_tm
from ...core.paths import RUNTIME
from ..cache import staging_file
from .cadastre import DB_PATH

PACKAGE = "https://data.gov.lv/dati/api/3/action/package_show?id=kadastra-informacijas-sistemas-atverti-telpiskie-dati"
ROOT = RUNTIME / "cadastre-sources"
SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS regions(code TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS features(id INTEGER PRIMARY KEY,region TEXT,kind TEXT,reference TEXT,geometry BLOB,overview BLOB,area REAL,properties TEXT);
CREATE INDEX IF NOT EXISTS object_ref ON features(kind,reference);
CREATE INDEX IF NOT EXISTS region_idx ON features(region);
CREATE INDEX IF NOT EXISTS feature_area ON features(area);
CREATE VIRTUAL TABLE IF NOT EXISTS spatial USING rtree(id,minx,maxx,miny,maxy);
"""


def download_resource(resource):
    code = resource["url"].split("/")[-1].split("_")[0]
    if not re.fullmatch(r"\d{7}", code) or urlparse(resource["url"]).hostname != "data.gov.lv":
        raise ValueError("Unexpected official resource URL")
    dest = ROOT / (code + ".zip")
    expected = resource.get("size")
    stamp = dest.with_suffix(".source.json")
    version = {"url": resource["url"], "modified": resource.get("last_modified"), "size": expected}
    previous = json.loads(stamp.read_text()) if stamp.exists() else None
    if (
        previous != version
        or not dest.exists()
        or (expected and dest.stat().st_size != int(expected))
    ):
        tmp = dest.with_suffix(".tmp")
        with urlopen(resource["url"], timeout=90) as reply, tmp.open("wb") as output:
            size = 0
            while data := reply.read(262144):
                size += len(data)
                if size > 80 * 1024 * 1024:
                    raise ValueError("Archive exceeds size budget")
                output.write(data)
        if expected and size != int(expected):
            raise ValueError("Archive size does not match source metadata")
        tmp.replace(dest)
        stamp.write_text(json.dumps(version))
    return resource, dest


SHAPEFILE_KINDS = {"KKParcel.shp": "parcels", "KKBuilding.shp": "buildings"}
REFERENCE_PATTERNS = {"parcels": r"\d{11}", "buildings": r"\d{14}"}


def import_archive(db, resource, path):
    code = path.stem
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    old = db.execute("SELECT value FROM regions WHERE code=?", (code,)).fetchone()
    if old and json.loads(old[0]).get("sha256") == digest:
        return json.loads(old[0])
    started = time.monotonic()
    counts = {"parcels": 0, "buildings": 0, "repaired": 0, "rejected": 0}
    db.execute("BEGIN")
    db.execute("DELETE FROM spatial WHERE id IN (SELECT id FROM features WHERE region=?)", (code,))
    db.execute("DELETE FROM features WHERE region=?", (code,))
    with ZipFile(path) as archive:
        for kind, name in _shapefile_members(archive):
            project, reader = _open_layer(archive, name)
            for record in reader.iterShapeRecords():
                _import_record(db, code, kind, record, project, resource, counts)
    result = {
        "code": code,
        "name": resource["name"],
        "sha256": digest,
        "sourceModified": resource.get("last_modified"),
        "url": resource["url"],
        **counts,
        "seconds": round(time.monotonic() - started, 2),
    }
    _record_region(db, code, result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return result


def _shapefile_members(archive):
    """Yield (kind, member name) for the parcel/building layers, refusing unsafe archives."""
    infos = archive.infolist()
    if len(infos) > 100000 or sum(i.file_size for i in infos) > 500 * 1024 * 1024:
        raise ValueError("ZIP expansion budget exceeded")
    for info in infos:
        name = info.filename
        if ".." in Path(name).parts or name.startswith("/"):
            raise ValueError("Unsafe ZIP member")
        kind = SHAPEFILE_KINDS.get(Path(name).name)
        if kind:
            yield kind, name


def _open_layer(archive, name):
    """Return the Web Mercator projection and a shapefile reader for one layer."""
    stem = name[:-4]
    crs = latvia_tm(archive.read(stem + ".prj").decode())
    if crs is None:
        raise ValueError("Unexpected source projection")
    project = Transformer.from_crs(crs, 3857, always_xy=True).transform
    reader = shapefile.Reader(
        shp=BytesIO(archive.read(name)),
        dbf=BytesIO(archive.read(stem + ".dbf")),
        shx=BytesIO(archive.read(stem + ".shx")),
        encoding="utf-8",
        encodingErrors="strict",
    )
    return project, reader


def _import_record(db, code, kind, record, project, resource, counts):
    attrs = record.record.as_dict()
    reference = str(attrs.get("CODE", "")).strip()
    if not re.fullmatch(REFERENCE_PATTERNS[kind], reference):
        counts["rejected"] += 1
        return
    geom = shape(record.shape.__geo_interface__)
    repaired = not geom.is_valid
    if repaired:
        geom = make_valid(geom)
        counts["repaired"] += 1
    if geom.is_empty or geom.geom_type not in ("Polygon", "MultiPolygon"):
        counts["rejected"] += 1
        return
    geom = transform(project, geom)
    b = geom.bounds
    if not (2000000 < b[0] <= b[2] < 3300000 and 7300000 < b[1] <= b[3] < 8200000):
        raise ValueError("Geometry outside Latvia import extent")
    cur = db.execute(
        "INSERT INTO features(region,kind,reference,geometry,overview,area,properties) VALUES(?,?,?,?,?,?,?)",
        (
            code,
            kind,
            reference,
            to_wkb(geom),
            to_wkb(geom.simplify(40, preserve_topology=True)),
            geom.area,
            json.dumps(_feature_properties(attrs, repaired, resource)),
        ),
    )
    db.execute("INSERT INTO spatial VALUES(?,?,?,?,?)", (cur.lastrowid, b[0], b[2], b[1], b[3]))
    counts[kind] += 1


def _feature_properties(attrs, repaired, resource):
    return {
        k: v
        for k, v in {
            "geometry_repaired": repaired,
            "parcel_reference": attrs.get("PARCELCODE"),
            "source_geometry_date": str(attrs.get("GEOM_ACT_D") or ""),
            "area_m2": attrs.get("AREA_SCALE"),
            "source_modified": resource.get("last_modified") or resource.get("metadata_modified"),
        }.items()
        if v is not None and v != ""
    }


def _record_region(db, code, result):
    """Store the region summary, refresh the generation hash and commit."""
    db.execute("INSERT OR REPLACE INTO regions VALUES(?,?)", (code, json.dumps(result)))
    hashes = "".join(r[0] for r in db.execute("SELECT value FROM regions ORDER BY code"))
    db.execute(
        "INSERT OR REPLACE INTO metadata VALUES(?,?)",
        ("generation", hashlib.sha256(hashes.encode()).hexdigest()[:16]),
    )
    db.execute("INSERT OR REPLACE INTO metadata VALUES(?,?)", ("complete", "false"))
    db.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--regions", nargs="*", default=["0001000", "0034000", "0045000"])
    args = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    with urlopen(PACKAGE, timeout=30) as reply:
        package = json.load(reply)["result"]
    resources = [r for r in package["resources"] if r.get("format", "").upper() == "SHP"]
    expected = len(resources)
    if not args.all:
        resources = [r for r in resources if r["url"].split("/")[-1].split("_")[0] in args.regions]
    priority = ["0001000", "0045000", "0034000", "0044000", "0039000"]
    resources.sort(
        key=lambda r: (
            priority.index(r["url"].split("/")[-1].split("_")[0])
            if r["url"].split("/")[-1].split("_")[0] in priority
            else 99
        )
    )
    # Refresh a complete national snapshot off to the side. Readers keep the
    # previous complete version if download, parsing or validation fails.
    target = DB_PATH
    publish = False
    if args.all and DB_PATH.is_file():
        with closing(sqlite3.connect(DB_PATH)) as active:
            ready = active.execute("SELECT value FROM metadata WHERE key='complete'").fetchone()
            if ready and ready[0] == "true":
                target = staging_file(DB_PATH.parent, "cadastre-staging-")
                stage = sqlite3.connect(target)
                active.backup(stage)
                stage.close()
                publish = True
    db = sqlite3.connect(target, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.executescript(SCHEMA)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for resource, path in pool.map(download_resource, resources):
            import_archive(db, resource, path)
    count = db.execute("SELECT COUNT(*) FROM regions").fetchone()[0]
    db.execute(
        "INSERT OR REPLACE INTO metadata VALUES(?,?)",
        ("complete", "true" if count == expected else "false"),
    )
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.execute("PRAGMA optimize")
    if publish:
        if count != expected:
            raise ValueError("Incomplete national refresh; old snapshot preserved")
        db.execute("PRAGMA journal_mode=DELETE")
        db.close()
        target.replace(DB_PATH)
    else:
        db.close()
    print(
        json.dumps(
            {"complete": count == expected, "regions": count, "bytes": DB_PATH.stat().st_size}
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
