"""Prepare every country forest overview tile before atomic activation."""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor

from ..cache import write_json_atomic
from ..vector.forest_overview import ForestOverview, country_tiles
from ..vector.store import VectorStore


def _prepare(task):
    path, prefix, generation, z, x, y = task
    native = VectorStore(path, ["forestStands"], prefix)
    try:
        return {
            "z": z,
            "x": x,
            "y": y,
            "bytes": ForestOverview(native).persist_prepared(generation, z, x, y),
        }
    finally:
        native.pool.shutdown()


def prepare(native, workers=4):
    if not 1 <= workers <= 4:
        raise ValueError("Use one to four workers")
    overview = ForestOverview(native)
    manifest = overview.manifest()
    if not manifest.get("complete"):
        raise ValueError("Complete forest snapshot required")
    generation = manifest["generation"]
    tasks = [
        (str(native.path), native.tile_prefix, generation, *tile)
        for tile in country_tiles(manifest["bounds"])
    ]
    started = time.monotonic()
    files = []
    total = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count, file in enumerate(pool.map(_prepare, tasks), 1):
            files.append(file)
            total += file["bytes"]
            if count % 10 == 0 or count == len(tasks):
                print(
                    json.dumps({"prepared": count, "total": len(tasks), "bytes": total}), flush=True
                )
    if overview.manifest().get("generation") != generation:
        raise ValueError("Source changed during preparation")
    result = {
        "complete": True,
        "generation": generation,
        "minzoom": 4,
        "maxzoom": 9,
        "tiles": len(files),
        "files": files,
        "bytes": total,
        "seconds": round(time.monotonic() - started, 2),
    }
    write_json_atomic(native.path.with_suffix(".forest-overview.ready.json"), result)
    return {k: v for k, v in result.items() if k != "files"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    from ..vector.context import FOREST_STORE

    print(json.dumps(prepare(FOREST_STORE, args.workers)), flush=True)
