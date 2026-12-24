"""Import official cycling, shelters, regional buses and trains manually.

python -m atlas.maps.mobility.import_civic_transport
Reuse downloaded inputs with --input-dir. Only imports run network requests.
An ATD archive may be selected explicitly with --regional-buses-archive URL
when its publisher is unavailable; the archive date stays in provenance.
"""

import argparse
import json
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from ...core.crawler import USER_AGENT
from ..cache import no_redirect_opener
from .civic_transport import (
    MAX_BYTES,
    ROOT,
    cycling_collection,
    gtfs_collection,
    publish,
    shelters_collection,
    source_metadata,
)

DATASETS = {
    "cycling": ("veloinfrastruktura", "CC-BY-4.0"),
    "shelters": (
        "rigas-valstspilsetas-pasvaldibas-teritorija-izvietotas-publiskas-patvertnes",
        "CC-BY-4.0",
    ),
    "regionalBuses": ("atd-gtfs", "CC0-1.0"),
    "trains": ("iekszemes-dzelzcela-vilcienu-kustibas-saraksts-gtfs-formata", "CC0-1.0"),
}
FILES = {
    "cycling": "veloinfrastruktura.gpkg",
    "shelter-entrances": "caoip_publiskas_patversmes.gpkg",
    "shelter-buildings": "caoip_ieejas_ekas.gpkg",
    "regionalBuses": "gtfs-latvia-lv.zip",
    "trains": "GTFS.zip",
}
ARCHIVE_PATH = re.compile(r"/mdb-992/(mdb-992-(\d{12}))/\1\.zip")
_HTTP = no_redirect_opener()


def validate_source_url(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.username
        or parts.password
        or parts.port not in {None, 443}
        or parts.fragment
    ):
        raise ValueError("Unexpected civic transport source URL")
    allowed = (
        (
            parts.hostname == "data.gov.lv"
            and (
                parts.path == "/dati/api/3/action/package_show"
                or parts.path.startswith("/dati/dataset/")
            )
        )
        or (
            parts.hostname in {"atd.lv", "www.atd.lv"}
            and parts.path == "/sites/default/files/GTFS/gtfs-latvia-lv.zip"
        )
        or (parts.hostname in {"vivi.lv", "www.vivi.lv"} and parts.path == "/uploads/GTFS.zip")
        or (parts.hostname == "files.mobilitydatabase.org" and ARCHIVE_PATH.fullmatch(parts.path))
    )
    if not allowed:
        raise ValueError("Unexpected civic transport source URL")
    return url


def fetch(url):
    validate_source_url(url)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with _HTTP.open(request, timeout=45) as response:
        raw = response.read(MAX_BYTES + 1)
        metadata = {
            "url": response.url,
            "headers": dict(response.headers),
            "fetchedAt": datetime.now(UTC).isoformat(),
        }
    if len(raw) > MAX_BYTES:
        raise ValueError("Civic transport publication too large")
    return raw, metadata


def catalog(kind, cache):
    slug, licence = DATASETS[kind]
    path = cache / (slug + ".json") if cache else None
    raw = (
        path.read_bytes()
        if path and path.exists()
        else fetch("https://data.gov.lv/dati/api/3/action/package_show?" + urlencode({"id": slug}))[
            0
        ]
    )
    payload = json.loads(raw)
    result = payload.get("result", {})
    if (
        payload.get("success") is not True
        or result.get("name") != slug
        or result.get("license_id") != licence
    ):
        raise ValueError("Official catalog or licence changed; review before import")
    if path and not path.exists():
        path.write_bytes(raw)
    return result


def load_input(key, result, cache=None, override_url=None):
    resource = next(
        (
            item
            for item in result["resources"]
            if urlsplit(item.get("url", "")).path.endswith("/" + FILES[key])
        ),
        None,
    )
    if not resource:
        raise ValueError("Official publication resource not found")
    validate_source_url(resource["url"])
    suffix = Path(FILES[key]).suffix
    path = cache / (key + suffix) if cache else None
    headers_path = cache / (key + "-headers.json") if cache else None
    if path and path.exists():
        if not headers_path.exists():
            raise ValueError("Cached input has no matching download metadata")
        raw, download = path.read_bytes(), json.loads(headers_path.read_text())
        download.setdefault(
            "fetchedAt", datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
        )
    else:
        if override_url and key != "regionalBuses":
            raise ValueError("Archive override only supports the official ATD archive")
        raw, download = fetch(override_url or resource["url"])
        if path:
            path.write_bytes(raw)
            headers_path.write_text(json.dumps(download))
    if len(raw) > MAX_BYTES:
        raise ValueError("Cached civic transport publication too large")
    actual_url = download.get("url", "")
    validate_source_url(actual_url)
    archive_match = ARCHIVE_PATH.fullmatch(urlsplit(actual_url).path)
    if actual_url != resource["url"] and not (key == "regionalBuses" and archive_match):
        raise ValueError("Cached bytes do not match the official publication URL")
    headers = {key.lower(): value for key, value in download.get("headers", {}).items()}
    modified = headers.get("last-modified")
    if modified:
        modified = parsedate_to_datetime(modified).isoformat()
    source = source_metadata(raw, result, resource, download.get("fetchedAt"), modified)
    if archive_match:
        source.update(
            {
                "downloadUrl": actual_url,
                "mirror": "MobilityDatabase",
                "mirrorUrl": "https://mobilitydatabase.org/feeds/gtfs/mdb-992",
                "archiveDownloadedAt": datetime.strptime(archive_match[2], "%Y%m%d%H%M")
                .replace(tzinfo=UTC)
                .isoformat(),
            }
        )
    return raw, source


def run(kinds, cache=None, output=ROOT, regional_buses_archive=None):
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    snapshots = {}
    for kind in kinds:
        result = catalog(kind, cache)
        if kind == "shelters":
            entrances, source = load_input("shelter-entrances", result, cache)
            buildings, building_source = load_input("shelter-buildings", result, cache)
            source["buildingResourceUrl"] = building_source["resourceUrl"]
            source["buildingSha256"] = building_source["sha256"]
            source["buildingPublishedAt"] = building_source.get("publishedAt")
            snapshots[kind] = shelters_collection(entrances, buildings, source)
        else:
            raw, source = load_input(
                kind, result, cache, regional_buses_archive if kind == "regionalBuses" else None
            )
            snapshots[kind] = (
                cycling_collection(raw, source)
                if kind == "cycling"
                else gtfs_collection(raw, kind, source)
            )
    publish(snapshots, output)
    return snapshots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kinds", nargs="+", choices=tuple(DATASETS), default=list(DATASETS))
    parser.add_argument("--input-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument("--regional-buses-archive", help="Explicit official ATD mirror ZIP URL")
    args = parser.parse_args()
    snapshots = run(args.kinds, args.input_dir, args.output_dir, args.regional_buses_archive)
    for kind, snapshot in snapshots.items():
        print(kind, json.dumps(snapshot["metadata"], ensure_ascii=False))


if __name__ == "__main__":
    main()
