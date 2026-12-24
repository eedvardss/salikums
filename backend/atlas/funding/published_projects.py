"""Imported CFLA projects: search, one project's evidence and its money trail."""

import re

from fastapi import HTTPException
from sqlalchemy import text

from ..core.db import engine
from ..core.domain import contains_pattern, public_name_sql
from .projects import evidence_source


def ready(conn):
    if not conn.execute(text("SELECT to_regclass('funding_projects')")).scalar():
        raise HTTPException(503, "Finansējuma dati īslaicīgi nav pieejami.")


def unlinked_ready(conn):
    """Unlinked source organisations exist only after an import that retains them."""
    return bool(conn.execute(text("SELECT to_regclass('funding_unlinked_participants')")).scalar())


# The largest CFLA project lists 171 such organisations; the total is always returned.
UNLINKED_LIMIT = 250
ROLE_ORDER = "CASE role WHEN 'recipient' THEN 0 WHEN 'partner' THEN 1 ELSE 2 END"


def unlinked_participants(conn, reference):
    """Exact identifier/name pairs as published, with their roles in this project."""
    params = {"id": reference, "limit": UNLINKED_LIMIT}
    rows = conn.execute(
        text(f"""SELECT identifier, name, array_agg(role ORDER BY {ROLE_ORDER}) AS roles
            FROM funding_unlinked_participants WHERE project_id=:id
            GROUP BY identifier, name
            ORDER BY min({ROLE_ORDER}), name NULLS LAST, identifier LIMIT :limit"""),
        params,
    ).mappings()
    total = conn.execute(
        text("""SELECT count(*) FROM (SELECT DISTINCT identifier, name
            FROM funding_unlinked_participants WHERE project_id=:id) u"""),
        params,
    ).scalar_one()
    return [dict(r) for r in rows], total


def matched_source_entity(conn, identifier):
    names = (
        conn.execute(
            text("""SELECT name FROM funding_unlinked_participants WHERE identifier=:identifier
            GROUP BY name ORDER BY count(*) DESC, name NULLS LAST LIMIT 20"""),
            {"identifier": identifier},
        )
        .scalars()
        .all()
    )
    if not names:
        return None
    published = [n for n in names if n]
    return {
        "identifier": identifier,
        "name": published[0] if published else None,
        "names": published,
    }


def _matches_text(params, query):
    """SQL condition: the query occurs in the project's own text or names one of its companies."""
    params.update(q=contains_pattern(query), reg=query)
    # Uncorrelated IN (not EXISTS under OR): matching companies are found once
    # through their trigram index instead of once per project row.
    return """(p.search_text LIKE :q ESCAPE '\\' OR p.id IN (
            SELECT fp.project_id FROM funding_participants fp
            JOIN companies c ON c.registration_number=fp.company_number
            WHERE c.search_name LIKE :q ESCAPE '\\' OR c.registration_number=:reg))"""


def _names_company(role, has_unlinked):
    """SQL condition: the project lists the exact number `:company`, optionally in one role."""
    role_filter = " AND role=:role" if role else ""
    # The same exact identifier also finds organisations absent from our company copy.
    unlinked_projects = (
        " UNION ALL SELECT project_id FROM funding_unlinked_participants"
        f" WHERE identifier=:company{role_filter}"
        if has_unlinked
        else ""
    )
    return (
        "p.id IN (SELECT project_id FROM funding_participants"
        f" WHERE company_number=:company{role_filter}{unlinked_projects})"
    )


def _project_page(conn, where, params, has_unlinked):
    """One page of projects, newest update first, with the roles `:company` holds in each."""
    unlinked_roles = (
        " UNION SELECT role FROM funding_unlinked_participants WHERE project_id=p.id AND identifier=:company"
        if has_unlinked
        else ""
    )
    rows = conn.execute(
        text(f"""SELECT p.data, ARRAY(SELECT role FROM funding_participants
                WHERE project_id=p.id AND company_number=:company{unlinked_roles}) AS roles
            FROM funding_projects p WHERE {where}
            ORDER BY p.data->>'updated_at' DESC NULLS LAST,p.id LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return [{**r["data"], "roles": r["roles"]} for r in rows]


def _matched_company(conn, company):
    row = (
        conn.execute(
            text(f"""SELECT registration_number,{public_name_sql()} AS name FROM companies
                WHERE registration_number=:company"""),
            {"company": company},
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def search(q="", program="", company="", role="", limit=20, offset=0):
    q = q.strip()
    if not company and re.fullmatch(r"[0-9]{11}", q):
        company, q = q, ""
    params = {"limit": limit, "offset": offset, "company": company, "role": role}
    conditions = []
    if q:
        conditions.append(_matches_text(params, q))
    if program:
        conditions.append("p.program=:program")
        params["program"] = program
    with engine().connect() as conn:
        ready(conn)
        unlinked_available = unlinked_ready(conn)
        has_unlinked = bool(company) and unlinked_available
        if company:
            conditions.append(_names_company(role, has_unlinked))
        where = " AND ".join(conditions) or "TRUE"
        total = conn.execute(
            text(f"SELECT count(*) FROM funding_projects p WHERE {where}"), params
        ).scalar_one()
        items = _project_page(conn, where, params, has_unlinked)
        matched_company = _matched_company(conn, company) if company else None
        source_entity = (
            matched_source_entity(conn, company) if has_unlinked and not matched_company else None
        )
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "matched_company": matched_company,
        # The publisher's own identifier/name for an organisation absent from our company copy.
        "matched_source_entity": source_entity,
        # False: the import predates retained unlinked organisations.
        "unlinked_available": unlinked_available,
    }


def _project(conn, reference):
    project = conn.execute(
        text("SELECT data FROM funding_projects WHERE id=:id"), {"id": reference}
    ).scalar()
    if not project:
        raise HTTPException(404, "Projekts nav atrasts.")
    return project


def _contract_count(conn, reference):
    return conn.execute(
        text("SELECT count(*) FROM funding_contracts WHERE project_id=:id"), {"id": reference}
    ).scalar_one()


def _participating_companies(conn, reference, limit, offset):
    """(total, one page) of linked companies with their roles, recipients first."""
    total = conn.execute(
        text("""SELECT count(DISTINCT f.company_number) FROM funding_participants f
            JOIN companies c ON c.registration_number=f.company_number WHERE f.project_id=:id"""),
        {"id": reference},
    ).scalar_one()
    rows = conn.execute(
        text(f"""
            SELECT f.company_number AS registration_number, {public_name_sql("c")} AS name,
              array_agg(DISTINCT f.role ORDER BY f.role) AS roles
            FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number
            WHERE f.project_id=:id GROUP BY f.company_number,c.name,c.data
            ORDER BY bool_or(f.role='recipient') DESC,bool_or(f.role='partner') DESC,name,f.company_number
            LIMIT :limit OFFSET :offset"""),
        {"id": reference, "limit": limit, "offset": offset},
    ).mappings()
    return total, [dict(row) for row in rows]


def _payment_period(conn, reference):
    return (
        conn.execute(
            text("""SELECT min(paid_on) AS first,max(paid_on) AS last,count(*) AS count
                FROM funding_payments WHERE project_id=:id"""),
            {"id": reference},
        )
        .mappings()
        .one()
    )


def detail(reference, limit=20, offset=0):
    with engine().connect() as conn:
        ready(conn)
        project = _project(conn, reference)
        params = {"id": reference, "limit": limit, "offset": offset}
        payments = conn.execute(
            text("""SELECT paid_on AS date, amount FROM funding_payments WHERE project_id=:id
                ORDER BY paid_on DESC NULLS LAST,row_id LIMIT :limit OFFSET :offset"""),
            params,
        ).mappings()
        contracts = conn.execute(
            text("""SELECT data FROM funding_contracts WHERE project_id=:id
                ORDER BY data->>'date' DESC NULLS LAST,source_id LIMIT :limit OFFSET :offset"""),
            params,
        ).scalars()
        participants = conn.execute(
            text(f"""SELECT f.company_number AS registration_number, {public_name_sql("c")} AS name,
                    f.role
                FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number
                WHERE project_id=:id AND role!='contractor' ORDER BY role,name"""),
            params,
        ).mappings()
        # None: the import predates retained source organisations (unknown, not empty).
        unlinked, unlinked_total = (
            unlinked_participants(conn, reference) if unlinked_ready(conn) else (None, None)
        )
        return {
            **project,
            "participants": [dict(r) for r in participants],
            "unlinked_participants": unlinked,
            "unlinked_participants_total": unlinked_total,
            "payments": {"items": [dict(r) for r in payments], "total": project["payment_count"]},
            "contracts": {"items": list(contracts), "total": _contract_count(conn, reference)},
            "limit": limit,
            "offset": offset,
        }


def trail(reference, limit=10, offset=0):
    """Exact-ID evidence links; no inferred transfers between participants."""
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '8s'"))
        ready(conn)
        project = _project(conn, reference)
        participant_total, participants = _participating_companies(conn, reference, limit, offset)
        contract_total = _contract_count(conn, reference)
        payments = _payment_period(conn, reference)
    return {
        "project_id": reference,
        "project_number": project["number"],
        "program_label": project["program_label"],
        "fund": project.get("fund"),
        "start": project.get("start"),
        "end": project.get("end"),
        "agreement_signed_on": project.get("agreement_signed_on"),
        "budget": {
            "total_cost": project.get("total_cost"),
            "eu_funding": project.get("eu_funding"),
            "currency": "EUR",
        },
        "payments": {
            "total": payments["count"],
            "amount": project.get("payments_total"),
            "first": payments["first"],
            "last": payments["last"],
            "payee_identified": False,
        },
        "contracts": {"total": contract_total, "amounts_are_payments": False},
        "participants": {
            "items": participants,
            "total": participant_total,
            "limit": limit,
            "offset": offset,
        },
        "sources": {
            "project": project["source_url"],
            "participants": project["source_url"],
            "payments": evidence_source(project["program"], "payments"),
            "contracts": evidence_source(project["program"], "contracts"),
        },
        "snapshot_at": project["snapshot_at"],
        "note": "Projekta budžets, ES līdzfinansējums, līgumu summas un projekta maksājumi nav saskaitāmi. "
        "CFLA maksājumu ieraksti neidentificē katra partnera vai izpildītāja saņemto summu. "
        "Uzņēmumu lomas sasaistītas tikai pēc avota reģistrācijas numura.",
    }
