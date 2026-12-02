"""One-shot VZD recorded-sale import for per-building and per-parcel deal timelines.

Run from backend: .venv/bin/python -m atlas.maps.realestate.import_deals
Existing CSVs may be supplied with --download-dir (apartment.csv, house.csv,
land.csv); sizes are still checked against the catalogue. The last good
snapshot is kept on any download, schema or coverage failure.

Only the publisher's deal attributes are stored: buyer and seller legal status
and kind (e.g. "LR pilsonis"), never names or codes, which VZD does not publish.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME

ROOT = RUNTIME / "property-deals"
SNAPSHOT = ROOT / "deals.sqlite"
SCHEMA_VERSION = 1
API_URL = "https://data.gov.lv/dati/api/3/action/"
MAX_DOWNLOAD = 512 * 1024 * 1024
DEAL_BATCH = 5000
# kind: (dataset slug, data resource id, minimum plausible row count)
DATASETS = {
    "apartment": (
        "darijumi-ar-telpu-grupam",
        "ee3a262f-dfc2-4e87-b74b-440629ee1e31",
        100_000,
    ),
    "house": (
        "darijumi-ar-zemes-vienibam-un-buvem",
        "1f84c7ed-be5f-4e53-a939-fcc9ea75f008",
        100_000,
    ),
    "land": (
        "darijumi-ar-zemes-vienibam",
        "a6ea0267-06b6-4f76-93dd-df54d13b5f95",
        100_000,
    ),
}
PARTIES = [
    "CuprPersCount",
    "CuprPersType",
    "CuprPersKind",
    "PrevPersCount",
    "PrevPersType",
    "PrevPersKind",
]
COMMON = [
    "DeaId",
    "ObjType",
    "Std",
    "DeaDate",
    "DeaAmount",
    "ParCadNrList",
    "ParShareParts",
    "ParNrOfShares",
    "ParTotalArea",
    "PurCode",
    *PARTIES,
]
REQUIRED = {
    "apartment": {
        *COMMON,
        "BuiCadNr",
        "BuiUtCode",
        "BuiUtKind",
        "PregCount",
        "PregCadNr",
        "PregShareParts",
        "PregNrOfShares",
        "PregUtCode",
        "PregFloorMin",
        "PregFloorMax",
        "PregTotalArea",
        "FlatCount",
        "FlatTotalArea",
        "PreCount",
    },
    "house": {
        *COMMON,
        "ParCount",
        "BuiCount",
        "BuiCadNr",
        "BuiShareParts",
        "BuiNrOfShares",
        "BuiUtCode",
        "BuiUtKind",
        "BuiGroundFloor",
        "BuiTotalArea",
    },
    "land": {*COMMON, "ParCount"},
}


def catalogue(slug):
    with urlopen(
        Request(
            API_URL + "package_show?id=" + slug,
            headers={"User-Agent": USER_AGENT},
        ),
        timeout=30,
    ) as response:
        payload = json.load(response)
    if payload.get("success") is not True:
        raise ValueError("VZD catalogue unavailable")
    return payload["result"]


def resource_from(kind, metadata):
    slug, rid, _ = DATASETS[kind]
    if metadata.get("name") != slug or metadata.get("license_id") != "CC-BY-4.0":
        raise ValueError(f"Unexpected {kind} deal dataset or licence")
    resource = next(
        (r for r in metadata.get("resources", []) if r.get("id") == rid), None
    )
    if resource is None:
        raise ValueError(f"Missing {kind} deal resource")
    url = urlparse(resource.get("url", ""))
    if (
        url.scheme != "https"
        or url.netloc != "data.gov.lv"
        or not url.path.endswith(".csv")
        or f"/resource/{rid}/download/" not in url.path
    ):
        raise ValueError("Unexpected deal resource URL")
    if (
        not resource.get("last_modified")
        or not 0 < int(resource.get("size") or 0) <= MAX_DOWNLOAD
    ):
        raise ValueError("Missing resource version or invalid size")
    return resource


def download(kind, resource, directory):
    target = directory / f"{kind}.csv"
    temporary = target.with_suffix(".part")
    try:
        with (
            urlopen(
                Request(
                    resource["url"],
                    headers={"User-Agent": USER_AGENT},
                ),
                timeout=120,
            ) as response,
            temporary.open("wb") as output,
        ):
            if urlparse(response.url).netloc != "data.gov.lv":
                raise ValueError("Unexpected download redirect")
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_DOWNLOAD:
                    raise ValueError("Deal file exceeds size budget")
                output.write(chunk)
        if size != int(resource["size"]):
            raise ValueError("Deal file size differs from catalogue")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _number(value):
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _count(value):
    number = _number(value)
    return (
        int(number)
        if number is not None and number >= 0 and number == int(number)
        else None
    )


def _area(value):
    number = _number(value)
    return number if number is not None and number > 0 else None


def _share(parts, shares):
    a, b = _count(parts), _count(shares)
    return [a, b] if a and b and a <= b else None


def _text(value, limit=120):
    value = " ".join(str(value or "").split())
    return value[:limit] or None


def _label(labels, value):
    """Repeated publisher wording is stored once; rows keep a small integer."""
    return labels.setdefault(value, len(labels) + 1) if value else None


def _kinds(value):
    """'LR pilsonis, LR pilsonis, ārvalstnieks' -> [('LR pilsonis', 2), ('ārvalstnieks', 1)]."""
    parts, merged = (
        [part.strip() for part in str(value or "").split(",") if part.strip()],
        [],
    )
    for part in parts:
        # One publisher category itself contains commas.
        if (
            merged
            and part in ("biedrība", "nodibinājums")
            and merged[-1].startswith("sabiedriska organizācija")
        ):
            merged[-1] += ", " + part
        else:
            merged.append(part)
    counts = {}
    for part in merged:
        counts[part[:80]] = counts.get(part[:80], 0) + 1
    return list(counts.items())


def _party(row, prefix, labels):
    kind, kinds = _text(row[prefix + "PersType"]), _kinds(row[prefix + "PersKind"])
    if not kind and not kinds:
        return None
    return [
        _count(row[prefix + "PersCount"]),
        _label(labels, kind),
        [[_label(labels, name), n] for name, n in kinds],
    ]


def _parcels(value):
    return [
        ref for ref in re.split(r"[\s,;]+", value or "") if re.fullmatch(r"\d{11}", ref)
    ]


def building_code(value):
    """14-digit building code; a numeric export may drop one leading zero, never more.

    A blank or short value is not a building: zero-filling it would invent
    "00000000000000" and link every such deal to one phantom building.
    """
    raw = str(value or "").strip()
    return raw.zfill(14) if raw.isdigit() and len(raw) in (13, 14) else None


def _floor(row):
    low, high = _count(row["PregFloorMin"]), _count(row["PregFloorMax"])
    return [low, high] if low is not None and high is not None else None


def parse(kind, row, uses, labels):
    """One source row -> (deal row, link references); None for unusable rows."""
    ident, amount = str(row["DeaId"]).strip(), _area(row["DeaAmount"])
    try:
        sold = date.fromisoformat(str(row["DeaDate"]).strip()[:10]).isoformat()
    except ValueError:
        return None
    if not ident.isdigit():
        return None
    parcels = _parcels(row["ParCadNrList"])
    data = {
        "landShare": _share(row["ParShareParts"], row["ParNrOfShares"]),
        "landArea": _area(row["ParTotalArea"]),
        "purpose": _text(row["PurCode"], 8),
        "seller": _party(row, "Cupr", labels),
        "buyer": _party(row, "Prev", labels),
    }
    building = unit = None
    links = [] if kind == "apartment" else ["p:" + ref for ref in parcels]
    if kind == "apartment":
        unit = str(row["PregCadNr"]).strip()
        building = building_code(row["BuiCadNr"])
        if not re.fullmatch(r"\d{17}", unit) or building != unit[:14]:
            return None
        data.update(
            flats=_count(row["FlatCount"]),
            groups=_count(row["PregCount"]),
            floor=_floor(row),
            area=_area(row["FlatTotalArea"]) or _area(row["PregTotalArea"]),
            rooms=_count(row["PreCount"]),
            unitShare=_share(row["PregShareParts"], row["PregNrOfShares"]),
            use=_label(labels, uses.get(str(row["PregUtCode"]).strip())),
        )
    elif kind == "house":
        building = building_code(row["BuiCadNr"])
        if building is None:
            return None
        data.update(
            parcelCount=_count(row["ParCount"]),
            buildings=_count(row["BuiCount"]),
            area=_area(row["BuiTotalArea"]),
            floors=_count(row["BuiGroundFloor"]),
            buildingShare=_share(row["BuiShareParts"], row["BuiNrOfShares"]),
            use=_label(labels, _text(row["BuiUtKind"])),
        )
    else:
        data.update(parcelCount=_count(row["ParCount"]))
    if building:
        links.append("b:" + building)
    if not links:
        return None
    data = {key: value for key, value in data.items() if value not in (None, [])}
    return (
        kind,
        int(ident),
        sold,
        amount,
        _text(row["ObjType"], 8),
        _text(row["Std"], 300),
        building,
        unit,
        json.dumps(data, ensure_ascii=False, separators=(",", ":")),
    ), links


def _rows(path, kind):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if not REQUIRED[kind] <= set(rows.fieldnames or []):
            raise ValueError(f"{kind} deal CSV schema changed")
        for row in rows:
            if None in row or any(row.get(key) is None for key in REQUIRED[kind]):
                raise ValueError(f"Incomplete {kind} deal CSV row")
            yield row


def use_names(files):
    """Building-use code names as published in the same deal files."""
    names = {}
    for kind in ("house", "apartment"):
        for row in _rows(Path(files[kind]), kind):
            code, name = str(row["BuiUtCode"]).strip(), _text(row["BuiUtKind"])
            if code.isdigit() and name:
                names.setdefault(code, name)
    return names


def publish_snapshot(files, catalogues, destination=SNAPSHOT, *, minimum=None):
    resources = {kind: resource_from(kind, catalogues[kind]) for kind in DATASETS}
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix="deals-", suffix=".sqlite.tmp", dir=destination.parent
    )
    os.close(fd)
    staging = Path(name)
    db = None
    try:
        db = sqlite3.connect(staging)
        db.executescript("""
            CREATE TABLE deals(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, deal INTEGER NOT NULL, date TEXT NOT NULL,
                               amount REAL, object TEXT, address TEXT, building TEXT, unit TEXT, data TEXT NOT NULL);
            CREATE TABLE links(ref TEXT NOT NULL, row INTEGER NOT NULL, PRIMARY KEY(ref,row)) WITHOUT ROWID;
            CREATE TABLE labels(id INTEGER PRIMARY KEY, text TEXT NOT NULL UNIQUE);
            CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        uses, labels = use_names(files), {}
        evidence, next_id = [], 1
        for kind, resource in resources.items():
            entry, next_id = _import_resource(
                db, kind, resource, Path(files[kind]), uses, labels, next_id, minimum
            )
            evidence.append(entry)
        snapshot = _finish_snapshot(db, labels, evidence)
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


def _import_resource(db, kind, resource, path, uses, labels, next_id, minimum):
    """Load one deal resource into staging; return (evidence entry, next row id)."""
    if path.stat().st_size != int(resource["size"]):
        raise ValueError("Downloaded file is truncated or does not match metadata")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    loaded = _load_deals(db, kind, path, uses, labels, next_id)
    floor = DATASETS[kind][2] if minimum is None else minimum
    if loaded["kept"] < floor or loaded["kept"] < loaded["count"] * 0.95:
        raise ValueError(f"{kind} deal resource is empty or unexpectedly incomplete")
    entry = {
        "kind": kind,
        "id": resource["id"],
        "url": resource["url"],
        "dataset": "https://data.gov.lv/dati/dataset/" + DATASETS[kind][0],
        "source_modified_at": resource["last_modified"],
        "bytes": path.stat().st_size,
        "sha256": digest,
        "rows": loaded["count"],
        "kept_rows": loaded["kept"],
        "from": loaded["first"],
        "to": loaded["last"],
    }
    return entry, loaded["next_id"]


def _load_deals(db, kind, path, uses, labels, next_id):
    """Parse and insert one CSV's deals in batches; return row counts and the date span."""
    count = kept = 0
    first = last = None
    deals, links = [], []
    for row in _rows(path, kind):
        count += 1
        parsed = parse(kind, row, uses, labels)
        if parsed is None:
            continue
        record, refs = parsed
        deals.append((next_id, *record))
        links.extend((ref, next_id) for ref in refs)
        first = min(first or record[2], record[2])
        last = max(last or record[2], record[2])
        next_id += 1
        kept += 1
        if len(deals) >= DEAL_BATCH:
            _insert_deals(db, deals, links)
            deals.clear()
            links.clear()
    _insert_deals(db, deals, links)
    return {"count": count, "kept": kept, "first": first, "last": last, "next_id": next_id}


def _insert_deals(db, deals, links):
    db.executemany("INSERT INTO deals VALUES (?,?,?,?,?,?,?,?,?,?)", deals)
    db.executemany("INSERT OR IGNORE INTO links VALUES (?,?)", links)


def _finish_snapshot(db, labels, evidence):
    """Write labels, index and snapshot metadata, commit and verify the staged DB."""
    db.executemany(
        "INSERT INTO labels VALUES (?,?)",
        [(ident, label) for label, ident in labels.items()],
    )
    db.execute("CREATE INDEX deal_identity ON deals(deal)")
    snapshot = {
        "schema_version": SCHEMA_VERSION,
        "imported_at": datetime.now(UTC).isoformat(),
        "licence": "CC-BY-4.0",
        "publisher": "Valsts zemes dienests",
        "resources": evidence,
    }
    db.execute(
        "INSERT INTO metadata VALUES (?,?)",
        ("snapshot", json.dumps(snapshot, ensure_ascii=False)),
    )
    db.commit()
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("Deal snapshot integrity check failed")
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download-dir",
        type=Path,
        help="Use already downloaded apartment/house/land CSVs",
    )
    parser.add_argument("--output", type=Path, default=SNAPSHOT)
    args = parser.parse_args()
    catalogues = {kind: catalogue(slug) for kind, (slug, _, _) in DATASETS.items()}
    directory = args.download_dir or args.output.parent / "downloads"
    directory.mkdir(parents=True, exist_ok=True)
    files = {
        kind: directory / f"{kind}.csv"
        if args.download_dir
        else download(kind, resource_from(kind, catalogues[kind]), directory)
        for kind in DATASETS
    }
    print(
        json.dumps(
            publish_snapshot(files, catalogues, args.output),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
