"""Sanctions screening as served by the API: company and person sanctions pages.

Reads the published lists (``atlas.sanctions_store``) and the company's UR
records, screens them (``atlas.sanctions_matching``) and shapes the responses
of ``/companies/{id}/sanctions`` and the person page. Match keys and name
normalisation live in ``atlas.sanctions_names``.

The names other modules and tests have always imported from ``atlas.sanctions``
are re-exported here.
"""

from collections import defaultdict

from sqlalchemy import text

from .db import engine
from .publication import person_publication_enabled, require_publication
from .sanctions_matching import (
    PERSON_TABLES,
    assess,
    birth_code,
    company_subjects,
    entry_view,
    evidence,
    iso_or_none,
    latvian,
    listed_births,
    screen,
    subject_keys,
    summary,
)
from .sanctions_names import canonical, entity_key, entry_keys, fold_tokens, person_keys
from .sanctions_sources import SOURCES
from .sanctions_store import (
    SanctionsSnapshotError,
    ensure_schema,
    publish_source,
    validate,
)

__all__ = [
    "SanctionsSnapshotError",
    "assess",
    "birth_code",
    "canonical",
    "checked_sources",
    "company_sanctions",
    "company_subjects",
    "ensure_schema",
    "entity_key",
    "entry_keys",
    "evidence",
    "fold_tokens",
    "latvian",
    "listed_births",
    "load_inputs",
    "person_keys",
    "person_page",
    "person_sanctions",
    "publish_source",
    "screen",
    "screen_companies",
    "subject_keys",
    "summary",
    "tables_available",
    "validate",
]

NOTES = [
    (
        "Vārda sakritība nav identitātes apstiprinājums. Salīdzini sankciju ieraksta datus "
        "oficiālajā avotā."
    ),
    (
        "Atbilstību neesamība neapliecina, ka uzņēmums vai tā personas nav sankciju subjekti "
        "vai to kontrolē. Netiek pārbaudītas netiešas īpašumtiesību ķēdes."
    ),
]
WITHHELD_NOTE = (
    "Sarakstos ir {count} ieraksts(-i) par fiziskām personām, kas saistītas ar šo uzņēmumu. "
    "Personu dati šajā versijā netiek publicēti; pārbaudi oficiālajā avotā."
)
PERSON_NOTES = [
    (
        "Personas lapā rādām tikai Uzņēmumu reģistra sankciju risku datu ierakstus, kuros UR "
        "pats šo personu saistījis ar uzņēmumu. Vārda sakritības ar sankciju sarakstiem šeit "
        "netiek rādītas."
    ),
]


# --- Stored lists -------------------------------------------------------------------


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('sanctions_keys') IS NOT NULL "
                "AND to_regclass('sanctions_sources') IS NOT NULL"
            )
        ).scalar()
    )


def checked_sources(conn):
    """The published list versions, in registry order."""
    rows = conn.execute(
        text("""SELECT source_key, title, short_title, publisher, list_url, licence, licence_url, version,
            source_published_at, acquired_at, entry_count FROM sanctions_sources""")
    ).mappings()
    order = list(SOURCES)
    return sorted(
        (
            {
                "key": row["source_key"],
                "title": row["title"],
                "short_title": row["short_title"],
                "publisher": row["publisher"],
                "url": row["list_url"],
                "licence": row["licence"],
                "licence_url": row["licence_url"],
                "version": row["version"],
                "published_at": iso_or_none(row["source_published_at"]),
                "acquired_at": iso_or_none(row["acquired_at"]),
                "entries": row["entry_count"],
            }
            for row in rows
        ),
        key=lambda s: order.index(s["key"]) if s["key"] in order else len(order),
    )


# --- Company screening --------------------------------------------------------------


def load_inputs(conn, numbers):
    """{registration number: (names, former names, role records, masked codes)}."""
    inputs = _company_names(conn, numbers)
    _add_role_records(conn, inputs)
    if inputs and conn.execute(
        text("SELECT to_regclass('atlas_private.person_evidence')")
    ).scalar():
        _add_masked_codes(conn, inputs)
    return inputs


def _company_names(conn, numbers):
    """{registration number: (names, [], {}, {})} for the companies that exist."""
    inputs = {}
    for row in conn.execute(
        text("""SELECT registration_number, name, data->>'name_in_quotes' AS quoted FROM companies
            WHERE registration_number = ANY(:numbers)"""),
        {"numbers": numbers},
    ).mappings():
        names = list(dict.fromkeys(filter(None, (row["name"], row["quoted"]))))
        inputs[row["registration_number"]] = (names, [], defaultdict(list), {})
    return inputs


def _add_role_records(conn, inputs):
    """Fill in each company's former names and UR role-table records."""
    for record in conn.execute(
        text("""SELECT company_number, table_name, data FROM source_records
            WHERE company_number = ANY(:numbers) AND table_name = ANY(:tables)
            ORDER BY company_number, table_name, source_id"""),
        {"numbers": list(inputs), "tables": [*PERSON_TABLES, "register_name_history"]},
    ).mappings():
        _, former, records, _ = inputs[record["company_number"]]
        if record["table_name"] == "register_name_history":
            if record["data"].get("name") and record["data"]["name"] not in former:
                former.append(record["data"]["name"])
        else:
            records[record["table_name"]].append(record["data"])


def _add_masked_codes(conn, inputs):
    """Fill in the masked personal codes held in the private identity evidence."""
    for row in conn.execute(
        text("""SELECT company_number, table_name, source_id, masked_code
            FROM atlas_private.person_evidence
            WHERE company_number = ANY(:numbers) AND masked_code IS NOT NULL"""),
        {"numbers": list(inputs)},
    ).mappings():
        inputs[row["company_number"]][3][(row["table_name"], row["source_id"])] = (
            row["masked_code"]
        )


def screen_companies(conn, numbers):
    """{registration number: {matches, counts}} for existing companies; None if not imported."""
    if not tables_available(conn):
        return None
    results = {}
    persons = person_publication_enabled()
    for number, (names, former, records, codes) in load_inputs(
        conn, list(numbers)
    ).items():
        matches, hidden = screen(
            conn, company_subjects(number, names, former, records, codes, persons)
        )
        withheld = 0
        if not persons:
            # The company's own UR register link can point at a natural person (e.g. a sanctioned
            # beneficial owner); without person approval that entry is counted, never shown.
            kept = [m for m in matches if m["entry"]["subject_type"] != "person"]
            withheld, matches = len(matches) - len(kept), kept
        results[number] = {
            "matches": matches,
            "counts": summary(matches, hidden, withheld),
        }
    return results


def company_sanctions(registration_number):
    """Screening of one company and its UR role holders against every imported list.

    Without person approval only the company and its organisation role holders
    are screened, so no natural person appears.
    """
    require_publication()
    result = {
        "available": False,
        "registration_number": registration_number,
        "checked": [],
        "matches": [],
        "counts": summary([]),
        "notes": NOTES,
    }
    with engine().connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM companies WHERE registration_number = :reg"),
            {"reg": registration_number},
        ).first()
        if exists is None:
            from .services import CompanyNotFound

            raise CompanyNotFound(registration_number)
        screened = screen_companies(conn, [registration_number])
        if screened is None:
            return result
        checked = checked_sources(conn)
    screening = screened[registration_number]
    withheld = screening["counts"]["withheld"]
    notes = NOTES + [WITHHELD_NOTE.format(count=withheld)] if withheld else NOTES
    return {
        **result,
        "available": True,
        "checked": checked,
        **screening,
        "notes": notes,
    }


# --- Person page --------------------------------------------------------------------


def person_sanctions(conn, occurrences):
    """UR-recorded sanctions links for one person's register occurrences.

    Only the UR sanctions-risk dataset, which itself links a sanctioned person to
    a company role, is used, and the person's name in that company must match.
    Name-only list matches are never attached to a person page.
    """
    if not tables_available(conn):
        return None
    by_company = defaultdict(set)
    for company, name in occurrences:
        by_company[company].update(
            key for kind, key in person_keys(name) if kind == "name_full"
        )
    rows = conn.execute(
        text("""SELECT k.key, e.* FROM sanctions_keys k JOIN sanctions_entries e ON e.id = k.entry
            WHERE k.key = ANY(:keys) AND e.subject_type = 'person' AND k.source_key = 'lv_ur'
            ORDER BY e.listed_on, e.id"""),
        {"keys": [f"u:{company}" for company in by_company]},
    ).mappings()
    return [
        {"strength": "register_link", "level": "confirmed", "entry": entry_view(row)}
        for row in rows
        if _same_person(by_company[row["key"][2:]], row["name"])
    ]


def _same_person(company_keys, listed_name):
    """The listed name has a full-name key among the person's names in that company."""
    return any(
        key in company_keys
        for kind, key in person_keys(listed_name)
        if kind == "name_full"
    )


def person_page(reference):
    """UR-recorded sanctions links for a person page (every occurrence of the resolved person)."""
    from .people import PersonNotFound, parse_reference

    require_publication(person=True)
    parse_reference(reference)
    result = {
        "available": False,
        "reference": reference,
        "items": [],
        "checked": [],
        "notes": PERSON_NOTES,
    }
    with engine().connect() as conn:
        if not conn.execute(
            text("SELECT to_regclass('atlas_private.person_evidence')")
        ).scalar():
            raise PersonNotFound(reference)
        occurrences = conn.execute(
            text("""SELECT company_number, source_name FROM atlas_private.person_evidence
                WHERE resolved_ref = (SELECT resolved_ref FROM atlas_private.person_evidence
                    WHERE reference = :reference)"""),
            {"reference": reference},
        ).all()
        if not occurrences:
            raise PersonNotFound(reference)
        if not tables_available(conn):
            return result
        items = person_sanctions(conn, [tuple(row) for row in occurrences])
        checked = checked_sources(conn)
    return {**result, "available": True, "items": items, "checked": checked}
