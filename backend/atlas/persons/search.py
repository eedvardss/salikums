"""Public-safe discovery over resolved people; search never changes identity groups."""

import re
import unicodedata

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import all_like

# Keep identical in queries and indexes. Accent folding applies to discovery only.
# C-locale PostgreSQL does not lowercase Ā/Č/etc.; map both cases explicitly.
PERSON_SEARCH_SQL = (
    "translate(lower(display_name),'āčēģīķļņšūžĀČĒĢĪĶĻŅŠŪŽ','acegiklnsuzacegiklnsuz')"
)
_LATVIAN = str.maketrans("āčēģīķļņšūž", "acegiklnsuz")
# Public summary of one resolved person group (aggregated over person_evidence).
GROUP_SUMMARY = """resolved_ref AS reference, min(display_name) AS name, min(match_method) AS match_method,
    count(DISTINCT company_number) AS company_count, count(*) AS role_count,
    array_agg(DISTINCT table_name ORDER BY table_name) AS role_kinds"""
# Search reads one narrow row per resolved group and distinct search spelling instead of
# aggregating wide evidence rows per query. atlas.persons.identity_store builds it with
# person_evidence in the same transaction, and a trigger keeps it in step with later
# edits (suppression, label backfills). Every row of a group repeats the group's name.
SEARCH_NAMES = "atlas_private.person_search_names"


def search_names_sql(evidence, refs_sql=None):
    """SELECT of SEARCH_NAMES rows from ``evidence``; ``refs_sql`` (an SQL text[] expression) limits groups.

    ``name`` is min(display_name) over the WHOLE group, not the matching spelling;
    ``sort_name`` is that name folded and whitespace-collapsed for exact-match ranking.
    """
    where = f"WHERE resolved_ref = ANY({refs_sql})" if refs_sql else ""
    return f"""WITH groups AS (
            SELECT resolved_ref, min(display_name) AS name FROM {evidence} {where} GROUP BY resolved_ref)
        SELECT DISTINCT e.resolved_ref, {PERSON_SEARCH_SQL} AS search_name,
               g.name, regexp_replace(btrim({PERSON_SEARCH_SQL.replace("display_name", "g.name")}),
                                      '[[:space:]]+', ' ', 'g') AS sort_name
        FROM (SELECT resolved_ref, display_name FROM {evidence} {where}) e JOIN groups g USING (resolved_ref)"""


MIN_QUERY_WORD = 3


def searchable(q):
    """Whether a name query can narrow the roster: one word of at least three letters or digits.

    'a a', 'a e' or '. .' pass a three-character length check yet match nearly every name, so a
    roster could be paged through with them.
    """
    return any(len(word) >= MIN_QUERY_WORD for word in re.findall(r"[^\W_]+", q or ""))


def person_query_words(q):
    """Fold a query the same way PERSON_SEARCH_SQL folds stored display names."""
    return q.lower().translate(_LATVIAN).split()


def name_orders(words):
    """Exact-match candidates: the query itself, plus a reversed two-word name."""
    names = [" ".join(words)]
    if len(words) == 2:
        names.append(" ".join(reversed(words)))
    return names


def search_people(q, limit=20, offset=0):
    q = unicodedata.normalize("NFC", q or "").strip()
    if len(q) > 200 or not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError("Invalid person search query or pagination")
    result = {"items": [], "total": 0, "limit": limit, "offset": offset}
    if len(q) < 3 or not searchable(q):
        return result
    words = person_query_words(q)
    params = {"limit": limit, "offset": offset, "exact_names": name_orders(words)}
    # A group matches when any of its spellings contains every word.
    matched = f"""SELECT DISTINCT resolved_ref, name, sort_name FROM {SEARCH_NAMES}
                  WHERE {all_like("search_name", words, "token", params)}"""
    with engine().connect() as conn:
        result["total"] = conn.execute(
            text(f"SELECT count(*) FROM ({matched}) matched"), params
        ).scalar_one()
        if not result["total"] or offset >= result["total"]:
            return result
        references = (
            conn.execute(
                text(f"""SELECT resolved_ref FROM ({matched}) matched
            ORDER BY sort_name=ANY(:exact_names) DESC, {PERSON_SEARCH_SQL.replace("display_name", "name")},
                     name, resolved_ref
            LIMIT :limit OFFSET :offset"""),
                params,
            )
            .scalars()
            .all()
        )
        # Summaries rejoin ALL evidence in each group: a spelling match must not
        # truncate the person's other companies/roles or merge namesakes.
        summaries = {item["reference"]: item for item in person_summaries(conn, references)}
        result["items"] = [summaries[reference] for reference in references]
    return result


def person_summaries(conn, references):
    """Fetch only selected resolved groups for shared cross-source discovery."""
    if not references:
        return []
    rows = conn.execute(
        text(f"""SELECT {GROUP_SUMMARY} FROM atlas_private.person_evidence
        WHERE resolved_ref=ANY(:references) GROUP BY resolved_ref"""),
        {"references": references},
    )
    return add_company_context(conn, rows.mappings().all())


def add_company_context(conn, rows):
    items = [{**dict(row), "companies": []} for row in rows]
    by_ref = {item["reference"]: item for item in items}
    contexts = conn.execute(
        text("""
        WITH distinct_companies AS (
            SELECT DISTINCT e.resolved_ref,c.registration_number,c.name
            FROM atlas_private.person_evidence e
            JOIN companies c ON c.registration_number=e.company_number
            WHERE e.resolved_ref=ANY(:references)
        ), ranked AS (
            SELECT *,row_number() OVER (
                PARTITION BY resolved_ref ORDER BY name,registration_number
            ) AS position FROM distinct_companies
        )
        SELECT resolved_ref,registration_number,name FROM ranked
        WHERE position<=3 ORDER BY resolved_ref,position
    """),
        {"references": list(by_ref)},
    ).mappings()
    for company in contexts:
        by_ref[company["resolved_ref"]]["companies"].append(
            {"registration_number": company["registration_number"], "name": company["name"]}
        )
    return items
