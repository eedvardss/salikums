"""Pre-fetch Foto karte tiles into the persistent local cache.

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.warm_photo_tiles \
        --bbox 24.0 56.85 24.35 57.05 --minzoom 8 --maxzoom 17

Polite by design: few workers, existing files skipped, resumable.
"""
import argparse
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import map_photo


def tile_range(west, south, east, north, z):
    n = 2**z
    def x(lng):
        return min(n - 1, max(0, int((lng + 180) / 360 * n)))
    def y(lat):
        value = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
        return min(n - 1, max(0, int(value)))
    return range(x(west), x(east) + 1), range(y(north), y(south) + 1)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    parser.add_argument("--minzoom", type=int, default=8)
    parser.add_argument("--maxzoom", type=int, default=17)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args(argv)
    todo = []
    for z in range(args.minzoom, min(args.maxzoom, map_photo.MAX_ZOOM) + 1):
        xs, ys = tile_range(*args.bbox, z)
        todo += [(z, x, y) for x in xs for y in ys if not map_photo.tile_path(z, x, y).exists()]
    print(f"{len(todo)} tiles to fetch", flush=True)
    done = failed = 0
    started = time.monotonic()
    with ThreadPoolExecutor(args.workers) as pool:
        futures = [pool.submit(map_photo.fetch_tile, *tile) for tile in todo]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception:
                failed += 1
            done += 1
            if done % 500 == 0 or done == len(todo):
                rate = done / (time.monotonic() - started)
                print(f"{done}/{len(todo)} failed={failed} {rate:.0f}/s", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
