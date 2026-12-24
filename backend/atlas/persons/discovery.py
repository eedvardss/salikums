"""One bounded directory, grouping uniquely associated professional records for display."""

import unicodedata

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import all_like, search_text
from .professional_service import PROFILE_COLUMNS
from .professional_service import available as professional_available
from .search import (
    SEARCH_NAMES,
    name_orders,
    person_query_words,
    person_summaries,
    searchable,
)

DIRECTORY_ORDER = "sort_name=ANY(:exact_names) DESC,sort_name,name,origin,reference"


def _all_like(expression, words, prefix, params):
    return all_like(expression, words, prefix, params) if words else "FALSE"


# Presentation grouping, never identity resolution: ALL company/name candidates are checked, not
# just this query or result page, and several resolved people stay separate even if one matched.
_PROFESSIONAL_LINKS = """professional_links AS MATERIALIZED (
    SELECT p.reference,min(e.resolved_ref) AS resolved_ref
    FROM matched_professionals p
    JOIN professional_affiliations a ON a.profile_reference=p.reference
    JOIN atlas_private.person_evidence e
      ON e.company_number=a.company_registration_number
     AND p.name_keys && e.name_keys
    GROUP BY p.reference
    HAVING count(DISTINCT e.resolved_ref)=1
       AND NOT bool_or(e.invalid_evidence)
)"""
_PROFESSIONAL_CANDIDATES = f""" UNION
    SELECT n.resolved_ref,'ur',n.name,n.sort_name
    FROM professional_links l JOIN {SEARCH_NAMES} n ON n.resolved_ref=l.resolved_ref
    UNION ALL
    SELECT p.reference,'professional' AS origin,p.name,p.search_key AS sort_name
    FROM matched_professionals p
    WHERE NOT EXISTS (SELECT 1 FROM professional_links l WHERE l.reference=p.reference)
"""
_GROUPED_MATCHES = """grouped.match_count,grouped.kinds FROM page LEFT JOIN LATERAL (
    SELECT count(*) AS match_count,array_agg(DISTINCT p.kind ORDER BY p.kind) AS kinds
    FROM professional_links l JOIN matched_professionals p USING(reference)
    WHERE page.origin='ur' AND l.resolved_ref=page.reference
) grouped ON true"""


def _directory_ctes(q, params, has_professionals):
    """CTEs ending in ``directory`` (every matching UR group and ungrouped professional) and ``page``."""
    ur_words = person_query_words(q)
    professional_words = search_text(q).split()
    # Keep source-specific discovery normalization without using it as identity evidence.
    params["exact_names"] = sorted({*name_orders(ur_words), *name_orders(professional_words)})
    # SEARCH_NAMES carries each group's whole-group name, so no evidence is aggregated here.
    candidates = f"""SELECT DISTINCT n.resolved_ref AS reference,'ur' AS origin,n.name,n.sort_name
        FROM {SEARCH_NAMES} n WHERE {_all_like("n.search_name", ur_words, "ur", params)}"""
    ctes = []
    if has_professionals:
        ctes = [
            f"""matched_professionals AS MATERIALIZED (
            SELECT p.reference,p.name,p.kind,p.search_key,p.name_keys
            FROM professional_profiles p WHERE {_all_like("p.search_key", professional_words, "pro", params)}
        )""",
            _PROFESSIONAL_LINKS,
        ]
        candidates += _PROFESSIONAL_CANDIDATES
    ctes.append(f"directory AS ({candidates})")
    # Count, rank and paginate the grouped directory once, in one statement, so the
    # professional links are computed once; original source records and confirmed
    # UR company/role counts remain unchanged.
    ctes.append(f"""page AS (
        SELECT reference,origin,name,sort_name,count(*) OVER () AS total FROM directory
        ORDER BY {DIRECTORY_ORDER} LIMIT :limit OFFSET :offset
    )""")
    return ctes


def _page(conn, ctes, params, has_professionals):
    """(rows of the requested page, total matches)."""
    grouped = (
        _GROUPED_MATCHES if has_professionals else "NULL AS match_count,NULL AS kinds FROM page"
    )
    page = (
        conn.execute(
            text(f"""WITH {",".join(ctes)}
            SELECT reference,origin,total,{grouped} ORDER BY {DIRECTORY_ORDER}"""),
            params,
        )
        .mappings()
        .all()
    )
    if page:
        return page, page[0]["total"]
    if params["offset"]:
        # Past the last page: the window count has no row to ride on.
        return page, conn.execute(
            text(f"WITH {','.join(ctes[:-1])} SELECT count(*) FROM directory"), params
        ).scalar_one()
    return page, 0


def _page_items(conn, page):
    """Full summaries for the page rows, in page order."""
    ur_refs = [row["reference"] for row in page if row["origin"] == "ur"]
    pro_refs = [row["reference"] for row in page if row["origin"] == "professional"]
    selected = {("ur", item["reference"]): item for item in person_summaries(conn, ur_refs)}
    for row in page:
        if row["origin"] == "ur" and row["match_count"]:
            selected[("ur", row["reference"])].update(
                professional_match_count=row["match_count"], professional_match_kinds=row["kinds"]
            )
    if pro_refs:
        profiles = conn.execute(
            text(
                f"""SELECT {PROFILE_COLUMNS} FROM professional_profiles p WHERE p.reference=ANY(:references)"""
            ),
            {"references": pro_refs},
        ).mappings()
        selected.update({("professional", row["reference"]): dict(row) for row in profiles})
    return [selected[(row["origin"], row["reference"])] for row in page]


def search_person_directory(q, limit=20, offset=0):
    if len(q or "") > 200 or not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError("Invalid person directory query or pagination")
    q = unicodedata.normalize("NFC", q or "").strip()
    result = {"items": [], "total": 0, "limit": limit, "offset": offset}
    if len(q) < 3 or not searchable(q):
        return result
    params = {"limit": limit, "offset": offset}
    with engine().execution_options(isolation_level="REPEATABLE READ").connect() as conn:
        has_professionals = professional_available(conn)
        ctes = _directory_ctes(q, params, has_professionals)
        page, result["total"] = _page(conn, ctes, params, has_professionals)
        if offset < result["total"]:
            result["items"] = _page_items(conn, page)
    return result
