"""Build the Latvia-wide relief overlay from the LĢIA open 20 m terrain model (once).

python -m atlas.maps.context.import_relief            # download (400 MB), read, shade, write tiles
python -m atlas.maps.context.import_relief --source DTM_Latvija_20m.7z   # reuse a downloaded archive
python -m atlas.maps.context.import_relief --overviews-only   # add zoom 5-7 overviews to the published tiles

Source: LĢIA "Digitālais reljefa modelis ar tīkla soli 20 m" (open data licence, CC BY 4.0),
a 4.7 GB text grid inside a 7z archive, read through bsdtar without unpacking it. Output in
.runtime/map-relief: ``hillshade.sqlite`` (PNG tiles z8-13), ``dtm-20m.npy`` (heights, cm),
``metadata.json``. Needs about 4 GB of memory and several minutes.
"""

import argparse
import io
import json
import math
import sqlite3
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request

import numpy as np
from PIL import Image
from pyproj import Transformer

from ...core.crawler import USER_AGENT
from ..cache import (
    file_sha256,
    no_redirect_opener,
    staging_file,
    stream_download,
    write_atomic,
)
from ..georiga.relief import block_mean, hillshade, shade_rgba
from ..tiles import LATVIA_LNGLAT, country_tiles, tile_bounds
from .relief import (
    HEIGHTS,
    MAXZOOM,
    MINZOOM,
    NODATA,
    RENDER_MINZOOM,
    ROOT,
    TILES,
    Grid,
)

PAGE = "https://www.lgia.gov.lv/lv/atvertie-dati"
SOURCE_URL = "https://s3.storage.pub.lvdc.gov.lv/lgia-opendata/citi/dtm/DTM_Latvija_20m.7z"
CATALOG = "https://data.gov.lv/dati/lv/dataset/digitlais-reljefa-modelis-ar-tkla-soli-20m"
MAX_ARCHIVE = 600 * 1024 * 1024
LEVELS = 7  # block means of 1..64 cells, so a coarse tile averages instead of aliasing
EXAGGERATION = 6.0
OVERVIEW_GAIN = 1.35  # per overview level (zoom 7, 6, 5)  # Latvia is flat: relief is stretched to read as light and shadow
_HTTP = no_redirect_opener("Unexpected relief source redirect")
_TO_LKS = Transformer.from_crs(3857, 3059, always_xy=True)


def download(path):
    request = Request(SOURCE_URL, headers={"User-Agent": USER_AGENT})
    with _HTTP.open(request, timeout=120) as response:
        stream_download(
            response, path, MAX_ARCHIVE, "Relief archive too large", "Relief download incomplete"
        )


def read_points(chunks, grid):
    """Heights (m, float32, NaN = none) from ``x y z`` text chunks in LKS-92 coordinates."""
    heights = np.full((grid.rows, grid.cols), np.nan, dtype=np.float32)
    rejected = 0
    tail = b""
    for chunk in chunks:
        data = tail + chunk
        cut = data.rfind(b"\n") + 1
        data, tail = data[:cut], data[cut:]
        values = np.fromstring(data, sep=" ", dtype=np.float64)
        if len(values) % 3:
            raise ValueError("Malformed terrain grid line")
        values = values.reshape(-1, 3)
        col = np.rint((values[:, 0] - grid.east0) / grid.cell).astype(np.int64)
        row = (grid.rows - 1) - np.rint((values[:, 1] - grid.north0) / grid.cell).astype(np.int64)
        inside = (col >= 0) & (col < grid.cols) & (row >= 0) & (row < grid.rows)
        rejected += int((~inside).sum())
        heights[row[inside], col[inside]] = values[inside, 2]
    if tail.strip():
        raise ValueError("Truncated terrain grid")
    if rejected:
        raise ValueError(f"{rejected} terrain points outside the grid")
    return heights


def shade_grid(heights, cell, strip=512):
    """Hillshade (0..1, NaN where no data) of the grid, one strip at a time."""
    shade = np.full(heights.shape, np.nan, dtype=np.float32)
    for first in range(0, heights.shape[0], strip):
        top, bottom = max(first - 1, 0), min(first + strip + 1, heights.shape[0])
        block = hillshade(heights[top:bottom].astype(np.float64), cell, exaggeration=EXAGGERATION)
        shade[first : min(first + strip, heights.shape[0])] = block[
            first - top : first - top + strip
        ]
    return shade


def pyramid(shade):
    return [block_mean(shade, 2**level) if level else shade for level in range(LEVELS)]


def sample(level, row, col):
    """NaN-aware bilinear lookup in float cell coordinates (cell centres on integers)."""
    rows, cols = level.shape
    r0, c0 = np.floor(row).astype(np.int64), np.floor(col).astype(np.int64)
    fr, fc = row - r0, col - c0
    total = np.zeros(row.shape)
    weight = np.zeros(row.shape)
    for dr, dc, w in (
        (0, 0, (1 - fr) * (1 - fc)),
        (0, 1, (1 - fr) * fc),
        (1, 0, fr * (1 - fc)),
        (1, 1, fr * fc),
    ):
        r, c = r0 + dr, c0 + dc
        inside = (r >= 0) & (r < rows) & (c >= 0) & (c < cols)
        value = np.full(row.shape, np.nan)
        value[inside] = level[r[inside], c[inside]]
        valid = np.isfinite(value)
        total += np.where(valid, value * w, 0)
        weight += np.where(valid, w, 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        result = total / weight
    result[weight < 0.5] = np.nan
    return result


def render_tile(levels, grid, z, x, y):
    """PNG bytes of one transparent hillshade tile, or None when nothing is drawn."""
    west, _south, east, north = tile_bounds(z, x, y)
    step = (east - west) / 256
    centres = (np.arange(256) + 0.5) * step
    mx, my = np.meshgrid(west + centres, north - centres)
    easting, northing = _TO_LKS.transform(mx.ravel(), my.ravel())
    # Latvia's metres per Web Mercator pixel shrink by cos(latitude); LKS metres are true.
    ground = step * math.cos(math.radians(57))
    level = int(min(LEVELS - 1, max(0, math.floor(math.log2(max(ground / grid.cell, 1))))))
    factor = 2**level
    row, col = grid.position(easting, northing)
    shade = sample(
        levels[level], (row - (factor - 1) / 2) / factor, (col - (factor - 1) / 2) / factor
    )
    rgba = shade_rgba(shade.reshape(256, 256).astype(np.float64), shadow=0.62, light=0.24)
    if not rgba[..., 3].any():
        return None
    return palette_png(rgba)


def palette_png(rgba):
    """PNG of the two-colour overlay as a 64-entry palette: dark or light ink x 32 opacities."""
    steps = 32
    level = np.rint(rgba[..., 3] / 255 * (steps - 1)).astype(np.uint8)
    light = rgba[..., 0] > 128
    image = Image.fromarray((level + steps * light).astype(np.uint8), "P")
    inks = [(34, 40, 46), (255, 252, 240)]
    palette = [channel for ink in inks for _ in range(steps) for channel in ink]
    image.putpalette(palette)
    opacity = bytes(round(i / (steps - 1) * 255) for i in range(steps)) * 2
    output = io.BytesIO()
    image.save(output, "PNG", optimize=True, transparency=opacity)
    return output.getvalue()


def write_tiles(
    levels, grid, path, minzoom=RENDER_MINZOOM, maxzoom=MAXZOOM, bounds=LATVIA_LNGLAT, progress=None
):
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=OFF")
    db.execute(
        "CREATE TABLE tiles(z INTEGER, x INTEGER, y INTEGER, data BLOB NOT NULL, PRIMARY KEY(z,x,y)) WITHOUT ROWID"
    )
    written = 0
    for scanned, (z, x, y) in enumerate(country_tiles(bounds, minzoom, maxzoom), 1):
        data = render_tile(levels, grid, z, x, y)
        if data:
            db.execute("INSERT INTO tiles VALUES(?,?,?,?)", (z, x, y, data))
            written += 1
        if progress and scanned % 500 == 0:
            progress(scanned, written)
    db.commit()
    db.close()
    return written


def _rgba(data):
    with Image.open(io.BytesIO(data)) as image:
        return np.asarray(image.convert("RGBA"))


def add_overviews(path, low=MINZOOM, top=RENDER_MINZOOM):
    """Zoom ``low``..``top - 1`` tiles, each the four children one zoom down shrunk to 256 px.

    Rendering coarse zooms straight from the grid would sample one cell per kilometre or more and
    alias; averaging finished child tiles keeps the shading smooth. Returns the number written.
    """
    db = sqlite3.connect(path)
    written = 0
    for z in range(top - 1, low - 1, -1):
        parents = {
            (x // 2, y // 2) for x, y in db.execute("SELECT x, y FROM tiles WHERE z=?", (z + 1,))
        }
        for px, py in sorted(parents):
            canvas = np.zeros((512, 512, 4), dtype=np.uint8)
            for dx in (0, 1):
                for dy in (0, 1):
                    row = db.execute(
                        "SELECT data FROM tiles WHERE z=? AND x=? AND y=?",
                        (z + 1, 2 * px + dx, 2 * py + dy),
                    ).fetchone()
                    if row:
                        canvas[dy * 256 : (dy + 1) * 256, dx * 256 : (dx + 1) * 256] = _rgba(row[0])
            # Premultiplied averaging: transparent ground does not darken or lighten the edges.
            image = (
                Image.fromarray(canvas, "RGBA")
                .convert("RGBa")
                .resize((256, 256), Image.Resampling.BOX)
            )
            rgba = np.array(image.convert("RGBA"))
            # Averaging flattens shading; lift opacity a step per level so the country view still reads.
            rgba[..., 3] = np.clip(rgba[..., 3].astype(np.float32) * OVERVIEW_GAIN, 0, 255).astype(
                np.uint8
            )
            if not rgba[..., 3].any():
                continue
            db.execute(
                "INSERT OR REPLACE INTO tiles VALUES(?,?,?,?)", (z, px, py, palette_png(rgba))
            )
            written += 1
        db.commit()
    db.close()
    return written


def overviews_in_place(output=ROOT, log=print):
    """Add overview tiles to the published store (copy, add, swap) without re-reading the source."""
    import shutil

    output = Path(output)
    stage = staging_file(output, "hillshade-overview-")
    shutil.copyfile(output / TILES, stage)
    count = add_overviews(stage)
    with sqlite3.connect(stage) as db:
        total = db.execute("SELECT count(*) FROM tiles").fetchone()[0]
    stage.replace(output / TILES)
    metadata_path = output / "metadata.json"
    metadata = json.loads(metadata_path.read_text())
    metadata.update(minzoom=MINZOOM, tiles=total)
    write_atomic(metadata_path, json.dumps(metadata, ensure_ascii=False))
    log(f"overview tiles written: {count}")
    return count


def archive_lines(source, size=64 * 1024 * 1024):
    process = subprocess.Popen(
        ["bsdtar", "-xOf", str(source)], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    while chunk := process.stdout.read(size):
        yield chunk
    if process.wait():
        raise ValueError("bsdtar failed: " + process.stderr.read().decode(errors="replace")[:300])


def build(
    source, output=ROOT, grid=None, chunks=None, minzoom=RENDER_MINZOOM, maxzoom=MAXZOOM, log=print
):
    grid = grid or Grid()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    started = time.time()
    heights = read_points(chunks if chunks is not None else archive_lines(source), grid)
    covered = int(np.isfinite(heights).sum())
    if not covered:
        raise ValueError("Empty terrain grid")
    log(f"read {covered:,} cells in {time.time() - started:.0f} s")
    levels = pyramid(shade_grid(heights, grid.cell))
    log(f"shaded in {time.time() - started:.0f} s")
    stage = staging_file(output, "hillshade-stage-")
    stage.unlink()
    count = write_tiles(
        levels,
        grid,
        stage,
        minzoom,
        maxzoom,
        progress=lambda a, b: log(f"tiles scanned {a}, written {b}"),
    )
    count += add_overviews(stage, MINZOOM, minzoom)
    cm = np.full(heights.shape, NODATA, dtype=np.int16)
    valid = np.isfinite(heights)
    cm[valid] = np.clip(np.rint(heights[valid] * 100), NODATA + 1, 32767)
    height_stage = output / (HEIGHTS + ".stage")
    with open(height_stage, "wb") as stream:
        np.save(stream, cm)
    # Publish heights and metadata with the tiles last, so a reader never sees a new set half-written.
    height_stage.replace(output / HEIGHTS)
    stage.replace(output / TILES)
    metadata = {
        "grid": {
            "east0": grid.east0,
            "north0": grid.north0,
            "cols": grid.cols,
            "rows": grid.rows,
            "cell": grid.cell,
        },
        "cells": covered,
        "tiles": count,
        "minzoom": min(MINZOOM, minzoom),
        "maxzoom": maxzoom,
        "heightRange": [float(np.nanmin(heights)), float(np.nanmax(heights))],
        "source": {
            "publisher": "Latvijas Ģeotelpiskās informācijas aģentūra (LĢIA)",
            "title": "Digitālais reljefa modelis ar tīkla soli 20 m (aerolāzerskenēšana 2013–2019)",
            "url": CATALOG,
            "page": PAGE,
            "licence": "CC BY 4.0",
            "heightSystem": "LAS-2000,5",
            "archive": SOURCE_URL,
            "sha256": file_sha256(source) if source and Path(source).is_file() else None,
        },
        "builtAt": datetime.now(UTC).isoformat(),
        "exaggeration": EXAGGERATION,
    }
    write_atomic(output / "metadata.json", json.dumps(metadata, ensure_ascii=False))
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "sources" / "DTM_Latvija_20m.7z")
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument(
        "--overviews-only",
        action="store_true",
        help="add zoom 5-7 overviews to the published tiles",
    )
    args = parser.parse_args()
    if args.overviews_only:
        overviews_in_place(args.output_dir)
        return
    if not args.source.is_file():
        args.source.parent.mkdir(parents=True, exist_ok=True)
        download(args.source)
    print(json.dumps(build(args.source, args.output_dir), ensure_ascii=False))


if __name__ == "__main__":
    main()
