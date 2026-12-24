"""Pre-generate map tiles for every vector layer through the running API.

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --plan riga
    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --plan cities
    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --bbox 24 56.85 24.35 57.05 --minzoom 13 --maxzoom 16

First-time tile generation costs 100-5000 ms per tile; the API keeps what it
generates, so requesting tiles ahead of users makes their first view instant.
Source manifests are read from the API, so new layers and generations are
picked up automatically. Safe to interrupt and repeat.

LAD field layers (the source draws only from zoom 14, so zoom 12-13 are rendered as larger
overviews and are slow the first time), wherever Latvia has addresses:

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --plan lad --dry-run
    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --plan lad --workers 4

Rasters rendered live by the state WMS (and Foto karte imagery) for the eleven
largest cities, which the API then keeps permanently:

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --plan city-rasters --dry-run
    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.layers --plan city-rasters

City extents come from the VZD address register snapshot. Only rasters the map
actually requests are included: one whose local vector replacement is complete
(per the API's manifests) is skipped unless ``--include-fallback``. Stored tiles
are skipped; the API's own per-source limits bound the load on the official
services, whatever ``--workers`` is.
"""

import argparse
import http.client
import json
import math
import os
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..tiles import tile_range

API = "http://127.0.0.1:8100"
MANIFESTS = [
    "cadastre/vector",
    "planning/vector",
    "nature/vector",
    "environment/vector",
    "context-vector",
    "vector-summaries",
    "property-points",
]
# (west, south, east, north); generous around each city's built-up area.
AREAS = {
    "riga": (23.92, 56.84, 24.38, 57.08),
    "latvia": (20.9, 55.6, 28.3, 58.15),
    "cities": [
        (26.4, 55.8, 26.7, 55.95),
        (20.9, 56.45, 21.1, 56.57),
        (22.9, 56.6, 23.8, 56.75),
        (23.5, 56.9, 23.9, 57.1),
        (21.5, 57.3, 21.7, 57.45),
        (27.2, 56.45, 27.4, 56.6),
        (25.3, 57.45, 25.5, 57.6),
        (25.8, 56.45, 26.0, 56.55),
        (24.5, 56.95, 24.8, 57.05),
        (25.6, 56.95, 25.9, 57.05),
    ],
}


def get_json(path):
    with urllib.request.urlopen(API + path, timeout=60) as response:
        return json.load(response)


def find_sources(node, inherited=None, found=None):
    """Every dict in a manifest that declares a tile template."""
    found = {} if found is None else found
    if isinstance(node, dict):
        context = (
            {k: node[k] for k in ("minzoom", "maxzoom", "bounds") if k in node} or inherited or {}
        )
        if isinstance(node.get("tiles"), list) and node["tiles"]:
            template = node["tiles"][0]
            if "{z}" in template:
                found[template] = {**(inherited or {}), **context}
        for value in node.values():
            find_sources(value, {**(inherited or {}), **context}, found)
    elif isinstance(node, list):
        for value in node:
            find_sources(value, inherited, found)
    return found


def tiles_for(bbox, z, bounds=None):
    west, south, east, north = bbox
    if bounds:
        west, south = max(west, bounds[0]), max(south, bounds[1])
        east, north = min(east, bounds[2]), min(north, bounds[3])
        if west >= east or south >= north:
            return []
    xs, ys = tile_range(west, south, east, north, z, clamp=True)
    return [(x, y) for x in xs for y in ys]


_LOCAL = threading.local()


def fetch(url):
    """Keep-alive request on a per-thread connection. A new socket per tile
    exhausts ephemeral ports at thousands of tiles per second."""
    path = url[len(API) :]
    for attempt in range(3):
        try:
            connection = getattr(_LOCAL, "connection", None)
            if connection is None:
                address = urlsplit(API)
                connection = _LOCAL.connection = http.client.HTTPConnection(
                    address.hostname, address.port or 80, timeout=150
                )
            connection.request("GET", path)
            response = connection.getresponse()
            response.read()
            if response.status in (200, 204, 404):
                return True
            if response.status != 503:
                return False
            time.sleep(0.5 * (attempt + 1))
        except Exception:  # noqa: BLE001 - transient failure, retried
            _LOCAL.connection = None
            time.sleep(0.2 * (attempt + 1))
    return False


CITIES = (
    "Rīga",
    "Jūrmala",
    "Daugavpils",
    "Liepāja",
    "Jelgava",
    "Ventspils",
    "Rēzekne",
    "Valmiera",
    "Jēkabpils",
    "Ogre",
    "Cēsis",
)
_CITY_ADDRESSES = """
    SELECT json_extract(data, '$.STD'), CAST(json_extract(data, '$.DD_E') AS REAL),
           CAST(json_extract(data, '$.DD_N') AS REAL)
    FROM addresses
    WHERE json_extract(data, '$.TIPS_CD') = '108' AND json_extract(data, '$.STATUSS') = 'EKS'
      AND coalesce(json_extract(data, '$.DAT_BEIG'), '') = ''
      AND CAST(json_extract(data, '$.DD_E') AS REAL) BETWEEN 20 AND 29
      AND CAST(json_extract(data, '$.DD_N') AS REAL) BETWEEN 55 AND 59
"""


def city_extents(rows, names=CITIES, pad=0.005):
    """WGS84 (west, south, east, north) around each city's existing building addresses.

    A city address names the city as a component of its own ("Brīvības iela 1,
    Rīga, LV-1010"); municipality and parish components ("Ogres nov.") never equal it.
    """
    wanted = set(names)
    extents = {}
    for text, lng, lat in rows:
        if not text or lng is None or lat is None:
            continue
        for name in wanted.intersection(text.split(", ")[1:]):
            west, south, east, north = extents.get(name, (lng, lat, lng, lat))
            extents[name] = (min(west, lng), min(south, lat), max(east, lng), max(north, lat))
    missing = [name for name in names if name not in extents]
    if missing:
        raise ValueError("No addresses for " + ", ".join(missing))
    return {
        name: (
            round(extents[name][0] - pad, 4),
            round(extents[name][1] - pad, 4),
            round(extents[name][2] + pad, 4),
            round(extents[name][3] + pad, 4),
        )
        for name in names
    }


_ADDRESS_POINTS = """
    SELECT CAST(json_extract(data, '$.DD_E') AS REAL), CAST(json_extract(data, '$.DD_N') AS REAL)
    FROM addresses
    WHERE json_extract(data, '$.STATUSS') = 'EKS' AND coalesce(json_extract(data, '$.DAT_BEIG'), '') = ''
      AND CAST(json_extract(data, '$.DD_E') AS REAL) BETWEEN 20 AND 29
      AND CAST(json_extract(data, '$.DD_N') AS REAL) BETWEEN 55 AND 59
"""
LAD_KINDS = ("fieldBlocks", "declaredFields")


def tile_of(lng, lat, z):
    n = 2**z
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int((lng + 180) / 360 * n), int(y)


def lad_urls(points, kinds=LAD_KINDS, stored=None):
    """One request per 2x2 metatile at zoom 12 and 13, only where an address lies within the zoom-12 tile.

    The API renders a whole metatile per request and stores all four tiles, so one tile of each block is
    enough. ``stored(kind, z, x, y)`` skips blocks that are already on disk.
    """
    occupied = {tile_of(lng, lat, 12) for lng, lat in points}
    blocks = {
        12: {(x - x % 2, y - y % 2) for x, y in occupied},
        13: {(2 * x, 2 * y) for x, y in occupied},
    }
    urls = []
    for kind in kinds:
        for z, cells in blocks.items():
            for x, y in sorted(cells):
                if stored and stored(kind, z, x, y):
                    continue
                urls.append(f"{API}/api/v1/map/context/{kind}/{z}/{x}/{y}.png?v=1")
    return urls


def within(points, bbox=None):
    """Address points inside ``bbox`` (west, south, east, north); all of them without one."""
    if not bbox:
        return list(points)
    west, south, east, north = bbox
    return [(lng, lat) for lng, lat in points if west <= lng <= east and south <= lat <= north]


def warm_lad(args):
    from ...addresses.register import open_snapshot
    from ..context.tiles import tile_path

    with open_snapshot() as (db, _):
        points = within(db.execute(_ADDRESS_POINTS), args.bbox)
    urls = lad_urls(points, stored=lambda kind, z, x, y: tile_path((kind, z, x, y)).exists())
    print(f"{len(points)} addresses, {len(urls)} metatile requests", flush=True)
    if args.dry_run:
        return 0
    started, done, failed = time.monotonic(), 0, 0
    with ThreadPoolExecutor(args.workers) as pool:
        for future in as_completed([pool.submit(fetch, u) for u in urls]):
            done += 1
            failed += 0 if future.result() else 1
            if done % 200 == 0 or done == len(urls):
                print(
                    f"{done}/{len(urls)} failed={failed} {done / (time.monotonic() - started):.1f}/s",
                    flush=True,
                )
    return 1 if failed else 0


def city_boxes(names=CITIES):
    from ...addresses.register import open_snapshot

    with open_snapshot() as (db, _):
        return city_extents(db.execute(_CITY_ADDRESSES), names)


@dataclass
class RasterLayer:
    name: str
    template: str
    minzoom: int
    maxzoom: int
    stored: Callable[[int, int, int], Path]
    bounds: tuple | None = None
    tiles_per_request: int = 1  # Context close-ups share one 2x2 native metatile.
    sample: Path | None = None
    default_bytes: int = 6000


def complete_vectors(manifest):
    """Kinds whose local vector replacement the map uses (complete and available)."""
    if "layers" not in manifest:
        return (
            {"*"}
            if manifest.get("complete") is True and manifest.get("available") is True
            else set()
        )
    layers = manifest["layers"]
    entries = (
        [{"id": kind, **value} for kind, value in layers.items()]
        if isinstance(layers, dict)
        else layers
    )
    return {
        entry.get("id")
        for entry in entries
        if isinstance(entry, dict)
        and entry.get("complete") is True
        and entry.get("available") is True
    }


def _api_vectors():
    found = {}
    for name, path in (
        ("context", "/api/v1/map/context-vector/manifest"),
        ("planning", "/api/v1/map/planning/vector/manifest"),
        ("cadastre", "/api/v1/map/cadastre/vector/manifest"),
    ):
        try:
            found[name] = complete_vectors(get_json(path))
        except Exception as error:  # noqa: BLE001 - a missing manifest keeps the existing rasters
            print(f"manifest {path} unavailable ({error}); keeping its rasters", file=sys.stderr)
            found[name] = set()
    return found


def raster_layers(include_fallback=False, vectors=None):
    """Raster tile sources the map requests, at the zooms it requests them.

    MapLibre asks a 256px raster source for round(map zoom + 1), so city
    browsing at map zoom 8-16 needs z9-17; prepared national atlases cover z4-8.
    """
    from .. import photo
    from ..context import planning
    from ..context import tiles as context_tiles
    from ..realestate import cadastre

    vectors = _api_vectors() if vectors is None else vectors
    layers = [
        RasterLayer(
            kind,
            f"/api/v1/map/context/{kind}/{{z}}/{{x}}/{{y}}.png?v=1",
            9,
            17,
            lambda z, x, y, kind=kind: context_tiles.tile_path((kind, z, x, y)),
            context_tiles.COVERAGE.get(kind),
            4,
            context_tiles.layer_dir(kind),
        )
        for kind in context_tiles.LAYERS
        if include_fallback or kind not in vectors["context"]
    ]
    layers += [
        RasterLayer(
            f"planning:{kind}",
            f"/api/v1/map/planning/{kind}/{{z}}/{{x}}/{{y}}.png",
            9,
            17,
            lambda z, x, y, kind=kind: planning.detail_path((kind, z, x, y)),
            sample=planning.PREPARED_DIR / "detail-v2" / kind,
        )
        for kind in planning.PLANNING_LAYERS
        if include_fallback or kind not in vectors["planning"]
    ]
    layers += [
        RasterLayer(
            f"cadastre:{kind}",
            f"/api/v1/map/cadastre/{kind}/{{z}}/{{x}}/{{y}}.png?v=256",
            9,
            17,
            lambda z, x, y, kind=kind: cadastre.TILES.path((kind, z, x, y)),
            sample=cadastre.TILES.root / kind,
            default_bytes=12000,
        )
        for kind in cadastre.SOURCES
        if include_fallback or "*" not in vectors["cadastre"]
    ]
    # Foto karte: 512px images drawn at about 304-430 px, so map zoom 9-16
    # requests source levels 10-17 (the last native level).
    layers.append(
        RasterLayer(
            "photo",
            "/api/v1/map/photo/{z}/{x}/{y}.webp",
            10,
            photo.MAX_ZOOM,
            photo.tile_path,
            sample=photo.CACHE,
            default_bytes=30000,
        )
    )
    return layers


def average_bytes(root, default, limit=400):
    """Mean size of up to ``limit`` stored tiles, closest zooms first; ``default`` if none."""
    sizes = []
    root = Path(root) if root is not None else None
    if root is None or not root.is_dir():
        return default
    for zoom in sorted((p for p in root.iterdir() if p.name.isdigit()), key=lambda p: -int(p.name)):
        for directory, _, files in os.walk(zoom):
            for name in files:
                try:
                    size = os.path.getsize(os.path.join(directory, name))
                except OSError:
                    continue
                if size and name.endswith((".png", ".webp")):
                    sizes.append(size)
            if len(sizes) >= limit:
                return sum(sizes) / len(sizes)
    return sum(sizes) / len(sizes) if sizes else default


def plan_rasters(layers, boxes, minzoom=None, maxzoom=None):
    """Per layer, every (z, x, y) inside a city box and the layer's extent, once."""
    plans = []
    for layer in layers:
        low = max(layer.minzoom, minzoom or layer.minzoom)
        high = min(layer.maxzoom, maxzoom or layer.maxzoom)
        tiles = []
        for z in range(low, high + 1):
            seen = {tile for box in boxes for tile in tiles_for(box, z, layer.bounds)}
            # Neighbours sharing a native metatile are requested together.
            tiles += [
                (z, x, y) for x, y in sorted(seen, key=lambda t: (t[1] // 2, t[0] // 2, t[1], t[0]))
            ]
        plans.append((layer, tiles))
    return plans


def raster_report(plans):
    rows = []
    for layer, tiles in plans:
        todo = [tile for tile in tiles if not layer.stored(*tile).exists()]
        zooms = sorted({tile[0] for tile in tiles})
        rows.append(
            {
                "layer": layer.name,
                "zooms": f"{zooms[0]}-{zooms[-1]}" if zooms else "-",
                "tiles": len(tiles),
                "stored": len(tiles) - len(todo),
                "fetch": len(todo),
                "requests": math.ceil(len(todo) / layer.tiles_per_request),
                "estimatedMB": len(todo)
                * average_bytes(layer.sample, layer.default_bytes)
                / 1024**2,
                "todo": todo,
            }
        )
    return rows


def print_report(rows, boxes):
    for name, box in boxes.items():
        print(f"{name}: {box}")
    columns = ("tiles", "stored", "fetch", "requests", "estimatedMB")
    print(
        f"{'layer':<26}{'zooms':>7}{'tiles':>10}{'stored':>10}{'to fetch':>10}{'requests':>10}{'est. MB':>10}"
    )
    for row in [
        *rows,
        {"layer": "total", "zooms": "", **{key: sum(r[key] for r in rows) for key in columns}},
    ]:
        print(
            f"{row['layer']:<26}{row['zooms']:>7}{row['tiles']:>10}{row['stored']:>10}"
            f"{row['fetch']:>10}{row['requests']:>10}{row['estimatedMB']:>10.0f}",
            flush=True,
        )


def warm_city_rasters(args):
    boxes = {"bbox": tuple(args.bbox)} if args.bbox else city_boxes(args.cities or CITIES)
    layers = raster_layers(args.include_fallback)
    if args.layers:
        layers = [layer for layer in layers if layer.name in args.layers]
    rows = raster_report(plan_rasters(layers, list(boxes.values()), args.minzoom, args.maxzoom))
    print_report(rows, boxes)
    if args.dry_run:
        return 0
    urls = [
        API + layer.template.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))
        for layer, row in zip(layers, rows, strict=True)
        for z, x, y in row["todo"]
    ]
    started, done, failed = time.monotonic(), 0, 0
    with ThreadPoolExecutor(args.workers) as pool:
        for future in as_completed([pool.submit(fetch, url) for url in urls]):
            done += 1
            failed += 0 if future.result() else 1
            if done % 1000 == 0 or done == len(urls):
                print(
                    f"{done}/{len(urls)} failed={failed} {done / (time.monotonic() - started):.1f}/s",
                    flush=True,
                )
    return 1 if failed else 0


def _parser():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--plan", choices=["riga", "cities", "latvia", "raster", "city-rasters", "lad"]
    )
    parser.add_argument("--bbox", nargs=4, type=float)
    parser.add_argument("--minzoom", type=int)
    parser.add_argument("--maxzoom", type=int)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--api", default=API, help="the running API that stores the tiles")
    parser.add_argument(
        "--dry-run", action="store_true", help="city-rasters, lad: print counts only"
    )
    parser.add_argument(
        "--cities", nargs="+", choices=CITIES, help="city-rasters: only these cities"
    )
    parser.add_argument("--layers", nargs="+", help="city-rasters: only these layer names")
    parser.add_argument(
        "--include-fallback",
        action="store_true",
        help="city-rasters: also rasters whose complete local vector replacement the map uses",
    )
    return parser


# Area plan -> default (minzoom, maxzoom) of its vector tile sweep.
_PLAN_ZOOMS = {"riga": (13, 16), "cities": (13, 15), "latvia": (4, 12)}


def _area_jobs(args, parser):
    """(bbox, minzoom, maxzoom) sweeps of the chosen area plan or explicit --bbox."""
    if args.bbox:
        return [(tuple(args.bbox), args.minzoom or 13, args.maxzoom or 16)]
    if args.plan == "raster":
        return []
    if args.plan not in _PLAN_ZOOMS:
        parser.error("choose --plan or --bbox")
    low, high = _PLAN_ZOOMS[args.plan]
    boxes = AREAS["cities"] if args.plan == "cities" else [AREAS[args.plan]]
    return [(box, args.minzoom or low, args.maxzoom or high) for box in boxes]


def _manifest_sources(plan):
    """Tile templates and their zoom/bounds from every map manifest (none for the raster plan)."""
    sources = {}
    for name in [] if plan == "raster" else MANIFESTS:
        try:
            sources.update(find_sources(get_json(f"/api/v1/map/{name}/manifest")))
        except Exception as error:  # noqa: BLE001 - one failing item must not stop the run
            print(f"manifest {name} unavailable: {error}", file=sys.stderr)
    return sources


def _vector_urls(jobs, sources):
    urls = []
    for bbox, low, high in jobs:
        for z in range(low, high + 1):
            for template, meta in sources.items():
                if z < meta.get("minzoom", 0) or z > meta.get("maxzoom", 22):
                    continue
                for x, y in tiles_for(bbox, z, meta.get("bounds")):
                    path = (
                        template.replace("{z}", str(z))
                        .replace("{x}", str(x))
                        .replace("{y}", str(y))
                    )
                    urls.append(API + path)
    return urls


def _night_noise_urls(minzoom, maxzoom, bbox=None):
    """Layers still served as WMS-backed PNG (night noise): only inside the
    provider's advertised model extents, clipped to ``bbox`` when given."""
    from ..context.tiles import COVERAGE

    urls = []
    for kind, box in COVERAGE.items():
        if not kind.endswith("Night"):
            continue
        for z in range(minzoom or 9, (maxzoom or 15) + 1):
            for x, y in tiles_for(box, z, bbox):
                urls.append(f"{API}/api/v1/map/context/{kind}/{z}/{x}/{y}.png?v=1")
    return urls


def _fetch_all(urls, workers):
    """Request every URL with progress lines; return the number that failed."""
    started, done, failed = time.monotonic(), 0, 0
    with ThreadPoolExecutor(workers) as pool:
        for future in as_completed([pool.submit(fetch, u) for u in urls]):
            done += 1
            failed += 0 if future.result() else 1
            if done % 1000 == 0 or done == len(urls):
                print(
                    f"{done}/{len(urls)} failed={failed} {done / (time.monotonic() - started):.0f}/s",
                    flush=True,
                )
    return failed


def main(argv=None):
    global API
    parser = _parser()
    args = parser.parse_args(argv)
    API = args.api.rstrip("/")
    if args.plan == "city-rasters":
        return warm_city_rasters(args)
    if args.plan == "lad":
        return warm_lad(args)
    jobs = _area_jobs(args, parser)
    sources = _manifest_sources(args.plan)
    print(f"{len(sources)} tile sources", flush=True)
    urls = _vector_urls(jobs, sources)
    if args.plan == "raster":
        urls += _night_noise_urls(args.minzoom, args.maxzoom, args.bbox)
    urls = list(dict.fromkeys(urls))
    print(f"{len(urls)} tiles", flush=True)
    return 1 if _fetch_all(urls, args.workers) else 0


if __name__ == "__main__":
    sys.exit(main())
