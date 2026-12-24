"""Real object locations for polygons too small to draw at overview zooms.

Markers retain a source object's interior point and identity. Subpixel overlaps
are deduplicated without averaging or moving coordinates. Point datasets use the
native vector tiles, which already retain their original source coordinates.
"""

import argparse
import hashlib
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor

from fastapi import APIRouter, HTTPException, Response
from shapely import from_wkb

from ...core.paths import RUNTIME
from ..cache import write_json_atomic
from .store import (
    WORLD,
    VectorStore,
    gzip_tile,
    run_preparation,
    tile_bounds,
)

ROOT = RUNTIME
CONFIG = {
    "natureMonuments": (ROOT / "map-vectors/nature.sqlite", "small-polygons"),
    "degradedBuildings": (ROOT / "map-vectors/environment.sqlite", "small-polygons"),
    "buildings": (ROOT / "cadastre.sqlite", "cadastre-buildings"),
}
CADASTRE_SOURCE = {
    "attribution": "Valsts zemes dienests · CC BY 4.0",
    "sourceUrl": "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati",
}
router = APIRouter(prefix="/api/v1/map/vector-summaries", tags=["map"])
_STORES = {}


def _anchor(geometry):
    return geometry if geometry.geom_type == "Point" else geometry.representative_point()


def _owner(point, z):
    """The one XYZ tile (x, y) owning a point. Encoding and preparation share this
    floor rule: float tile edges from ``tile_bounds`` do not partition the plane."""
    span = 2 * WORLD / 2**z
    return int((point.x + WORLD) / span), int((WORLD - point.y) / span)


class SummaryStore(VectorStore):
    def __init__(self, path, kind, mode):
        self.kind = kind
        self.mode = mode
        super().__init__(
            path,
            [kind + "_summary"],
            f"/api/v1/map/vector-summaries/{kind}",
            maxzoom=10 if mode == "points" else 12,
        )

    def generation(self, snapshot):
        return hashlib.sha256(
            f"{snapshot}:source-locations-4:{self.kind}:{self.mode}".encode()
        ).hexdigest()[:16]

    @property
    def ready_path(self):
        return self.path.parent / "summary-readiness" / f"{self.kind}.json"

    def _ready(self, generation):
        try:
            marker = json.loads(self.ready_path.read_text())
        except (OSError, ValueError):
            return False
        return (
            marker.get("generation") == generation
            and marker.get("complete") is True
            and marker.get("minzoom") == 4
            and marker.get("maxzoom") == self.maxzoom
            and marker.get("representation") == "source-object-locations"
        )

    def manifest(self):
        if not self.path.is_file():
            return {"available": False, "complete": False, "kind": self.kind}
        with self.connect() as db:
            metadata = dict(db.execute("SELECT key,value FROM metadata"))
            source = CADASTRE_SOURCE
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='layers'").fetchone():
                row = db.execute(
                    "SELECT metadata FROM layers WHERE kind=?", (self.kind,)
                ).fetchone()
                source = json.loads(row[0]) if row else {}
        generation = self.generation(metadata.get("generation", ""))
        complete = metadata.get("complete") == "true"
        return {
            **source,
            "id": self.kind,
            "kind": self.kind,
            "available": complete and self._ready(generation),
            "complete": complete,
            "generation": generation,
            "sourceLayer": self.kind + "_summary",
            "minzoom": 4,
            "maxzoom": self.maxzoom,
            "displayMaxzoom": self.maxzoom + 1,
            "replaceNativePointsBelow": None,
            "tiles": [f"{self.tile_prefix}/{generation}/{{z}}/{{x}}/{{y}}.mvt"],
            "bounds": json.loads(metadata.get("geographic_bounds", "[20.8,55.5,28.4,58.2]")),
            "representation": "source-object-locations",
            "countScope": "displayed_objects",
            "anchors": "source_geometry",
            "overlapPolicy": "one-real-object-per-pixel",
            "geometryType": "point",
        }

    def area_cutoff(self, z):
        """Largest summarized area at ``z``; None when every object is summarized."""
        if self.mode == "points" or (self.mode == "cadastre-buildings" and z < 12):
            return None
        return (2 * WORLD / 2**z / 256) ** 2 * (2 if self.mode == "cadastre-buildings" else 0.15)

    def predicate(self, z):
        cutoff = self.area_cutoff(z)
        if cutoff is None:
            return "f.kind=?", (self.kind,)
        return "f.kind=? AND f.area>0 AND f.area<?", (self.kind, cutoff)

    def encode(self, db, z, x, y):
        bounds = tile_bounds(z, x, y, self.maxzoom)
        west, south, east, north = bounds
        pixel_size = (east - west) / 512
        predicate, params = self.predicate(z)
        # Cadastre's source identity uses a reference column; prepared thematic
        # snapshots use source_id. Preserve either identity for object inspection.
        columns = {row[1] for row in db.execute("PRAGMA table_info(features)")}
        identity = "f.source_id" if "source_id" in columns else "f.reference"
        query = (
            f"SELECT f.id,{identity},f.geometry,f.properties FROM spatial s CROSS JOIN features f ON f.id=s.id "
            f"WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? AND {predicate} ORDER BY f.id"
        )
        features = []
        pixels = set()
        for fid, source_id, raw, props in db.execute(query, (east, west, north, south, *params)):
            geometry = from_wkb(raw)
            if geometry.is_empty:
                continue
            point = _anchor(geometry)
            # The tile owns its north and west edges, by the same floor rule as occupied().
            if _owner(point, z) != (x, y):
                continue
            pixel = (int((point.x - west) / pixel_size), int((north - point.y) / pixel_size))
            if pixel in pixels:
                continue
            pixels.add(pixel)
            features.append(
                {
                    "id": fid,
                    "geometry": point,
                    "properties": {
                        **json.loads(props),
                        "source_id": source_id,
                        "kind": self.kind,
                        # MVT coordinates are quantized; inspect at the original anchor.
                        "source_lng": point.x / WORLD * 180,
                        "source_lat": math.degrees(math.atan(math.sinh(point.y / WORLD * math.pi))),
                        "point_count": 1,
                        "aggregate": False,
                        "anchor": "source_geometry",
                    },
                }
            )
        return gzip_tile({self.kind + "_summary": features}, bounds)

    def occupied(self):
        # A bounding-box centre can lie in empty space or even in another tile.
        # Preparation must use the very same interior anchor as tile encoding.
        coordinates = set()
        cutoffs = {z: self.area_cutoff(z) for z in range(4, self.maxzoom + 1)}
        with self.connect() as db:
            for raw, area in db.execute(
                "SELECT geometry,area FROM features WHERE kind=?", (self.kind,)
            ):
                geometry = from_wkb(raw)
                if geometry.is_empty:
                    continue
                point = _anchor(geometry)
                for z, cutoff in cutoffs.items():
                    if cutoff is not None and not 0 < area < cutoff:
                        continue
                    coordinates.add((z, *_owner(point, z)))
        return sorted(coordinates)


def store(kind):
    if kind not in CONFIG:
        raise HTTPException(404, "Nezināms pārskata slānis.")
    if kind not in _STORES:
        _STORES[kind] = SummaryStore(CONFIG[kind][0], kind, CONFIG[kind][1])
    return _STORES[kind]


@router.get("/manifest")
def manifest(response: Response = None):
    if response is not None:
        response.headers["Cache-Control"] = "no-cache"
    return {"layers": {kind: store(kind).manifest() for kind in CONFIG}}


@router.get("/{kind}/{generation}/{z}/{x}/{y}.mvt")
async def tile(kind: str, generation: str, z: int, x: int, y: int):
    return await store(kind).tile_response(generation, z, x, y)


def _prepare(task):
    path, kind, mode, generation, z, x, y = task
    return SummaryStore(path, kind, mode).persist_prepared(generation, z, x, y)


def prepare(s, workers=4):
    if not 1 <= workers <= 4:
        raise ValueError("Use one to four preparation workers")
    current = s.manifest()
    if not current.get("complete"):
        raise ValueError("Complete native snapshot required")
    generation = current["generation"]
    started = time.monotonic()
    tasks = [(str(s.path), s.kind, s.mode, generation, *coordinate) for coordinate in s.occupied()]
    print(json.dumps({"kind": s.kind, "tiles": len(tasks)}), flush=True)
    total = run_preparation(
        ProcessPoolExecutor,
        _prepare,
        tasks,
        workers,
        100,
        lambda count, _: {"kind": s.kind, "prepared": count, "total": len(tasks)},
    )
    if s.manifest()["generation"] != generation:
        raise ValueError("Source changed during preparation")
    result = {
        "complete": True,
        "generation": generation,
        "minzoom": 4,
        "maxzoom": s.maxzoom,
        "tiles": len(tasks),
        "bytes": total,
        "seconds": round(time.monotonic() - started, 2),
        "coverage": "eligible-source-locations-with-subpixel-deduplication",
        "representation": "source-object-locations",
    }
    write_json_atomic(s.ready_path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["all", *CONFIG], default="all", nargs="?")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    for kind in CONFIG if args.kind == "all" else [args.kind]:
        print(json.dumps(prepare(store(kind), args.workers)), flush=True)


if __name__ == "__main__":
    main()
