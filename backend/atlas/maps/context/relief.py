"""Latvia-wide relief from the LĢIA 20 m terrain model: prepared hillshade tiles and heights.

``atlas.maps.context.import_relief`` renders the whole country once into one SQLite tile store and
a 20 m height grid (``dtm-20m.npy``, centimetres). Requests only read those local files;
nothing is fetched or rendered while the map moves. The grid is LKS-92 TM (EPSG:3059).
"""

import json
from dataclasses import dataclass

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Response
from pyproj import Transformer

from ...core.paths import RUNTIME
from ..cache import READ_ONLY
from ..tiles import blank_png, valid_tile

ROOT = RUNTIME / "map-relief"
TILES = "hillshade.sqlite"
HEIGHTS = "dtm-20m.npy"
# Tiles from zoom 8 are rendered from the height grid; 5-7 are overviews shrunk from zoom 8.
MINZOOM, RENDER_MINZOOM, MAXZOOM = 5, 8, 13
NODATA = -32768
router = APIRouter(prefix="/api/v1/map/relief", tags=["map"])
_TO_LKS = Transformer.from_crs(4326, 3059, always_xy=True)


@dataclass(frozen=True)
class Grid:
    """Cell centres at ``east0 + cell * i`` / ``north0 + cell * j``; row 0 is the northernmost."""

    east0: float = 300016.0
    north0: float = 160016.0
    cols: int = 24000
    rows: int = 14528
    cell: float = 20.0

    def position(self, east, north):
        """Float (row, column) of coordinates, as in the published point order."""
        return (self.rows - 1) - (north - self.north0) / self.cell, (east - self.east0) / self.cell


def heights_at(grid, heights, lng, lat):
    """Terrain height in metres at a WGS84 point (nearest cell), or None without data."""
    east, north = _TO_LKS.transform(lng, lat)
    row, col = (round(value) for value in grid.position(east, north))
    if not (0 <= row < grid.rows and 0 <= col < grid.cols):
        return None
    value = int(heights[row, col])
    return None if value == NODATA else value / 100


def _store(name):
    path = ROOT / name
    if not path.is_file():
        raise HTTPException(503, "Reljefa dati šajā serverī vēl nav sagatavoti.")
    return path


_HEIGHTS = {}


def _heights():
    path = _store(HEIGHTS)
    stat = path.stat()
    key = (stat.st_mtime_ns, stat.st_size)
    if _HEIGHTS.get("key") != key:
        _HEIGHTS.update(key=key, data=np.load(path, mmap_mode="r"))
    return _HEIGHTS["data"]


@router.get("/{z}/{x}/{y}.png")
def tile(z: int, x: int, y: int):
    if not valid_tile(z, x, y, 4, 19):
        raise HTTPException(400, "Nederīga kartes koordināta.")
    path = _store(TILES)
    data = None
    if MINZOOM <= z <= MAXZOOM:
        with READ_ONLY.connect(path, timeout=2) as db:
            row = db.execute(
                "SELECT data FROM tiles WHERE z=? AND x=? AND y=?", (z, x, y)
            ).fetchone()
        data = row[0] if row else None
    # A missing prepared tile is open ground or sea: nothing to draw.
    return Response(
        data or blank_png(),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400, stale-while-revalidate=604800"},
    )


@router.get("/elevation")
def elevation(lng: float = Query(ge=20.8, le=28.4), lat: float = Query(ge=55.5, le=58.2)):
    metadata = json.loads((_store("metadata.json")).read_text())
    value = heights_at(Grid(**metadata["grid"]), _heights(), lng, lat)
    if value is None:
        raise HTTPException(404, "Šajā punktā reljefa augstuma nav.")
    return {"elevation": value}


@router.get("/metadata")
def metadata():
    return json.loads(_store("metadata.json").read_text())
