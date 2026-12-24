"""Manual parcel-locker import from the carriers' own public location feeds.

python -m atlas.maps.mobility.import_parcel_lockers [--carriers omniva venipak ...] [--input-dir DIR]

Only keyless feeds that the carriers publish for their e-shop modules are used.
A failing or suspiciously shrunken feed keeps that carrier's last-good snapshot;
the other carriers are still refreshed. No scheduler of its own: the unified source
updater (atlas.refresh) runs it.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request

from ...core.crawler import USER_AGENT
from ..cache import no_redirect_opener
from .parcel_lockers import (
    CARRIERS,
    MANIFEST_FILE,
    MAX_BYTES,
    ROOT,
    carrier_snapshot,
    load_snapshot,
    publish,
)

_HTTP = no_redirect_opener("Unexpected parcel-locker feed redirect")


def validate_url(url):
    expected = {urlsplit(item["url"]).hostname: item["url"] for item in CARRIERS.values()}
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in expected or url != expected[parts.hostname]:
        raise ValueError("Unexpected parcel-locker source URL")
    return url


def fetch(url):
    validate_url(url)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with _HTTP.open(request, timeout=60) as response:
        if response.url != url:
            raise ValueError("Unexpected parcel-locker feed redirect")
        raw = response.read(MAX_BYTES + 1)
        headers = {key.lower(): value for key, value in response.headers.items()}
    if len(raw) > MAX_BYTES:
        raise ValueError("Parcel-locker feed too large")
    download = {"url": url, "fetchedAt": datetime.now(UTC).isoformat()}
    if headers.get("last-modified"):
        download["lastModified"] = parsedate_to_datetime(headers["last-modified"]).isoformat()
    if headers.get("etag"):
        download["etag"] = headers["etag"]
    return raw, download


def load_input(carrier, cache=None, fetcher=fetch):
    """Reuse a cached download (with its metadata) or fetch the official feed."""
    url = CARRIERS[carrier]["url"]
    path = cache / f"{carrier}.json" if cache else None
    meta_path = cache / f"{carrier}-download.json" if cache else None
    if path and path.exists():
        if not meta_path.exists():
            raise ValueError("Cached feed has no matching download metadata")
        download = json.loads(meta_path.read_text())
        if download.get("url") != url:
            raise ValueError("Cached feed does not match the official URL")
        return path.read_bytes(), download
    raw, download = fetcher(url)
    if path:
        path.write_bytes(raw)
        meta_path.write_text(json.dumps(download))
    return raw, download


def run(carriers=tuple(CARRIERS), cache=None, root=ROOT, fetcher=fetch, log=print):
    """Refresh the requested carriers; returns (layer, failures)."""
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    fresh, statuses, failures = {}, {}, {}
    attempted = datetime.now(UTC).isoformat()
    for carrier in carriers:
        try:
            previous = load_snapshot(root, carrier)
        except ValueError as error:
            log(f"{carrier}: ignoring unreadable last-good snapshot ({error})")
            previous = None
        try:
            raw, download = load_input(carrier, cache, fetcher)
            fresh[carrier] = carrier_snapshot(
                carrier, raw, download, previous["count"] if previous else None
            )
        except Exception as error:  # noqa: BLE001 - any feed failure keeps the last-good snapshot
            failures[carrier] = f"{type(error).__name__}: {error}"[:300]
            statuses[carrier] = {
                "status": "stale" if previous else "missing",
                "lastAttemptAt": attempted,
                "error": failures[carrier],
            }
            log(f"{carrier}: refresh failed, keeping last-good snapshot — {failures[carrier]}")
    # Carriers not requested this time keep their previously recorded state.
    try:
        previous_manifest = json.loads((Path(root) / MANIFEST_FILE).read_text())
    except (OSError, ValueError):
        previous_manifest = {}
    for carrier in CARRIERS:
        if carrier not in carriers:
            recorded = {
                **previous_manifest.get("carriers", {}),
                **previous_manifest.get("unavailable", {}),
            }
            state = recorded.get(carrier, {})
            statuses[carrier] = {
                key: state[key] for key in ("status", "lastAttemptAt", "error") if key in state
            } or {"status": "ok"}
    if not fresh and not any(load_snapshot(root, c) for c in CARRIERS):
        raise RuntimeError("No parcel-locker feed could be imported: " + json.dumps(failures))
    layer = publish(fresh, statuses, root)
    return layer, failures


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--carriers", nargs="+", choices=tuple(CARRIERS), default=list(CARRIERS))
    parser.add_argument("--input-dir", type=Path, help="Cache raw downloads here and reuse them")
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    layer, failures = run(tuple(args.carriers), args.input_dir, args.output_dir)
    for carrier, info in layer["metadata"]["carriers"].items():
        print(
            carrier,
            info["status"],
            json.dumps({"count": info["count"], "kinds": info["kinds"]}, ensure_ascii=False),
            info["source"]["sha256"][:12],
        )
    print("total", layer["metadata"]["count"], "→", args.output_dir)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
