"""UR list of interest representatives (lobbyists), official CC0 data.gov.lv feed.

During the transition period (1 Sep 2025 – 1 Sep 2028) the Register of
Enterprises keeps a voluntary list of persons who identify themselves as
interest representatives. Only legal entities with a Latvian registration
number are imported. Natural-person rows (name, surname, personal code, birth
date, document number) are never read beyond detecting that they are such rows.
"""

import csv
import io
from datetime import UTC, date, datetime

from ..core import open_data
from ..core.paths import RUNTIME
from ..registers.licences import lv_identifier
from ..registers.ptac_licences import clean

REGISTER = "ur"
PUBLISHER = "Uzņēmumu reģistrs"
ORGANIZATION = "ur"
LICENCE = "CC0-1.0"
PACKAGE = "interest-representatives"
RAW_ROOT = RUNTIME / "register-facts" / REGISTER
MAX_BYTES = 4 * 1024 * 1024
COLUMNS = (
    "date_created",
    "date_updated",
    "registration_number",
    "legal_name",
    "legal_form",
    "legal_entity_country",
)
PERSON_COLUMNS = (
    "natural_person_name",
    "natural_person_surname",
    "identity_number",
    "birth_date",
    "document_number",
)


def listed_on(value, column):
    value = clean(value)
    if value is None:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        raise ValueError(f"Invalid UR date in {column!r}") from None


def parse(body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), delimiter=";")
    missing = [c for c in (*COLUMNS, *PERSON_COLUMNS) if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"UR interest representatives schema changed; missing {missing}")
    source_key = f"{REGISTER}:interest_representatives"
    facts, seen = [], set()
    diagnostics = {"natural_person": 0, "foreign_or_other_identifier": 0, "duplicates": 0}
    for row in reader:
        if any(clean(row[column]) for column in PERSON_COLUMNS):
            diagnostics["natural_person"] += 1
            continue
        code = clean(row["registration_number"])
        if not lv_identifier(code):
            diagnostics["foreign_or_other_identifier"] += 1
            continue
        if code in seen:
            diagnostics["duplicates"] += 1
            continue
        seen.add(code)
        created = listed_on(row["date_created"], "date_created")
        updated = listed_on(row["date_updated"], "date_updated")
        facts.append({
            'id': f'{source_key}:{code}', 'source_key': source_key, 'register': REGISTER,
            'family': 'interest_representatives', 'record_number': code, 'company_number': code,
            'subject_name': clean(row['legal_name']) or code, 'role': None, 'event_on': created,
            'start_on': created, 'end_on': None, 'status': 'listed', 'status_label': 'Sarakstā',
            'title': clean(row['legal_form']), 'amount': None, 'currency': None, 'url': None,
            'details': {'updated_on': updated.isoformat()} if updated else {},
        })  # fmt: skip
    if not facts:
        raise ValueError("Empty UR interest representatives publication")
    return facts, diagnostics


def fetch_snapshot(read=open_data.read_url, acquired_at=None, raw_root=RAW_ROOT):
    result = open_data.package(PACKAGE, ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result)
    body = read(resource["url"], MAX_BYTES)
    modified = open_data.timestamp(resource.get("last_modified"))
    digest, path = open_data.archive_raw(raw_root / "interest_representatives", body, modified)
    facts, diagnostics = parse(body)
    source = open_data.source_entry(
        f'{REGISTER}:interest_representatives', REGISTER, 'interest_representatives', 'list', result, resource,
        publisher=PUBLISHER, acquired=acquired_at or datetime.now(UTC), digest=digest, size=len(body),
        rows=len(facts), labels={'family': 'Interešu pārstāvju saraksts'},
    )  # fmt: skip
    return {
        "sources": [source],
        "facts": facts,
        "diagnostics": {"interest_representatives": {**diagnostics, "raw_file": str(path)}},
    }
