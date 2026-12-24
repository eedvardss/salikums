"""Prepare local overview pyramids before activating a new vector snapshot."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

from ..cache import write_json_atomic
from ..tiles import country_tiles
from ..vector.store import VectorStore, run_preparation


def _build(task):
    path, kinds, prefix, maxzoom, generation, z, x, y = task
    store = VectorStore(path, kinds, prefix, maxzoom=maxzoom)
    # Serving may intentionally tolerate a full/unwritable cache disk, but
    # preparation must not advertise memory-only tiles as durable coverage.
    return store.persist_prepared(generation, z, x, y)


def warm_store(store, maxzoom=8, workers=2):
    manifest = store.manifest()
    if not manifest.get("complete"):
        raise ValueError("Finish and validate the source import before preparing it")
    generation = manifest["generation"]
    tasks = [
        (str(store.path), store.layer_names, store.tile_prefix, store.maxzoom, generation, *tile)
        for tile in country_tiles(manifest["bounds"], 4, min(maxzoom, store.maxzoom))
    ]
    run_preparation(
        ProcessPoolExecutor,
        _build,
        tasks,
        workers,
        25,
        lambda count, total: {
            "snapshot": store.path.stem,
            "tiles": count,
            "total": len(tasks),
            "bytes": total,
        },
    )
    if store.manifest().get("generation") != generation:
        raise ValueError("Snapshot changed during preparation")
    result = {
        "complete": True,
        "generation": generation,
        "minzoom": 4,
        "maxzoom": maxzoom,
        "tiles": len(tasks),
    }
    write_json_atomic(store.path.with_suffix(".ready.json"), result)
    return result


def source_store(source, flood_kind=None, planning_kind=None):
    """The configured vector store for a CLI source name."""
    if source == "environment":
        from ..vector.environment import store

        return store
    if source == "nature":
        from ..vector.nature import STORE

        return STORE
    if source == "planning":
        from ..vector.planning import store

        return store(planning_kind)
    from ..vector.context import FLOOD_STORES, FOREST_STORE, STORE

    return {"forest": FOREST_STORE, "flood": FLOOD_STORES.get(flood_kind)}.get(source, STORE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("environment", "nature", "context", "forest", "flood"))
    parser.add_argument("--flood-kind", choices=("floodSea", "floodSpring", "floodIce"))
    parser.add_argument("--maxzoom", type=int, default=8, choices=range(4, 11))
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 5))
    args = parser.parse_args()
    if args.source == "flood" and not args.flood_kind:
        parser.error("--flood-kind is required for flood preparation")
    print(
        json.dumps(
            warm_store(source_store(args.source, args.flood_kind), args.maxzoom, args.workers)
        )
    )


if __name__ == "__main__":
    main()
