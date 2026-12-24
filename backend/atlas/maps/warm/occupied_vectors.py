"""Persist a finite exact vector pyramid only where imported feature bounds occur.

This prepares mid/detail scales without requesting any provider or changing the
renderer, native geometry, source identities or immutable tile generation.
"""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor

from ..cache import write_json_atomic
from ..vector.store import VectorStore, run_preparation
from ..vector.store import occupied_tiles as occupied_in
from .vectors import source_store


def occupied_tiles(store, minzoom=11, maxzoom=13):
    if not 4 <= minzoom <= maxzoom <= store.maxzoom:
        raise ValueError("Invalid zoom range")
    with store.connect() as db:
        return occupied_in(db, minzoom, maxzoom)


def _prepare(task):
    path, kinds, prefix, maxzoom, generation, z, x, y = task
    return VectorStore(path, kinds, prefix, maxzoom=maxzoom).persist_prepared(generation, z, x, y)


def warm_occupied(store, minzoom=11, maxzoom=13, workers=2):
    manifest = store.manifest()
    if not manifest.get("complete"):
        raise ValueError("Import must be complete before preparation")
    if not 1 <= workers <= 4:
        raise ValueError("Use one to four preparation workers")
    generation = manifest["generation"]
    started = time.monotonic()
    tiles = occupied_tiles(store, minzoom, maxzoom)
    tasks = [
        (str(store.path), store.layer_names, store.tile_prefix, store.maxzoom, generation, *tile)
        for tile in tiles
    ]
    print(
        json.dumps(
            {
                "snapshot": store.path.stem,
                "occupiedTiles": len(tiles),
                "minzoom": minzoom,
                "maxzoom": maxzoom,
            }
        ),
        flush=True,
    )
    total = run_preparation(
        ProcessPoolExecutor,
        _prepare,
        tasks,
        workers,
        25,
        lambda count, size: {"prepared": count, "total": len(tasks), "bytes": size},
    )
    if store.manifest().get("generation") != generation:
        raise ValueError("Source changed during preparation")
    result = {
        "complete": True,
        "generation": generation,
        "minzoom": minzoom,
        "maxzoom": maxzoom,
        "tiles": len(tiles),
        "bytes": total,
        "seconds": round(time.monotonic() - started, 3),
        "coverage": "all-imported-feature-bounds",
    }
    write_json_atomic(store.path.with_suffix(".occupied.ready.json"), result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["noise", "nature", "planning", "forest", "flood"])
    parser.add_argument("--flood-kind", choices=["floodSea", "floodSpring", "floodIce"])
    parser.add_argument(
        "--planning-kind",
        choices=[
            "zoning",
            "restrictions",
            "specialConditions",
            "riskZones",
            "localPlans",
            "detailedPlans",
        ],
    )
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 5))
    parser.add_argument("--minzoom", type=int, default=11)
    parser.add_argument("--maxzoom", type=int, default=13)
    args = parser.parse_args()
    if args.source == "flood" and not args.flood_kind:
        parser.error("--flood-kind is required")
    if args.source == "planning" and not args.planning_kind:
        parser.error("--planning-kind is required")
    store = source_store(args.source, args.flood_kind, args.planning_kind)
    print(json.dumps(warm_occupied(store, args.minzoom, args.maxzoom, args.workers)), flush=True)


if __name__ == "__main__":
    main()
