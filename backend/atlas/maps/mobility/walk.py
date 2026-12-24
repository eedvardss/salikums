"""15-minute pedestrian reachability against a manually imported local OSM graph."""

import heapq
import json
import math
import sqlite3
from collections import defaultdict
from functools import lru_cache
from typing import Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from pyproj import Transformer
from shapely import linestrings
from shapely.geometry import Point
from shapely.strtree import STRtree

from ...core.paths import RUNTIME

ROOT = RUNTIME / "map-walk"
DB = ROOT / "latvia.sqlite"
router = APIRouter(prefix="/api/v1/map/walk", tags=["map"])
SPEED = 80.0  # metres/minute; steps are costed more slowly during import
CATEGORIES = {
    "grocery": "Pārtika",
    "pharmacy": "Aptiekas",
    "education": "Izglītība",
    "park": "Parki un rotaļas",
    "cafe": "Kafejnīcas",
    "transport": "Pieturas",
}


def project(lng, lat):
    # Latvia-wide metric projection; unlike degrees, distances remain meaningful.
    return transformer().transform(lng, lat)


@lru_cache(maxsize=1)
def transformer():
    return Transformer.from_crs(4326, 3059, always_xy=True)


@lru_cache(maxsize=1)
def untransformer():
    return Transformer.from_crs(3059, 4326, always_xy=True)


def wgs(point):
    return [round(v, 7) for v in untransformer().transform(*point)]


def wgs_many(points):
    """``wgs`` for many points with one vectorized projection call."""
    if not points:
        return []
    xs, ys = untransformer().transform(
        np.array([p[0] for p in points]), np.array([p[1] for p in points])
    )
    return [[round(float(x), 7), round(float(y), 7)] for x, y in zip(xs, ys, strict=True)]


def snap(point, edges):
    """Nearest segment among the given edges; the first one wins exact ties."""
    best = None
    for edge in edges:
        _, _, _, x1, y1, x2, y2, _, _, _ = edge
        dx, dy = x2 - x1, y2 - y1
        fraction = max(
            0, min(1, ((point[0] - x1) * dx + (point[1] - y1) * dy) / (dx * dx + dy * dy))
        )
        at = (x1 + fraction * dx, y1 + fraction * dy)
        distance = math.hypot(point[0] - at[0], point[1] - at[1])
        if best is None or distance < best[0]:
            best = (distance, fraction, at, edge)
    return best


def snap_indexed(point, edges, tree):
    """``snap`` over ALL local edges, including disconnected components.

    The STRtree finds the nearest segment; only edges within that distance (plus
    a millimetre for float rounding) are rechecked exactly, in their original
    order, so ties resolve exactly as a full scan would.
    """
    if not edges:
        return None
    location = Point(point)
    nearest = snap(point, [edges[int(tree.nearest(location))]])
    candidates = sorted(tree.query(location, predicate="dwithin", distance=nearest[0] + 1e-3))
    return snap(point, [edges[int(i)] for i in candidates])


def traverse(edges, start, budget=15):
    gap, fraction, _at, first = start
    adjacency, vertices = defaultdict(list), {}
    for edge in edges:
        ident, u, v, x1, y1, x2, y2, _length, cost, direction = edge
        vertices[u], vertices[v] = (x1, y1), (x2, y2)
        if direction >= 0:
            adjacency[u].append((v, cost, ident))
        if direction <= 0:
            adjacency[v].append((u, cost, ident))
    distances, previous = {}, {}
    _, u, v, *_rest = first
    cost, direction = first[8], first[9]
    if direction <= 0 or fraction == 0:
        distances[u] = gap / SPEED + fraction * cost
    if direction >= 0 or fraction == 1:
        distances[v] = gap / SPEED + (1 - fraction) * cost
    queue = [(d, n) for n, d in distances.items() if d <= budget]
    heapq.heapify(queue)
    while queue:
        current, node = heapq.heappop(queue)
        if current != distances[node]:
            continue
        for other, cost, _ident in adjacency[node]:
            total = current + cost
            if total <= budget and total < distances.get(other, math.inf):
                distances[other] = total
                previous[other] = node
                heapq.heappush(queue, (total, other))
    return distances, previous, vertices


def reachable_segments(edges, start, distances, budget):
    ends = []
    for edge in edges:
        ident, u, v, x1, y1, x2, y2, _, cost, direction = edge
        intervals = []
        if direction >= 0 and distances.get(u, math.inf) < budget:
            intervals.append((0, min(1, (budget - distances[u]) / cost)))
        if direction <= 0 and distances.get(v, math.inf) < budget:
            intervals.append((max(0, 1 - (budget - distances[v]) / cost), 1))
        if ident == start[3][0]:
            remaining = max(0, budget - start[0] / SPEED) / cost
            intervals.append(
                (
                    max(0, start[1] - remaining) if direction <= 0 else start[1],
                    min(1, start[1] + remaining) if direction >= 0 else start[1],
                )
            )
        # Merge only overlapping intervals, not an unreachable middle of a long edge.
        merged = []
        for a, b in sorted(intervals):
            if b <= a:
                continue
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        for a, b in merged:
            ends += [
                (x1 + (x2 - x1) * a, y1 + (y2 - y1) * a),
                (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b),
            ]
    points = wgs_many(ends)
    return [points[i : i + 2] for i in range(0, len(points), 2)]


def _arrival(dest, start, distances):
    """Cheapest (minutes, graph node) to a snapped place; node None means the start edge."""
    gap, fraction, _at, edge = dest
    _, u, v, _, _, _, _, _, cost, direction = edge
    options = []
    if direction >= 0 or fraction == 0:
        options.append((distances.get(u, math.inf) + fraction * cost + gap / SPEED, u))
    if direction <= 0 or fraction == 1:
        options.append((distances.get(v, math.inf) + (1 - fraction) * cost + gap / SPEED, v))
    if edge[0] == start[3][0] and (direction == 0 or (fraction - start[1]) * direction >= 0):
        options.append((start[0] / SPEED + abs(fraction - start[1]) * cost + gap / SPEED, None))
    return min(options, key=lambda option: option[0])


def _route(origin, start, node, previous, vertices, at, place):
    """Origin -> snapped start -> graph path -> snapped place -> place, in WGS84."""
    path = []
    while node is not None:
        path.append(wgs(vertices[node]))
        node = previous.get(node)
    return [list(origin), wgs(start[2]), *reversed(path), wgs(at), wgs(place)]


def _reachable_places(pois, edges, spatial, start, traversal, minutes, origin):
    distances, previous, vertices = traversal
    items, seen = [], set()
    for _ident, osm_id, category, title, x, y in pois:
        dest = snap((x, y), [edges[int(spatial.nearest(Point(x, y)))]])
        if dest is None or dest[0] > 80:
            continue
        total, node = _arrival(dest, start, distances)
        if total > minutes:
            continue
        # Adjacent platform/node and outline mappings shouldn't inflate place counts.
        key = (category, title.casefold(), round(x / 25), round(y / 25))
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "id": osm_id,
                "category": category,
                "title": title,
                "minutes": round(total, 1),
                "coordinates": wgs((x, y)),
                "route": _route(origin, start, node, previous, vertices, dest[2], (x, y)),
                "connectorMeters": round(dest[0]),
                "url": f"https://www.openstreetmap.org/{osm_id}",
            }
        )
    items.sort(key=lambda item: (item["minutes"], item["title"]))
    return items


def calculate(path, lng, lat, minutes=15, mode="foot"):
    point = project(lng, lat)
    radius = minutes * (100000 / 60 if mode == "car" else SPEED) + 200
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        bounds = (point[0] - radius, point[0] + radius, point[1] - radius, point[1] + radius)
        edges = db.execute(
            "SELECT e.* FROM edges e JOIN edge_bounds r ON r.id=e.id WHERE r.maxx>=? AND r.minx<=? AND r.maxy>=? AND r.miny<=?",
            bounds,
        ).fetchall()
        if len(edges) > (1500000 if mode == "car" else 300000):
            raise ValueError("Šajā vietā ceļu tīkls ir pārāk blīvs aprēķinam.")
        spatial = STRtree(
            linestrings(np.array([e[3:7] for e in edges], dtype=float).reshape(-1, 2, 2))
        )
        start = snap_indexed(point, edges, spatial)
        if start is None or start[0] > 100:
            raise ValueError("Šeit nav tuvumā atbilstoša ceļa. Atzīmē sākumu tuvāk ielai.")
        traversal = traverse(edges, start, minutes)
        pois = db.execute(
            "SELECT p.* FROM places p JOIN place_bounds r ON r.id=p.id WHERE r.maxx>=? AND r.minx<=? AND r.maxy>=? AND r.miny<=?",
            bounds,
        ).fetchall()
        metadata = json.loads(
            db.execute("SELECT value FROM metadata WHERE key='source'").fetchone()[0]
        )
    items = _reachable_places(pois, edges, spatial, start, traversal, minutes, (lng, lat))
    counts = {key: sum(i["category"] == key for i in items) for key in CATEGORIES}
    return {
        "origin": [lng, lat],
        "snapped": wgs(start[2]),
        "connectorMeters": round(start[0]),
        "minutes": minutes,
        "mode": mode,
        "speedKmh": 4.8 if mode == "foot" else None,
        "items": items[:400],
        "limited": len(items) > 400,
        "counts": counts,
        "source": metadata,
        "network": {
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "MultiLineString",
                "coordinates": reachable_segments(edges, start, traversal[0], minutes),
            },
        },
    }


@lru_cache(maxsize=64)
def cached_result(lng, lat, version, minutes=15, mode="foot"):
    path = ROOT / "latvia-car.sqlite" if mode == "car" else DB
    return calculate(path, lng, lat, minutes, mode)


@router.get("")
def walk(
    lng: float = Query(ge=20.8, le=28.3),
    lat: float = Query(ge=55.6, le=58.2),
    minutes: int = Query(default=15, ge=5, le=30),
    mode: Literal["foot", "car"] = "foot",
):
    path = ROOT / "latvia-car.sqlite" if mode == "car" else DB
    if not path.exists():
        raise HTTPException(503, "Gājēju ceļu dati vēl nav sagatavoti.")
    try:
        return cached_result(round(lng, 5), round(lat, 5), path.stat().st_mtime_ns, minutes, mode)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
