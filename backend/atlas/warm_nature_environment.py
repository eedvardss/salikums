"""Prepare complete local DAP/environment snapshots before accepting map traffic.

PYTHONPATH=backend backend/.venv/bin/python -m atlas.warm_nature_environment
Use --refresh to revalidate all sources, preserving old snapshots on failure.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import map_environment as environment
from . import map_nature as nature


def prepare(item):
    family, kind, force = item
    start = time.perf_counter()
    if family == 'natureRaster':
        existing = nature._raster_snapshot('protectedAreas', 8)
        meta = (
            existing
            if existing and not force and time.time() - existing['fetched_at'] < nature._TTL
            else nature.prepare_protected_raster()
        )
        return {
            "family": family,
            "kind": kind,
            "tiles": meta['tileCount'],
            "seconds": round(time.perf_counter() - start, 3),
            "fetchedAt": meta['fetched_at'],
        }
    if family == 'nature':
        disk = nature._read_point_snapshot(kind)
        if disk and not force and disk[0] > time.monotonic():
            nature._OVERVIEWS[kind] = disk
            records = disk[1]
        else:
            records = nature._load_overview_points(kind)
        status = nature.overview_status(kind)
    else:
        disk = environment._read_snapshot(kind)
        if disk and not force and disk[0] > time.monotonic():
            environment._DATA[kind] = disk
            records = disk[1]
        else:
            records = environment._refresh_records(kind)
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
    parser.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    jobs = (
        [('nature', kind, args.refresh) for kind in nature.LAYERS]
        + [('environment', kind, args.refresh) for kind in environment.SOURCES]
        + [('natureRaster', 'protectedAreas', args.refresh)]
    )
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(prepare, jobs):
            print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
