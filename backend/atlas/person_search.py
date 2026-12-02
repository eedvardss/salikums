"""Public-safe discovery over resolved people; search never changes identity groups."""

import re
import unicodedata

from sqlalchemy import text

from .db import engine
from .domain import all_like

# Keep identical in queries and indexes. Accent folding applies to discovery only.
# C-locale PostgreSQL does not lowercase Ā/Č/etc.; map both cases explicitly.
PERSON_SEARCH_SQL = "translate(lower(display_name),'āčēģīķļņšūžĀČĒĢĪĶĻŅŠŪŽ','acegiklnsuzacegiklnsuz')"
_LATVIAN = str.maketrans('āčēģīķļņšūž', 'acegiklnsuz')
# Public summary of one resolved person group (aggregated over person_evidence).
GROUP_SUMMARY = '''resolved_ref AS reference, min(display_name) AS name, min(match_method) AS match_method,
    count(DISTINCT company_number) AS company_count, count(*) AS role_count,
    array_agg(DISTINCT table_name ORDER BY table_name) AS role_kinds'''
# Folded display name, matching PERSON_SEARCH_SQL, for ranking grouped rows.
FOLDED_GROUP_NAME = PERSON_SEARCH_SQL.replace('display_name', 'min(e.display_name)')


MIN_QUERY_WORD = 3


def searchable(q):
    """Whether a name query can narrow the roster: one word of at least three letters or digits.

    'a a', 'a e' or '. .' pass a three-character length check yet match nearly every name, so a
    roster could be paged through with them.
    """
    return any(len(word) >= MIN_QUERY_WORD for word in re.findall(r'[^\W_]+', q or ''))


def person_query_words(q):
    """Fold a query the same way PERSON_SEARCH_SQL folds stored display names."""
    return q.lower().translate(_LATVIAN).split()


def name_orders(words):
    """Exact-match candidates: the query itself, plus a reversed two-word name."""
    names = [' '.join(words)]
    if len(words) == 2:
        names.append(' '.join(reversed(words)))
    return names


def search_people(q, limit=20, offset=0):
    q = unicodedata.normalize('NFC', q or '').strip()
    if len(q) > 200 or not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError('Invalid person search query or pagination')
    result = {'items': [], 'total': 0, 'limit': limit, 'offset': offset}
    if len(q) < 3 or not searchable(q):
        return result
    words = person_query_words(q)
    params = {'limit': limit, 'offset': offset, 'exact_names': name_orders(words)}
    matched = f'''SELECT DISTINCT resolved_ref FROM atlas_private.person_evidence
                  WHERE {all_like(PERSON_SEARCH_SQL, words, 'token', params)}'''
    with engine().connect() as conn:
        result['total'] = conn.execute(text(f'SELECT count(*) FROM ({matched}) matched'), params).scalar_one()
        if not result['total'] or offset >= result['total']:
            return result
        # Rejoin ALL evidence in each matched group: a spelling match must not
        # truncate the person's other companies/roles or merge namesakes.
        rows = (
            conn.execute(
                text(f'''WITH matched AS ({matched})
            SELECT {GROUP_SUMMARY} FROM atlas_private.person_evidence e JOIN matched USING (resolved_ref)
            GROUP BY resolved_ref
            ORDER BY regexp_replace(btrim({FOLDED_GROUP_NAME}), '[[:space:]]+', ' ', 'g')=ANY(:exact_names) DESC,
                     {FOLDED_GROUP_NAME}, min(e.display_name), resolved_ref
            LIMIT :limit OFFSET :offset'''),
                params,
            )
            .mappings()
            .all()
        )
        result['items'] = add_company_context(conn, rows)
    return result


def person_summaries(conn, references):
    """Fetch only selected resolved groups for shared cross-source discovery."""
    if not references:
        return []
    rows = conn.execute(
        text(f'''SELECT {GROUP_SUMMARY} FROM atlas_private.person_evidence
        WHERE resolved_ref=ANY(:references) GROUP BY resolved_ref'''),
        {'references': references},
    )
    return add_company_context(conn, rows.mappings().all())


def add_company_context(conn, rows):
    items = [{**dict(row), 'companies': []} for row in rows]
    by_ref = {item['reference']: item for item in items}
    contexts = conn.execute(
        text('''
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
    '''),
        {'references': list(by_ref)},
    ).mappings()
    for company in contexts:
        by_ref[company['resolved_ref']]['companies'].append(
            {'registration_number': company['registration_number'], 'name': company['name']}
        )
    return items
