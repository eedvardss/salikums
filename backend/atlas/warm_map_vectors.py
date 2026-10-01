"""Prepare local overview pyramids before activating a new vector snapshot."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import json
import math
from pathlib import Path

from .map_vector_store import VectorStore


def prepared_manifest(store):
    manifest = store.manifest()
    try:
        ready = json.loads(store.path.with_suffix(".ready.json").read_text())
        prepared = ready.get("complete") is True and ready.get("generation") == manifest.get("generation")
    except (OSError, ValueError):
        prepared = False
    return {**manifest, "available": bool(manifest.get("complete") and prepared),
            "overviewPrepared": prepared,
            "layers": [{**layer, "available": bool(layer.get("complete") and prepared)} for layer in manifest.get("layers", [])]}


def _build(task):
    path, kinds, prefix, maxzoom, generation, z, x, y = task
    store = VectorStore(path, kinds, prefix, maxzoom=maxzoom)
    try:
        data = store.tile(generation, z, x, y)
        # Serving may intentionally tolerate a full/unwritable cache disk, but
        # preparation must not advertise memory-only tiles as durable coverage.
        persisted = store.path.parent / (store.path.stem + '-tiles') / generation / str(z) / str(x) / f'{y}.mvt.gz'
        if not persisted.is_file() or persisted.stat().st_size != len(data):
            raise OSError(f'Prepared vector tile was not persisted: {persisted}')
        return len(data)
    finally:
        store.pool.shutdown(wait=True)


def warm_store(store, maxzoom=8, workers=2):
    manifest = store.manifest()
    if not manifest.get("complete"):
        raise ValueError("Finish and validate the source import before preparing it")
    west, south, east, north = manifest["bounds"]
    tasks = []
    for z in range(4, min(maxzoom, store.maxzoom) + 1):
        tx = lambda lng: int((lng + 180) / 360 * 2**z)
        ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z)
        for x in range(tx(west), tx(east) + 1):
            for y in range(ty(north), ty(south) + 1):
                tasks.append((str(store.path), store.layer_names, store.tile_prefix, store.maxzoom, manifest["generation"], z, x, y))
    total = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count, size in enumerate(pool.map(_build, tasks), 1):
            total += size
            if count % 25 == 0 or count == len(tasks):
                print(json.dumps({"snapshot": store.path.stem, "tiles": count, "total": len(tasks), "bytes": total}), flush=True)
    if store.manifest().get("generation") != manifest["generation"]:
        raise ValueError("Snapshot changed during preparation")
    result = {"complete": True, "generation": manifest["generation"], "minzoom": 4, "maxzoom": maxzoom, "tiles": len(tasks)}
    path = store.path.with_suffix(".ready.json")
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result))
    temporary.replace(path)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("environment", "nature", "context", "forest", "flood"))
    parser.add_argument("--flood-kind", choices=("floodSea", "floodSpring", "floodIce"))
    parser.add_argument("--maxzoom", type=int, default=8, choices=range(4, 11))
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 5))
    args = parser.parse_args()
    if args.source == "environment":
        from .map_vector_environment import store
    elif args.source == "nature":
        from .map_vector_nature import STORE as store
    elif args.source == "forest":
        from .map_vector_context import FOREST_STORE as store
    elif args.source == "flood":
        from .map_vector_context import FLOOD_STORES
        if not args.flood_kind:
            parser.error("--flood-kind is required for flood preparation")
        store = FLOOD_STORES[args.flood_kind]
    else:
        from .map_vector_context import STORE as store
    print(json.dumps(warm_store(store, args.maxzoom, args.workers)))


if __name__ == "__main__":
    main()
