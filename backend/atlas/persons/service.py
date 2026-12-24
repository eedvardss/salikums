"""Public business roles resolved using private source evidence, shared by REST/MCP."""

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import clean, number
from .enrichment import company_enrichment, role_dates
from .presentation import (
    PERSON_TABLES,
    PersonNotFound,
    display_name,
    parse_reference,
    person_reference,
)
from .professional_service import professional_matches

COMPANY_COLUMNS = ("registration_number", "name", "status", "address", "registered_on")
CANDIDATE_PAGE = 20
ROLE_ORDER = {table: position for position, table in enumerate(PERSON_TABLES)}
SOURCE_TABLES = (*PERSON_TABLES, "register_name_history", "reorganizations", "equity_capitals")


def public_role(table, record, aliases):
    return {
        "id": str(record["id"]),
        "source_kind": table,
        **role_dates(record),
        "name": display_name(record, aliases),
        "position": clean(record.get("position")),
        "representation": clean(record.get("rights_of_representation_type")),
        "since": clean(record.get("date_from") or record.get("registered_on")),
        "shares": number(record.get("number_of_shares")),
        "nominal_value": number(record.get("share_nominal_value")),
        "currency": clean(record.get("share_currency")),
        "nationality": clean(record.get("nationality")),
        "votes": number(record.get("votes")),
        "updated_at": clean(record.get("last_modified_at")),
        "raw": {
            key: record[key]
            for key in ("representation_with_at_least", "residence")
            if record.get(key) is not None
        },
    }


# Every occurrence in one resolved group, joined back to its public source row.
_GROUP_ROLES = """SELECT s.company_number,s.table_name,s.source_id,s.data
    FROM atlas_private.person_evidence e JOIN source_records s
    ON s.company_number=e.company_number AND s.table_name=e.table_name AND s.source_id=e.source_id
    WHERE e.resolved_ref=:resolved_ref"""
# Same-name suggestions: known contradictory identifiers are excluded rather than suggested.
_CANDIDATE_MATCH = """e.name_keys && CAST(:name_keys AS text[]) AND e.resolved_ref<>:resolved_ref
    AND e.resolution_reason<>'manual_separation'
    AND NOT (e.masked_code IS NOT NULL AND CAST(:mask AS text) IS NOT NULL AND e.masked_code<>:mask)
    AND NOT (e.birth_month IS NOT NULL AND CAST(:birth AS text) IS NOT NULL AND e.birth_month<>:birth)"""


def _candidates(conn, identity, offset):
    """Same-name suggestions are a separate collection, NEVER part of totals or graph."""
    params = {
        "resolved_ref": identity["resolved_ref"],
        "name_keys": identity["name_keys"],
        "mask": identity["masked_code"],
        "birth": identity["birth_month"],
        "offset": offset,
        "limit": CANDIDATE_PAGE,
    }
    total = conn.execute(
        text(
            f"SELECT count(DISTINCT e.resolved_ref) FROM atlas_private.person_evidence e WHERE {_CANDIDATE_MATCH}"
        ),
        params,
    ).scalar_one()
    items = conn.execute(
        text(f"""SELECT e.resolved_ref AS reference,min(e.display_name) AS name,
            count(DISTINCT e.company_number) AS company_count,min(c.name) AS company_name
            FROM atlas_private.person_evidence e JOIN companies c ON c.registration_number=e.company_number
            WHERE {_CANDIDATE_MATCH}
            GROUP BY e.resolved_ref ORDER BY e.resolved_ref LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return {
        "total": total,
        "items": [dict(c) for c in items],
        "limit": CANDIDATE_PAGE,
        "offset": offset,
    }


def _associations(rows, enrichment, origin, display_name):
    """Group role rows by company, origin company first, in a stable role order."""
    associations = {}
    for row in rows:
        reg = row["registration_number"]
        entry = associations.setdefault(
            reg,
            {
                "company": {key: row[key] for key in COMPANY_COLUMNS},
                "is_origin": reg == origin,
                "roles": [],
                "history": enrichment[reg]["history"],
            },
        )
        role = public_role(row["table_name"], row["data"], {})
        role["name"] = display_name
        role["ownership_percent"] = (
            enrichment[reg]["ownership"].get(role["id"])
            if role["source_kind"] == "members"
            else None
        )
        entry["roles"].append(role)
    for entry in associations.values():
        entry["roles"].sort(key=lambda r: (ROLE_ORDER[r["source_kind"]], r["since"] or "", r["id"]))
    return list(associations.values())


def _role_occurrence(conn, table, company, source_id):
    """The source row a reference points to, with its company; None when it does not exist."""
    return (
        conn.execute(
            text("""SELECT s.data,c.registration_number,c.name,c.status,c.address,c.registered_on
            FROM source_records s JOIN companies c ON c.registration_number=s.company_number
            WHERE s.table_name=:table AND s.company_number=:company AND s.source_id=:source_id"""),
            {"table": table, "company": company, "source_id": source_id},
        )
        .mappings()
        .first()
    )


def _identity(conn, reference):
    """The resolved group of one occurrence, with the evidence that separates namesakes."""
    return (
        conn.execute(
            text("""SELECT resolved_ref,display_name,match_method,name_keys,masked_code,birth_month
                    FROM atlas_private.person_evidence WHERE reference=:reference"""),
            {"reference": reference},
        )
        .mappings()
        .first()
    )


def _group_totals(conn, resolved_ref):
    row = (
        conn.execute(
            text(f"""WITH matching AS ({_GROUP_ROLES})
            SELECT count(*) AS role_count,count(DISTINCT c.registration_number) AS company_count,
            count(DISTINCT c.registration_number) FILTER (WHERE c.status='active') AS active_company_count
            FROM matching m JOIN companies c ON c.registration_number=m.company_number"""),
            {"resolved_ref": resolved_ref},
        )
        .mappings()
        .one()
    )
    return dict(row)


def _company_page_roles(conn, resolved_ref, origin, limit, offset):
    """Every role in one page of the group's companies: the origin first, then active ones by name."""
    return (
        conn.execute(
            text(f"""WITH matching AS MATERIALIZED ({_GROUP_ROLES}), selected_companies AS (
            SELECT c.registration_number,c.name,c.status,c.address,c.registered_on
            FROM companies c WHERE c.registration_number IN (SELECT company_number FROM matching)
            ORDER BY c.registration_number=:company DESC,c.status='active' DESC,c.name,c.registration_number
            LIMIT :limit OFFSET :offset)
            SELECT c.*,m.table_name,m.source_id,m.data FROM selected_companies c
            JOIN matching m ON m.company_number=c.registration_number
            ORDER BY c.registration_number=:company DESC,c.status='active' DESC,c.name,c.registration_number,
                m.table_name,m.source_id"""),
            {"resolved_ref": resolved_ref, "company": origin, "limit": limit, "offset": offset},
        )
        .mappings()
        .all()
    )


def get_person(reference, limit=20, offset=0, candidate_offset=0):
    table, company, source_id = parse_reference(reference)
    limit = max(1, min(int(limit), 50))
    offset = max(0, min(int(offset), 10000))
    candidate_offset = max(0, min(int(candidate_offset), 10000))
    with engine().connect() as conn:
        occurrence = _role_occurrence(conn, table, company, source_id)
        if not occurrence or not person_reference(table, company, occurrence["data"]):
            raise PersonNotFound(reference)
        identity = _identity(conn, reference)
        if not identity:
            raise PersonNotFound(reference)
        resolved_ref = identity["resolved_ref"]
        totals = _group_totals(conn, resolved_ref)
        roles = _company_page_roles(conn, resolved_ref, company, limit, offset)
        enrichment = company_enrichment(
            conn, list(dict.fromkeys(r["registration_number"] for r in roles))
        )
        candidates = _candidates(conn, identity, candidate_offset)
        snapshot = (
            conn.execute(text("SELECT observed_at,sources FROM snapshots WHERE id=1"))
            .mappings()
            .one()
        )
        professional = professional_matches(conn, resolved_ref)
    return {
        "reference": reference,
        "name": identity["display_name"],
        "match_method": identity["match_method"],
        "origin_company": {key: occurrence[key] for key in COMPANY_COLUMNS},
        **totals,
        "associations": _associations(roles, enrichment, company, identity["display_name"]),
        "limit": limit,
        "offset": offset,
        "candidates": candidates,
        "professional_matches": professional,
        "snapshot_at": snapshot["observed_at"].isoformat(),
        "sources": [s for s in snapshot["sources"] if s["name"] in SOURCE_TABLES],
    }
