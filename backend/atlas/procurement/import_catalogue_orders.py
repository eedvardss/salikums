"""Import EIS e-catalogue order and delivery totals (VDAA open data, CC0-1.0).

    python -m atlas.procurement.import_catalogue_orders [--from-year 2022]

Resolves ``pirkuma-pasutijumu-datu-grupa`` (orders) and ``piegazu-datu-grupa``
(deliveries) through the data.gov.lv catalogue, streams each yearly line-item CSV
(100+ MB) and keeps only per-year totals by buyer, supplier and catalogue under
``.runtime/procurement-notices/catalogue-orders/`` (the download is not kept).
Unchanged years are reused. Orders and deliveries stay in separate columns and are
never added to each other or to procurement contracts. Tables are swapped in one
transaction, so a failed import leaves the previous publication in place.
"""

import argparse
import gzip
import hashlib
import json
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

from ..core.db import psycopg_url
from . import catalogue_orders as co
from . import import_notices as base

FOLDER = "catalogue-orders"
LOCK = 621944
DATASETS = {
    # key: (package, file name pattern, columns, title)
    "orders": ("pirkuma-pasutijumu-datu-grupa", r"EIS_E_PASUT_APST_([0-9]{4})\.csv", co.ORDER_COLUMNS,
              "EIS e-kataloga pirkuma pasūtījumi"),
    "deliveries": ("piegazu-datu-grupa", r"EIS_E_PASUT_([0-9]{4})\.csv", co.DELIVERY_COLUMNS,
                   "EIS e-kataloga piegādes"),
}  # fmt: skip
TABLES = {
    "catalogue_order_totals": """year integer NOT NULL, buyer_number text NOT NULL, supplier_number text NOT NULL,
        catalogue text NOT NULL, order_lines integer NOT NULL, orders integer NOT NULL, order_sum numeric,
        delivery_lines integer NOT NULL, delivery_sum numeric""",
    "catalogue_parties": "number text PRIMARY KEY, name text NOT NULL",
    "catalogue_labels": "code text PRIMARY KEY, label text NOT NULL",
}
INDEXES = {
    "catalogue_order_totals": ["(supplier_number, year)", "(buyer_number, year)"],
    "catalogue_parties": [],
    "catalogue_labels": [],
}


def _fetch(task):
    """Download one year (or reuse the cached totals) and return its aggregate."""
    key, resource, root = task
    _, pattern, columns, _ = DATASETS[key]
    year = int(re.fullmatch(pattern, resource["name"], re.IGNORECASE)[1])
    folder = root / FOLDER / key
    folder.mkdir(parents=True, exist_ok=True)
    path, modified = (
        folder / f"{year}.json.gz",
        resource.get("last_modified") or resource.get("metadata_modified"),
    )
    if path.exists():
        known = json.loads(gzip.decompress(path.read_bytes()))
        if known["id"] == resource["id"] and known["last_modified"] == modified:
            return known
    digest, size = hashlib.sha256(), 0
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".part") as temp:
        with base.open_source(resource["url"], "data.gov.lv") as response:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > base.MAX_CSV:
                    raise ValueError(
                        f"Resource exceeds import bound: {resource['name']}"
                    )
                digest.update(chunk)
                temp.write(chunk)
        temp.flush()
        with open(temp.name, encoding="utf-8-sig", newline="") as handle:
            reader = base.csv_reader(handle)
            base.notices.require_columns(reader.fieldnames, columns, resource["name"])
            groups, parties, labels, discarded = co.aggregate(reader, key)
    known = {"id": resource["id"], "name": resource["name"], "url": resource["url"], "year": year,
             "last_modified": modified, "sha256": digest.hexdigest(), "bytes": size, "groups": groups,
             "parties": parties, "labels": labels, "discarded": discarded}  # fmt: skip
    path.write_bytes(gzip.compress(json.dumps(known, ensure_ascii=False).encode()))
    return known


def collect(from_year, root=base.ROOT, workers=3):
    tasks, packages = [], {}
    for key, (name, pattern, _, _) in DATASETS.items():
        packages[key] = base.catalogue_package(name, base.EIS_PUBLISHER)
        for resource in packages[key]["resources"]:
            match = re.fullmatch(pattern, resource.get("name") or "", re.IGNORECASE)
            if (
                match
                and int(match[1]) >= from_year
                and (resource.get("format") or "").upper() == "CSV"
            ):
                tasks.append((key, resource, root))
    with ThreadPoolExecutor(workers) as pool:
        fetched = list(pool.map(_fetch, tasks))
    by_kind = {
        key: [f for (k, _, _), f in zip(tasks, fetched, strict=True) if k == key]
        for key in DATASETS
    }
    current = datetime.now(UTC).year
    for key, files in by_kind.items():
        if not files or max(f["year"] for f in files) < current - 1:
            raise ValueError(f"EIS {key} resources for {from_year}+ not found")
    groups = {
        key: [g for f in sorted(files, key=lambda f: f["year"]) for g in f["groups"]]
        for key, files in by_kind.items()
    }
    parties = {
        n: name
        for files in by_kind.values()
        for f in files
        for n, name in f["parties"].items()
    }
    labels = {
        c: label
        for files in by_kind.values()
        for f in files
        for c, label in f["labels"].items()
    }
    acquired = datetime.now(UTC)
    sources = []
    for key, files in by_kind.items():
        modified = max(
            (f["last_modified"] for f in files if f["last_modified"]), default=None
        )
        sources.append({
            "key": f"eis_catalogue_{key}", "title": DATASETS[key][3], "publisher": "VDAA (EIS)",
            "dataset_url": f"https://data.gov.lv/dati/dataset/{packages[key]['name']}", "licence": packages[key]["license_id"],
            "files": [{k: f[k] for k in ("name", "url", "last_modified", "sha256")} for f in files],
            # CKAN resource timestamps are naive UTC.
            "source_modified_at": datetime.fromisoformat(modified).replace(tzinfo=UTC) if modified else None,
            "acquired_at": acquired, "rows": sum(len(f["groups"]) for f in files),
        })  # fmt: skip
    totals = co.merge(groups["orders"], groups["deliveries"])
    return {"totals": totals, "parties": parties, "labels": labels, "sources": sources,
            "discarded": {k: {kind: sum(f["discarded"].get(kind, 0) for f in files)
                              for kind in {x for f in files for x in f["discarded"]}} for k, files in by_kind.items()}}  # fmt: skip


TOTAL_KEYS = ("year", "buyer_number", "supplier_number", "catalogue", "order_lines", "orders", "order_sum",
              "delivery_lines", "delivery_sum")  # fmt: skip


def publish(result, *, allow_coverage_drop=False):
    data = {
        "catalogue_order_totals": [
            tuple(r[k] for k in TOTAL_KEYS) for r in result["totals"]
        ],
        "catalogue_parties": sorted(result["parties"].items()),
        "catalogue_labels": sorted(result["labels"].items()),
    }
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        base.check_drop(
            conn,
            "catalogue_order_totals",
            len(data["catalogue_order_totals"]),
            allow_coverage_drop,
        )
        for table, rows in data.items():
            base.swap_table(conn, table, TABLES[table], INDEXES[table], rows)
        for item in result["sources"]:
            base.save_source(conn, item)
        for table in data:
            conn.execute(f"ANALYZE {table}")
    return {table: len(rows) for table, rows in data.items()}


def summary(result):
    years = {}
    for row in result["totals"]:
        entry = years.setdefault(
            row["year"],
            {"order_sum": Decimal(0), "delivery_sum": Decimal(0), "groups": 0},
        )
        entry["order_sum"] += row["order_sum"] or 0
        entry["delivery_sum"] += row["delivery_sum"] or 0
        entry["groups"] += 1
    return {"years": {y: {k: float(v) for k, v in e.items()} for y, e in sorted(years.items())},
            "parties": len(result["parties"]), "catalogues": len(result["labels"]),
            "discarded": result["discarded"]}  # fmt: skip


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--from-year",
        type=int,
        default=datetime.now(UTC).year - 4,
        help="first year (default: five years)",
    )
    parser.add_argument("--folder", type=Path, default=base.ROOT)
    parser.add_argument(
        "--dry-run", action="store_true", help="download and parse without publishing"
    )
    parser.add_argument("--allow-coverage-drop", action="store_true")
    parser.add_argument("--clear-cache", action="store_true")
    args = parser.parse_args(argv)
    if args.clear_cache:
        shutil.rmtree(args.folder / FOLDER, ignore_errors=True)
    result = collect(args.from_year, args.folder)
    report = summary(result)
    if not args.dry_run:
        report["published"] = publish(
            result, allow_coverage_drop=args.allow_coverage_drop
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
