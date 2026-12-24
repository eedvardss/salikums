"""Prepare GEO RĪGA 3D open data for the map, once, into ``.runtime/georiga-3d``.

    python -m atlas.maps.georiga.import_3d lod2 [--dry-run] [--only kleisti,kipsala]
    python -m atlas.maps.georiga.import_3d lod1 [--dry-run]
    python -m atlas.maps.georiga.import_3d dtm  [--dry-run] [--step 1] [--sheets 4311-21.3,...]
    python -m atlas.maps.georiga.import_3d status

Sources (CC BY 4.0, Rīgas valstspilsētas pašvaldība / GEO RĪGA) are downloaded
to ``.runtime/georiga-3d/sources`` and kept for reruns. Every product is built
in a staging SQLite file next to its destination and published by an atomic
rename only after it is complete, so the running API never sees a partial
dataset. Each product records source URLs, dates, sizes and SHA-256 hashes.
"""

import argparse
import gzip
import hashlib
import json
import math
import sqlite3
import struct
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import numpy as np
import shapely
from shapely import to_wkb
from shapely.geometry import LineString, mapping
from shapely.ops import transform

from ..cache import staging_file, write_atomic
from ..tiles import tile_bounds, tile_range
from ..vector.store import gzip_tile, publish_snapshot
from . import models_3d as g
from . import relief

CONVERTER = "georiga-3d-2"
CELL = 250.0  # metres: full-detail LOD2 tile
BLOCK = 1000.0  # metres: coarse overview tile and its 16 detail children
# Screen-space error budget (deck.gl default 16 px): blocks appear from about
# zoom 13.5 and are replaced by full detail from about zoom 14.8 (see docs).
ROOT_ERROR = 60.0
BLOCK_ERROR = 24.0
COARSE_MIN_AREA = 12.0

LOD2_SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE areas(id TEXT PRIMARY KEY, label TEXT NOT NULL, source TEXT NOT NULL);
CREATE TABLE buildings(id INTEGER PRIMARY KEY, area TEXT NOT NULL, objectid INTEGER,
  base REAL NOT NULL, top REAL NOT NULL, roof REAL NOT NULL, footprint_area REAL NOT NULL,
  triangles INTEGER NOT NULL, cell TEXT NOT NULL, block TEXT NOT NULL, footprint BLOB NOT NULL);
CREATE VIRTUAL TABLE spatial USING rtree(id, minx, maxx, miny, maxy);
CREATE TABLE tiles(path TEXT PRIMARY KEY, data BLOB NOT NULL);
"""
DTM_SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE grid(col INTEGER, row INTEGER, data BLOB NOT NULL, PRIMARY KEY(col, row));
CREATE TABLE hillshade(z INTEGER, x INTEGER, y INTEGER, data BLOB NOT NULL, PRIMARY KEY(z, x, y));
CREATE TABLE contours(z INTEGER, x INTEGER, y INTEGER, data BLOB NOT NULL, PRIMARY KEY(z, x, y));
"""


def log(**fields):
    print(json.dumps(fields, ensure_ascii=False, default=str), flush=True)


def now():
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"
        size /= 1024
    return str(size)


# ---------------------------------------------------------------- LOD2


def _pack_parts(triangles, shade, roof):
    return (
        struct.pack("<I", len(triangles))
        + np.ascontiguousarray(triangles, "<f4").tobytes()
        + shade.astype(np.uint8).tobytes()
        + roof.astype(np.uint8).tobytes()
    )


def _unpack_parts(blob):
    (count,) = struct.unpack_from("<I", blob)
    triangles = np.frombuffer(blob, "<f4", count * 9, 4).reshape(count, 3, 3).astype(np.float64)
    offset = 4 + count * 36
    shade = np.frombuffer(blob, np.uint8, count, offset)
    roof = np.frombuffer(blob, np.uint8, count, offset + count).astype(bool)
    return triangles, shade, roof


def _key(x, y, size):
    return f"{math.floor(x / size)}_{math.floor(y / size)}"


def _origin(key, size):
    ix, iy = (int(v) for v in key.split("_"))
    return ix * size, iy * size


def import_lod2(only=None, dry_run=False, workers=6):
    package = g.ckan_resources("lod2")
    resources = _lod2_resources(package, only)
    if dry_run:
        _log_lod2_estimate(resources)
        return None
    g.STORE.mkdir(parents=True, exist_ok=True)
    stage = staging_file(g.STORE, "lod2-stage-")
    parts_path = staging_file(g.STORE, "lod2-parts-")
    db = sqlite3.connect(stage)
    parts = sqlite3.connect(parts_path)
    started = time.monotonic()
    try:
        _create_lod2_tables(db, parts)
        digest = hashlib.sha256(CONVERTER.encode())
        sources, buildings, skipped = _import_lod2_areas(db, parts, resources, digest, started)
        if not buildings:
            raise ValueError(
                f"Source has no usable LOD2 buildings ({skipped} skipped in {len(sources)} areas)"
            )
        parts.execute("CREATE INDEX part_cell ON parts(cell)")
        tileset, sizes = _lod2_tiles(db, parts, workers, digest)
        digest.update(json.dumps(tileset, sort_keys=True).encode())
        # Tile URLs are immutable: the version covers sources and every byte served.
        generation = digest.hexdigest()[:16]
        triangles = db.execute("SELECT sum(triangles) FROM buildings").fetchone()[0]
        counts = {"buildings": buildings, "skipped": skipped, "triangles": triangles}
        metadata = _lod2_metadata(db, package, resources, only, generation, tileset, sizes, counts)
        db.executemany("INSERT INTO metadata VALUES(?,?)", metadata.items())
        db.commit()
        db.close()
        parts.close()
        stage.replace(g.LOD2_PATH)
        report = {
            "dataset": "lod2",
            "generation": generation,
            **counts,
            "areas": len(sources),
            "source_bytes": sum(s["size"] or 0 for s in sources),
            "output_bytes": g.LOD2_PATH.stat().st_size,
            "tiles": sizes,
            "seconds": round(time.monotonic() - started),
            "sources": sources,
            "created": metadata["created"],
        }
        write_atomic(g.STORE / "lod2.report.json", json.dumps(report, ensure_ascii=False, indent=1))
        return report
    except BaseException:
        db.close()
        parts.close()
        stage.unlink(missing_ok=True)
        raise
    finally:
        parts_path.unlink(missing_ok=True)


def _lod2_resources(package, only):
    """The package's area resources, narrowed to ``only`` (every id must exist)."""
    resources = package["resources"]
    if not only:
        return resources
    resources = [r for r in resources if r["id"] in only]
    missing = set(only) - {r["id"] for r in resources}
    if missing:
        raise SystemExit(f"Unknown LOD2 areas: {', '.join(sorted(missing))}")
    return resources


def _log_lod2_estimate(resources):
    total = sum(r["size"] or 0 for r in resources)
    have = sum(
        (g.SOURCES / "lod2" / r["file"]).stat().st_size
        for r in resources
        if (g.SOURCES / "lod2" / r["file"]).is_file()
    )
    log(
        dataset="lod2",
        areas=len(resources),
        source_bytes=total,
        source=human(total),
        to_download=human(max(0, total - have)),
        # Measured on Ķīpsala, Kleisti and Vecpilsēta: about 1/9 of the CityGML.
        estimated_output=human(total / 9),
    )


def _create_lod2_tables(db, parts):
    db.execute("PRAGMA journal_mode=OFF")
    db.executescript(LOD2_SCHEMA)
    parts.execute("PRAGMA journal_mode=OFF")
    parts.execute(
        "CREATE TABLE parts(building INTEGER PRIMARY KEY, cell TEXT NOT NULL, data BLOB NOT NULL)"
    )


def _import_lod2_areas(db, parts, resources, digest, started):
    """Download and load every area; return its source records, building and skip counts."""
    sources, next_id, skipped = [], 1, 0
    for resource in resources:
        path, sha = g.download(resource, g.SOURCES / "lod2")
        digest.update(sha.encode())
        count, missed = _load_lod2_area(db, parts, resource["id"], path, next_id)
        next_id += count
        skipped += missed
        source = {**resource, "sha256": sha, "buildings": count}
        sources.append(source)
        db.execute(
            "INSERT INTO areas VALUES(?,?,?)",
            (resource["id"], resource["label"], json.dumps(source)),
        )
        db.commit()
        parts.commit()
        log(
            dataset="lod2",
            area=resource["id"],
            buildings=count,
            seconds=round(time.monotonic() - started),
        )
    return sources, next_id - 1, skipped


def _load_lod2_area(db, parts, area, path, first_id):
    """Insert one area's buildings with ids from ``first_id``; return (inserted, skipped)."""
    count = skipped = 0
    with g.open_citygml(path) as stream:
        for item in g.iter_city_objects(stream):
            model = g.building(item.triangles)
            if model is None:
                skipped += 1
                continue
            _insert_lod2_building(db, parts, first_id + count, area, item, model)
            count += 1
    return count, skipped


def _insert_lod2_building(db, parts, building_id, area, item, model):
    """One building row, its spatial index entry and its cell-local mesh parts."""
    centre = model.footprint.centroid
    cell = _key(centre.x, centre.y, CELL)
    block = _key(centre.x, centre.y, BLOCK)
    ox, oy = _origin(cell, CELL)
    local = model.triangles - np.array([ox, oy, model.base])
    minx, miny, maxx, maxy = model.footprint.bounds
    objectid = item.attributes.get("OBJECTID")
    db.execute(
        "INSERT INTO buildings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            building_id,
            area,
            objectid if isinstance(objectid, int) else None,
            round(model.base, 2),
            round(model.top, 2),
            round(model.roof_mean, 2),
            round(model.footprint.area, 1),
            len(local),
            cell,
            block,
            to_wkb(model.footprint),
        ),
    )
    db.execute("INSERT INTO spatial VALUES(?,?,?,?,?)", (building_id, minx, maxx, miny, maxy))
    parts.execute(
        "INSERT INTO parts VALUES(?,?,?)",
        (building_id, cell, _pack_parts(local, model.shade, model.roof)),
    )


def _lod2_metadata(db, package, resources, only, generation, tileset, sizes, counts):
    bounds = db.execute("SELECT min(minx), min(miny), max(maxx), max(maxy) FROM spatial").fetchone()
    blocks = {
        tuple(int(v) for v in key.split("_"))
        for (key,) in db.execute("SELECT DISTINCT block FROM buildings")
    }
    return {
        "complete": "true",
        "generation": generation,
        "converter": CONVERTER,
        "created": now(),
        "tileset": json.dumps(tileset, separators=(",", ":")),
        "bounds": json.dumps(g.wgs_bounds(bounds)),
        "buildings": str(counts["buildings"]),
        "skipped": str(counts["skipped"]),
        "triangles": str(counts["triangles"]),
        "source": json.dumps({k: v for k, v in package.items() if k != "resources"}),
        "areas": json.dumps([r["id"] for r in resources]),
        "source_modified": max((r["modified"] or "" for r in resources), default=""),
        "complete_city": "true" if not only else "false",
        "sizes": json.dumps(sizes),
        "coverage": json.dumps(g.coverage_runs(blocks, BLOCK)),
    }


def _lod2_tiles(db, parts, workers, digest):
    """Write detail (cell) and overview (block) b3dm tiles; return the tileset."""
    cells = {
        cell: (bounds, top)
        for cell, *bounds, top in db.execute(
            "SELECT b.cell, min(s.minx), min(s.miny), max(s.maxx), max(s.maxy), max(b.top - b.base) "
            "FROM buildings b JOIN spatial s ON s.id = b.id GROUP BY b.cell"
        )
    }
    blocks = _cells_by_block(cells)
    sizes = _write_lod2_tiles(db, parts, cells, blocks, workers, digest)
    written = {path for (path,) in db.execute("SELECT path FROM tiles")}
    tileset = _lod2_tileset(db, cells, blocks, written)
    return tileset, {k: {"count": v[0], "bytes": v[1]} for k, v in sizes.items()}


def _cells_by_block(cells):
    blocks = {}
    for cell in cells:
        ox, oy = _origin(cell, CELL)
        blocks.setdefault(_key(ox + 1, oy + 1, BLOCK), []).append(cell)
    return blocks


def _detail_meshes(parts, cell):
    """Full-detail meshes of one cell, moved back to absolute coordinates."""
    ox, oy = _origin(cell, CELL)
    meshes = []
    for (blob,) in parts.execute("SELECT data FROM parts WHERE cell = ?", (cell,)).fetchall():
        triangles, shade, roof = _unpack_parts(blob)
        triangles[..., 0] += ox
        triangles[..., 1] += oy
        meshes.append((triangles, shade, roof))
    return meshes


def _overview_meshes(db, block):
    """Coarse prisms of a block's larger footprints, extruded to their mean roof."""
    meshes = []
    for wkb, roof, base in db.execute(
        "SELECT footprint, roof, base FROM buildings WHERE block = ? AND footprint_area >= ?",
        (block, COARSE_MIN_AREA),
    ).fetchall():
        made = g.prism(shapely.from_wkb(wkb), 0.0, roof - base)
        if made:
            meshes.append(made)
    return meshes


def _encode_tile(task):
    kind, key, meshes = task
    size = CELL if kind == "cells" else BLOCK
    ox, oy = _origin(key, size)
    data = g.mesh_b3dm(meshes, (ox + size / 2, oy + size / 2))
    return kind, key, gzip.compress(data, compresslevel=6, mtime=0)


def _write_lod2_tiles(db, parts, cells, blocks, workers, digest):
    """Encode and store every non-empty tile; return [count, bytes] per kind."""
    sizes = {"cells": [0, 0], "blocks": [0, 0]}
    # SQLite handles are used only on this thread; workers only encode.
    tasks = (
        (("cells", cell, _detail_meshes(parts, cell)) for cell in cells),
        (("blocks", b, _overview_meshes(db, b)) for b in blocks),
    )
    with ThreadPoolExecutor(workers) as pool:
        for stream in tasks:
            for kind, key, data in pool.map(_encode_tile, (t for t in stream if t[2])):
                db.execute("INSERT INTO tiles VALUES(?,?)", (f"{kind}/{key}.b3dm", data))
                digest.update(f"{kind}/{key}".encode() + hashlib.sha256(data).digest())
                sizes[kind][0] += 1
                sizes[kind][1] += len(data)
    db.commit()
    return sizes


def _cell_tile(cells, cell):
    bounds, top = cells[cell]
    return {
        "boundingVolume": {"region": g.region(bounds, top)},
        "geometricError": 0,
        "content": {"uri": f"cells/{cell}.b3dm"},
    }


def _block_tile(cells, block, members, written):
    """A block refined by its written cells, or None when no cell tile was written."""
    members = [m for m in sorted(members) if f"cells/{m}.b3dm" in written]
    if not members:
        return None
    bounds = [
        min(cells[m][0][0] for m in members),
        min(cells[m][0][1] for m in members),
        max(cells[m][0][2] for m in members),
        max(cells[m][0][3] for m in members),
    ]
    top = max(cells[m][1] for m in members)
    tile = {
        "boundingVolume": {"region": g.region(bounds, top)},
        "geometricError": BLOCK_ERROR,
        "refine": "REPLACE",
        "children": [_cell_tile(cells, m) for m in members],
    }
    if f"blocks/{block}.b3dm" in written:
        tile["content"] = {"uri": f"blocks/{block}.b3dm"}
    return tile


def _lod2_tileset(db, cells, blocks, written):
    children = []
    for block, members in sorted(blocks.items()):
        tile = _block_tile(cells, block, members, written)
        if tile is not None:
            children.append(tile)
    everything = db.execute(
        "SELECT min(minx), min(miny), max(maxx), max(maxy) FROM spatial"
    ).fetchone()
    tallest = max(top for _, top in cells.values())
    return {
        "asset": {
            "version": "1.0",
            "gltfUpAxis": "Z",
            "copyright": "GEO RĪGA · Rīgas valstspilsētas pašvaldība · CC BY 4.0",
        },
        "geometricError": ROOT_ERROR * 4,
        "root": {
            "boundingVolume": {"region": g.region(everything, tallest)},
            "geometricError": ROOT_ERROR,
            "refine": "REPLACE",
            "children": children,
        },
    }


# ---------------------------------------------------------------- LOD1


def import_lod1(dry_run=False):
    package = g.ckan_resources("lod1")
    if len(package["resources"]) != 1:
        raise ValueError("Expected one city-wide LOD1 CityGML resource")
    resource = package["resources"][0]
    if dry_run:
        log(
            dataset="lod1",
            source=human(resource["size"] or 0),
            unpacked="≈2.4 GB CityGML (streamed from the zip, never extracted)",
            estimated_output="≈60 MB vector store",
        )
        return None
    started = time.monotonic()
    path, sha = g.download(resource, g.SOURCES / "lod1")
    stats = {"buildings": 0, "skipped": 0, "height_mismatch": 0}
    blocks = set()

    def features():
        with g.open_citygml(path) as stream:
            for item in g.iter_city_objects(stream):
                attributes = item.attributes
                height, base = attributes.get("BLDGHEIGHT"), attributes.get("BASEELEV")
                footprint = _lod1_footprint(item.triangles)
                if footprint is None or not isinstance(height, (int, float)) or height <= 0:
                    stats["skipped"] += 1
                    continue
                measured = item.triangles[..., 2].max() - item.triangles[..., 2].min()
                if abs(measured - height) > 1.0:
                    stats["height_mismatch"] += 1
                stats["buildings"] += 1
                centre = footprint.centroid
                blocks.add((math.floor(centre.x / BLOCK), math.floor(centre.y / BLOCK)))
                objectid = attributes.get("OBJECTID")
                yield {
                    "kind": "georigaLod1",
                    "source_id": str(objectid if objectid is not None else stats["buildings"]),
                    "geometry": transform(g.TO_MERCATOR.transform, footprint),
                    "properties": {
                        "height": round(float(height), 1),
                        "base": round(float(base), 1) if isinstance(base, (int, float)) else None,
                        "objectid": objectid if isinstance(objectid, int) else None,
                        "area": round(footprint.area),
                    },
                }
        # Layer metadata is written after the last feature: coverage is known now.
        metadata["georigaLod1"]["coverage"] = g.coverage_runs(blocks, BLOCK)

    metadata = {
        "georigaLod1": {
            "complete": True,
            "geometryType": "polygon",
            "sourceUrl": g.PAGES["lod1"],
            "attribution": g.ATTRIBUTION,
            "sourceModified": resource["modified"],
            "sourceSha256": sha,
            "sourceSize": resource["size"],
            "fetchedAt": now(),
        }
    }
    result = publish_snapshot(g.LOD1_PATH, metadata, features())
    report = {
        "dataset": "lod1",
        **result,
        **stats,
        "source": {**resource, "sha256": sha},
        "output_bytes": g.LOD1_PATH.stat().st_size,
        "seconds": round(time.monotonic() - started),
        "created": now(),
    }
    write_atomic(g.STORE / "lod1.report.json", json.dumps(report, ensure_ascii=False, indent=1))
    return report


def _lod1_footprint(triangles):
    """Ground plate of a block model: the union of its downward faces."""
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normal, axis=1)
    usable = length > 1e-6
    down = usable & (normal[:, 2] < -g.UP * length)
    chosen = (
        triangles[down]
        if down.any()
        else triangles[usable & (np.abs(normal[:, 2]) >= g.UP * length)]
    )
    return g.triangle_footprint(chosen) if len(chosen) else None


# ---------------------------------------------------------------- DTM

HILLSHADE_ZOOMS = range(12, 17)
CONTOUR_ZOOMS = range(13, 17)
TILE_PIXELS = 256
GRID_CHUNK = 250
# Ground-pixel size (m) of a 256 px tile at Rīga's latitude is about
# 20.8 / 2 ** (z - 12); pick the coarsest pyramid level that keeps it sharp.
HILLSHADE_LEVEL = {12: 20, 13: 10, 14: 5, 15: 2, 16: 1}
EXAGGERATION = {1: 1.6, 2: 2.0, 5: 2.6, 10: 3.2, 20: 4.0}
CONTOUR_LEVEL = {13: 10, 14: 5, 15: 2, 16: 1}
CONTOUR_SMOOTH = {1: 3, 2: 2, 5: 1, 10: 1}
CONTOUR_INTERVAL = {13: 5.0, 14: 1.0, 15: 1.0, 16: 1.0}
MAJOR_INTERVAL = 5.0


class Mosaic:
    """Sheet grids at several resolutions, assembled into windows on demand."""

    def __init__(self, sheets, step):
        self.step = step
        self.sheets = sheets  # name -> (bounds, grid)
        self.west = min(b[0] for b, _ in sheets.values())
        self.north = max(b[3] for b, _ in sheets.values())
        self.levels = {1: {name: grid for name, (_, grid) in sheets.items()}}
        size = next(iter(sheets.values()))[1].shape[0]
        for factor in (2, 5, 10, 20):
            if size % factor == 0:
                self.levels[factor] = {
                    name: relief.block_mean(grid, factor) for name, (_, grid) in sheets.items()
                }

    def nearest_level(self, metres):
        factors = sorted(f for f in self.levels if f * self.step <= max(metres, self.step))
        return factors[-1]

    def window(self, factor, west, south, east, north):
        """Grid covering the box at ``factor`` x step, with its top-left corner."""
        cell = self.step * factor
        c0 = math.floor((west - self.west) / cell)
        r0 = math.floor((self.north - north) / cell)
        c1 = math.ceil((east - self.west) / cell)
        r1 = math.ceil((self.north - south) / cell)
        out = np.full((r1 - r0, c1 - c0), np.nan, dtype=np.float32)
        for name, (bounds, _) in self.sheets.items():
            grid = self.levels[factor][name]
            sc0 = round((bounds[0] - self.west) / cell)
            sr0 = round((self.north - bounds[3]) / cell)
            rows, cols = grid.shape
            a0, a1 = max(r0, sr0), min(r1, sr0 + rows)
            b0, b1 = max(c0, sc0), min(c1, sc0 + cols)
            if a0 < a1 and b0 < b1:
                out[a0 - r0 : a1 - r0, b0 - c0 : b1 - c0] = grid[
                    a0 - sr0 : a1 - sr0, b0 - sc0 : b1 - sc0
                ]
        return out, (self.west + c0 * cell, self.north - r0 * cell), cell


def _tile_lks_box(z, x, y, margin):
    west, south, east, north = tile_bounds(z, x, y)
    xs = np.linspace(west, east, 9)
    ys = np.linspace(south, north, 9)
    gx, gy = np.meshgrid(xs, ys)
    ex, ny = g.FROM_MERCATOR.transform(gx.ravel(), gy.ravel())
    return (min(ex) - margin, min(ny) - margin, max(ex) + margin, max(ny) + margin)


def hillshade_tile(mosaic, z, x, y):
    from io import BytesIO

    from PIL import Image

    factor = mosaic.nearest_level(HILLSHADE_LEVEL[z])
    cell = mosaic.step * factor
    box = _tile_lks_box(z, x, y, 3 * cell)
    values, (left, top), cell = mosaic.window(factor, *box)
    if not np.isfinite(values).any():
        return None
    shade = relief.hillshade(values, cell, exaggeration=EXAGGERATION.get(factor * mosaic.step, 2.0))
    west, _, east, north = tile_bounds(z, x, y)
    span = (east - west) / TILE_PIXELS
    centres = (np.arange(TILE_PIXELS) + 0.5) * span
    mx, my = np.meshgrid(west + centres, north - centres)
    ex, ny = g.FROM_MERCATOR.transform(mx.ravel(), my.ravel())
    col = (np.asarray(ex) - left) / cell - 0.5
    row = (top - np.asarray(ny)) / cell - 0.5
    sampled = _bilinear(shade, row, col).reshape(TILE_PIXELS, TILE_PIXELS)
    if not np.isfinite(sampled).any():
        return None
    out = BytesIO()
    Image.fromarray(relief.shade_rgba(sampled), "RGBA").save(
        out, "WEBP", quality=80, alpha_quality=85, method=4
    )
    return out.getvalue()


def _bilinear(grid, row, col):
    rows, cols = grid.shape
    r0 = np.floor(row).astype(np.int64)
    c0 = np.floor(col).astype(np.int64)
    fr, fc = row - r0, col - c0
    inside = (r0 >= 0) & (c0 >= 0) & (r0 + 1 < rows) & (c0 + 1 < cols)
    r0c, c0c = np.clip(r0, 0, rows - 2), np.clip(c0, 0, cols - 2)
    a, b = grid[r0c, c0c], grid[r0c, c0c + 1]
    c, d = grid[r0c + 1, c0c], grid[r0c + 1, c0c + 1]
    value = a * (1 - fr) * (1 - fc) + b * (1 - fr) * fc + c * fr * (1 - fc) + d * fr * fc
    return np.where(inside, value, np.nan)


def contour_tile(mosaic, z, x, y):
    factor = mosaic.nearest_level(CONTOUR_LEVEL[z])
    cell = mosaic.step * factor
    radius = CONTOUR_SMOOTH.get(factor * mosaic.step, 1)
    box = _tile_lks_box(z, x, y, (radius * 3 + 4) * cell)
    values, (left, top), cell = mosaic.window(factor, *box)
    if not np.isfinite(values).any():
        return None
    smooth = relief.nan_box_blur(values, radius)
    bounds = tile_bounds(z, x, y)
    span = bounds[2] - bounds[0]
    clip = (
        bounds[0] - span / 32,
        bounds[1] - span / 32,
        bounds[2] + span / 32,
        bounds[3] + span / 32,
    )
    pixel = span / 512
    interval = CONTOUR_INTERVAL[z]
    features = []
    for level in relief.contour_levels(np.nanmin(smooth), np.nanmax(smooth), interval):
        for line in relief.contour_lines(smooth, level):
            if len(line) < 2:
                continue
            ex = left + (line[:, 1] + 0.5) * cell
            ny = top - (line[:, 0] + 0.5) * cell
            mx, my = g.TO_MERCATOR.transform(ex, ny)
            geometry = shapely.clip_by_rect(LineString(np.column_stack([mx, my])), *clip)
            closed = np.allclose(line[0], line[-1])
            for part in shapely.get_parts(geometry):
                if part.is_empty or part.length < pixel * (40 if closed else 12):
                    continue
                part = part.simplify(pixel * 0.6)
                major = abs(level / MAJOR_INTERVAL - round(level / MAJOR_INTERVAL)) < 1e-6
                features.append(
                    {
                        "geometry": part,
                        "properties": {
                            "ele": int(level) if float(level).is_integer() else level,
                            "major": major,
                        },
                    }
                )
    if not features:
        return None
    return gzip_tile({"contours": features}, bounds)


def dtm_grids(sheets, step, workers):
    """Per-sheet grids at ``step`` metres, cached under sources/ keyed by ETag."""
    directory = g.SOURCES / "dtm"
    directory.mkdir(parents=True, exist_ok=True)
    grids, records = {}, []
    for sheet in sheets:
        info = g.head(sheet["url"])
        cache = directory / f"{sheet['name']}.s{step:g}.npy"
        sidecar = cache.with_suffix(".json")
        try:
            known = json.loads(sidecar.read_text())
        except (OSError, ValueError):
            known = {}
        if (
            cache.is_file()
            and known.get("etag") == info["etag"]
            and known.get("size") == info["size"]
        ):
            grid = np.load(cache)
        else:
            began = time.monotonic()
            layout = g.read_tiff_layout(sheet["url"], info["size"])
            left, top = layout.origin
            width = layout.width * layout.pixel
            expected = sheet["bounds"]
            if (
                abs(left - expected[0]) > 1
                or abs(top - expected[3]) > 1
                or abs(width - (expected[2] - expected[0])) > 1
            ):
                raise ValueError(
                    f"Sheet {sheet['name']} georeferencing differs from the sheet index"
                )

            def progress(done, rows, name=sheet["name"]):
                log(dataset="dtm", sheet=name, rows=f"{done}/{rows}")

            grid = g.sample_rows(sheet["url"], layout, step, workers, progress)
            np.save(cache, grid)
            known = {
                **info,
                "url": sheet["url"],
                "step": step,
                "sampled": now(),
                "grid_sha256": g.file_sha256(cache),
                "pixel": layout.pixel,
                "seconds": round(time.monotonic() - began),
            }
            write_atomic(sidecar, json.dumps(known))
        grids[sheet["name"]] = (sheet["bounds"], grid)
        records.append(
            {
                **sheet,
                **{k: known.get(k) for k in ("etag", "size", "modified", "grid_sha256", "sampled")},
            }
        )
        log(dataset="dtm", sheet=sheet["name"], ready=True)
    return grids, records


def check_chunk_alignment(index, step):
    """Every sheet must split into whole GRID_CHUNK blocks on the mosaic's chunk grid.

    The elevation lookup reads cell (row % chunk, col % chunk) of chunk (row // chunk,
    col // chunk); a short or offset block would answer with another cell's height.
    """
    if not index:
        return
    west, north = min(s["bounds"][0] for s in index), max(s["bounds"][3] for s in index)
    for sheet in index:
        b = sheet["bounds"]
        for metres in (b[2] - b[0], b[3] - b[1], b[0] - west, north - b[3]):
            cells = metres / step
            if abs(cells - round(cells)) > 1e-6 or round(cells) % GRID_CHUNK:
                raise ValueError(
                    f"DTM step {step:g} m does not split sheet {sheet['name']} into whole {GRID_CHUNK}-cell chunks"
                )


def import_dtm(step=1.0, sheets=None, dry_run=False, workers=32):
    index = g.dtm_sheets()
    if sheets:
        index = [s for s in index if s["name"] in sheets]
    check_chunk_alignment(index, step)
    if dry_run:
        _log_dtm_estimate(index, step)
        return None
    started = time.monotonic()
    grids, records = dtm_grids(index, step, workers)
    low, high = _elevation_range(grids)
    mosaic = Mosaic(grids, step)
    stage = staging_file(g.STORE, "dtm-stage-")
    db = sqlite3.connect(stage, check_same_thread=False)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.executescript(DTM_SCHEMA)
        _write_elevation_grid(db, grids, mosaic, step)
        db.commit()
        wgs = g.wgs_bounds(_grids_extent(grids))
        coverage = shapely.union_all([shapely.box(*b) for b, _ in grids.values()])
        content = hashlib.sha256()
        counts = {
            table: _write_raster_product(
                db, table, zooms, render, mosaic, wgs, coverage, workers, content
            )
            for table, zooms, render in (
                ("hillshade", HILLSHADE_ZOOMS, hillshade_tile),
                ("contours", CONTOUR_ZOOMS, contour_tile),
            )
        }
        generation = _dtm_generation(step, records, content)
        metadata = {
            "complete": "true",
            "generation": generation,
            "converter": CONVERTER,
            "created": now(),
            "step": str(step),
            "west": str(mosaic.west),
            "north": str(mosaic.north),
            "chunk": str(GRID_CHUNK),
            "bounds": json.dumps(wgs),
            "elevation": json.dumps([round(low, 2), round(high, 2)], allow_nan=False),
            "sheets": json.dumps(records),
            "coverage": json.dumps(mapping(transform(g.TO_WGS.transform, coverage.simplify(1)))),
            "contourIntervals": json.dumps(CONTOUR_INTERVAL),
            "products": json.dumps(counts),
            "source": json.dumps(
                {"page": g.PAGES["dtm"], "index": g.DTM_SHEETS, "license": g.LICENSE}
            ),
        }
        db.executemany("INSERT INTO metadata VALUES(?,?)", metadata.items())
        db.commit()
        db.close()
        stage.replace(g.DTM_PATH)
        report = {
            "dataset": "dtm",
            "generation": generation,
            "sheets": len(records),
            "step": step,
            "elevation": [round(low, 2), round(high, 2)],
            "products": counts,
            "output_bytes": g.DTM_PATH.stat().st_size,
            "seconds": round(time.monotonic() - started),
            "sources": records,
            "created": metadata["created"],
        }
        write_atomic(
            g.STORE / "dtm.report.json",
            json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False),
        )
        return report
    except BaseException:
        db.close()
        stage.unlink(missing_ok=True)
        raise


def _log_dtm_estimate(index, step):
    size = g.head(index[0]["url"])["size"] if index else 0
    rows = round(2500 / step)
    log(
        dataset="dtm",
        sheets=len(index),
        source=f"{len(index)} × {human(size)} GeoTIFF (10 cm, float32, never downloaded whole)",
        to_fetch=human(len(index) * rows * 25000 * 4),
        sampled_grid=human(len(index) * rows * rows * 4),
        estimated_output="≈150–250 MB (grid, hillshade z12–16, contours z13–16)",
    )


def _elevation_range(grids):
    """Lowest and highest sampled height over every sheet; an error when there is none."""
    low, high = math.inf, -math.inf
    for _, grid in grids.values():
        if np.isfinite(grid).any():
            low, high = min(low, float(np.nanmin(grid))), max(high, float(np.nanmax(grid)))
    if not math.isfinite(low):
        raise ValueError(f"DTM sheets have no finite heights ({len(grids)} sampled)")
    return low, high


def _grids_extent(grids):
    return (
        min(b[0] for b, _ in grids.values()),
        min(b[1] for b, _ in grids.values()),
        max(b[2] for b, _ in grids.values()),
        max(b[3] for b, _ in grids.values()),
    )


def _write_elevation_grid(db, grids, mosaic, step):
    """Store every sheet as zlib'd centimetre chunks on the mosaic's chunk grid."""
    for bounds, grid in grids.values():
        col0 = round((bounds[0] - mosaic.west) / step)
        row0 = round((mosaic.north - bounds[3]) / step)
        if (
            col0 % GRID_CHUNK
            or row0 % GRID_CHUNK
            or grid.shape[0] % GRID_CHUNK
            or grid.shape[1] % GRID_CHUNK
        ):
            raise ValueError("DTM sheet grid is not made of whole, aligned elevation chunks")
        for r in range(0, grid.shape[0], GRID_CHUNK):
            for c in range(0, grid.shape[1], GRID_CHUNK):
                _write_elevation_chunk(
                    db, grid[r : r + GRID_CHUNK, c : c + GRID_CHUNK], col0 + c, row0 + r
                )


def _write_elevation_chunk(db, chunk, col, row):
    if not np.isfinite(chunk).any():
        return
    centimetres = np.where(np.isfinite(chunk), np.round(chunk * 100), -32768).astype("<i2")
    db.execute(
        "INSERT INTO grid VALUES(?,?,?)",
        (col // GRID_CHUNK, row // GRID_CHUNK, zlib.compress(centimetres.tobytes(), 6)),
    )


def _raster_jobs(zooms, wgs, coverage):
    """Every (z, x, y) of ``zooms`` whose LKS footprint touches the sampled coverage."""
    return [
        (z, tx, ty)
        for z in zooms
        for tx in tile_range(*wgs, z)[0]
        for ty in tile_range(*wgs, z)[1]
        if shapely.box(*_tile_lks_box(z, tx, ty, 0)).intersects(coverage)
    ]


def _write_raster_product(db, table, zooms, render, mosaic, wgs, coverage, workers, content):
    """Render and store one tile product; fold each tile into ``content``; return its totals."""
    jobs = _raster_jobs(zooms, wgs, coverage)
    written = size = 0

    def run(job):
        return job, render(mosaic, *job)

    with ThreadPoolExecutor(max(1, min(12, workers))) as pool:
        for done, ((z, x, y), data) in enumerate(pool.map(run, jobs), 1):
            if data:
                db.execute(f"INSERT INTO {table} VALUES(?,?,?,?)", (z, x, y, data))
                content.update(f"{table}/{z}/{x}/{y}".encode() + hashlib.sha256(data).digest())
                written += 1
                size += len(data)
            if done % 200 == 0 or done == len(jobs):
                log(dataset="dtm", product=table, tiles=f"{done}/{len(jobs)}", bytes=size)
    db.commit()
    return {"tiles": written, "bytes": size}


def _dtm_generation(step, records, content):
    digest = hashlib.sha256(CONVERTER.encode() + str(step).encode())
    for record in records:
        digest.update(f"{record['name']}:{record['etag']}".encode())
    digest.update(content.digest())
    return digest.hexdigest()[:16]


# ---------------------------------------------------------------- CLI


def status():
    result = {}
    for name, path in (("lod2", g.LOD2_PATH), ("lod1", g.LOD1_PATH), ("dtm", g.DTM_PATH)):
        report = g.STORE / f"{name}.report.json"
        try:
            details = json.loads(report.read_text())
            details.pop("sources", None)
            details.pop("source", None)
        except (OSError, ValueError):
            details = None
        result[name] = {
            "published": path.is_file(),
            "bytes": path.stat().st_size if path.is_file() else 0,
            "report": details,
        }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m atlas.maps.georiga.import_3d", description=__doc__.split("\n\n")[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)
    lod2 = commands.add_parser("lod2", help="Rīgas apkaimju LOD2 modeļi → 3D Tiles")
    lod2.add_argument(
        "--only", help="comma-separated area ids, e.g. kleisti,kipsala (partial city)"
    )
    lod2.add_argument("--workers", type=int, default=6)
    lod2.add_argument("--dry-run", action="store_true")
    lod1 = commands.add_parser("lod1", help="Rīgas LOD1 modelis → vector footprints with heights")
    lod1.add_argument("--dry-run", action="store_true")
    dtm = commands.add_parser("dtm", help="Digitālais reljefa modelis → hillshade and contours")
    dtm.add_argument(
        "--step", type=float, default=1.0, help="grid size in metres (multiple of 0.1)"
    )
    dtm.add_argument("--sheets", help="comma-separated sheet names (partial coverage)")
    dtm.add_argument("--workers", type=int, default=32)
    dtm.add_argument("--dry-run", action="store_true")
    commands.add_parser("status", help="published products and their reports")
    args = parser.parse_args(argv)

    def split(value):
        return [v.strip() for v in value.split(",") if v.strip()] if value else None

    if args.command == "lod2":
        result = import_lod2(split(args.only), args.dry_run, args.workers)
    elif args.command == "lod1":
        result = import_lod1(args.dry_run)
    elif args.command == "dtm":
        result = import_dtm(args.step, split(args.sheets), args.dry_run, args.workers)
    else:
        result = status()
    if result is not None:
        summary = {k: v for k, v in result.items() if k not in ("sources", "source")}
        print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
