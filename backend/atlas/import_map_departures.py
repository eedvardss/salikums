"""Build the per-stop departure indexes from the official GTFS feeds, on demand.

python -m atlas.import_map_departures [--kinds publicTransport regionalBuses trains]
Downloaded ZIPs are kept under .runtime/map-departures/sources and reused with
--reuse (a first --reuse run downloads them). Only this command makes network requests; there is no scheduler.
"""

import argparse
from datetime import datetime, UTC
import hashlib
import json
from pathlib import Path

from . import import_map_civic_transport as civic
from .import_map_mobility import CATALOG, fetch, latest_resource
from .map_departures import KINDS, ROOT, build_index
from .map_mobility import GTFS_DATASET, text

SOURCES = ROOT / "sources"


def riga_feed(cache, reuse):
    catalog = json.loads(fetch(CATALOG))
    if catalog.get("success") is not True or catalog["result"].get("license_id") != "CC0-1.0":
        raise ValueError("GTFS catalog/licence changed; review before import")
    resource = latest_resource(catalog)
    path = cache / "publicTransport.zip"
    marker = cache / "publicTransport.url"
    if reuse and path.exists() and marker.exists() and marker.read_text() == resource["url"]:
        raw = path.read_bytes()
    else:
        raw = fetch(resource["url"])
        path.write_bytes(raw)
        marker.write_text(resource["url"])
    return raw, {
        "publisher": "Rīgas satiksme",
        "url": GTFS_DATASET,
        "licence": "CC0-1.0",
        "publishedAt": resource.get("last_modified") or resource.get("created"),
        "resourceName": text(resource.get("name")),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "fetchedAt": datetime.now(UTC).isoformat(),
    }


def run(kinds, reuse=False, output=ROOT):
    cache = output / "sources"
    cache.mkdir(parents=True, exist_ok=True)
    results = {}
    for kind in kinds:
        if kind == "publicTransport":
            raw, source = riga_feed(cache, reuse)
        else:
            # The same official ATD / Vivi publications as the route layers.
            store = cache if reuse else None
            raw, source = civic.load_input(kind, civic.catalog(kind, store), store)
        results[kind] = build_index(raw, kind, source, output / f"{kind}.sqlite")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=list(KINDS))
    parser.add_argument("--reuse", action="store_true", help="keep and reuse downloaded ZIPs")
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    for kind, metadata in run(args.kinds, args.reuse, args.output_dir).items():
        print(kind, json.dumps({key: value for key, value in metadata.items() if key != "source"}))


if __name__ == "__main__":
    main()
