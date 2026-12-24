"""CFLA procurement-plan occurrences, never advertised as open tender notices."""

import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import psycopg
from fastapi import HTTPException
from sqlalchemy import text

from ..core.crawler import USER_AGENT
from ..core.db import engine, psycopg_url
from ..core.domain import clean, contains_pattern, search_text
from ..core.publication import require_publication
from ..funding.projects import project_key, source_date

RESOURCE_ID = "4f492e16-1d9f-43eb-aa83-16d0d9aadf33"
PACKAGE_ID = "bfa55ed7-f58c-48c4-bf8e-cb7ff4f12b05"
SOURCE_URL = (
    "https://data.gov.lv/dati/dataset/"
    "eiropas-savienibas-fondu-21-27-perioda-lidzfinansetie-projekti/resource/" + RESOURCE_ID
)
REQUIRED = {
    "ProjektaNumurs",
    "IepirkumaLigumaPrieksmets",
    "TiesiskaisRegulejums",
    "PlanotaIepirkumaProcedura",
    "IepirkumaProcedurasIzsludinasanasTermins",
}
MAX_BYTES = 5_000_000
MAX_OFFSET = 10_000
PERIODS = {"upcoming", "all", "undated"}
CC0_LICENSES = {"CC0-1.0", "cc-zero"}
COVERAGE_NOTE = (
    "CFLA 2021–2027 projektu iepirkumu plāna ieraksti. Plānotais izsludināšanas "
    "datums nav piedāvājumu iesniegšanas termiņš; tas neapliecina, ka konkurss "
    "jau ir izsludināts vai vēl ir atvērts. Plānā nav publicēta iepirkuma summa. "
    "Vienādi plāna ieraksti netiek uzskatīti par vienu unikālu iepirkumu. "
    "Uzņēmumu un projektu saites izmanto tikai precīzus avota identifikatorus."
)


def _official_bytes(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname != "data.gov.lv"
        or parts.username
        or parts.password
    ):
        raise ValueError("Unexpected official source URL")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        if urlsplit(response.url).hostname != "data.gov.lv":
            raise ValueError("Unexpected source redirect")
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Procurement-plan source exceeds import bound")
    return payload


def download(folder):
    """Verify the exact official resource, package and reuse licence before saving."""
    folder = Path(folder)
    metadata = json.loads(
        _official_bytes(f"https://data.gov.lv/dati/api/3/action/resource_show?id={RESOURCE_ID}")
    )["result"]
    package = json.loads(
        _official_bytes(f"https://data.gov.lv/dati/api/3/action/package_show?id={PACKAGE_ID}")
    )["result"]
    if (
        metadata.get("id") != RESOURCE_ID
        or metadata.get("package_id") != PACKAGE_ID
        or package.get("id") != PACKAGE_ID
        or package.get("license_id") not in CC0_LICENSES
        or metadata.get("format", "").upper() != "CSV"
    ):
        raise ValueError("Official procurement-plan identity, schema or licence changed")
    payload = _official_bytes(metadata["url"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "cfla-procurement-plan.csv"
    path.write_bytes(payload)
    metadata.update(
        license_id=package["license_id"],
        observed_at=datetime.now(UTC).isoformat(),
        content_sha256=hashlib.sha256(payload).hexdigest(),
    )
    (folder / "resource.json").write_text(
        json.dumps(metadata, ensure_ascii=False), encoding="utf-8"
    )
    return path, metadata


def parse_rows(payload):
    if len(payload) > MAX_BYTES:
        raise ValueError("Procurement-plan source exceeds import bound")
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    if not REQUIRED.issubset(reader.fieldnames or []):
        raise ValueError("Changed procurement-plan schema")
    result = []
    duplicates = Counter()
    for position, row in enumerate(reader, 1):
        project_number = clean(row.get("ProjektaNumurs"))
        subject = clean(row.get("IepirkumaLigumaPrieksmets"))
        if not project_number or not subject:
            raise ValueError(f"Plan row {position} lacks its project or subject")
        planned_on = source_date(row.get("IepirkumaProcedurasIzsludinasanasTermins"))
        record = {
            "project_id": project_key("2127", project_number),
            "project_number": project_number,
            "subject": subject,
            "planned_on": planned_on,
            "procedure": clean(row.get("PlanotaIepirkumaProcedura")),
            "legal_framework": clean(row.get("TiesiskaisRegulejums")),
        }
        # The feed has no plan ID. This local ID preserves repeated occurrences,
        # and does not claim to identify a unique tender or link later notices.
        fingerprint = json.dumps(record, sort_keys=True, ensure_ascii=False)
        duplicates[fingerprint] += 1
        record["id"] = hashlib.sha256(
            f"{RESOURCE_ID}:{fingerprint}:{duplicates[fingerprint]}".encode()
        ).hexdigest()[:24]
        record["source_row"] = position
        result.append(record)
    if not result:
        raise ValueError("Empty procurement-plan source")
    return result


PLAN_COLUMNS = (
    "id",
    "project_id",
    "project_number",
    "subject",
    "planned_on",
    "procedure",
    "legal_framework",
    "source_row",
)


def _verified_payload(path, metadata):
    """The downloaded file's bytes, once its licence, resource and hash are the checked ones."""
    if metadata.get("id") != RESOURCE_ID or metadata.get("license_id") not in CC0_LICENSES:
        raise ValueError("Unverified procurement-plan metadata")
    payload = Path(path).read_bytes()
    if hashlib.sha256(payload).hexdigest() != metadata.get("content_sha256"):
        raise ValueError("Procurement-plan download hash does not match")
    return payload


def _refuse_coverage_drop(conn, count):
    previous = conn.execute("SELECT count(*) FROM procurement_opportunities").fetchone()[0]
    if count < previous * 0.8:
        raise ValueError("Unexpected procurement-plan coverage drop")


def _stage_plans(conn, records):
    conn.execute("DROP TABLE IF EXISTS procurement_opportunities_next")
    conn.execute("""CREATE TABLE procurement_opportunities_next(
            id text PRIMARY KEY, project_id text NOT NULL, project_number text NOT NULL,
            subject text NOT NULL, planned_on date, procedure text, legal_framework text,
            source_row integer NOT NULL, search_text text NOT NULL
        )""")
    with conn.cursor().copy("COPY procurement_opportunities_next FROM STDIN") as copy:
        for row in records:
            searchable = search_text(row["subject"] + " " + row["project_number"])
            copy.write_row((*(row[column] for column in PLAN_COLUMNS), searchable))
    conn.execute("CREATE INDEX ON procurement_opportunities_next(planned_on,id)")
    conn.execute("CREATE INDEX ON procurement_opportunities_next(project_id)")


def _publish_staged_plans(conn, replaces_existing):
    """Swap the staged table in; the replaced one stays as ``_previous``."""
    conn.execute("DROP TABLE IF EXISTS procurement_opportunities_previous")
    if replaces_existing:
        conn.execute(
            "ALTER TABLE procurement_opportunities RENAME TO procurement_opportunities_previous"
        )
    conn.execute("ALTER TABLE procurement_opportunities_next RENAME TO procurement_opportunities")


def _record_source(conn, metadata, observed, row_count):
    conn.execute("""CREATE TABLE IF NOT EXISTS procurement_plan_source(
            id integer PRIMARY KEY CHECK(id=1), observed_at timestamptz NOT NULL,
            source_modified_at text, source_url text NOT NULL, download_url text NOT NULL,
            content_sha256 text NOT NULL, license_id text NOT NULL, rows integer NOT NULL
        )""")
    conn.execute(
        """INSERT INTO procurement_plan_source VALUES(1,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT(id) DO UPDATE SET observed_at=EXCLUDED.observed_at,
            source_modified_at=EXCLUDED.source_modified_at,source_url=EXCLUDED.source_url,
            download_url=EXCLUDED.download_url,content_sha256=EXCLUDED.content_sha256,
            license_id=EXCLUDED.license_id,rows=EXCLUDED.rows""",
        (
            observed,
            metadata.get("last_modified"),
            SOURCE_URL,
            metadata["url"],
            metadata["content_sha256"],
            metadata["license_id"],
            row_count,
        ),
    )


def import_plans(path, metadata, *, allow_coverage_drop=False):
    records = parse_rows(_verified_payload(path, metadata))
    observed = datetime.fromisoformat(metadata["observed_at"])
    if observed.tzinfo is None:
        raise ValueError("Source observation needs its timezone")
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(621941)")
        existing = conn.execute("SELECT to_regclass('procurement_opportunities')").fetchone()[0]
        if existing and not allow_coverage_drop:
            _refuse_coverage_drop(conn, len(records))
        _stage_plans(conn, records)
        _publish_staged_plans(conn, replaces_existing=bool(existing))
        _record_source(conn, metadata, observed, len(records))
        conn.execute("ANALYZE procurement_opportunities")
    return {
        "plan_occurrences": len(records),
        "source_url": SOURCE_URL,
        "observed_at": observed.isoformat(),
    }


def present(row, as_of, *, terms=(), company="", project=""):
    planned = row["planned_on"].isoformat() if row["planned_on"] else None
    subject_search = search_text(row["subject"])
    subject_matches = bool(terms) and all(term in subject_search for term in terms)
    reasons = []
    if company:
        reasons.append("Uzņēmums ir projekta saņēmējs vai partneris")
    if project:
        reasons.append("Precīza projekta numura saite")
    if terms:
        reasons.append(
            "Atslēgvārdi iepirkuma priekšmetā"
            if subject_matches
            else "Atslēgvārdi projekta vai saņēmēja datos"
        )
    return {
        "id": row["id"],
        "kind": "planned",
        "subject": row["subject"],
        "planned_on": planned,
        "date_state": "undated"
        if not planned
        else "upcoming"
        if planned >= as_of
        else "date_passed",
        "procedure": row["procedure"],
        "legal_framework": row["legal_framework"],
        "project_number": row["project_number"],
        "project": row["project_data"] if row["project_data"] else None,
        "source_url": SOURCE_URL,
        "source_row": row["source_row"],
        "match_reason": " · ".join(reasons) if reasons else None,
    }


def _plan_conditions(period, company, project, terms):
    """(WHERE clause, its parameters) for the visitor's filters."""
    params, conditions = {}, []
    if period == "upcoming":
        conditions.append("o.planned_on >= CAST(:today AS date)")
    elif period == "undated":
        conditions.append("o.planned_on IS NULL")
    if project:
        conditions.append("o.project_id=:project")
        params["project"] = project
    if company:
        conditions.append(
            """EXISTS (SELECT 1 FROM funding_participants fp WHERE fp.project_id=o.project_id
            AND fp.company_number=:company AND fp.role IN ('recipient','partner'))"""
        )
        params["company"] = company
    for index, term in enumerate(terms):
        conditions.append(
            f"(o.search_text LIKE :term{index} ESCAPE '\\' OR p.search_text LIKE :term{index} ESCAPE '\\')"
        )
        params[f"term{index}"] = contains_pattern(term)
    return " WHERE " + " AND ".join(conditions) if conditions else "", params


def search(q="", period="upcoming", company="", project="", limit=20, offset=0, *, as_of=None):
    require_publication()
    if period not in PERIODS:
        raise ValueError("Unknown opportunity period")
    if company and not re.fullmatch(r"[0-9]{11}", company):
        raise ValueError("Company must be an exact 11-digit registration number")
    if project and not re.fullmatch(r"[a-f0-9]{24}", project):
        raise ValueError("Invalid project reference")
    limit, offset = max(1, min(int(limit), 50)), max(0, min(int(offset), MAX_OFFSET))
    today = as_of or datetime.now(ZoneInfo("Europe/Riga")).date().isoformat()
    date.fromisoformat(today)
    terms = search_text(q.strip()[:200]).split()[:12]
    where, params = _plan_conditions(period, company, project, terms)
    params |= {"limit": limit, "offset": offset, "today": today}
    matching = f"""FROM procurement_opportunities o
        LEFT JOIN funding_projects p ON p.id=o.project_id{where}"""
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not conn.execute(text("SELECT to_regclass('procurement_opportunities')")).scalar():
            raise HTTPException(503, "Iepirkumu plāna dati vēl nav ielādēti.")
        total = conn.execute(text(f"SELECT count(*) {matching}"), params).scalar_one()
        rows = (
            conn.execute(
                text(f"""SELECT o.*, CASE WHEN p.id IS NOT NULL THEN
                    jsonb_build_object('id',p.id,'name',p.data->>'name','recipient',p.data->'recipient')
                    END AS project_data
                {matching}
                ORDER BY o.planned_on ASC NULLS LAST,o.id LIMIT :limit OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
        source = (
            conn.execute(text("SELECT * FROM procurement_plan_source WHERE id=1")).mappings().one()
        )
    return {
        "items": [
            present(row, today, terms=terms, company=company, project=project) for row in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(rows) < total,
        "as_of": today,
        "snapshot_at": source["observed_at"].isoformat(),
        "source_modified_at": source["source_modified_at"],
        "source_url": SOURCE_URL,
        "coverage_note": COVERAGE_NOTE,
        "license_id": source["license_id"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", default=".runtime/opportunities")
    parser.add_argument("--allow-coverage-drop", action="store_true")
    args = parser.parse_args()
    path, metadata = download(args.folder)
    print(
        json.dumps(
            import_plans(path, metadata, allow_coverage_drop=args.allow_coverage_drop),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
