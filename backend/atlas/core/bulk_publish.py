"""Plumbing shared by importers that replace their tables in one transaction.

Used by ``atlas.funding.import_deminimis`` and ``atlas.funding.import_lad_support``.
"""

import argparse
import json
from pathlib import Path


def ensure_tables(conn, tables, indexes):
    for table, definition in tables.items():
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({definition})")
    for name, table, expression in indexes:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {expression}")


def copy_rows(conn, table, columns, records):
    with conn.cursor().copy(f"COPY {table} ({','.join(columns)}) FROM STDIN") as copy:
        for record in records:
            copy.write_row(tuple(record.get(c) for c in columns))


def main(doc, root, collect, summary, publish, argv=None):
    """Collect, summarise and (unless ``--dry-run``) publish; print the JSON report."""
    parser = argparse.ArgumentParser(description=doc.split("\n", 1)[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="download, parse and link without publishing",
    )
    parser.add_argument("--allow-coverage-drop", action="store_true")
    parser.add_argument("--folder", type=Path, default=root)
    args = parser.parse_args(argv)
    snapshot = collect(args.folder)
    report = summary(snapshot)
    if not args.dry_run:
        report["published"] = publish(
            snapshot, allow_coverage_drop=args.allow_coverage_drop
        )
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
