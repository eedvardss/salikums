"""Shared Web Mercator tile arithmetic and request validation for map modules."""

import math
from functools import cache
from io import BytesIO

from fastapi import HTTPException
from PIL import Image

WORLD = 20037508.342789244  # Half the EPSG:3857 world width in metres.
LATVIA_LNGLAT = (20.9, 55.6, 28.3, 58.15)


def tile_bounds(z, x, y):
    """EPSG:3857 (west, south, east, north) of an XYZ tile, without validation."""
    width = WORLD * 2 / 2**z
    west, north = -WORLD + x * width, WORLD - y * width
    return west, north - width, west + width, north


def valid_tile(z, x, y, minzoom, maxzoom):
    return minzoom <= z <= maxzoom and 0 <= x < 2**z and 0 <= y < 2**z


def checked_tile_bounds(z, x, y, minzoom, maxzoom, message="Nederīga kartes koordināta."):
    if not valid_tile(z, x, y, minzoom, maxzoom):
        raise HTTPException(400, message)
    return tile_bounds(z, x, y)


def block_bounds(z, x0, y0, x1, y1):
    """Bounds covering the inclusive tile block from (x0, y0) to (x1, y1)."""
    west, _, _, north = tile_bounds(z, x0, y0)
    _, south, east, _ = tile_bounds(z, x1, y1)
    return west, south, east, north


def tile_index(lng, lat, z):
    """Unclamped XYZ tile column/row containing a WGS84 coordinate."""
    n = 2**z
    return (
        int((lng + 180) / 360 * n),
        int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n),
    )


def tile_range(west, south, east, north, z, clamp=False):
    """Column and row ranges covering a WGS84 box at one zoom."""
    (x0, y0), (x1, y1) = tile_index(west, north, z), tile_index(east, south, z)
    if clamp:
        last = 2**z - 1
        x0, y0, x1, y1 = (min(last, max(0, value)) for value in (x0, y0, x1, y1))
    return range(x0, x1 + 1), range(y0, y1 + 1)


def country_tiles(bounds, minzoom, maxzoom):
    """Every (z, x, y) intersecting a WGS84 box, coarse zooms first."""
    for z in range(minzoom, maxzoom + 1):
        xs, ys = tile_range(*bounds, z)
        for x in xs:
            for y in ys:
                yield z, x, y


def intersects(a, b):
    """Closed (west, south, east, north) boxes share at least one point."""
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def parse_bbox(value):
    """A finite, ordered WGS84 ``west,south,east,north`` query value."""
    try:
        coords = tuple(float(part) for part in value.split(","))
        if len(coords) != 4 or not all(math.isfinite(v) for v in coords):
            raise ValueError
        west, south, east, north = coords
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError
        return coords
    except (ValueError, TypeError):
        raise HTTPException(400, "Nederīgs kartes apgabals.") from None


@cache
def blank_png(size=256):
    """A fully transparent RGBA PNG, encoded once per process."""
    out = BytesIO()
    Image.new("RGBA", (size, size)).save(out, "PNG")
    return out.getvalue()
