"""Prepare complete local DAP/environment snapshots before accepting map traffic.

PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.nature_environment
Use --refresh to revalidate all sources, preserving old snapshots on failure.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

from ..context import environment, nature_overview, nature_raster
from ..context.nature_source import LAYERS


def prepare(item):
    family, kind, force = item
    start = time.perf_counter()
    if family == "natureRaster":
        meta = nature_raster.warm_protected_raster(force)
        return {
            "family": family,
            "kind": kind,
            "tiles": meta["tileCount"],
            "seconds": round(time.perf_counter() - start, 3),
            "fetchedAt": meta["fetched_at"],
        }
    if family == "nature":
        records = nature_overview.warm_overview(kind, force)
        status = nature_overview.overview_status(kind)
    else:
        records = environment.warm_records(kind, force)
        status = environment.snapshot_status(kind)
    return {
        "family": family,
        "kind": kind,
        "records": len(records),
        "seconds": round(time.perf_counter() - start, 3),
        **status,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    jobs = (
        [("nature", kind, args.refresh) for kind in LAYERS]
        + [("environment", kind, args.refresh) for kind in environment.SOURCES]
        + [("natureRaster", "protectedAreas", args.refresh)]
    )
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(prepare, jobs):
            print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
