"""One-shot VZD bulk address import; no scheduler or request-time downloads.

Run from backend: .venv/bin/python -m atlas.addresses.import_register
Existing CSVs may be supplied with --download-dir; metadata size is verified.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from ..core.crawler import USER_AGENT
from .context import (
    API_URL,
    BUILDING_RESOURCE,
    DATASET_ID,
    DATASET_URL,
    PREMISES_RESOURCE,
)
from .register import SCHEMA_VERSION, build_spatial_index, snapshot_path

RESOURCES = {BUILDING_RESOURCE: ("aw_eka.csv", "108"), PREMISES_RESOURCE: ("aw_dziv.csv", "109")}
FIELDS = (
    "KODS",
    "TIPS_CD",
    "STATUSS",
    "STD",
    "DAT_MOD",
    "DAT_BEIG",
    "VKUR_CD",
    "VKUR_TIPS",
    "DD_N",
    "DD_E",
)
MAX_DOWNLOAD = 512 * 1024 * 1024
REQUIRED_FIELDS = frozenset(
    {"KODS", "TIPS_CD", "STATUSS", "STD", "DAT_MOD", "DAT_BEIG", "VKUR_CD", "VKUR_TIPS"}
)
INSERT_BATCH = 5000


def catalogue():
    with urlopen(
        Request(API_URL + "package_show?id=" + DATASET_ID, headers={"User-Agent": USER_AGENT}),
        timeout=30,
    ) as response:
        payload = json.load(response)
    if payload.get("success") is not True:
        raise ValueError("VZD catalogue unavailable")
    return payload["result"]


def resources_from(metadata):
    if metadata.get("license_id") != "CC-BY-4.0":
        raise ValueError("Unexpected address dataset licence")
    resources = {r["id"]: r for r in metadata.get("resources", []) if r.get("id") in RESOURCES}
    if set(resources) != set(RESOURCES):
        raise ValueError("Missing address dataset resource")
    for rid, resource in resources.items():
        url = urlparse(resource["url"])
        expected_path = f"/dati/dataset/{DATASET_ID}/resource/{rid}/download/{RESOURCES[rid][0]}"
        if url.scheme != "https" or url.netloc != "data.gov.lv" or url.path != expected_path:
            raise ValueError("Unexpected address resource URL")
        if (
            not resource.get("last_modified")
            or not 0 < int(resource.get("size", 0)) <= MAX_DOWNLOAD
        ):
            raise ValueError("Missing resource version or invalid size")
    return resources


def download(resource, directory):
    target = directory / RESOURCES[resource["id"]][0]
    # Always fetch on an explicit refresh; same-sized files can contain changes.
    temporary = target.with_suffix(".part")
    try:
        with (
            urlopen(
                Request(resource["url"], headers={"User-Agent": USER_AGENT}), timeout=90
            ) as response,
            temporary.open("wb") as output,
        ):
            if urlparse(response.url).netloc != "data.gov.lv":
                raise ValueError("Unexpected download redirect")
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_DOWNLOAD:
                    raise ValueError("Address file exceeds size budget")
                output.write(chunk)
        if size != int(resource["size"]):
            raise ValueError("Address file size differs from catalogue")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def publish_snapshot(files, metadata, destination, *, min_rows=100_000):
    """Validate both resources in staging; any failure preserves the last-good DB."""
    resources = resources_from(metadata)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="addresses-", suffix=".sqlite.tmp", dir=destination.parent)
    os.close(fd)
    staging = Path(name)
    db = None
    try:
        db = sqlite3.connect(staging)
        db.executescript("""
            CREATE TABLE addresses(resource TEXT NOT NULL, code TEXT NOT NULL, data TEXT NOT NULL,
                                   PRIMARY KEY(resource,code)) WITHOUT ROWID;
            CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        evidence = [
            _import_resource(db, rid, resource, Path(files[rid]), min_rows)
            for rid, resource in resources.items()
        ]
        build_spatial_index(db)
        snapshot = _write_snapshot_metadata(db, evidence)
        db.close()
        db = None
        with staging.open("rb") as stream:
            os.fsync(stream.fileno())
        staging.replace(destination)
        return snapshot
    finally:
        if db is not None:
            db.close()
        staging.unlink(missing_ok=True)


def _required_fields(rid):
    return REQUIRED_FIELDS | {"DD_N", "DD_E"} if rid == BUILDING_RESOURCE else set(REQUIRED_FIELDS)


def _file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _import_resource(db, rid, resource, path, min_rows):
    """Load one catalogue resource into staging and return its evidence entry."""
    if path.stat().st_size != int(resource["size"]):
        raise ValueError("Downloaded file is truncated or does not match metadata")
    digest = _file_sha256(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        count, active = _insert_rows(db, rid, csv.DictReader(stream, strict=True))
    if count < min_rows or active < min_rows:
        raise ValueError("Address resource is empty or unexpectedly small")
    return {
        "id": rid,
        "url": resource["url"],
        "source_modified_at": resource["last_modified"],
        "bytes": path.stat().st_size,
        "sha256": digest,
        "rows": count,
        "active_rows": active,
    }


def _insert_rows(db, rid, rows):
    """Insert validated CSV rows in batches; return (rows, active rows)."""
    required = _required_fields(rid)
    if not required <= set(rows.fieldnames or []):
        raise ValueError("Address CSV schema changed")
    count = active = 0
    batch = []
    for row in rows:
        _check_address_row(rid, row, required)
        data = {key: row[key] for key in FIELDS if key in row}
        batch.append((rid, row["KODS"], json.dumps(data, ensure_ascii=False)))
        count += 1
        active += row["STATUSS"] == "EKS" and not row["DAT_BEIG"]
        if len(batch) == INSERT_BATCH:
            db.executemany("INSERT INTO addresses VALUES (?,?,?)", batch)
            batch.clear()
    db.executemany("INSERT INTO addresses VALUES (?,?,?)", batch)
    return count, active


def _check_address_row(rid, row, required):
    if None in row or any(row.get(key) is None for key in required):
        raise ValueError("Incomplete address CSV row")
    if not re.fullmatch(r"[0-9]{9}", row["KODS"]) or row["TIPS_CD"] != RESOURCES[rid][1]:
        raise ValueError("Invalid address identity or type")
    if not row["STATUSS"] or not row["STD"].strip():
        raise ValueError("Missing address status or label")


def _write_snapshot_metadata(db, evidence):
    """Record the snapshot description, commit and verify the staged DB."""
    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "imported_at": datetime.now(UTC).isoformat(),
        "source_url": DATASET_URL,
        "licence": "CC-BY-4.0",
        "resources": evidence,
    }
    db.execute("INSERT INTO metadata VALUES (?,?)", ("snapshot", json.dumps(snapshot)))
    db.commit()
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("Address snapshot integrity check failed")
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download-dir", type=Path, help="Use already downloaded CSVs after size/schema validation"
    )
    parser.add_argument(
        "--catalogue", type=Path, help="Saved catalogue JSON matching the supplied CSVs"
    )
    parser.add_argument("--output", type=Path, default=snapshot_path())
    args = parser.parse_args()
    metadata = json.loads(args.catalogue.read_text())["result"] if args.catalogue else catalogue()
    resources = resources_from(metadata)
    directory = args.download_dir or args.output.parent / "downloads"
    directory.mkdir(parents=True, exist_ok=True)
    files = {
        rid: directory / RESOURCES[rid][0] if args.download_dir else download(resource, directory)
        for rid, resource in resources.items()
    }
    print(json.dumps(publish_snapshot(files, metadata, args.output), indent=2))
    if args.output == snapshot_path():
        from .search_index import build as build_search_index

        print(json.dumps({"search_index": build_search_index()}, indent=2))


if __name__ == "__main__":
    main()
