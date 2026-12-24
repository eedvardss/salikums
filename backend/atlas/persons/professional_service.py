"""Source-qualified professional facts. Name/company overlaps are candidates only."""

import re

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import all_like, search_text
from .presentation import PersonNotFound, parse_reference
from .search import searchable


class ProfessionalNotFound(Exception):
    pass


SHOWN_COMPANIES = 5
REFERENCE = re.compile(
    r"(?:bis:(?:specialist|inspector|energy)|lzra:auditor|lmb:surveyor|vid:accountant|lad:livestock):[^\s/\\]{1,150}"
)
_PROVENANCE = "source_url,source_updated_at,acquired_at"
# Per-profile collections: (columns, order, FROM clause).
_COLLECTIONS = {
    "credentials": (
        (
            "id,scope_number,scope,status,issued_on,issuer_name,issuer_registration_number,certificate_status,"
            f"certificate_issued_on,valid_until,{_PROVENANCE}"
        ),
        "scope_number NULLS LAST,id",
        "professional_credentials",
    ),
    "affiliations": (
        (
            "a.id,a.employer_name,a.employer_country,a.employer_registration_number,a.company_registration_number,"
            "(c.registration_number IS NOT NULL) AS company_available,a.scope_number,a.scope,a.started_on,a.ended_on,"
            "a.source_url,a.source_updated_at,a.acquired_at"
        ),
        "a.started_on DESC NULLS LAST,a.id",
        "professional_affiliations a LEFT JOIN companies c ON c.registration_number=a.company_registration_number",
    ),
    "status_history": (
        f"id,kind,scope_number,scope,status,changed_on,decision_on,{_PROVENANCE}",
        "changed_on DESC NULLS LAST,id",
        "professional_status_history",
    ),
}
PROFILE_COLUMNS = """p.reference,p.kind,p.source_id,p.name,p.status,p.issued_on,p.ended_on,
    p.source_url,p.source_updated_at,p.acquired_at"""


def available(conn):
    return conn.execute(
        text("SELECT to_regclass('professional_profiles') IS NOT NULL")
    ).scalar_one()


def bounds(limit, offset):
    if not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError("Invalid professional pagination")


def search_professionals(q, limit=20, offset=0):
    bounds(limit, offset)
    if len(q or "") > 200:
        raise ValueError("Search query too long")
    result = {"items": [], "total": 0, "limit": limit, "offset": offset}
    q = search_text(q).strip()
    if len(q) < 3 or not searchable(q):
        return result
    words = q.split()
    params = {
        "limit": limit,
        "offset": offset,
        "exact": [" ".join(words), " ".join(reversed(words))],
    }
    where = all_like("p.search_key", words, "q", params)
    with engine().connect() as conn:
        if not available(conn):
            return result
        result["total"] = conn.execute(
            text(f"SELECT count(*) FROM professional_profiles p WHERE {where}"), params
        ).scalar_one()
        result["items"] = [
            dict(row)
            for row in conn.execute(
                text(f"""
            SELECT {PROFILE_COLUMNS} FROM professional_profiles p WHERE {where}
            ORDER BY p.search_key=ANY(:exact) DESC,p.search_key,p.reference
            LIMIT :limit OFFSET :offset"""),
                params,
            ).mappings()
        ]
    return result


def professional_matches(conn, resolved_ref, limit=20, offset=0):
    bounds(limit, offset)
    result = {"items": [], "total": 0, "limit": limit, "offset": offset}
    if not available(conn):
        return result
    # Exact, accent-preserving name AND explicit legal registration-number link.
    # Professional employment is not proof of the same person as a UR role.
    matching = """SELECT DISTINCT p.reference,a.company_registration_number
        FROM professional_profiles p JOIN professional_affiliations a ON a.profile_reference=p.reference
        JOIN atlas_private.person_evidence e ON e.company_number=a.company_registration_number
            AND p.name_keys && e.name_keys
        WHERE e.resolved_ref=:resolved_ref"""
    params = {"resolved_ref": resolved_ref, "limit": limit, "offset": offset}
    result["total"] = conn.execute(
        text(f"SELECT count(DISTINCT reference) FROM ({matching}) m"), params
    ).scalar_one()
    profiles = (
        conn.execute(
            text(f"""WITH matching AS ({matching})
        SELECT {PROFILE_COLUMNS} FROM professional_profiles p
        WHERE p.reference IN (SELECT reference FROM matching)
        ORDER BY p.kind,p.name,p.reference LIMIT :limit OFFSET :offset"""),
            params,
        )
        .mappings()
        .all()
    )
    if not profiles:
        return result
    # One query for every listed profile: its shared-company count and first companies.
    companies = (
        conn.execute(
            text(f"""WITH matching AS ({matching}), ranked AS (
            SELECT m.reference, c.registration_number, c.name,
                count(*) OVER (PARTITION BY m.reference) AS company_count,
                row_number() OVER (PARTITION BY m.reference ORDER BY c.name, c.registration_number) AS position
            FROM matching m LEFT JOIN companies c ON c.registration_number=m.company_registration_number
            WHERE m.reference=ANY(:references))
            SELECT * FROM ranked WHERE position<=:shown ORDER BY reference, position"""),
            {**params, "references": [p["reference"] for p in profiles], "shown": SHOWN_COMPANIES},
        )
        .mappings()
        .all()
    )
    for profile in profiles:
        rows = [row for row in companies if row["reference"] == profile["reference"]]
        result["items"].append(
            {
                **dict(profile),
                "match_status": "candidate",
                "evidence": ["exact_name", "shared_company"],
                "shared_company_count": rows[0]["company_count"] if rows else 0,
                "companies": [
                    {"registration_number": row["registration_number"], "name": row["name"]}
                    for row in rows
                    if row["registration_number"] is not None
                ],
            }
        )
    return result


def get_professional_matches(reference, limit=20, offset=0):
    parse_reference(reference)
    with engine().connect() as conn:
        seed = conn.execute(
            text("SELECT resolved_ref FROM atlas_private.person_evidence WHERE reference=:ref"),
            {"ref": reference},
        ).scalar_one_or_none()
        if seed is None:
            raise PersonNotFound(reference)
        return professional_matches(conn, seed, limit, offset)


def get_professional(
    reference, limit=50, affiliation_offset=0, credential_offset=0, history_offset=0
):
    for offset in (affiliation_offset, credential_offset, history_offset):
        bounds(limit, offset)
    if len(reference) > 200 or not REFERENCE.fullmatch(reference):
        raise ProfessionalNotFound(reference)
    with engine().connect() as conn:
        if not available(conn):
            raise ProfessionalNotFound(reference)
        profile = (
            conn.execute(
                text(
                    f"SELECT {PROFILE_COLUMNS} FROM professional_profiles p WHERE p.reference=:ref"
                ),
                {"ref": reference},
            )
            .mappings()
            .first()
        )
        if not profile:
            raise ProfessionalNotFound(reference)
        result = {"profile": dict(profile)}
        offsets = {
            "credentials": credential_offset,
            "affiliations": affiliation_offset,
            "status_history": history_offset,
        }
        for key, (columns, order, source) in _COLLECTIONS.items():
            params = {"ref": reference, "limit": limit, "offset": offsets[key]}
            total = conn.execute(
                text(f"SELECT count(*) FROM professional_{key} WHERE profile_reference=:ref"),
                params,
            ).scalar_one()
            rows = conn.execute(
                text(f"""SELECT {columns} FROM {source} WHERE profile_reference=:ref
                    ORDER BY {order} LIMIT :limit OFFSET :offset"""),
                params,
            ).mappings()
            result[key] = {
                "items": [dict(row) for row in rows],
                "total": total,
                "limit": limit,
                "offset": offsets[key],
            }
        return result
