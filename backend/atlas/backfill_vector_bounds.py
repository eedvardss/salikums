"""Offline coverage metadata backfill; does not alter tile bytes or generations.

PYTHONPATH=backend backend/.venv/bin/python -m atlas.backfill_vector_bounds PATH.sqlite [...]
Only stores explicitly configured with tight_bounds=True use this metadata.
"""

import argparse
import json

from .map_vector_store import backfill_geographic_bounds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='+')
    args = parser.parse_args()
    for path in args.paths:
        print(json.dumps({'path': path, 'bounds': backfill_geographic_bounds(path)}), flush=True)


if __name__ == '__main__':
    main()
