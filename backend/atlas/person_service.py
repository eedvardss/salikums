"""Public business roles resolved using private source evidence, shared by REST/MCP."""
from sqlalchemy import text
from .db import engine
from .domain import clean, number
from .people import display_name, name_aliases, name_key, person_reference
from .person_lookup import PERSON_NAME_SQL, PERSON_PREDICATE, PersonNotFound, parse_reference, lookup_name
from .professional_service import professional_matches
from .person_enrichment import company_enrichment, role_dates


def person_spellings(seed, records):
    aliases = name_aliases(records)
    name = display_name(seed, aliases)
    spellings = {lookup_name(seed.get("name")), lookup_name(name)}
    for row in [seed, *records]:
        first, last = clean(row.get("forename")), clean(row.get("surname"))
        if first and last and name_key(f"{first} {last}") == name_key(name):
            spellings.update((lookup_name(f"{first} {last}"), lookup_name(f"{last} {first}")))
    spellings.discard("")
    return name, sorted(spellings)


def public_role(table, record, aliases):
    return {
        "id": str(record["id"]), "source_kind": table, **role_dates(record),
        "name": display_name(record, aliases), "position": clean(record.get("position")),
        "representation": clean(record.get("rights_of_representation_type")),
        "since": clean(record.get("date_from") or record.get("registered_on")),
        "shares": number(record.get("number_of_shares")), "nominal_value": number(record.get("share_nominal_value")),
        "currency": clean(record.get("share_currency")), "nationality": clean(record.get("nationality")),
        "votes": number(record.get("votes")), "updated_at": clean(record.get("last_modified_at")),
        "raw": {key: record[key] for key in ("representation_with_at_least", "residence") if record.get(key) is not None},
    }


def get_person(reference, limit=20, offset=0, candidate_offset=0):
    table, company, source_id = parse_reference(reference)
    limit = max(1, min(int(limit), 50))
    offset = max(0, min(int(offset), 10000))
    candidate_offset = max(0, min(int(candidate_offset), 10000))
    with engine().connect() as conn:
        seed_row = conn.execute(text("""SELECT s.data,c.registration_number,c.name,c.status,c.address,c.registered_on
            FROM source_records s JOIN companies c ON c.registration_number=s.company_number
            WHERE s.table_name=:table AND s.company_number=:company AND s.source_id=:source_id"""),
            {"table": table, "company": company, "source_id": source_id}).mappings().first()
        if not seed_row or not person_reference(table, company, seed_row["data"]):
            raise PersonNotFound(reference)
        seed = conn.execute(text("SELECT * FROM atlas_private.person_evidence WHERE reference=:reference"),
                            {"reference":reference}).mappings().first()
        if not seed:
            raise PersonNotFound(reference)
        matching = """SELECT s.company_number,s.table_name,s.source_id,s.data
            FROM atlas_private.person_evidence e JOIN source_records s
            ON s.company_number=e.company_number AND s.table_name=e.table_name AND s.source_id=e.source_id
            WHERE e.resolved_ref=:resolved_ref"""
        params = {"resolved_ref":seed["resolved_ref"], "company":company,"limit":limit,"offset":offset}
        totals = conn.execute(text(f"""WITH matching AS ({matching})
            SELECT count(*) AS role_count,count(DISTINCT c.registration_number) AS company_count,
            count(DISTINCT c.registration_number) FILTER (WHERE c.status='active') AS active_company_count
            FROM matching m JOIN companies c ON c.registration_number=m.company_number"""), params).mappings().one()
        rows = conn.execute(text(f"""WITH matching AS MATERIALIZED ({matching}), selected_companies AS (
            SELECT c.registration_number,c.name,c.status,c.address,c.registered_on
            FROM companies c WHERE c.registration_number IN (SELECT company_number FROM matching)
            ORDER BY c.registration_number=:company DESC,c.status='active' DESC,c.name,c.registration_number
            LIMIT :limit OFFSET :offset)
            SELECT c.*,m.table_name,m.source_id,m.data FROM selected_companies c
            JOIN matching m ON m.company_number=c.registration_number
            ORDER BY c.registration_number=:company DESC,c.status='active' DESC,c.name,c.registration_number,m.table_name,m.source_id"""), params).mappings().all()
        enrichment = company_enrichment(conn, list(dict.fromkeys(r['registration_number'] for r in rows)))
        # Same-name suggestions are a separate collection, NEVER part of totals or graph.
        # Known contradictory identifiers are excluded rather than suggested.
        candidate_match = """e.name_keys && CAST(:name_keys AS text[]) AND e.resolved_ref<>:resolved_ref
            AND e.resolution_reason<>'manual_separation'
            AND NOT (e.masked_code IS NOT NULL AND CAST(:mask AS text) IS NOT NULL AND e.masked_code<>:mask)
            AND NOT (e.birth_month IS NOT NULL AND CAST(:birth AS text) IS NOT NULL AND e.birth_month<>:birth)"""
        candidate_params = {**params, 'name_keys':seed['name_keys'], 'mask':seed['masked_code'],
                            'birth':seed['birth_month'], 'candidate_offset':candidate_offset}
        candidate_total = conn.execute(text(f"SELECT count(DISTINCT e.resolved_ref) FROM atlas_private.person_evidence e WHERE {candidate_match}"), candidate_params).scalar_one()
        candidates = conn.execute(text(f"""SELECT e.resolved_ref AS reference,min(e.display_name) AS name,
            count(DISTINCT e.company_number) AS company_count,min(c.name) AS company_name
            FROM atlas_private.person_evidence e JOIN companies c ON c.registration_number=e.company_number WHERE {candidate_match}
            GROUP BY e.resolved_ref ORDER BY e.resolved_ref LIMIT 20 OFFSET :candidate_offset"""), candidate_params).mappings().all()
        snapshot = conn.execute(text("SELECT observed_at,sources FROM snapshots WHERE id=1")).mappings().one()
        professional = professional_matches(conn, seed['resolved_ref'])
    associations = {}
    role_order = {"officers": 0, "members": 1, "stockholders": 2, "beneficial_owners": 3}
    for row in rows:
        reg = row["registration_number"]
        entry = associations.setdefault(reg, {
            "company": {key: row[key] for key in ("registration_number", "name", "status", "address", "registered_on")},
            "is_origin": reg == company, "roles": [], "history": enrichment[reg]["history"],
        })
        role = public_role(row["table_name"], row["data"], {})
        role['name'] = seed['display_name']
        role['ownership_percent'] = enrichment[reg]['ownership'].get(role['id']) if role['source_kind'] == 'members' else None
        entry["roles"].append(role)
    for entry in associations.values():
        entry["roles"].sort(key=lambda r: (role_order[r["source_kind"]], r["since"] or "", r["id"]))
    return {
        "reference": reference, "name": seed['display_name'], "match_method": seed['match_method'],
        "origin_company": {key: seed_row[key] for key in ("registration_number", "name", "status", "address", "registered_on")},
        **dict(totals), "associations": list(associations.values()), "limit": limit, "offset": offset,
        "candidates": {"total":candidate_total,"items":[dict(c) for c in candidates],"limit":20,"offset":candidate_offset},
        "professional_matches": professional,
        "snapshot_at": snapshot["observed_at"].isoformat(),
        "sources": [s for s in snapshot["sources"] if s["name"] in ("officers", "members", "stockholders", "beneficial_owners", "register_name_history", "reorganizations", "equity_capitals")],
    }
