"""LOD2 building models (one CityGML file per neighbourhood) -> 3D Tiles with a coarse overview level."""

import gzip
import hashlib
import json
import math
import sqlite3
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import shapely
from shapely import to_wkb

from ..cache import staging_file
from . import models_3d as g
from .import_3d_report import human, log, now, save_report

CELL = 250.0  # metres: full-detail tile; an overview tile spans g.BLOCK and its 16 cells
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
        digest = hashlib.sha256(g.CONVERTER.encode())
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
        build = Lod2Build(generation, tileset, sizes, counts)
        metadata = _lod2_metadata(db, package, resources, only, build)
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
        save_report(report)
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
    block = _key(centre.x, centre.y, g.BLOCK)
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


@dataclass(frozen=True)
class Lod2Build:
    """What the finished tile set consists of."""

    generation: str
    tileset: dict
    tile_sizes: dict
    counts: dict  # buildings, skipped, triangles


def _lod2_metadata(db, package, resources, only, build):
    bounds = db.execute("SELECT min(minx), min(miny), max(maxx), max(maxy) FROM spatial").fetchone()
    blocks = {
        tuple(int(v) for v in key.split("_"))
        for (key,) in db.execute("SELECT DISTINCT block FROM buildings")
    }
    return {
        "complete": "true",
        "generation": build.generation,
        "converter": g.CONVERTER,
        "created": now(),
        "tileset": json.dumps(build.tileset, separators=(",", ":")),
        "bounds": json.dumps(g.wgs_bounds(bounds)),
        "buildings": str(build.counts["buildings"]),
        "skipped": str(build.counts["skipped"]),
        "triangles": str(build.counts["triangles"]),
        "source": json.dumps({k: v for k, v in package.items() if k != "resources"}),
        "areas": json.dumps([r["id"] for r in resources]),
        "source_modified": max((r["modified"] or "" for r in resources), default=""),
        "complete_city": "true" if not only else "false",
        "sizes": json.dumps(build.tile_sizes),
        "coverage": json.dumps(g.coverage_runs(blocks, g.BLOCK)),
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
        blocks.setdefault(_key(ox + 1, oy + 1, g.BLOCK), []).append(cell)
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
    size = CELL if kind == "cells" else g.BLOCK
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
