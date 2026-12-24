"""Overview tile of one GEO RIGA scene: a top-down textured height grid of its coarsest meshes."""

import struct
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image
from pyproj import Transformer

from .. import photo
from .reality_mesh import is_geographic, pack_b3dm, read_soup, to_ecef

_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True)
_HALF_WORLD = 20037508.342789244  # metres from the Web Mercator origin to its edge
OVERVIEW_CELL_PX = 12
OVERVIEW_TEXTURE_PX = 1024
MAX_PHOTO_TILES = 80
PHOTO_TILE_PX = 512


@dataclass(frozen=True)
class OverviewGrid:
    """Raster over the scene, relative to its node's centre; rows run from north to south."""

    min_x: float
    max_y: float
    pixel: float
    width: int
    height: int


def _grid_over(parts):
    every = np.concatenate([corners.reshape(-1, 3) for corners, _, _ in parts])
    min_x, max_x = float(every[:, 0].min()), float(every[:, 0].max())
    min_y, max_y = float(every[:, 1].min()), float(every[:, 1].max())
    pixel = max(max_x - min_x, max_y - min_y, 1.0) / OVERVIEW_TEXTURE_PX
    cell = OVERVIEW_CELL_PX
    width = -(-int((max_x - min_x) / pixel + 1) // cell) * cell
    height = -(-int((max_y - min_y) / pixel + 1) // cell) * cell
    return OverviewGrid(min_x, max_y, pixel, width, height)


def _mercator_pixel_centres(scene, node, grid):
    """Web Mercator x of every grid column and y of every row."""
    cx, cy, _, _ = node["mbs"]
    xs = cx + grid.min_x + (np.arange(grid.width) + 0.5) * grid.pixel
    ys = cy + grid.max_y - (np.arange(grid.height) + 0.5) * grid.pixel
    if is_geographic(scene):
        xs, ys = (
            xs * _HALF_WORLD / 180,
            np.log(np.tan((90 + ys) * np.pi / 360)) * _HALF_WORLD / np.pi,
        )
    return xs, ys


def _fetch_photo_tile(z, x, y):
    """RGB pixels of one photo tile, or None when the source has none there."""
    # A transient upstream failure must not bake a worse overview into the
    # persistent cache: retry, then fail the request (never cached).
    for attempt in range(3):
        try:
            body = photo.fetch_tile(z, int(x), int(y))
            return np.asarray(Image.open(BytesIO(body)).convert("RGB")) if body else None
        except Exception:  # noqa: BLE001 - transient failure, retried
            time.sleep(0.4 * (attempt + 1))
    raise RuntimeError("photo tile unavailable for overview")


def photo_texture(scene, node, grid):
    """Orthographic crop of the cached Foto karte imagery for the overview, so the
    far view is seamless with the photo map. None if tiles are unavailable."""
    xs, ys = _mercator_pixel_centres(scene, node, grid)
    metres = (xs[-1] - xs[0]) / max(grid.width - 1, 1)
    z = int(np.clip(np.ceil(np.log2(78271.516964 / max(metres, 0.01))), 8, photo.MAX_ZOOM))
    size = 2 * _HALF_WORLD / 2**z
    tile_x = np.floor((xs + _HALF_WORLD) / size).astype(int)
    tile_y = np.floor((_HALF_WORLD - ys) / size).astype(int)
    last = PHOTO_TILE_PX - 1
    px = np.clip((((xs + _HALF_WORLD) / size - tile_x) * PHOTO_TILE_PX).astype(int), 0, last)
    py = np.clip((((_HALF_WORLD - ys) / size - tile_y) * PHOTO_TILE_PX).astype(int), 0, last)
    wanted = [(tx, ty) for tx in np.unique(tile_x) for ty in np.unique(tile_y)]
    if len(wanted) > MAX_PHOTO_TILES:
        return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        images = list(pool.map(lambda tile: _fetch_photo_tile(z, *tile), wanted))
    out = np.zeros((grid.height, grid.width, 3), dtype=np.uint8)
    have = np.zeros((grid.height, grid.width), dtype=bool)
    for (tx, ty), image in zip(wanted, images, strict=True):
        if image is None:
            continue
        rows, cols = np.flatnonzero(tile_y == ty), np.flatnonzero(tile_x == tx)
        out[np.ix_(rows, cols)] = image[py[rows][:, None], px[cols][None, :]]
        have[np.ix_(rows, cols)] = True
    return (out, have) if have.any() else None


def make_overview(scene, node, sources, schema):
    """Top-down textured height grid of a scene's coarsest meshes.

    `sources` is a list of (node, geometry, texture): the root, or its children
    when the root itself carries no usable mesh. Walls are not modelled, which is
    invisible at the distances where this tile is selected, and it costs tens of
    kilobytes instead of megabytes. Meshes are rasterized (highest surface wins)
    into a height grid; colours come from the cached Foto karte imagery, falling
    back to each mesh's own texture atlas.
    """
    shifts_origin = np.array(node["mbs"][:3], dtype=np.float64)
    geographic = is_geographic(scene)
    metric_origin = _MERCATOR.transform(*shifts_origin[:2]) if geographic else None
    parts = _overview_parts(sources, schema, shifts_origin, metric_origin)
    if not parts:
        raise ValueError("No usable mesh for overview")
    if geographic:
        node = {**node, "mbs": [*metric_origin, *node["mbs"][2:]]}
        scene = {**scene, "wkid": 3857}
    grid = _grid_over(parts)
    point, sampled = _surface_samples(parts, grid.pixel)
    top, color = _rasterize_highest(point, sampled, grid)
    photo_crop = photo_texture(scene, node, grid)
    _fill_pixel_gaps(top, color)
    origin, vertices, uv, indices = _height_grid_mesh(top, scene, node, grid)
    if photo_crop:
        photo_rgb, has_photo = photo_crop
        color = np.where(has_photo[:, :, None], photo_rgb, color)
    jpg = BytesIO()
    Image.fromarray(color).save(jpg, "JPEG", quality=80, optimize=True)
    return pack_b3dm(origin, vertices, uv, indices, jpg.getvalue())


def _overview_parts(sources, schema, shifts_origin, metric_origin):
    """(triangle corners, triangle uvs, texture rgb) per readable source mesh.

    Corners are relative to the overview node; geographic scenes are converted to
    metres around ``metric_origin``. Unreadable geometry is skipped.
    """
    parts = []
    for source_node, geometry, texture in sources:
        try:
            _, attrs = read_soup(geometry, schema)
        except (ValueError, struct.error):
            continue
        shift = np.array(source_node["mbs"][:3], dtype=np.float64) - shifts_origin
        pos = attrs["position"].astype(np.float64).reshape(-1, 3) + shift
        if metric_origin is not None:
            px, py = _MERCATOR.transform(shifts_origin[0] + pos[:, 0], shifts_origin[1] + pos[:, 1])
            pos[:, 0] = np.asarray(px) - metric_origin[0]
            pos[:, 1] = np.asarray(py) - metric_origin[1]
        uv = attrs["uv0"].astype(np.float64).reshape(-1, 2)
        triangles = len(pos) // 3
        rgb = np.asarray(Image.open(BytesIO(texture)).convert("RGB"))
        parts.append((pos.reshape(triangles, 3, 3), uv.reshape(triangles, 3, 2), rgb))
    return parts


def _surface_samples(parts, pixel):
    """Points densely sampled over every triangle with their texture colours, lowest first."""
    points, colors = [], []
    for corners, coords, texture_rgb in parts:
        th, tw = texture_rgb.shape[:2]
        reach = (
            np.hypot(
                *(corners[:, :, :2] - np.roll(corners[:, :, :2], 1, axis=1)).transpose(2, 0, 1)
            ).max(axis=1)
            / pixel
        )
        steps = np.clip(np.ceil(reach * 1.5), 1, 64).astype(int)
        for k in np.unique(steps):
            chosen = np.flatnonzero(steps == k)
            lattice = np.array([(i / k, j / k) for i in range(k + 1) for j in range(k + 1 - i)])
            weights = np.column_stack([1 - lattice.sum(axis=1), lattice])  # (L, 3)
            for part in np.array_split(chosen, max(1, len(chosen) * len(weights) // 2_000_000)):
                point = np.einsum("lc,tcd->tld", weights, corners[part]).reshape(-1, 3)
                point_uv = np.einsum("lc,tcd->tld", weights, coords[part]).reshape(-1, 2)
                sample_u = np.clip((point_uv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
                sample_v = np.clip((point_uv[:, 1] * (th - 1)).astype(int), 0, th - 1)
                points.append(point)
                colors.append(texture_rgb[sample_v, sample_u])
    point = np.concatenate(points)
    sampled = np.concatenate(colors)
    order = np.argsort(point[:, 2], kind="stable")
    return point[order], sampled[order]


def _rasterize_highest(point, sampled, grid):
    """Height and colour grids; samples come lowest first, so the highest surface wins."""
    top = np.full((grid.height, grid.width), -np.inf)
    color = np.zeros((grid.height, grid.width, 3), dtype=np.uint8)
    col = np.clip(((point[:, 0] - grid.min_x) / grid.pixel).astype(int), 0, grid.width - 1)
    row = np.clip(((grid.max_y - point[:, 1]) / grid.pixel).astype(int), 0, grid.height - 1)
    top[row, col] = point[:, 2]
    color[row, col] = sampled
    return top, color


def _fill_pixel_gaps(top, color):
    """Fill pixel gaps from neighbours (in place) so seams between samples do not show."""
    covered = np.isfinite(top)
    for _ in range(3):
        for shift, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            donor = np.roll(covered, shift, axis=axis)
            take = ~covered & donor
            color[take] = np.roll(color, shift, axis=axis)[take]
            top[take] = np.roll(top, shift, axis=axis)[take]
            covered = covered | take


def _height_grid_mesh(top, scene, node, grid):
    """Grid mesh over the per-cell maximum heights: ECEF origin, vertices, uvs, indices."""
    height, width = top.shape
    cell = OVERVIEW_CELL_PX
    grid_y, grid_x = height // cell, width // cell
    blocks = top.reshape(grid_y, cell, grid_x, cell).max(axis=(1, 3))
    corner_z = _corner_heights(blocks)
    live = np.isfinite(corner_z)
    ids = np.full(corner_z.shape, -1, dtype=np.int64)
    ids[live] = np.arange(live.sum())
    rr, cc = np.nonzero(live)
    cell_m = cell * grid.pixel
    cx, cy, cz, _ = node["mbs"]
    ecef = to_ecef(scene)
    origin = ecef.transform(cx, cy, cz)
    x, y, z = ecef.transform(
        cx + grid.min_x + cc * cell_m, cy + grid.max_y - rr * cell_m, cz + corner_z[rr, cc]
    )
    vertices = np.column_stack(
        [np.asarray(v, dtype=np.float64) - o for v, o in zip((x, y, z), origin, strict=False)]
    ).astype(np.float32)
    coords_out = np.column_stack([cc * cell / width, rr * cell / height]).astype(np.float32)
    return origin, vertices, coords_out, _cell_indices(ids, np.isfinite(blocks))


def _corner_heights(blocks):
    """Height of each grid corner: the highest of the (up to four) cells around it."""
    grid_y, grid_x = blocks.shape
    padded = np.full((grid_y + 2, grid_x + 2), -np.inf)
    padded[1:-1, 1:-1] = blocks
    return np.max(
        [padded[dy : dy + grid_y + 1, dx : dx + grid_x + 1] for dy in (0, 1) for dx in (0, 1)],
        axis=0,
    )


def _cell_indices(ids, used):
    """Two triangles per used cell, from the vertex ids of its four corners."""
    cr, cc = np.nonzero(used)
    tl, tr = ids[cr, cc], ids[cr, cc + 1]
    bl, br = ids[cr + 1, cc], ids[cr + 1, cc + 1]
    return np.column_stack([tl, bl, tr, tr, bl, br]).reshape(-1)
