"""Prepare GEO RĪGA 3D open data for the map, once, into ``.runtime/georiga-3d``.

    python -m atlas.maps.georiga.import_3d lod2 [--dry-run] [--only kleisti,kipsala]
    python -m atlas.maps.georiga.import_3d lod1 [--dry-run]
    python -m atlas.maps.georiga.import_3d dtm  [--dry-run] [--step 1] [--sheets 4311-21.3,...]
    python -m atlas.maps.georiga.import_3d status

Sources (CC BY 4.0, Rīgas valstspilsētas pašvaldība / GEO RĪGA) are downloaded
to ``.runtime/georiga-3d/sources`` and kept for reruns. Every product is built
in a staging SQLite file next to its destination and published by an atomic
rename only after it is complete, so the running API never sees a partial
dataset. Each product records source URLs, dates, sizes and SHA-256 hashes.
"""

import argparse
import json
import sys

from . import models_3d as g
from .import_3d_dtm import import_dtm
from .import_3d_lod1 import import_lod1
from .import_3d_lod2 import import_lod2
from .import_3d_report import report_path


def status():
    result = {}
    for name, path in (("lod2", g.LOD2_PATH), ("lod1", g.LOD1_PATH), ("dtm", g.DTM_PATH)):
        try:
            details = json.loads(report_path(name).read_text())
            details.pop("sources", None)
            details.pop("source", None)
        except (OSError, ValueError):
            details = None
        result[name] = {
            "published": path.is_file(),
            "bytes": path.stat().st_size if path.is_file() else 0,
            "report": details,
        }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m atlas.maps.georiga.import_3d", description=__doc__.split("\n\n")[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)
    lod2 = commands.add_parser("lod2", help="Rīgas apkaimju LOD2 modeļi → 3D Tiles")
    lod2.add_argument(
        "--only", help="comma-separated area ids, e.g. kleisti,kipsala (partial city)"
    )
    lod2.add_argument("--workers", type=int, default=6)
    lod2.add_argument("--dry-run", action="store_true")
    lod1 = commands.add_parser("lod1", help="Rīgas LOD1 modelis → vector footprints with heights")
    lod1.add_argument("--dry-run", action="store_true")
    dtm = commands.add_parser("dtm", help="Digitālais reljefa modelis → hillshade and contours")
    dtm.add_argument(
        "--step", type=float, default=1.0, help="grid size in metres (multiple of 0.1)"
    )
    dtm.add_argument("--sheets", help="comma-separated sheet names (partial coverage)")
    dtm.add_argument("--workers", type=int, default=32)
    dtm.add_argument("--dry-run", action="store_true")
    commands.add_parser("status", help="published products and their reports")
    args = parser.parse_args(argv)

    def split(value):
        return [v.strip() for v in value.split(",") if v.strip()] if value else None

    if args.command == "lod2":
        result = import_lod2(split(args.only), args.dry_run, args.workers)
    elif args.command == "lod1":
        result = import_lod1(args.dry_run)
    elif args.command == "dtm":
        result = import_dtm(args.step, split(args.sheets), args.dry_run, args.workers)
    else:
        result = status()
    if result is not None:
        summary = {k: v for k, v in result.items() if k not in ("sources", "source")}
        print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
