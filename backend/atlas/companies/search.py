"""Companies by registration number or name, with a near-miss fallback for typos."""

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import contains_pattern, escape_like, search_text
from ..core.publication import require_publication
from ..core.registration_numbers import company_number_from
from .profile import SUMMARY_COLUMNS, company_summary

# A name search that finds nothing falls back to trigram word similarity (pg_trgm ``<%``, the
# GIN index on search_name, threshold pg_trgm.word_similarity_threshold = 0.6): "paraugenergp"
# still finds Paraugenergo. Registration numbers and very short queries are never fuzzed.
SIMILAR_MIN_LENGTH = 4
SIMILAR_COUNT_CAP = 200


def _exact_condition(q):
    """Number, number prefix (digits only) or name substring; every branch can use an index."""
    # Only a digits-only query adds the prefix branch: a placeholder pattern there would be an
    # unindexable LIKE and turn every name search into a full table scan (35 ms -> under 1 ms).
    prefix = "registration_number LIKE :reg_prefix OR " if q.isascii() and q.isdigit() else ""
    return f"(registration_number = :exact OR {prefix}search_name LIKE :pattern ESCAPE '\\')"


def _exact_companies(conn, q, limit, offset):
    """(total, rows) of names containing the query, or the registration number itself."""
    pattern = contains_pattern(q)
    condition = _exact_condition(q)
    params = {
        # A pasted VAT or formatted number ("LV40003900008", "4000 390 0008") is the exact number.
        "exact": company_number_from(q) or q,
        "core_exact": q.casefold(),
        "reg_prefix": escape_like(q) + "%",
        "pattern": pattern,
        "prefix": pattern[1:],
        "limit": limit,
        "offset": offset,
    }
    total = conn.execute(
        text(f"SELECT count(*) FROM companies WHERE {condition}"), params
    ).scalar_one()
    rows = conn.execute(
        text(f"""SELECT {",".join(SUMMARY_COLUMNS)} FROM companies WHERE {condition}
            ORDER BY CASE WHEN status='active' THEN 0 ELSE 1 END, registration_number=:exact DESC,
                lower(coalesce(data->>'name_in_quotes',''))=:core_exact DESC,
                search_name LIKE :prefix ESCAPE '\\' DESC, length(name), name, registration_number
            LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return total, list(rows)


def _may_be_a_typo(q):
    folded = search_text(q).strip()
    return (
        len(folded) >= SIMILAR_MIN_LENGTH
        and not company_number_from(q)
        and not folded.replace(" ", "").isdigit()
    )


def _similar_companies(conn, q, limit, offset):
    """(total capped at SIMILAR_COUNT_CAP, rows) of names most similar to the query, best first."""
    params = {
        "folded": search_text(q).strip(),
        "limit": limit,
        "offset": offset,
        "cap": SIMILAR_COUNT_CAP,
    }
    total = conn.execute(
        text(
            "SELECT count(*) FROM (SELECT 1 FROM companies WHERE :folded <% search_name LIMIT :cap) s"
        ),
        params,
    ).scalar_one()
    rows = conn.execute(
        text(f"""SELECT {",".join(SUMMARY_COLUMNS)} FROM companies WHERE :folded <% search_name
            ORDER BY word_similarity(:folded, search_name) DESC, status='active' DESC,
                length(name), name, registration_number
            LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return total, list(rows)


def search_companies(q, limit=20, offset=0):
    """Companies by name or number; ``match`` is "similar" when only near-miss names were found."""
    require_publication()
    q = (q or "").strip()[:200]
    limit = max(1, min(int(limit), 50))
    offset = max(0, min(int(offset), 10000))
    result = {"items": [], "total": 0, "limit": limit, "offset": offset, "match": "exact"}
    if not q:
        return result
    with engine().connect() as conn:
        total, rows = _exact_companies(conn, q, limit, offset)
        if not total and _may_be_a_typo(q):
            total, rows = _similar_companies(conn, q, limit, offset)
            result["match"] = "similar"
    return {**result, "items": [company_summary(r) for r in rows], "total": total}
