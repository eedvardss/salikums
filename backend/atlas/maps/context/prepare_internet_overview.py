"""Manually prepare public coverage-grid overview tiles; reruns reuse valid cache."""

import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from ..tiles import tile_range
from . import internet


def _tiles(bounds, z):
    xs, ys = tile_range(*bounds, z)
    return [(z, x, y) for x in xs for y in ys]


def prepare(kind):
    bounds = internet.LAYERS[kind][2]
    jobs = [(kind, *tile) for tile in _tiles(bounds, 8)]
    failures = []
    with ThreadPoolExecutor(4) as pool:
        futures = {pool.submit(internet.grid_tile, *job): job for job in jobs}
        for index, future in enumerate(as_completed(futures), 1):
            try:
                future.result()
            except Exception as exc:  # noqa: BLE001 - one failing item must not stop the run
                failures.append({"tile": futures[future], "error": str(exc)})
            print(
                json.dumps(
                    {"kind": kind, "processed": index, "selected": len(jobs), "failures": failures}
                ),
                flush=True,
            )
    if failures:
        raise RuntimeError(f"{len(failures)} overview tiles failed; rerun to resume")
    for z in (7, 6, 5):
        for tile in _tiles(bounds, z):
            internet.grid_tile(kind, *tile)
    (internet.ROOT / kind / "overview-ready").write_text("ready\n")
    print(json.dumps({"kind": kind, "complete": True}), flush=True)


if __name__ == "__main__":
    for kind in internet.GRID_KINDS:
        prepare(kind)
