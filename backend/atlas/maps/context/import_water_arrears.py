"""Manual import of one complete Rīgas ūdens building-arrears report as a dated historical map layer.

    python -m atlas.maps.context.import_water_arrears --pdf 06.05.2026.pdf \\
        --source-url https://www.rigasudens.lv/sites/default/files/06.05.2026.pdf [--dry-run]

Optional ``--repayment-pdf``/``--repayment-source-url`` add the repayment-agreement
balance report (``…_MP.pdf``) as a separate kind; it is never summed with debts.
``--fixture`` publishes clearly labelled synthetic test data to a separate folder
(source URL host must end in ``.invalid``); ``--remove`` unpublishes.

Not a scheduled refresh: the provider no longer publishes these reports, so an
owner supplies a complete official PDF. Validation fails loudly: every page must
yield text, every data-looking line must be parsed or explicitly accounted for,
and the in-report date must fit the file name. Rows are joined to active Rīga
building addresses of the VZD register snapshot only by exact standard address or
by a building key that exactly one address has; never by fuzzy matching.
"""

import argparse
import hashlib
import json
import sys
from collections import defaultdict, namedtuple
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from ...addresses.context import BUILDING_RESOURCE
from ...addresses.register import SnapshotUnavailable, open_snapshot
from ..cache import write_atomic
from . import water_arrears_report as report_rows
from .building_identity import building_key, normalise
from .utilities import parse_debts, pdf_pages, report_date
from .water_arrears import (
    ACTIVE,
    DEBT,
    PREVIOUS,
    PROVIDER,
    REPAYMENT,
    SCHEMA_VERSION,
    snapshot_dir,
)

MAX_PDF_BYTES = 32 * 1024 * 1024
OFFICIAL_HOSTS = {"www.rigasudens.lv", "rigasudens.lv"}
Report = namedtuple("Report", "kind source_url sha256 pages as_of rows problems date_check")
RigaIndex = namedtuple("RigaIndex", "by_std by_key")
_RIGA_BUILDINGS = """
    SELECT code, json_extract(data, '$.STD'), CAST(json_extract(data, '$.DD_E') AS REAL),
           CAST(json_extract(data, '$.DD_N') AS REAL)
    FROM addresses
    WHERE resource = ? AND json_extract(data, '$.TIPS_CD') = '108' AND json_extract(data, '$.STATUSS') = 'EKS'
      AND coalesce(json_extract(data, '$.DAT_BEIG'), '') = '' AND json_extract(data, '$.STD') LIKE '%Rīga%'
"""


def _source_problem(source_url, fixture):
    parts = urlsplit(source_url)
    host = parts.hostname or ""
    if parts.scheme != "https":
        return "Source URL must be https"
    if fixture and not host.endswith(".invalid"):
        return (
            "Fixture source URLs must use a .invalid host so they can never pass as a real report"
        )
    if not fixture and host not in OFFICIAL_HOSTS:
        return "Source URL must be the official rigasudens.lv address of the report"
    return None


def _read_pdf(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_PDF_BYTES:
        raise ValueError(f"{path} is larger than {MAX_PDF_BYTES} bytes")
    if not raw.startswith(b"%PDF-"):
        raise ValueError(f"{path} is not a PDF file")
    return raw


def read_report(path, source_url, kind, fixture=False, force_date=False):
    """Extract, parse and account one report; problems are collected, not raised."""
    raw = _read_pdf(path)
    pages = pdf_pages(raw)
    text = "\n".join(pages)
    as_of = report_date(text)
    rows = report_rows.account(text, kind)
    date_issue = report_rows.date_problem(as_of, source_url)
    problems = [
        _source_problem(source_url, fixture),
        report_rows.parser_disagreement(rows, parse_debts(text, source_url, "ru", kind)),
    ]
    problems += report_rows.page_problems(pages) + report_rows.unparsed_problems(rows)
    if date_issue and not force_date:
        problems.append(date_issue + " (use --force-date only after checking the PDF by eye)")
    date_check = "forced" if date_issue else "file-name"
    return Report(
        kind,
        source_url,
        hashlib.sha256(raw).hexdigest(),
        len(pages),
        as_of,
        rows,
        [p for p in problems if p],
        date_check,
    )


def load_riga_buildings(db):
    """Active Rīga building addresses by normalised standard address and by building key."""
    by_std, by_key = defaultdict(list), defaultdict(list)
    for code, std, lng, lat in db.execute(_RIGA_BUILDINGS, (BUILDING_RESOURCE,)):
        if not (20 <= lng <= 29 and 55 <= lat <= 59):
            continue
        key = building_key(std, require_riga=True)
        if key is None:
            continue
        place = {"code": code, "std": std, "lng": round(lng, 6), "lat": round(lat, 6)}
        by_std[normalise(std)].append(place)
        by_key[key].append(place)
    return RigaIndex(dict(by_std), dict(by_key))


def match(row, index):
    """('exact'|'key', place) for one attributable register address, else ('ambiguous'|'unmatched', None)."""
    exact = index.by_std.get(normalise(row.address), [])
    if len(exact) == 1:
        return "exact", exact[0]
    candidates = exact or index.by_key.get(row.key, [])
    if len(candidates) == 1:
        return "key", candidates[0]
    return ("ambiguous" if candidates else "unmatched"), None


def _feature(row, method, place, index, kind):
    feature = {
        **place,
        "key": row.key,
        "key_unique": len(index.by_key.get(row.key, [])) == 1,
        "address": row.address,
        "amount": float(row.amount),
        "currency": "EUR",
        "scope": "building-repayment-balance" if kind == REPAYMENT else "building-total",
        "match": method,
    }
    if kind == REPAYMENT:
        feature["repaymentDelayed"] = row.delayed
    return feature


def _cents(amounts):
    return float(sum(amounts, Decimal(0)).quantize(Decimal("0.01")))


def _statistics(report, outcomes):
    rows = report.rows
    count = defaultdict(int)
    for row in rows:
        count[row.category] += 1
    for method, _row, _feature_value in outcomes:
        count[method] += 1
    stats = {
        "total_rows": len(rows),
        "parsed_buildings": count["parsed"],
        "matched_exact": count["exact"],
        "matched_key": count["key"],
        "ambiguous": count["ambiguous"],
        "unmatched": count["unmatched"],
        "excluded_duplicate_rows": count["duplicate"],
        "excluded_duplicate_buildings": len(
            {row.key for row in rows if row.category == "duplicate"}
        ),
        "outside_riga_rows": count["outside_riga"],
        "non_positive_rows": count["non_positive"],
        "unparsed_rows": count["unparsed"],
        "sum_parsed_eur": _cents(row.amount for row in rows if row.category == "parsed"),
        "sum_matched_eur": _cents(
            row.amount for method, row, _ in outcomes if method in {"exact", "key"}
        ),
    }
    accounted = (
        stats["parsed_buildings"]
        + count["duplicate"]
        + count["outside_riga"]
        + count["non_positive"]
        + count["unparsed"]
    )
    joined = stats["matched_exact"] + stats["matched_key"] + stats["ambiguous"] + stats["unmatched"]
    if accounted != len(rows) or joined != stats["parsed_buildings"]:
        raise AssertionError("Row accounting does not add up")
    return stats


def report_entry(report, index):
    """One report's snapshot section: provenance, statistics, matched features and the rest by address."""
    outcomes = []
    for row in report_rows.buildings(report.rows).values():
        method, place = match(row, index)
        outcomes.append(
            (method, row, _feature(row, method, place, index, report.kind) if place else None)
        )

    def addresses(category):
        return sorted(
            row.address for row in report.rows if row.category == category and row.address
        )

    return {
        "kind": report.kind,
        "as_of": report.as_of.isoformat(),
        "source_url": report.source_url,
        "sha256": report.sha256,
        "pages": report.pages,
        "date_check": report.date_check,
        "statistics": _statistics(report, outcomes),
        "features": sorted(
            (feature for _, _, feature in outcomes if feature), key=lambda item: item["std"]
        ),
        "ambiguous": sorted(row.address for method, row, _ in outcomes if method == "ambiguous"),
        "unmatched": sorted(row.address for method, row, _ in outcomes if method == "unmatched"),
        "excluded_duplicates": addresses("duplicate"),
        "outside_riga": addresses("outside_riga"),
        "unparsed_lines": [
            {"line": row.number, "text": row.line}
            for row in report.rows
            if row.category == "unparsed"
        ],
    }


def build_snapshot(reports, index, register, fixture):
    sections = [report_entry(report, index) for report in reports]
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": PROVIDER,
        "fixture": fixture,
        "imported_at": datetime.now(UTC).isoformat(),
        "as_of": sections[0]["as_of"],
        "source_url": sections[0]["source_url"],
        "address_register": {
            "imported_at": register.get("imported_at"),
            "source_modified_at": [
                resource.get("source_modified_at") for resource in register.get("resources", [])
            ],
        },
        "reports": sections,
    }


def publish(snapshot, directory):
    """Atomically replace the active snapshot; the one it replaces stays as previous.json."""
    active = directory / ACTIVE
    if active.exists():
        write_atomic(directory / PREVIOUS, active.read_bytes(), durable=True)
    write_atomic(
        active, json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), durable=True
    )
    return active


def remove(fixture):
    """Unpublish: the layer and place panel then report that no data is loaded."""
    directory = snapshot_dir(fixture)
    names = (ACTIVE, PREVIOUS) if fixture else (ACTIVE,)
    removed = [str(directory / name) for name in names if (directory / name).exists()]
    for name in names:
        (directory / name).unlink(missing_ok=True)
    return removed


def _pair_problems(reports):
    if len(reports) == 2 and reports[0].as_of != reports[1].as_of:
        return [
            f"Debt report is as of {reports[0].as_of} but the repayment report as of {reports[1].as_of}"
        ]
    return []


def summary(snapshot, problems):
    sections = [
        {
            key: section[key]
            for key in (
                "kind",
                "as_of",
                "source_url",
                "sha256",
                "pages",
                "date_check",
                "statistics",
                "unparsed_lines",
            )
        }
        for section in snapshot["reports"]
    ]
    return {"fixture": snapshot["fixture"], "reports": sections, "problems": problems}


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--pdf", type=Path, help="complete official reported-debt PDF")
    parser.add_argument(
        "--source-url", help="official URL the PDF was published at (dated file name)"
    )
    parser.add_argument("--repayment-pdf", type=Path, help="optional repayment-agreement (_MP) PDF")
    parser.add_argument("--repayment-source-url")
    parser.add_argument(
        "--fixture",
        action="store_true",
        help="synthetic test data: separate folder, always labelled",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate, match and print statistics; publish nothing",
    )
    parser.add_argument(
        "--force-date",
        action="store_true",
        help="accept a report date that does not fit the file name",
    )
    parser.add_argument(
        "--remove", action="store_true", help="unpublish the active snapshot (or the fixture)"
    )
    args = parser.parse_args(argv)
    if not args.remove and not (args.pdf and args.source_url):
        parser.error("--pdf and --source-url are required")
    if bool(args.repayment_pdf) != bool(args.repayment_source_url):
        parser.error("--repayment-pdf and --repayment-source-url go together")
    return args


def _import(args):
    reports = [read_report(args.pdf, args.source_url, DEBT, args.fixture, args.force_date)]
    if args.repayment_pdf:
        reports.append(
            read_report(
                args.repayment_pdf,
                args.repayment_source_url,
                REPAYMENT,
                args.fixture,
                args.force_date,
            )
        )
    problems = [problem for report in reports for problem in report.problems]
    problems += [] if args.force_date else _pair_problems(reports)
    with open_snapshot() as (db, register):
        snapshot = build_snapshot(reports, load_riga_buildings(db), register, args.fixture)
    result = summary(snapshot, problems)
    if not problems and not args.dry_run:
        result["published"] = str(publish(snapshot, snapshot_dir(args.fixture)))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if problems else 0


def main(argv=None):
    args = _arguments(argv)
    if args.remove:
        print(json.dumps({"removed": remove(args.fixture)}, ensure_ascii=False))
        return 0
    try:
        return _import(args)
    except (OSError, ValueError, SnapshotUnavailable) as exc:
        print(f"Import refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
