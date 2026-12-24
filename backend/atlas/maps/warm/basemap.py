"""Fill the local street-basemap mirror ahead of use.

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.basemap \
        --bbox 20.9 55.6 28.3 58.15 --minzoom 0 --maxzoom 12
"""

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .. import basemap as base
from ..tiles import tile_range


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--bbox", nargs=4, type=float, required=True)
    parser.add_argument("--minzoom", type=int, default=0)
    parser.add_argument("--maxzoom", type=int, default=12)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    version = base.version_of(base.planet())
    tiles = []
    for z in range(args.minzoom, min(args.maxzoom, base.MAX_ZOOM) + 1):
        xs, ys = tile_range(*args.bbox, z, clamp=True)
        tiles += [
            (z, x, y)
            for x in xs
            for y in ys
            if not (base.ROOT / f"tiles/{version}/{z}/{x}/{y}.pbf").exists()
        ]
    print(f"{len(tiles)} tiles", flush=True)
    failed = done = 0
    started = time.monotonic()

    def fetch(tile):
        z, x, y = tile
        base.cached_file(
            f"tiles/{version}/{z}/{x}/{y}.pbf",
            f"{base.PLANET_PATH}/{version}/{z}/{x}/{y}.pbf",
            compress=True,
        )

    with ThreadPoolExecutor(args.workers) as pool:
        for future in as_completed([pool.submit(fetch, t) for t in tiles]):
            done += 1
            try:
                future.result()
            except Exception:  # noqa: BLE001 - one failing item must not stop the run
                failed += 1
            if done % 500 == 0 or done == len(tiles):
                print(
                    f"{done}/{len(tiles)} failed={failed} {done / (time.monotonic() - started):.0f}/s",
                    flush=True,
                )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
