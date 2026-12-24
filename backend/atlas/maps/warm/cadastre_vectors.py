"""Prepare persistent cadastral tiles outside requests, including occupied detail."""

import argparse
import json
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor

from ..cache import write_json_atomic
from ..tiles import country_tiles
from ..vector import cadastre as tiles
from ..vector.store import occupied_tiles as occupied_in
from ..vector.store import run_preparation


def build(item):
    generation, z, x, y = item
    response = tiles.get_tile(generation, z, x, y)
    persisted = tiles.tile_path(generation, z, x, y)
    if not persisted.is_file() or persisted.stat().st_size != len(response.body):
        raise OSError(f"Prepared cadastral tile was not persisted: {persisted}")
    return len(response.body)


def occupied_tiles(minzoom, maxzoom):
    with tiles.connect() as db:
        return occupied_in(db, minzoom, maxzoom)


def warm(minzoom=4, maxzoom=10, workers=4, occupied=False):
    if not 4 <= minzoom <= maxzoom <= 16:
        raise ValueError("Invalid zoom range")
    if not 1 <= workers <= 4:
        raise ValueError("Use one to four workers")
    current = tiles.manifest()
    if not current.get("complete"):
        raise ValueError("Finish nationwide import first")
    generation = current["generation"]
    started = time.monotonic()
    coordinates = (
        occupied_tiles(minzoom, maxzoom)
        if occupied
        else list(country_tiles(current["bounds"], minzoom, maxzoom))
    )
    tasks = [(generation, *coordinate) for coordinate in coordinates]
    print(
        json.dumps(
            {"total": len(tasks), "minzoom": minzoom, "maxzoom": maxzoom, "occupied": occupied}
        ),
        flush=True,
    )
    total = run_preparation(
        ProcessPoolExecutor,
        build,
        tasks,
        workers,
        25,
        lambda count, size: {"prepared": count, "total": len(tasks), "bytes": size},
    )
    if tiles.manifest()["generation"] != generation:
        raise ValueError("Source changed during preparation")
    result = {
        "complete": True,
        "generation": generation,
        "minzoom": minzoom,
        "maxzoom": maxzoom,
        "tiles": len(tasks),
        "bytes": total,
        "seconds": round(time.monotonic() - started, 3),
        "coverage": "all-imported-feature-bounds" if occupied else "country-bounds",
    }
    write_json_atomic(
        tiles.DB_PATH.with_suffix(".occupied.ready.json" if occupied else ".overview.ready.json"),
        result,
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minzoom", type=int, default=4)
    parser.add_argument("--maxzoom", type=int, default=10)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    parser.add_argument("--occupied", action="store_true")
    args = parser.parse_args()
    # Migration for snapshots imported before the area index existed.
    with sqlite3.connect(tiles.DB_PATH, timeout=30) as db:
        db.execute("CREATE INDEX IF NOT EXISTS feature_area ON features(area)")
    print(json.dumps(warm(args.minzoom, args.maxzoom, args.workers, args.occupied)), flush=True)


if __name__ == "__main__":
    main()
