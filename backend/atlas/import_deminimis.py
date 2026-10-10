"""Refresh the de minimis (state aid) register from the Finance Ministry export (CC0-1.0).

    python -m atlas.import_deminimis [--dry-run] [--allow-coverage-drop]

Reads the data.gov.lv catalogue entry first and stops unless the dataset is still
``pieskirtais-de-minimis-atbalsts-latvija`` of Finanšu ministrija under CC0-1.0, then downloads the CSV
export the catalogue lists (host allow-list, size bound), archives the raw copy under
``.runtime/deminimis/`` and publishes in one transaction: the new rows replace the previous ones (and the
stale 2023 copy kept in ``source_records``), or, on any failure, nothing changes. Every run appends a row
to ``deminimis_snapshots`` (hash, size, row count, dates) so later runs can be diffed. Natural-person
recipients are dropped while parsing; see ``atlas.deminimis``.
"""

import argparse
import hashlib
import json
import ssl
import urllib.request
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg.types.json import Jsonb

from . import deminimis as aid
from .crawler import USER_AGENT
from .db import psycopg_url

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "deminimis"
PACKAGE = "pieskirtais-de-minimis-atbalsts-latvija"
ORGANISATION = "finansu-ministrija"
CATALOGUE = "https://data.gov.lv/dati/api/3/action/package_show?id=" + PACKAGE
DATASET = "https://data.gov.lv/dati/dataset/" + PACKAGE
HOSTS = {"data.gov.lv", "deminimis.fm.gov.lv"}
EXPORT_PATH = "/public/mekletajs/export_csv"
# deminimis.fm.gov.lv serves its certificate without the intermediate; the public Sectigo DV R36 CA
# certificate (chains to a standard root) completes the chain, so verification stays on.
INTERMEDIATE = Path(__file__).parent / "data" / "sectigo-public-server-ca-dv-r36.pem"
MAX_BYTES = 120 * 1024 * 1024
MAX_DROP = 0.5
LOCK = 621952
TITLE = "Piešķirtais de minimis atbalsts Latvijā"

SOURCE_COLUMNS = (
    "source_key", "title", "publisher", "dataset_url", "resource_url", "licence_id", "source_modified_at",
    "acquired_at", "published_at", "sha256", "byte_size", "row_count", "window_start", "latest_assigned_on",
    "counters",
)  # fmt: skip
SOURCE_DEFINITION = """title text NOT NULL, publisher text NOT NULL, dataset_url text NOT NULL,
    resource_url text NOT NULL, licence_id text NOT NULL, source_modified_at timestamptz,
    acquired_at timestamptz NOT NULL, published_at timestamptz NOT NULL, sha256 text NOT NULL,
    byte_size integer NOT NULL, row_count integer NOT NULL, window_start date, latest_assigned_on date,
    counters jsonb NOT NULL"""
AWARD_COLUMNS = (
    "id", "source_key", "company_number", "assigned_on", "listed_until", "institution", "programme", "project",
    "amount", "instrument", "regulation_code", "regulation", "sole_trader",
)  # fmt: skip
TABLES = {
    "deminimis_sources": f"source_key text PRIMARY KEY, {SOURCE_DEFINITION}",
    # Append-only: provenance of every publication, for later change detection.
    "deminimis_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {SOURCE_DEFINITION}",
    "deminimis_awards": """id text PRIMARY KEY,
        source_key text NOT NULL REFERENCES deminimis_sources (source_key),
        company_number text NOT NULL, assigned_on date NOT NULL, listed_until date NOT NULL,
        institution text NOT NULL, programme text, project text, amount numeric NOT NULL, instrument text,
        regulation_code text, regulation text, sole_trader boolean NOT NULL""",
}
INDEXES = (
    (
        "deminimis_awards_company_idx",
        "deminimis_awards",
        "(company_number, assigned_on DESC)",
    ),
    (
        "deminimis_snapshots_source_idx",
        "deminimis_snapshots",
        "(source_key, published_at)",
    ),
)


def _check(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in HOSTS
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
    ):
        raise ValueError(f"Unexpected de minimis source URL: {url}")


def fetch(url):
    """(body, Last-Modified) of an allow-listed HTTPS resource, bounded in size."""
    _check(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=str(INTERMEDIATE))
    with urllib.request.urlopen(request, timeout=300, context=context) as response:
        _check(response.url)
        body = response.read(MAX_BYTES + 1)
        modified = response.headers.get("Last-Modified")
    if len(body) > MAX_BYTES:
        raise ValueError("De minimis export exceeds the size limit")
    return body, parsedate_to_datetime(modified).astimezone(UTC) if modified else None


def catalogue_entry(catalogue):
    """(publisher, licence, CSV export URL) from the catalogue; stops unless publisher and licence still hold."""
    result = json.loads(catalogue)["result"]
    organisation = result.get("organization") or {}
    if (
        result.get("name") != PACKAGE
        or organisation.get("name") != ORGANISATION
        or result.get("license_id") != "CC0-1.0"
    ):
        raise ValueError(
            "The de minimis dataset is no longer Finanšu ministrija's under CC0-1.0"
        )
    exports = [
        r["url"]
        for r in result.get("resources", [])
        if r.get("format") == "CSV" and urlsplit(r.get("url", "")).path == EXPORT_PATH
    ]
    if len(exports) != 1:
        raise ValueError("The de minimis CSV export is not listed in the catalogue")
    return organisation["title"], result["license_id"], exports[0]


def load_companies():
    """{registration number: register type} of every company in the database."""
    with psycopg.connect(psycopg_url()) as conn:
        return dict(
            conn.execute(
                "SELECT registration_number, data->>'type' FROM companies"
            ).fetchall()
        )


def collect(root=ROOT, companies=None, fetcher=fetch):
    """Download, parse and link the export; returns the snapshot to publish."""
    acquired = datetime.now(UTC)
    publisher, licence_id, url = catalogue_entry(fetcher(CATALOGUE)[0])
    body, modified = fetcher(url)
    digest = hashlib.sha256(body).hexdigest()
    records, parsed = aid.parse(body)
    records, linked = aid.link(
        records, companies if companies is not None else load_companies()
    )
    if not records:
        raise ValueError("No de minimis rows could be linked to companies")
    root.mkdir(parents=True, exist_ok=True)
    (root / f"deminimis-{digest[:16]}.csv").write_bytes(body)
    dates = [r["assigned_on"] for r in records]
    source = {
        "source_key": aid.SOURCE_KEY, "title": TITLE, "publisher": publisher, "dataset_url": DATASET,
        "resource_url": url, "licence_id": licence_id, "source_modified_at": modified, "acquired_at": acquired,
        "sha256": digest, "byte_size": len(body), "row_count": len(records), "window_start": min(dates),
        "latest_assigned_on": max(dates), "counters": {**parsed, **linked},
    }  # fmt: skip
    return {"source": source, "awards": records}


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
    """Replace every de minimis record in one transaction and log the snapshot; return row counts."""
    awards = snapshot["awards"]
    source = {**snapshot["source"], "published_at": datetime.now(UTC)}
    source["counters"] = Jsonb(source["counters"])
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn)
        previous = conn.execute("SELECT count(*) FROM deminimis_awards").fetchone()[0]
        if not allow_coverage_drop and len(awards) < previous * MAX_DROP:
            raise ValueError(
                f"Unexpected coverage drop in deminimis_awards: {previous} -> {len(awards)}"
            )
        conn.execute("DELETE FROM deminimis_awards")
        conn.execute("DELETE FROM deminimis_sources")
        # The 2023 copy loaded with the register snapshot; the dedicated tables replace it.
        stale = conn.execute(
            "DELETE FROM source_records WHERE table_name='deminimis'"
        ).rowcount
        _copy(conn, "deminimis_sources", SOURCE_COLUMNS, [source])
        _copy(conn, "deminimis_snapshots", SOURCE_COLUMNS, [source])
        _copy(conn, "deminimis_awards", AWARD_COLUMNS, awards)
        conn.execute("ANALYZE deminimis_awards")
    return {
        "awards": len(awards),
        "replaced_previous": previous,
        "removed_stale_register_rows": stale,
    }


def summary(snapshot):
    source, awards = snapshot["source"], snapshot["awards"]
    return {
        "publisher": source["publisher"], "licence": source["licence_id"], "resource": source["resource_url"],
        "source_modified_at": source["source_modified_at"], "sha256": source["sha256"],
        "counters": source["counters"], "window": [source["window_start"], source["latest_assigned_on"]],
        "companies": len({r["company_number"] for r in awards}),
        "sole_trader_records": sum(1 for r in awards if r["sole_trader"]),
        "institutions": len({r["institution"] for r in awards}),
        "amount_eur": float(sum(r["amount"] for r in awards)),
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
