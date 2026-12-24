"""Pure raster helpers for the GEO RĪGA terrain model: smoothing, hillshade, contours.

Grids are row-major numpy arrays with north at row 0 and NaN for missing data.
Nothing here performs I/O, so every step is unit-testable on small synthetic grids.
"""

import numpy as np


def nan_box_blur(values, radius, passes=3):
    """NaN-aware separable box blur; three passes approximate a Gaussian.

    Missing cells stay missing; valid cells near gaps average only valid
    neighbours, so a coastline or sheet edge never drags heights towards zero.
    """
    if radius <= 0:
        return values.astype(np.float32, copy=True)
    valid = np.isfinite(values)
    data = np.where(valid, values, 0).astype(np.float64)
    weight = valid.astype(np.float64)
    for _ in range(passes):
        for axis in (0, 1):
            data = _box(data, radius, axis)
            weight = _box(weight, radius, axis)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = data / weight
    out[~valid] = np.nan
    return out.astype(np.float32)


def _box(array, radius, axis):
    """Moving sum over 2 * radius + 1 cells along ``axis`` with zero padding."""
    pad = [(0, 0), (0, 0)]
    pad[axis] = (radius + 1, radius)
    total = np.cumsum(np.pad(array, pad), axis=axis)
    upper = np.take(total, np.arange(2 * radius + 1, total.shape[axis]), axis=axis)
    lower = np.take(total, np.arange(0, total.shape[axis] - 2 * radius - 1), axis=axis)
    return upper - lower


def block_mean(values, factor):
    """Average non-overlapping factor x factor blocks, ignoring NaN cells."""
    if factor == 1:
        return values.astype(np.float32, copy=True)
    rows, cols = values.shape
    if rows % factor or cols % factor:
        raise ValueError("Grid size must be a multiple of the block factor")
    blocks = values.reshape(rows // factor, factor, cols // factor, factor)
    valid = np.isfinite(blocks)
    count = valid.sum(axis=(1, 3))
    total = np.where(valid, blocks, 0).sum(axis=(1, 3), dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = total / count
    # Mostly empty blocks are coastline or sheet-edge fragments; keep them empty.
    out[count < factor * factor / 4] = np.nan
    return out.astype(np.float32)


def hillshade(
    values, cell, azimuths=((315, 0.6), (270, 0.2), (360, 0.2)), altitude=45, exaggeration=1.0
):
    """Multi-directional Horn hillshade in 0..1 (flat ground = sin(altitude)).

    ``values`` should carry a one-cell halo; edge cells use one-sided slopes.
    """
    z = np.where(np.isfinite(values), values, np.nan).astype(np.float64) * exaggeration
    filled = _fill_nan_edges(z)
    p = np.pad(filled, 1, mode="edge")
    a, b, c = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    d, f = p[1:-1, :-2], p[1:-1, 2:]
    g, h, i = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * cell)
    # Row 0 is north: a positive gradient along rows points south.
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * cell)
    slope = np.arctan(np.hypot(dzdx, dzdy))
    # ESRI convention: downslope direction as a mathematical angle (east = 0).
    aspect = np.arctan2(dzdy, -dzdx)
    zenith = np.radians(90 - altitude)
    shade = np.zeros_like(slope)
    for azimuth, weight in azimuths:
        light = np.radians((360 - azimuth + 90) % 360)
        shade += weight * (
            np.cos(zenith) * np.cos(slope) + np.sin(zenith) * np.sin(slope) * np.cos(light - aspect)
        )
    shade = np.clip(shade / sum(w for _, w in azimuths), 0, 1)
    shade[~np.isfinite(values)] = np.nan
    return shade


def _fill_nan_edges(values):
    """Replace NaN by the nearest valid neighbour (a few passes) for slope edges."""
    out = values.copy()
    for _ in range(2):
        missing = ~np.isfinite(out)
        if not missing.any():
            break
        padded = np.pad(out, 1, mode="edge")
        neighbours = np.stack(
            [padded[:-2, 1:-1], padded[2:, 1:-1], padded[1:-1, :-2], padded[1:-1, 2:]]
        )
        valid = np.isfinite(neighbours)
        count = valid.sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = np.where(valid, neighbours, 0).sum(axis=0) / count
        out[missing] = mean[missing]
    return out


def shade_rgba(shade, shadow=0.72, light=0.4):
    """Transparent overlay: dark where shaded, light where lit, clear on flat ground.

    Works over both the street map and the orthophoto; ``shadow`` and ``light``
    cap the opacity of each side (highlights matter only on darker imagery).
    """
    flat = np.sin(np.radians(45))
    delta = np.nan_to_num(shade - flat, nan=0.0)
    dark = delta < 0
    alpha = np.clip(np.abs(delta) * 3.2, 0, 1) ** 0.8 * np.where(dark, shadow, light)
    rgba = np.empty((*shade.shape, 4), dtype=np.uint8)
    rgba[..., 0] = np.where(dark, 34, 255)
    rgba[..., 1] = np.where(dark, 40, 252)
    rgba[..., 2] = np.where(dark, 46, 240)
    rgba[..., 3] = np.round(np.where(np.isfinite(shade), alpha, 0) * 255).astype(np.uint8)
    return rgba


# Marching squares: corner bits tl=8, tr=4, br=2, bl=1; edges 0 top, 1 right,
# 2 bottom, 3 left. Saddles 5 and 10 are resolved by the cell-centre mean.
_SEGMENTS = {
    1: ((3, 2),),
    2: ((2, 1),),
    3: ((3, 1),),
    4: ((0, 1),),
    6: ((0, 2),),
    7: ((3, 0),),
    8: ((0, 3),),
    9: ((0, 2),),
    11: ((0, 1),),
    12: ((3, 1),),
    13: ((2, 1),),
    14: ((3, 2),),
}
_SADDLES = {
    # (case, centre above level) -> segments
    (5, True): ((0, 3), (1, 2)),
    (5, False): ((0, 1), (3, 2)),
    (10, True): ((0, 1), (3, 2)),
    (10, False): ((0, 3), (1, 2)),
}


# Edge -> (row offset, column offset, vertical) of the edge's first corner.
# Horizontal edges run to the corner on the right, vertical ones to the corner below.
_EDGES = {
    0: (0, 0, False),
    1: (0, 1, True),
    2: (1, 0, False),
    3: (0, 0, True),
}


def contour_lines(values, level):
    """Polylines of ``values == level`` in (row, col) grid coordinates.

    Returns a list of (N, 2) float arrays; closed rings repeat their first point.
    Cells touching NaN are skipped, so gaps never invent contours.
    """
    rows, cols = values.shape
    if rows < 2 or cols < 2:
        return []
    v = values.astype(np.float64)
    cells = _contour_cells(v, level)
    if cells is None:
        return []
    points, segments, links = _cell_segments(v, level, cells)
    chains = _chain_segments(segments, links)
    return [np.array([points[key] for key in chain], dtype=np.float64) for chain in chains]


def _contour_cells(v, level):
    """(rows, cols, case, centre above level) of every cell the level crosses, or None."""
    finite = np.isfinite(v)
    above = np.where(finite, v > level, False)
    tl, tr, br, bl = above[:-1, :-1], above[:-1, 1:], above[1:, 1:], above[1:, :-1]
    usable = finite[:-1, :-1] & finite[:-1, 1:] & finite[1:, 1:] & finite[1:, :-1]
    case = (tl * 8 + tr * 4 + br * 2 + bl).astype(np.int8)
    case[~usable] = 0
    case[case == 15] = 0
    ci, cj = np.nonzero(case)
    if not len(ci):
        return None
    cases = case[ci, cj]
    centre = (v[ci, cj] + v[ci, cj + 1] + v[ci + 1, cj] + v[ci + 1, cj + 1]) / 4 > level
    return ci.tolist(), cj.tolist(), cases.tolist(), centre.tolist()


def _edge_crossing(v, level, i, j, e):
    """Global key and (row, col) of the crossing on edge ``e`` of cell (i, j)."""
    cols = v.shape[1]
    row_offset, col_offset, vertical = _EDGES[e]
    r, c = i + row_offset, j + col_offset
    a = v[r, c]
    if vertical:
        b = v[r + 1, c]
        t = (level - a) / (b - a)
        return 2 * (r * cols + c) + 1, (r + t, c)
    b = v[r, c + 1]
    t = (level - a) / (b - a)
    return 2 * (r * cols + c), (r, c + t)


def _cell_segments(v, level, cells):
    """Crossing points by key, segments as key pairs, and key -> segment indexes."""
    points = {}
    links = {}
    segments = []
    for i, j, c, mid in zip(*cells, strict=True):
        pairs = _SADDLES[(c, mid)] if c in (5, 10) else _SEGMENTS[c]
        for e1, e2 in pairs:
            k1, p1 = _edge_crossing(v, level, i, j, e1)
            k2, p2 = _edge_crossing(v, level, i, j, e2)
            if k1 == k2:
                continue
            points[k1], points[k2] = p1, p2
            index = len(segments)
            segments.append((k1, k2))
            links.setdefault(k1, []).append(index)
            links.setdefault(k2, []).append(index)
    return points, segments, links


def _chain_segments(segments, links):
    """Join segments into key chains: open lines from their endpoints, then rings."""
    used = [False] * len(segments)

    def walk(start_key, first):
        chain = [start_key]
        key, index = start_key, first
        while True:
            used[index] = True
            a, b = segments[index]
            key = b if a == key else a
            chain.append(key)
            following = [s for s in links[key] if not used[s]]
            if not following:
                return chain
            index = following[0]

    chains = []
    # Open lines start at an endpoint used once; then whatever remains is rings.
    for key, members in links.items():
        if len(members) == 1 and not used[members[0]]:
            chains.append(walk(key, members[0]))
    for index, (a, _) in enumerate(segments):
        if not used[index]:
            chains.append(walk(a, index))
    return chains


def contour_levels(minimum, maximum, interval):
    """Every multiple of ``interval`` strictly inside the value range."""
    if not (np.isfinite(minimum) and np.isfinite(maximum)) or maximum <= minimum:
        return []
    first = np.floor(minimum / interval) + 1
    last = np.ceil(maximum / interval) - 1
    return [round(float(k * interval), 3) for k in np.arange(first, last + 1)]
