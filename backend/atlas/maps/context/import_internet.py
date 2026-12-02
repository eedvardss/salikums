"""Vector internet coverage import status; a reusable bulk source is not yet verified.

Run ``python -m atlas.maps.context.import_internet --status`` for the source handoff.
The default import exits nonzero without network requests or file writes. Public
map visibility and a per-location XLSX export do not establish a reusable bulk
coverage feed. Raster display is implemented separately in atlas.maps.context.internet.
The investigation (checked 2026-10-04) is recorded in ``source_status()``: no explicit bulk
redistribution licence, and the coverage WMS groups are not exposed as public WFS feature types.
"""

import argparse
import json
import sys

SOURCE_URL = "https://www.platjoslaskarte.lv/"
OUTPUT = ".runtime/map-community/internetCoverage.geojson"


def source_status():
    """Return investigation status, never a fabricated empty coverage dataset."""
    return {
        "kind": "internetCoverage",
        "scope": "bulk-vector-import",
        "rasterManifest": "/api/v1/map/internet/manifest",
        "available": False,
        "status": "source-unverified",
        "checkedAt": "2026-10-04",
        "source": {
            "publisher": "Satiksmes ministrija / SIA Elektroniskie sakari / SPRK",
            "url": SOURCE_URL,
            "licence": None,
        },
        "blockers": [
            "No explicit licence for bulk redistribution was verified.",
            "Public coverage WMS groups are not exposed as public WFS feature types.",
        ],
        "nextStep": "Obtain a publisher-approved bulk coverage feed and its reuse terms.",
        "output": OUTPUT,
        "writesSnapshot": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print recorded source investigation as JSON; does not refresh it",
    )
    args = parser.parse_args(argv)
    status = source_status()
    if args.status:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    print(
        "Internet coverage import unavailable: "
        + " ".join(status["blockers"])
        + " Existing snapshots are unchanged.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
