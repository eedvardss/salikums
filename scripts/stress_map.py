#!/usr/bin/env python3
"""Bounded, read-only load probe for the running local map API.

Exercises every advertised native source across overview/detail zooms, repeated
tile requests, and all six point layers. It neither imports nor refreshes data.
Use the web port to include Next's proxy: --base http://127.0.0.1:3000.
"""

import argparse
import hashlib
import json
import math
import random
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

MANIFESTS = (
    "cadastre/vector",
    "planning/vector",
    "nature/vector",
    "environment/vector",
    "context-vector",
    "vector-summaries",
)
POINTS = (
    "newBuildings",
    "reconstruction",
    "demolition",
    "apartmentTransactions",
    "landTransactions",
    "houseTransactions",
)


def request(base, path):
    started = time.perf_counter()
    try:
        with urlopen(
            Request(base + path, headers={"Accept-Encoding": "gzip"}), timeout=20
        ) as response:
            data = response.read(24 * 1024 * 1024)
            return {
                "path": path,
                "status": response.status,
                "ms": (time.perf_counter() - started) * 1000,
                "bytes": len(data),
                "digest": hashlib.sha256(data).hexdigest(),
                "timing": response.headers.get("Server-Timing"),
            }
    except HTTPError as error:
        return {
            "path": path,
            "status": error.code,
            "ms": (time.perf_counter() - started) * 1000,
            "error": error.read(400).decode(errors="replace"),
        }
    except Exception as error:  # noqa: BLE001 - a stress run records every failure as a result
        return {
            "path": path,
            "status": 0,
            "ms": (time.perf_counter() - started) * 1000,
            "error": str(error),
        }


RIGA = (24.121, 56.954)
LATVIA = [20.8, 55.5, 28.4, 58.2]
ZOOMS = (4, 6, 9, 12, 16)
POINT_BOXES = (((20.9, 55.6, 28.3, 58.15), 4), ((24.10, 56.94, 24.14, 56.97), 14))


def manifest_layers(base, name):
    """The manifest's layers, each merged with the manifest-level fields."""
    with urlopen(f"{base}/api/v1/map/{name}/manifest", timeout=10) as response:
        data = json.load(response)
    layers = data.get("layers", [data])
    if isinstance(layers, dict):
        layers = list(layers.values())
    return [{**data, **layer} for layer in layers]


def tile_xy(lng, lat, z):
    x = int((lng + 180) / 360 * 2**z)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z)
    return x, y


def layer_tiles(layer, template):
    """Tile paths at each sample zoom, at the layer's centre and, when covered, central Rīga."""
    w, s, e, n = layer.get("bounds", LATVIA)
    locations = [((w + e) / 2, (s + n) / 2)]
    if w <= RIGA[0] <= e and s <= RIGA[1] <= n:
        locations.append(RIGA)
    for zoom in ZOOMS:
        z = max(layer.get("minzoom", 4), min(layer.get("maxzoom", 16), zoom))
        for lng, lat in locations:
            x, y = tile_xy(lng, lat, z)
            yield template.replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))


def point_urls():
    for kind in POINTS:
        for box, zoom in POINT_BOXES:
            yield f"/api/v1/map/property-layers/{kind}?" + urlencode(
                {"bbox": ",".join(map(str, box)), "zoom": zoom, "limit": 500}
            )


def urls(base):
    result, missing, sources = set(), [], set()
    for name in MANIFESTS:
        try:
            layers = manifest_layers(base, name)
        except Exception as error:  # noqa: BLE001 - a missing manifest is reported, not fatal
            missing.append({"manifest": name, "error": str(error)})
            continue
        for layer in layers:
            if not layer.get("available", layer.get("complete", False)):
                continue
            for template in layer.get("tiles", []):
                if template.startswith("/api/v1/map/"):
                    sources.add(template)
                    result.update(layer_tiles(layer, template))
    result.update(point_urls())
    return sorted(result), missing, len(sources)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8100")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--requests", type=int, default=600)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if urlparse(args.base).hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("This stress test only targets a local development server.")
    workers = max(1, min(args.workers, 32))
    paths, missing, sources = urls(args.base.rstrip("/"))
    if not paths:
        raise SystemExit("No ready local sources")
    queue = (paths * math.ceil(max(args.requests, len(paths)) / len(paths)))[
        : max(args.requests, len(paths))
    ]
    random.Random(42).shuffle(queue)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda path: request(args.base.rstrip("/"), path), queue))
    durations = sorted(row["ms"] for row in rows)
    digests = defaultdict(set)
    for row in rows:
        if row["status"] == 200 and ".mvt" in row["path"]:
            digests[row["path"]].add(row["digest"])
    report = {
        "requests": len(rows),
        "concurrent": workers,
        "sources": sources,
        "uniqueUrls": len(paths),
        "elapsedSeconds": round(time.perf_counter() - started, 2),
        "statuses": dict(Counter(row["status"] for row in rows)),
        "p50Ms": round(durations[len(rows) // 2], 2),
        "p95Ms": round(durations[int(len(rows) * 0.95)], 2),
        "maxMs": round(max(durations), 2),
        "unstableTiles": [path for path, hashes in digests.items() if len(hashes) > 1],
        "missingManifests": missing,
        "failures": [row for row in rows if row["status"] != 200],
        "slowest": sorted(rows, key=lambda row: row["ms"], reverse=True)[:10],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    raise SystemExit(bool(report["failures"] or report["unstableTiles"] or missing))


if __name__ == "__main__":
    main()
