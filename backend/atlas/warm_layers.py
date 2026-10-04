"""Pre-generate map tiles for every vector layer through the running API.

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.warm_layers --plan riga
    PYTHONPATH=backend backend/.venv/bin/python -m atlas.warm_layers --plan cities
    PYTHONPATH=backend backend/.venv/bin/python -m atlas.warm_layers --bbox 24 56.85 24.35 57.05 --minzoom 13 --maxzoom 16

First-time tile generation costs 100-5000 ms per tile; the API keeps what it
generates, so requesting tiles ahead of users makes their first view instant.
Source manifests are read from the API, so new layers and generations are
picked up automatically. Safe to interrupt and repeat.
"""
import argparse
import http.client
import json
import math
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "http://127.0.0.1:8100"
MANIFESTS = [
    "cadastre/vector", "planning/vector", "nature/vector", "environment/vector",
    "context-vector", "vector-summaries", "property-points",
]
# (west, south, east, north); generous around each city's built-up area.
AREAS = {
    "riga": (23.92, 56.84, 24.38, 57.08),
    "latvia": (20.9, 55.6, 28.3, 58.15),
    "cities": [
        (26.4, 55.8, 26.7, 55.95), (20.9, 56.45, 21.1, 56.57), (22.9, 56.6, 23.8, 56.75),
        (23.5, 56.9, 23.9, 57.1), (21.5, 57.3, 21.7, 57.45), (27.2, 56.45, 27.4, 56.6),
        (25.3, 57.45, 25.5, 57.6), (25.8, 56.45, 26.0, 56.55), (24.5, 56.95, 24.8, 57.05),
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
        context = {k: node[k] for k in ("minzoom", "maxzoom", "bounds") if k in node} or inherited or {}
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
    n = 2**z
    def x(lng):
        return min(n - 1, max(0, int((lng + 180) / 360 * n)))
    def y(lat):
        return min(n - 1, max(0, int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)))
    return [(x_, y_) for x_ in range(x(west), x(east) + 1) for y_ in range(y(north), y(south) + 1)]


_LOCAL = threading.local()


def fetch(url):
    """Keep-alive request on a per-thread connection. A new socket per tile
    exhausts ephemeral ports at thousands of tiles per second."""
    path = url[len(API):]
    for attempt in range(3):
        try:
            connection = getattr(_LOCAL, "connection", None)
            if connection is None:
                connection = _LOCAL.connection = http.client.HTTPConnection("127.0.0.1", 8100, timeout=90)
            connection.request("GET", path)
            response = connection.getresponse()
            response.read()
            if response.status in (200, 204, 404):
                return True
            if response.status != 503:
                return False
            time.sleep(0.5 * (attempt + 1))
        except Exception:
            _LOCAL.connection = None
            time.sleep(0.2 * (attempt + 1))
    return False


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", choices=["riga", "cities", "latvia", "raster"])
    parser.add_argument("--bbox", nargs=4, type=float)
    parser.add_argument("--minzoom", type=int)
    parser.add_argument("--maxzoom", type=int)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    jobs = []
    if args.bbox:
        jobs.append((tuple(args.bbox), args.minzoom or 13, args.maxzoom or 16))
    elif args.plan == "riga":
        jobs.append((AREAS["riga"], args.minzoom or 13, args.maxzoom or 16))
    elif args.plan == "cities":
        jobs += [(box, args.minzoom or 13, args.maxzoom or 15) for box in AREAS["cities"]]
    elif args.plan == "latvia":
        jobs.append((AREAS["latvia"], args.minzoom or 4, args.maxzoom or 12))
    elif args.plan == "raster":
        jobs = []
    else:
        parser.error("choose --plan or --bbox")
    sources = {}
    for name in ([] if args.plan == "raster" else MANIFESTS):
        try:
            sources.update(find_sources(get_json(f"/api/v1/map/{name}/manifest")))
        except Exception as error:
            print(f"manifest {name} unavailable: {error}", file=sys.stderr)
    print(f"{len(sources)} tile sources", flush=True)
    urls = []
    for bbox, low, high in jobs:
        for z in range(low, high + 1):
            for template, meta in sources.items():
                if z < meta.get("minzoom", 0) or z > meta.get("maxzoom", 22):
                    continue
                for x, y in tiles_for(bbox, z, meta.get("bounds")):
                    urls.append(API + template.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y)))
    if args.plan == "raster":
        # Layers still served as WMS-backed PNG (night noise): only inside the
        # provider's advertised model extents.
        from .map_context_tiles import COVERAGE
        for kind, box in COVERAGE.items():
            if not kind.endswith("Night"):
                continue
            for z in range(args.minzoom or 9, (args.maxzoom or 15) + 1):
                for x, y in tiles_for(box, z):
                    urls.append(f"{API}/api/v1/map/context/{kind}/{z}/{x}/{y}.png?v=1")
    urls = list(dict.fromkeys(urls))
    print(f"{len(urls)} tiles", flush=True)
    started, done, failed = time.monotonic(), 0, 0
    with ThreadPoolExecutor(args.workers) as pool:
        for future in as_completed([pool.submit(fetch, u) for u in urls]):
            done += 1
            failed += 0 if future.result() else 1
            if done % 1000 == 0 or done == len(urls):
                print(f"{done}/{len(urls)} failed={failed} {done / (time.monotonic() - started):.0f}/s", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
