"""Scheduled import of the monthly Rīgas Siltums list of building heating arrears.

    python -m atlas.maps.context.import_heating_arrears [--dry-run] [--accept-smaller]

Finds the current PDF on the provider's page, ties every row to one building of the VZD address
register (``listed_address``) and replaces the published list. A failed download or an implausible
list exits non-zero and changes nothing, so the last good list stays and the refresh reports it.
``--accept-smaller`` publishes a list that really did shrink, after the owner has checked it.
"""

import argparse
import json
import re
import sys
from collections import Counter, namedtuple
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from ...addresses.register import SnapshotUnavailable, open_snapshot
from ..cache import write_atomic
from .heating_arrears import ACTIVE, PROVIDER, SCHEMA_VERSION, SNAPSHOT_DIR
from .import_water_arrears import load_riga_buildings
from .listed_address import RegisterStreets
from .utilities import RS_PAGE, fetch, pdf_links, pdf_pages, read_debt_line, report_date

MIN_ROWS = 1000  # The list has had over 2,000 buildings in every edition seen.
MIN_SHARE = Decimal("0.8")  # of the previous list's rows, and of rows tied to a building
MAX_AGE = timedelta(days=75)  # A monthly list older than this means publication has stopped.
_ENDS_WITH_AMOUNT = re.compile(r".*[^\W\d_].*\d[.,]\d{2}\s*")
Row = namedtuple("Row", "address amount key")


def read_rows(text, streets):
    """Every data row with its register building key, or None as key when that is not certain."""
    rows = []
    for line in text.splitlines():
        parsed = read_debt_line(line, "rs")
        if parsed:
            rows.append(Row(parsed.address, parsed.amount, streets.find(parsed.address)))
        elif _ENDS_WITH_AMOUNT.fullmatch(line):
            raise ValueError(f"Unreadable row in the list: {line.strip()[:120]!r}")
    return rows


def build_snapshot(text, source_url, streets, now):
    rows = read_rows(text, streets)
    uses = Counter(row.key for row in rows)
    # Two rows for one building are neither added up nor chosen between.
    placed = [row for row in rows if row.key and uses[row.key] == 1 and row.amount > 0]
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": PROVIDER,
        "as_of": report_date(text).isoformat(),
        "source_url": source_url,
        "checked_at": now.isoformat(),
        "statistics": {
            "rows": len(rows),
            "placed_rows": len(placed),
            "unplaced_rows": len(rows) - len(placed),
            "sum_eur": float(sum(row.amount for row in rows)),
            "placed_sum_eur": float(sum(row.amount for row in placed)),
        },
        "buildings": {
            row.key: {"address": row.address, "amount": float(row.amount)} for row in placed
        },
    }


def problems(snapshot, previous, today, accept_smaller=False):
    """Why a freshly read list must not replace the published one; empty when it may."""
    counts, as_of = snapshot["statistics"], date.fromisoformat(snapshot["as_of"])
    found = []
    if today - as_of > MAX_AGE:
        found.append(f"the newest list is from {as_of}; the provider may have stopped publishing")
    if previous and snapshot["as_of"] < previous["as_of"]:
        found.append(f"the list is from {as_of}, older than the published {previous['as_of']}")
    if counts["placed_rows"] < counts["rows"] * MIN_SHARE:
        found.append(f"only {counts['placed_rows']} of {counts['rows']} rows match the register")
    if not accept_smaller:
        expected = previous["statistics"]["rows"] * MIN_SHARE if previous else MIN_ROWS
        if counts["rows"] < expected:
            found.append(f"only {counts['rows']} rows, expected at least {int(expected)}")
    return found


def download():
    """(text, URL) of the PDF the provider currently links."""
    url, _kind = pdf_links(fetch(RS_PAGE).decode("utf-8"), RS_PAGE, "rs")[0]
    return "\n".join(pdf_pages(fetch(url))), url


def register_streets():
    with open_snapshot() as (db, _register):
        by_key = load_riga_buildings(db).by_key
    return RegisterStreets(key for key, places in by_key.items() for _ in places)


def published():
    """The list being replaced; an unreadable one cannot be compared with and counts as none."""
    try:
        return json.loads((SNAPSHOT_DIR / ACTIVE).read_text())
    except (OSError, ValueError):
        return None


def run(dry_run=False, accept_smaller=False):
    text, url = download()
    now = datetime.now(UTC)
    snapshot = build_snapshot(text, url, register_streets(), now)
    if found := problems(snapshot, published(), now.date(), accept_smaller):
        raise ValueError("; ".join(found))
    if not dry_run:
        write_atomic(
            SNAPSHOT_DIR / ACTIVE, json.dumps(snapshot, ensure_ascii=False, indent=0), durable=True
        )
    return {key: snapshot[key] for key in ("as_of", "source_url", "statistics")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--dry-run", action="store_true", help="check and count, publish nothing")
    parser.add_argument("--accept-smaller", action="store_true", help="the list really did shrink")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(run(args.dry_run, args.accept_smaller), ensure_ascii=False, indent=2))
    except (OSError, ValueError, SnapshotUnavailable) as exc:
        print(f"Heating arrears not updated, the last good list stays: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
