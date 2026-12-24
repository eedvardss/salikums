"""Rewrite already-prepared 3D tiles into the current, faster-to-parse layout.

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.georiga.migrate_reality_cache

Idempotent: tiles that already use the tight layout are left untouched, and each
file is replaced atomically, so it is safe while the API is serving.
"""

import gzip
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from ..cache import write_atomic
from .b3dm import repack_b3dm
from .reality import CACHE


def migrate(path):
    try:
        raw = gzip.decompress(path.read_bytes())
        if raw[:4] != b"b3dm":
            return 0
        upgraded = repack_b3dm(raw)
        if upgraded is None:
            return 0
        write_atomic(path, gzip.compress(upgraded, compresslevel=5, mtime=0))
        return 1
    except Exception as exc:  # noqa: BLE001 - one failing item must not stop the run
        print(f"skip {path.name}: {exc}", file=sys.stderr)
        return -1


def main():
    files = list(CACHE.glob("*.gz"))
    started = time.monotonic()
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(migrate, files))
    print(
        f"{len(files)} files: {results.count(1)} rewritten, {results.count(0)} already current/not b3dm, "
        f"{results.count(-1)} failed in {time.monotonic() - started:.0f}s"
    )


if __name__ == "__main__":
    main()
