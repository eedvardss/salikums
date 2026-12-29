"""BIS/VZD points tiled at their source coordinates, including country views.

Only subpixel overlaps are thinned by VectorStore; retained markers keep the
original record identity and coordinate. No cluster or grid centre is emitted.
"""

import hashlib
import json
import logging
import math
import sqlite3
import struct
import threading
import time
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from shapely.geometry import Point

from ...core.paths import RUNTIME
from ..tiles import parse_bbox
from ..vector.snapshot import publish_snapshot
from ..vector.store import EXTENT, WORLD, VectorStore, gzip_tile, tile_bounds
from . import index

ROOT = RUNTIME / "map-property-vectors"
KINDS = Literal[
    "newBuildings",
    "reconstruction",
    "demolition",
    "apartmentTransactions",
    "landTransactions",
    "houseTransactions",
]
router = APIRouter(prefix="/api/v1/map/property-points", tags=["map"])
_STORES = {}
_LOCKS = {kind: threading.Lock() for kind in index.KINDS}
_RETRIES = {}


def project(lng, lat):
    return lng * WORLD / 180, math.log(
        math.tan(math.pi / 4 + math.radians(lat) / 2)
    ) * WORLD / math.pi


def signature(path):
    stat = path.stat()
    return f"{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}"


class PropertyPointStore(VectorStore):
    def __init__(self, kind):
        self.kind = kind
        super().__init__(
            ROOT / f"{kind}.sqlite",
            [kind],
            f"/api/v1/map/property-points/{kind}",
            tight_bounds=True,
        )

    def generation(self, snapshot):
        return hashlib.sha256(f"{snapshot}:source-points-1:{self.maxzoom}".encode()).hexdigest()[
            :16
        ]

    def manifest(self):
        return {**super().manifest(), "representation": "source-points"}

    def encode(self, db, z, x, y):
        # These snapshots contain only 2D points. Read their exact WKB doubles
        # directly, avoiding polygon clipping/GEOS work for hundreds of thousands
        # of records when the country is first opened.
        bounds = tile_bounds(z, x, y, self.maxzoom)
        span = bounds[2] - bounds[0]
        padding = span / EXTENT * 16
        west, south, east, north = (
            bounds[0] - padding,
            bounds[1] - padding,
            bounds[2] + padding,
            bounds[3] + padding,
        )
        rows = db.execute(
            """SELECT f.id,f.source_id,f.geometry,f.properties
            FROM spatial s JOIN features f ON f.id=s.id
            WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?
            ORDER BY f.id""",
            (east, west, north, south),
        )
        features, pixels = [], set()
        for fid, source_id, raw, properties in rows:
            order = "<" if raw[0] == 1 else ">"
            point_type, px, py = struct.unpack(order + "Idd", raw[1:])
            if point_type != 1:
                raise ValueError("Source point tile contains a non-point geometry")
            if not west <= px <= east or not south <= py <= north:
                continue
            if z < 11:
                pixel = (
                    math.floor((px - bounds[0]) / (span / 512)),
                    math.floor((py - bounds[1]) / (span / 512)),
                )
                if pixel in pixels:
                    continue
                pixels.add(pixel)
            features.append(
                {
                    "id": fid,
                    "geometry": {"type": "Point", "coordinates": [px, py]},
                    "properties": {
                        **json.loads(properties),
                        "kind": self.kind,
                        "source_id": source_id,
                    },
                }
            )
        return gzip_tile({self.kind: features}, bounds)


def store(kind):
    if kind not in index.KINDS:
        raise HTTPException(404, "Nezināms punktu slānis.")
    if kind not in _STORES:
        _STORES[kind] = PropertyPointStore(kind)
    return _STORES[kind]


def prepare(kind):
    """Build locally from the complete source index; atomically retain old tiles on failure."""
    target = store(kind)
    source_path = index.snapshot_path(kind)
    stamp = signature(source_path)
    existing = target.manifest()
    if any(layer.get("sourceSignature") == stamp for layer in existing.get("layers", [])):
        return existing
    with closing(sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        source = json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])
        metadata = {
            **source,
            "sourceSignature": stamp,
            "geometryType": "point",
            "representation": "source-points",
            "pointThinning": "subpixel-source-locations",
        }

        def features():
            for lng, lat, payload in db.execute("SELECT lng,lat,payload FROM features ORDER BY id"):
                feature = json.loads(payload)
                yield {
                    "kind": kind,
                    "source_id": str(feature["id"]),
                    "geometry": Point(*project(lng, lat)),
                    "properties": feature["properties"],
                }
            if signature(source_path) != stamp:
                raise ValueError("Source snapshot changed during tile preparation")

        publish_snapshot(target.path, {kind: metadata}, features())
    return target.manifest()


def refresh(kind):
    """Coalesce preparation away from requests; old complete tiles stay usable."""
    source_path = index.snapshot_path(kind)
    if not source_path.is_file() or _RETRIES.get(kind, 0) > time.monotonic():
        return
    current = store(kind).manifest()
    if any(
        layer.get("sourceSignature") == signature(source_path)
        for layer in current.get("layers", [])
    ):
        return
    if not _LOCKS[kind].acquire(blocking=False):
        return

    def work():
        try:
            prepare(kind)
        except Exception:
            logging.getLogger(__name__).exception("Source point tiles failed: %s", kind)
            _RETRIES[kind] = time.monotonic() + 300
        finally:
            _LOCKS[kind].release()

    threading.Thread(target=work, name=f"point-tiles-{kind}", daemon=True).start()


def refresh_source(kind):
    from .property_source import build_property_snapshot

    def rebuild(current_kind):
        count = build_property_snapshot(current_kind)
        # Index refresh finishes asynchronously, often after the manifest was
        # returned. Start point preparation against that newly published index.
        refresh(current_kind)
        return count

    index.refresh(kind, rebuild)


@router.get("/manifest")
def manifest(response: Response):
    response.headers["Cache-Control"] = "no-cache"
    layers = []
    refreshing = False
    for kind in sorted(index.KINDS):
        refresh_source(kind)
        refresh(kind)
        layers.extend(store(kind).manifest().get("layers", []))
        refreshing = refreshing or index.is_refreshing(kind) or _LOCKS[kind].locked()
    return {"layers": layers, "refreshing": refreshing}


@router.get("/{kind}/{generation}/{z}/{x}/{y}.mvt")
async def tile(kind: KINDS, generation: str, z: int, x: int, y: int):
    return await store(kind).tile_response(generation, z, x, y)


@router.get("/{kind}")
def fallback(kind: KINDS, bbox: str = Query(max_length=120), limit: int = Query(500, ge=1, le=500)):
    """A truthful bounded fallback during preparation: actual records, never grid dots."""
    from .property_source import feature_collection

    bounds = parse_bbox(bbox)
    snapshot = index.read(kind, bounds, limit)
    refresh_source(kind)
    refresh(kind)
    if snapshot is None:
        raise HTTPException(503, "Slāņa dati tiek sagatavoti.", headers={"Retry-After": "2"})
    features, source = snapshot
    limited = len(features) > limit
    result = feature_collection([], bounds, limit, kind)
    result.update(
        features=features[:limit],
        source=source,
        limited=limited,
        complete=not limited,
        detailComplete=not limited,
        mode="source-points",
        aggregates=False,
    )
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    # No default list here: argparse in Python 3.13 refuses it together with choices.
    parser.add_argument("kinds", nargs="*", choices=sorted(index.KINDS), help="Default: all")
    args = parser.parse_args()
    for kind in args.kinds or sorted(index.KINDS):
        start = time.monotonic()
        result = prepare(kind)
        print(
            json.dumps(
                {
                    "kind": kind,
                    "seconds": round(time.monotonic() - start, 2),
                    "count": result["layers"][0]["featureCount"],
                }
            ),
            flush=True,
        )
