"""Manual mobility import; no accounts, API keys or request-time fetches.

python -m atlas.maps.mobility.import_transit
Optional --gtfs-zip, --gtfs-metadata and --osm-json reuse downloaded inputs.
"""

import argparse
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from ...core.crawler import USER_AGENT
from ..cache import no_redirect_opener
from .transit import MAX_BYTES, gtfs_collection, osm_collections, publish

CATALOG = (
    "https://data.gov.lv/dati/api/3/action/package_show?"
    "id=marsrutu-saraksti-rigas-satiksme-sabiedriskajam-transportam"
)
OVERPASS = "https://overpass-api.de/api/interpreter"
QUERY = (
    '[out:json][timeout:60];area["ISO3166-1"="LV"]["admin_level"="2"]->.lv;'
    'nwr["amenity"~"^(fuel|charging_station)$"](area.lv);out center tags;'
)
_HTTP = no_redirect_opener()


def fetch(url, data=None):
    allowed = {"data.gov.lv", "overpass-api.de"}
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in allowed:
        raise ValueError("Unexpected mobility source")
    request = Request(url, data=data, headers={"User-Agent": USER_AGENT})
    with _HTTP.open(request, timeout=75) as response:
        if urlsplit(response.url).hostname not in allowed:
            raise ValueError("Unexpected source redirect")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Mobility source too large")
    return raw


def latest_resource(catalog):
    """The newest published GTFS ZIP of the Rīgas satiksme catalogue entry."""
    candidates = [
        r
        for r in catalog["result"]["resources"]
        if r.get("format", "").upper() == "ZIP" and r.get("url", "").endswith(".zip")
    ]
    if not candidates:
        raise ValueError("No GTFS publication")
    return max(candidates, key=lambda r: r.get("last_modified") or r.get("created") or "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gtfs-zip", type=Path)
    parser.add_argument("--gtfs-metadata", type=Path)
    parser.add_argument("--osm-json", type=Path)
    args = parser.parse_args()
    catalog = json.loads(args.gtfs_metadata.read_bytes() if args.gtfs_metadata else fetch(CATALOG))
    if catalog.get("success") is not True or catalog["result"].get("license_id") != "CC0-1.0":
        raise ValueError("GTFS catalog/licence changed; review before import")
    latest = latest_resource(catalog)
    if args.gtfs_zip and not args.gtfs_metadata:
        raise ValueError("A reused GTFS archive requires its matching catalog metadata")
    gtfs_raw = args.gtfs_zip.read_bytes() if args.gtfs_zip else fetch(latest["url"])
    osm_raw = (
        args.osm_json.read_bytes()
        if args.osm_json
        else fetch(OVERPASS, urlencode({"data": QUERY}).encode())
    )
    snapshots = {"publicTransport": gtfs_collection(gtfs_raw, latest), **osm_collections(osm_raw)}
    publish(snapshots)
    for kind, data in snapshots.items():
        print(kind, json.dumps(data["metadata"], ensure_ascii=False))


if __name__ == "__main__":
    main()
