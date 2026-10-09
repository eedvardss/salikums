"""Import contract awards from IUB eForms result notices (open.iub.gov.lv, CC0-1.0).

    python -m atlas.import_procurement_awards [--iub-days N]

Reads the same daily IUB notice files as ``atlas.import_procurement_notices``
(after the same catalogue licence check) but caches only the allowlisted result
fields under ``.runtime/procurement-notices/iub-awards/``: no winner names,
addresses or contact points. Publishes ``procurement_awards`` in one
transaction; awards that EIS also publishes are removed at query time, so the
table does not depend on the EIS import order.
"""

import argparse
import gzip
import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

from . import import_procurement_notices as base
from . import procurement_awards as awards
from .db import psycopg_url

FOLDER = "iub-awards"
LOCK = 621943
TABLE = "procurement_awards"
DDL = """id text PRIMARY KEY, procedure_id text NOT NULL, notice_id text NOT NULL, notice_ids text[] NOT NULL,
    eis_procurement_id text, notice_type text, title text NOT NULL, reference text, buyer_number text NOT NULL,
    buyer_name text, supplier_number text NOT NULL, lot text NOT NULL, contract_reference text, amount numeric,
    amount_kind text, currency text, framework boolean NOT NULL, decided_on date, concluded_on date,
    published_on date, ends_on date, year integer, cpv_code text, legal_framework text, subject_type text,
    iub_url text, eis_url text"""
INDEXES = [
    "(supplier_number, year)",
    "(buyer_number, year)",
    "(eis_procurement_id) WHERE eis_procurement_id IS NOT NULL",
]
COLUMNS = [c.split()[0] for c in DDL.replace("\n", " ").split(",")]
SOURCE_KEY = "iub_awards"


def collect(now, first, refresh_days, root=base.ROOT):
    files = base.iub_days(
        first,
        now.astimezone(base.notices.RIGA).date(),
        refresh_days,
        root,
        FOLDER,
        awards.award_projection,
    )
    raw = []
    for item in files:
        for notice in json.loads(gzip.decompress(item["path"].read_bytes())):
            notice["_day"] = item["day"]
            raw.append(notice)
    rows, discarded = awards.awards(raw)
    modified = max((f["day"] for f in files), default=None)
    source = {
        "key": SOURCE_KEY, "title": "IUB rezultātu paziņojumi (līgumu piešķīrumi)",
        "publisher": "Iepirkumu uzraudzības birojs", "dataset_url": f"https://data.gov.lv/dati/dataset/{base.IUB_PACKAGE}",
        "licence": base.LICENCE, "files": [{"from": first.isoformat(), "days": len(files), "url": base.IUB_BASE}],
        "source_modified_at": datetime.combine(modified, datetime.min.time(), UTC) if modified else None,
        "acquired_at": datetime.now(UTC), "rows": len(rows),
    }  # fmt: skip
    return {"awards": rows, "discarded": discarded, "source": source}


def publish(result, *, allow_coverage_drop=False):
    rows = [tuple(r.get(c) for c in COLUMNS) for r in result["awards"]]
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        base.check_drop(conn, TABLE, len(rows), allow_coverage_drop)
        base.swap_table(conn, TABLE, DDL, INDEXES, rows)
        base.save_source(conn, result["source"])
        conn.execute(f"ANALYZE {TABLE}")
    return len(rows)


def summary(result):
    rows = result["awards"]
    years = {}
    for row in rows:
        years[row["year"]] = years.get(row["year"], 0) + 1
    return {
        "awards": len(rows),
        "with_amount": sum(1 for r in rows if r["amount"] is not None),
        "without_eis_link": sum(1 for r in rows if not r["eis_procurement_id"]),
        "by_year": dict(sorted(years.items(), key=lambda kv: kv[0] or 0)),
        "discarded": result["discarded"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--iub-days",
        type=int,
        default=None,
        help="days of IUB notices (default: since eForms started)",
    )
    parser.add_argument(
        "--iub-refresh-days",
        type=int,
        default=7,
        help="recent IUB days to download again",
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
    now = datetime.now(UTC)
    first = (
        base.IUB_FIRST_DAY
        if args.iub_days is None
        else max(base.IUB_FIRST_DAY, now.date() - timedelta(days=args.iub_days))
    )
    result = collect(now, first, args.iub_refresh_days, args.folder)
    report = summary(result)
    if not args.dry_run:
        report["published"] = publish(
            result, allow_coverage_drop=args.allow_coverage_drop
        )
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
