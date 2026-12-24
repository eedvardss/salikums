"""Writing the SQLite snapshot that a VectorStore serves: exact WKB, overview copy and RTree."""

import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path

from shapely import make_valid, to_wkb

from ..cache import staging_file
from ..tiles import WORLD

# feature_kind is not created for new snapshots: UNIQUE(kind,source_id) already
# indexes every kind lookup. Older snapshots keep their (harmless) extra index.
SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE layers(kind TEXT PRIMARY KEY,metadata TEXT NOT NULL);
CREATE TABLE features(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,source_id TEXT NOT NULL,
 geometry BLOB NOT NULL,overview BLOB NOT NULL,area REAL NOT NULL,properties TEXT NOT NULL,
 UNIQUE(kind,source_id));
CREATE VIRTUAL TABLE spatial USING rtree(id,minx,maxx,miny,maxy);
CREATE INDEX feature_area ON features(area);
"""

# Every source geometry must lie in this generous EPSG:3857 Latvia envelope.
_IMPORT_ENVELOPE = (1900000, 7000000, 3500000, 8500000)


def geographic_bounds(extent):
    """Outward-rounded geographic coverage, including a one-metre safety margin."""
    if not extent or any(value is None or not math.isfinite(value) for value in extent):
        return None
    west, south, east, north = extent

    def longitude(x):
        return x / WORLD * 180

    def latitude(y):
        return math.degrees(math.atan(math.sinh(y / WORLD * math.pi)))

    return [
        math.floor(longitude(west - 1) * 1e6) / 1e6,
        math.floor(latitude(south - 1) * 1e6) / 1e6,
        math.ceil(longitude(east + 1) * 1e6) / 1e6,
        math.ceil(latitude(north + 1) * 1e6) / 1e6,
    ]


def backfill_geographic_bounds(path):
    """Explicit offline metadata migration; never scans the RTree on requests."""
    with sqlite3.connect(f"file:{Path(path)}?mode=rw", uri=True) as db:
        db.execute("BEGIN IMMEDIATE")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if metadata.get("complete") != "true":
            raise ValueError("Complete vector snapshot required")
        extent = db.execute(
            "SELECT min(minx),min(miny),max(maxx),max(maxy) FROM spatial"
        ).fetchone()
        bounds = geographic_bounds(extent)
        if bounds is None:
            raise ValueError("Snapshot has no spatial coverage")
        db.execute(
            "INSERT OR REPLACE INTO metadata VALUES(?,?)", ("geographic_bounds", json.dumps(bounds))
        )
    return bounds


def _valid_property(key, value):
    if not isinstance(key, str) or len(key) > 64:
        return False
    if not isinstance(value, (str, int, float, bool, type(None))):
        return False
    if isinstance(value, str):
        return len(value) <= 500
    return not isinstance(value, float) or math.isfinite(value)


def _validated_geometry(geom):
    """Repair invalid source geometry; return (geometry, repaired) or raise."""
    if geom is None or geom.is_empty:
        raise ValueError("Missing source geometry")
    repaired = not geom.is_valid
    if repaired:
        geom = make_valid(geom)
    if geom.is_empty:
        raise ValueError("Unusable repaired geometry")
    west, south, east, north = geom.bounds
    minx, miny, maxx, maxy = _IMPORT_ENVELOPE
    if not all(math.isfinite(v) for v in geom.bounds) or not (
        minx <= west <= east <= maxx and miny <= south <= north <= maxy
    ):
        raise ValueError("Source geometry outside Latvia import envelope")
    return geom, repaired


def publish_snapshot(path, layer_metadata, features):
    """Stream EPSG3857 Shapely features into a new DB; publish only after success.

    Each item is {kind,source_id,geometry,properties:{}}. Kind metadata must describe
    only fully fetched sources; partial/failed sources are not published. Generator
    exceptions and duplicate source identifiers leave the previous DB untouched.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _check_layer_metadata(layer_metadata)
    stage = staging_file(path.parent, path.stem + "-stage-")
    db = sqlite3.connect(stage)
    digest = hashlib.sha256()
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.executescript(SCHEMA)
        counts, repairs, extent = _write_features(db, layer_metadata, features, digest)
        for kind, meta in layer_metadata.items():
            full = {
                **meta,
                "id": kind,
                "sourceLayer": kind,
                "complete": True,
                "featureCount": counts[kind],
                "repairedGeometries": repairs[kind],
            }
            db.execute(
                "INSERT INTO layers VALUES(?,?)", (kind, json.dumps(full, separators=(",", ":")))
            )
        snapshot = digest.hexdigest()[:24]
        db.executemany(
            "INSERT INTO metadata VALUES(?,?)", [("complete", "true"), ("generation", snapshot)]
        )
        if extent is not None:
            db.execute(
                "INSERT INTO metadata VALUES(?,?)",
                ("geographic_bounds", json.dumps(geographic_bounds(extent))),
            )
        db.commit()
        db.execute("PRAGMA optimize")
        db.close()
        stage.replace(path)
        return {"generation": snapshot, "counts": counts, "repairedGeometries": repairs}
    except BaseException:  # Ctrl-C too: never leave the stage file behind
        db.close()
        stage.unlink(missing_ok=True)
        raise


def _check_layer_metadata(layer_metadata):
    if not layer_metadata or any(
        not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", kind) for kind in layer_metadata
    ):
        raise ValueError("Invalid vector layer names")
    if any(meta.get("complete") is False for meta in layer_metadata.values()):
        raise ValueError("Cannot publish an incomplete layer")


def _write_features(db, layer_metadata, features, digest):
    """Insert every feature; return per-kind counts and repairs and the overall extent."""
    counts = dict.fromkeys(layer_metadata, 0)
    repairs = dict.fromkeys(layer_metadata, 0)
    extent = None
    for item in features:
        kind, repaired, bounds = _write_feature(db, item, layer_metadata, digest)
        repairs[kind] += repaired
        extent = _widened(extent, bounds)
        counts[kind] += 1
        if sum(counts.values()) % 5000 == 0:
            db.commit()
    return counts, repairs, extent


def _widened(extent, bounds):
    if extent is None:
        return bounds
    return (
        min(extent[0], bounds[0]),
        min(extent[1], bounds[1]),
        max(extent[2], bounds[2]),
        max(extent[3], bounds[3]),
    )


def _source_identity(item):
    source_id = str(item["source_id"])
    if not source_id or len(source_id) > 160:
        raise ValueError("Invalid source identity")
    return source_id


def _encoded_properties(item):
    """Validated tile properties without nulls, as compact sorted JSON."""
    props = item.get("properties") or {}
    if not isinstance(props, dict) or len(props) > 24:
        raise ValueError("Too many tile properties")
    if not all(_valid_property(key, value) for key, value in props.items()):
        raise ValueError("Invalid tile property")
    props = {k: v for k, v in props.items() if v is not None}
    return json.dumps(props, separators=(",", ":"), sort_keys=True)


def _visibility_area(item):
    """Optional non-negative finite area that ranks a part as visibly as its parent."""
    visibility = item.get("visibility_area")
    if visibility is not None and (
        type(visibility) not in (int, float) or not math.isfinite(visibility) or visibility < 0
    ):
        raise ValueError("Invalid parent visibility area")
    return visibility


def _write_feature(db, item, layer_metadata, digest):
    """Validate and insert one feature and fold it into ``digest``; return (kind, repaired, bounds)."""
    kind = item["kind"]
    if kind not in layer_metadata:
        raise ValueError("Unlisted source layer")
    source_id = _source_identity(item)
    geom, repaired = _validated_geometry(item["geometry"])
    bounds = geom.bounds
    encoded = _encoded_properties(item)
    visibility = _visibility_area(item)
    priority = max(geom.area, visibility) if visibility is not None else geom.area
    raw = to_wkb(geom)
    # This copy is only a national-scale drawing aid. Exact source WKB is
    # always retained and used at detail scales and for object lookup.
    overview = to_wkb(geom.simplify(60, preserve_topology=True))
    cursor = db.execute(
        "INSERT INTO features(kind,source_id,geometry,overview,area,properties) VALUES(?,?,?,?,?,?)",
        (kind, source_id, raw, overview, priority, encoded),
    )
    db.execute(
        "INSERT INTO spatial VALUES(?,?,?,?,?)",
        (cursor.lastrowid, bounds[0], bounds[2], bounds[1], bounds[3]),
    )
    digest.update(kind.encode() + b"\0" + source_id.encode() + b"\0" + raw + encoded.encode())
    if visibility is not None:
        digest.update(b"visibility-area:" + repr(priority).encode())
    return kind, repaired, bounds
