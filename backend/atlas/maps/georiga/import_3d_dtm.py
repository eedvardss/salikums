"""Digital terrain model (GeoTIFF sheets) -> elevation grid, hillshade tiles and contour tiles."""

import hashlib
import json
import math
import sqlite3
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO

import numpy as np
import shapely
from PIL import Image
from shapely.geometry import LineString, mapping
from shapely.ops import transform

from ..cache import staging_file, write_atomic
from ..tiles import tile_bounds, tile_range
from ..vector.store import gzip_tile
from . import models_3d as g
from . import relief
from .import_3d_report import human, log, now, save_report

DTM_SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE grid(col INTEGER, row INTEGER, data BLOB NOT NULL, PRIMARY KEY(col, row));
CREATE TABLE hillshade(z INTEGER, x INTEGER, y INTEGER, data BLOB NOT NULL, PRIMARY KEY(z, x, y));
CREATE TABLE contours(z INTEGER, x INTEGER, y INTEGER, data BLOB NOT NULL, PRIMARY KEY(z, x, y));
"""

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


def _check_georeferencing(sheet, layout):
    """The GeoTIFF must cover the box the sheet index promises, to the metre."""
    west, _, east, north = sheet["bounds"]
    left, top = layout.origin
    width = layout.width * layout.pixel
    if abs(left - west) > 1 or abs(top - north) > 1 or abs(width - (east - west)) > 1:
        raise ValueError(f"Sheet {sheet['name']} georeferencing differs from the sheet index")


def _sample_sheet(sheet, info, cache, step, workers):
    """Read one sheet's grid from the published GeoTIFF into ``cache``; returns it and its record."""
    began = time.monotonic()
    layout = g.read_tiff_layout(sheet["url"], info["size"])
    _check_georeferencing(sheet, layout)

    def progress(done, rows):
        log(dataset="dtm", sheet=sheet["name"], rows=f"{done}/{rows}")

    grid = g.sample_rows(sheet["url"], layout, step, workers, progress)
    np.save(cache, grid)
    return grid, {
        **info,
        "url": sheet["url"],
        "step": step,
        "sampled": now(),
        "grid_sha256": g.file_sha256(cache),
        "pixel": layout.pixel,
        "seconds": round(time.monotonic() - began),
    }


def _sheet_grid(sheet, directory, step, workers):
    """One sheet's (grid, record), from the cache while the published file is unchanged."""
    info = g.head(sheet["url"])
    cache = directory / f"{sheet['name']}.s{step:g}.npy"
    sidecar = cache.with_suffix(".json")
    try:
        known = json.loads(sidecar.read_text())
    except (OSError, ValueError):
        known = {}
    unchanged = known.get("etag") == info["etag"] and known.get("size") == info["size"]
    if cache.is_file() and unchanged:
        return np.load(cache), known
    grid, record = _sample_sheet(sheet, info, cache, step, workers)
    write_atomic(sidecar, json.dumps(record))
    return grid, record


def dtm_grids(sheets, step, workers):
    """Per-sheet grids at ``step`` metres, cached under sources/ keyed by ETag."""
    directory = g.SOURCES / "dtm"
    directory.mkdir(parents=True, exist_ok=True)
    grids, records = {}, []
    for sheet in sheets:
        grid, known = _sheet_grid(sheet, directory, step, workers)
        grids[sheet["name"]] = (sheet["bounds"], grid)
        provenance = ("etag", "size", "modified", "grid_sha256", "sampled")
        records.append({**sheet, **{key: known.get(key) for key in provenance}})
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


@dataclass(frozen=True)
class RasterBuild:
    """The staging database and terrain that both tile products are rendered from."""

    db: sqlite3.Connection
    mosaic: Mosaic
    bounds: list  # WGS 84
    coverage: object  # shapely geometry of the sampled sheets, EPSG:3059
    workers: int
    content: object  # running SHA-256 of every stored tile


def _dtm_metadata(build, step, generation, elevation, records, products):
    coverage = transform(g.TO_WGS.transform, build.coverage.simplify(1))
    return {
        "complete": "true",
        "generation": generation,
        "converter": g.CONVERTER,
        "created": now(),
        "step": str(step),
        "west": str(build.mosaic.west),
        "north": str(build.mosaic.north),
        "chunk": str(GRID_CHUNK),
        "bounds": json.dumps(build.bounds),
        "elevation": json.dumps(elevation, allow_nan=False),
        "sheets": json.dumps(records),
        "coverage": json.dumps(mapping(coverage)),
        "contourIntervals": json.dumps(CONTOUR_INTERVAL),
        "products": json.dumps(products),
        "source": json.dumps({"page": g.PAGES["dtm"], "index": g.DTM_SHEETS, "license": g.LICENSE}),
    }


def _write_dtm(db, grids, records, step, workers):
    """Fill the staging database; returns the generation, products, elevation range and creation time."""
    elevation = [round(height, 2) for height in _elevation_range(grids)]
    build = RasterBuild(
        db=db,
        mosaic=Mosaic(grids, step),
        bounds=g.wgs_bounds(_grids_extent(grids)),
        coverage=shapely.union_all([shapely.box(*b) for b, _ in grids.values()]),
        workers=workers,
        content=hashlib.sha256(),
    )
    db.execute("PRAGMA journal_mode=OFF")
    db.executescript(DTM_SCHEMA)
    _write_elevation_grid(db, grids, build.mosaic, step)
    db.commit()
    products = {
        "hillshade": _write_raster_product(build, "hillshade", HILLSHADE_ZOOMS, hillshade_tile),
        "contours": _write_raster_product(build, "contours", CONTOUR_ZOOMS, contour_tile),
    }
    generation = _dtm_generation(step, records, build.content)
    metadata = _dtm_metadata(build, step, generation, elevation, records, products)
    db.executemany("INSERT INTO metadata VALUES(?,?)", metadata.items())
    db.commit()
    return generation, products, elevation, metadata["created"]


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
    stage = staging_file(g.STORE, "dtm-stage-")
    db = sqlite3.connect(stage, check_same_thread=False)
    try:
        generation, products, elevation, created = _write_dtm(db, grids, records, step, workers)
        db.close()
        stage.replace(g.DTM_PATH)
        report = {
            "dataset": "dtm",
            "generation": generation,
            "sheets": len(records),
            "step": step,
            "elevation": elevation,
            "products": products,
            "output_bytes": g.DTM_PATH.stat().st_size,
            "seconds": round(time.monotonic() - started),
            "sources": records,
            "created": created,
        }
        save_report(report)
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


def _write_raster_product(build, table, zooms, render):
    """Render and store one tile product; fold each tile into ``build.content``; return its totals."""
    jobs = _raster_jobs(zooms, build.bounds, build.coverage)
    written = size = 0

    def run(job):
        return job, render(build.mosaic, *job)

    with ThreadPoolExecutor(max(1, min(12, build.workers))) as pool:
        for done, ((z, x, y), data) in enumerate(pool.map(run, jobs), 1):
            if data:
                build.db.execute(f"INSERT INTO {table} VALUES(?,?,?,?)", (z, x, y, data))
                build.content.update(
                    f"{table}/{z}/{x}/{y}".encode() + hashlib.sha256(data).digest()
                )
                written += 1
                size += len(data)
            if done % 200 == 0 or done == len(jobs):
                log(dataset="dtm", product=table, tiles=f"{done}/{len(jobs)}", bytes=size)
    build.db.commit()
    return {"tiles": written, "bytes": size}


def _dtm_generation(step, records, content):
    digest = hashlib.sha256(g.CONVERTER.encode() + str(step).encode())
    for record in records:
        digest.update(f"{record['name']}:{record['etag']}".encode())
    digest.update(content.digest())
    return digest.hexdigest()[:16]
