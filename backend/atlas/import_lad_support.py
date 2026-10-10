"""Import LAD rural and fisheries support per legal-person beneficiary (CC0-1.0).

    python -m atlas.import_lad_support [--dry-run] [--allow-coverage-drop]

Resolves the current export links from the two official LAD pages, checks the licence of the
data.gov.lv dataset they belong to (anything but CC0-1.0 stops the run), downloads the files,
archives the raw copies under ``.runtime/lad-support/`` and publishes everything in one
transaction: a failed run leaves the previous publication in place. Every run appends a row per
source to ``lad_support_snapshots`` (hash, size, row count), so later runs can be diffed.
Natural persons are dropped while parsing; see ``atlas.lad_support``.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
from collections import Counter
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import psycopg
from psycopg.types.json import Jsonb

from . import lad_support as lad
from .crawler import USER_AGENT
from .db import psycopg_url

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "lad-support"
PACKAGE = "lauku-atbalsta-dienesta-maksajumu-sanemeji"
CATALOGUE = "https://data.gov.lv/dati/api/3/action/package_show?id=" + PACKAGE
DATASET = "https://data.gov.lv/dati/dataset/" + PACKAGE
PORTAL = "https://eps.lad.gov.lv/payment_recipients"
FISHERIES = "https://www.lad.gov.lv/lv/ejzaf-ejzf-publiskosana"
HOSTS = {"data.gov.lv", "eps.lad.gov.lv", "www.lad.gov.lv"}
TITLES = {
    'eu_payments': ('ES fondu (ELGF, ELFLA) atbalsta saņēmēji', '{previous}.–{year}. finanšu gads'),
    'crisis_aid': ('Atbalsts nelabvēlīgu klimatisko apstākļu radīto seku mazināšanai (ELGF un valsts)', '{year}. gads'),
    'ejzf': ('EJZF apstiprinātie projekti (2014.–2020.)', 'apstiprinātie projekti'),
    'ejzaf': ('EJZAF apstiprinātie projekti (2021.–2027.)', 'apstiprinātie projekti'),
}  # fmt: skip
MAX_BYTES = 120 * 1024 * 1024
MAX_DROP = 0.5
LOCK = 621951
PUBLISHER = "Lauku atbalsta dienests (LAD)"

SOURCE_COLUMNS = (
    'source_key', 'kind', 'title', 'publisher', 'dataset_url', 'resource_url', 'licence_id', 'year',
    'period_label', 'period_start', 'period_end', 'partial', 'source_modified_at', 'acquired_at',
    'published_at', 'sha256', 'byte_size', 'row_count', 'counters',
)  # fmt: skip
SOURCE_DEFINITION = """kind text NOT NULL, title text NOT NULL, publisher text NOT NULL, dataset_url text NOT NULL,
    resource_url text NOT NULL, licence_id text NOT NULL, year integer, period_label text NOT NULL,
    period_start date, period_end date, partial boolean NOT NULL, source_modified_at timestamptz,
    acquired_at timestamptz NOT NULL, published_at timestamptz NOT NULL, sha256 text NOT NULL,
    byte_size integer NOT NULL, row_count integer NOT NULL, counters jsonb NOT NULL"""
PAYMENT_COLUMNS = (
    'id', 'source_key', 'fund', 'year', 'period_start', 'period_end', 'beneficiary_name', 'municipality',
    'measure_code', 'measure_name', 'objective', 'project_start', 'project_end', 'eu_amount',
    'national_amount', 'company_number', 'legal_form', 'match_method', 'match_note', 'sole_trader',
)  # fmt: skip
PROJECT_COLUMNS = (
    'id', 'source_key', 'fund', 'beneficiary_name', 'measure_code', 'measure_name', 'title', 'project_start',
    'project_end', 'public_funding', 'eu_funding', 'eu_rate', 'location', 'municipality', 'postal_code',
    'company_number', 'legal_form', 'match_method', 'match_note', 'sole_trader',
)  # fmt: skip
TABLES = {
    "lad_support_sources": f"source_key text PRIMARY KEY, {SOURCE_DEFINITION}",
    # Append-only: provenance of every publication, for later change detection.
    "lad_support_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {SOURCE_DEFINITION}",
    "lad_support_payments": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES lad_support_sources (source_key),
        fund text NOT NULL, year integer NOT NULL, period_start date NOT NULL, period_end date NOT NULL,
        beneficiary_name text NOT NULL, municipality text, measure_code text NOT NULL, measure_name text,
        objective text, project_start date, project_end date, eu_amount numeric NOT NULL,
        national_amount numeric NOT NULL, company_number text, legal_form text, match_method text,
        match_note text, sole_trader boolean NOT NULL""",
    "lad_fisheries_projects": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES lad_support_sources (source_key),
        fund text NOT NULL, beneficiary_name text NOT NULL, measure_code text, measure_name text, title text,
        project_start date, project_end date, public_funding numeric, eu_funding numeric, eu_rate numeric,
        location text, municipality text, postal_code text, company_number text, legal_form text,
        match_method text, match_note text, sole_trader boolean NOT NULL""",
}
INDEXES = (
    ('lad_support_payments_company_idx', 'lad_support_payments', '(company_number) WHERE company_number IS NOT NULL'),
    ('lad_fisheries_projects_company_idx', 'lad_fisheries_projects', '(company_number) WHERE company_number IS NOT NULL'),
    ('lad_support_snapshots_source_idx', 'lad_support_snapshots', '(source_key, published_at)'),
)  # fmt: skip


def _check(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in HOSTS
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
    ):
        raise ValueError(f"Unexpected LAD source URL: {url}")


def fetch(url):
    """(body, Last-Modified) of an allow-listed HTTPS resource, bounded in size."""
    _check(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=180) as response:
        _check(response.url)
        body = response.read(MAX_BYTES + 1)
        modified = response.headers.get("Last-Modified")
    if len(body) > MAX_BYTES:
        raise ValueError("LAD source exceeds the size limit")
    return body, parsedate_to_datetime(modified).astimezone(UTC) if modified else None


def links(page, base):
    """(text, absolute URL) of every anchor on an HTML page."""
    return [
        (
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text)).strip(),
            urljoin(base, href.replace("&amp;", "&")),
        )
        for href, text in re.findall(
            r'<a [^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.DOTALL
        )
    ]


def resolve(portal_page, fisheries_page):
    """Current export URLs and periods from the official LAD pages; fails when one is missing."""
    found = {}
    for text, url in links(portal_page, PORTAL):
        if match := re.search(r"pilnu sarakstu par (\d{4})-(\d{4}) finanšu gadu", text):
            first, last = int(match[1]), int(match[2])
            if last != first + 1:
                raise ValueError("Unexpected LAD financial year")
            found["eu_payments"] = {
                "url": url,
                "year": last,
                "start": date(first, 10, 16),
                "end": date(last, 10, 15),
            }
        elif match := re.search(
            r"pilnu sarakstu par (\d{4})\.\s*gadā izmaksāto atbalstu", text
        ):
            found["crisis_aid"] = {
                "url": url,
                "year": int(match[1]),
                "start": date(int(match[1]), 1, 1),
                "end": None,
            }
    for text, url in links(fisheries_page, FISHERIES):
        if text.startswith("EJZAF apstiprinātie projekti") and text.endswith("xlsx"):
            found["ejzaf"] = {"url": url, "year": None, "start": None, "end": None}
        elif text == "EJZF apstiprinātie projekti csv":
            found["ejzf"] = {"url": url, "year": None, "start": None, "end": None}
    missing = {"eu_payments", "crisis_aid", "ejzf", "ejzaf"} - set(found)
    if missing:
        raise ValueError(f"LAD export links not found: {sorted(missing)}")
    return found


def licence(catalogue):
    """The dataset's licence; the run stops unless it is CC0-1.0."""
    result = json.loads(catalogue)["result"]
    if result.get("license_id") != "CC0-1.0" or result.get("name") != PACKAGE:
        raise ValueError(
            "The LAD beneficiary dataset is no longer published under CC0-1.0"
        )
    return result["license_id"]


def ejzaf_rows(body):
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    try:
        rows = [
            r
            for r in workbook.worksheets[0].iter_rows(values_only=True)
            if any(v is not None for v in r)
        ]
    finally:
        workbook.close()
    start = next(
        (
            i
            for i, r in enumerate(rows)
            if str(r[0] or "").startswith("Darbības numurs")
        ),
        None,
    )
    if start is None or len(rows[start]) != 15:
        raise ValueError("Unexpected EJZAF sheet layout")
    return rows[start + 1 :]


def load_companies():
    columns = (
        "registration_number",
        "name",
        "status",
        "address",
        "name_in_quotes",
        "type",
        "type_text",
        "index",
    )
    with psycopg.connect(psycopg_url()) as conn:
        return [
            dict(zip(columns, row, strict=True))
            for row in conn.execute(
                """SELECT registration_number, name, status, address, data->>'name_in_quotes', data->>'type',
                data->>'type_text', data->>'index' FROM companies"""
            )
        ]


def collect(root=ROOT, companies=None, fetcher=fetch):
    """Download, parse and link every source; returns the snapshot to publish."""
    acquired = datetime.now(UTC)
    licence_id = licence(fetcher(CATALOGUE)[0])
    found = resolve(fetcher(PORTAL)[0].decode(), fetcher(FISHERIES)[0].decode())
    index = lad.Companies(companies if companies is not None else load_companies())
    root.mkdir(parents=True, exist_ok=True)
    sources, payments, projects = [], [], []
    for kind, item in found.items():
        body, modified = fetcher(item["url"])
        digest = hashlib.sha256(body).hexdigest()
        extension = "xlsx" if kind == "ejzaf" else "csv"
        (root / f"{kind}-{digest[:16]}.{extension}").write_bytes(body)
        key = f"lad:{kind}:{item['year']}" if item["year"] else f"lad:{kind}"
        if kind in lad.LAYOUTS:
            period = {'year': item['year'], 'start': item['start'].isoformat(),
                      'end': (item['end'] or (modified or acquired).date()).isoformat()}  # fmt: skip
            records, counters = lad.parse_payments(
                lad.read_csv(body, kind),
                {"key": key, "layout": lad.LAYOUTS[kind]},
                period,
            )
            payments += records
        else:
            if kind == "ejzf":
                rows = list(
                    csv.reader(io.StringIO(body.decode("utf-8-sig")), delimiter=";")
                )[1:]
                projects_in = [lad.ejzf_project(r) for r in rows if any(r)]
            else:
                projects_in = [lad.ejzaf_project(r) for r in ejzaf_rows(body)]
            records, counters = lad.parse_projects(projects_in, key)
            projects += records
        title, label = TITLES[kind]
        label = label.format(year=item["year"], previous=(item["year"] or 0) - 1)
        sources.append({
            'source_key': key, 'kind': kind, 'title': title, 'publisher': PUBLISHER, 'dataset_url': DATASET,
            'resource_url': item['url'], 'licence_id': licence_id, 'year': item['year'], 'period_label': label,
            'period_start': item['start'], 'period_end': period['end'] if kind in lad.LAYOUTS else None,
            'partial': kind == 'crisis_aid', 'source_modified_at': modified, 'acquired_at': acquired,
            'sha256': digest, 'byte_size': len(body), 'row_count': len(records), 'counters': counters,
        })  # fmt: skip
    outcomes = {
        "payments": lad.link(payments, index),
        "projects": lad.link(projects, index),
    }
    # A sole trader that matches no company may carry a private person's name: not kept.
    dropped = {
        "payments": sum(
            1 for r in payments if r["sole_trader"] and not r["company_number"]
        ),
        "projects": sum(
            1 for r in projects if r["sole_trader"] and not r["company_number"]
        ),
    }
    payments = [r for r in payments if r["company_number"] or not r["sole_trader"]]
    projects = [r for r in projects if r["company_number"] or not r["sole_trader"]]
    by_key = Counter(r["source_key"] for r in (*payments, *projects))
    for source in sources:
        source["row_count"] = by_key[source["source_key"]]
    return {'sources': sources, 'payments': payments, 'projects': projects, 'outcomes': outcomes,
            'dropped_unmatched_sole_traders': dropped}  # fmt: skip


def ensure_schema(conn):
    for table, definition in TABLES.items():
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({definition})")
    for name, table, expression in INDEXES:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {expression}")


def _copy(conn, table, columns, records):
    with conn.cursor().copy(f"COPY {table} ({','.join(columns)}) FROM STDIN") as copy:
        for record in records:
            copy.write_row(tuple(record.get(c) for c in columns))


def publish(snapshot, *, allow_coverage_drop=False):
    """Replace every LAD record in one transaction and log the snapshot; return row counts."""
    published = datetime.now(UTC)
    counts = {
        "payments": len(snapshot["payments"]),
        "projects": len(snapshot["projects"]),
    }
    if not counts["payments"] or not counts["projects"]:
        raise ValueError("Empty LAD snapshot")
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn)
        if not allow_coverage_drop:
            for table, key in (
                ("lad_support_payments", "payments"),
                ("lad_fisheries_projects", "projects"),
            ):
                previous = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                if counts[key] < previous * MAX_DROP:
                    raise ValueError(
                        f"Unexpected coverage drop in {table}: {previous} -> {counts[key]}"
                    )
        for table in (
            "lad_support_payments",
            "lad_fisheries_projects",
            "lad_support_sources",
        ):
            conn.execute(f"DELETE FROM {table}")
        sources = [
            {
                **s,
                "published_at": published,
                "counters": Jsonb({**s["counters"], "linked": snapshot["outcomes"]}),
            }
            for s in snapshot["sources"]
        ]
        _copy(conn, "lad_support_sources", SOURCE_COLUMNS, sources)
        _copy(conn, "lad_support_snapshots", SOURCE_COLUMNS, sources)
        _copy(conn, "lad_support_payments", PAYMENT_COLUMNS, snapshot["payments"])
        _copy(conn, "lad_fisheries_projects", PROJECT_COLUMNS, snapshot["projects"])
        for table in ("lad_support_payments", "lad_fisheries_projects"):
            conn.execute(f"ANALYZE {table}")
    return counts


def summary(snapshot):
    linked = [r for r in snapshot["payments"] if r["company_number"]]

    def value(rows):
        return float(sum(r["eu_amount"] + r["national_amount"] for r in rows))

    return {
        'sources': {s['source_key']: {'rows': s['row_count'], 'counters': s['counters']} for s in snapshot['sources']},
        'payment_lines': len(snapshot['payments']), 'linked_payment_lines': len(linked),
        'linked_companies': len({r['company_number'] for r in linked}),
        'linked_share_of_value': round(value(linked) / value(snapshot['payments']), 3),
        'projects': len(snapshot['projects']), 'linked_projects': sum(1 for r in snapshot['projects'] if r['company_number']),
        'outcomes': snapshot['outcomes'], 'dropped_unmatched_sole_traders': snapshot['dropped_unmatched_sole_traders'],
    }  # fmt: skip


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="download, parse and link without publishing",
    )
    parser.add_argument("--allow-coverage-drop", action="store_true")
    parser.add_argument("--folder", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    snapshot = collect(args.folder)
    report = summary(snapshot)
    if not args.dry_run:
        report["published"] = publish(
            snapshot, allow_coverage_drop=args.allow_coverage_drop
        )
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
