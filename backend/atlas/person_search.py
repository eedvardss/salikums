"""Public-safe discovery over resolved people; search never changes identity groups."""
import unicodedata
from sqlalchemy import text
from .db import engine

# Keep identical in queries and indexes. Accent folding applies to discovery only.
# C-locale PostgreSQL does not lowercase Ā/Č/etc.; map both cases explicitly.
PERSON_SEARCH_SQL = "translate(lower(display_name),'āčēģīķļņšūžĀČĒĢĪĶĻŅŠŪŽ','acegiklnsuzacegiklnsuz')"
_LATVIAN = str.maketrans('āčēģīķļņšūž', 'acegiklnsuz')


def search_people(q, limit=20, offset=0):
    q = unicodedata.normalize('NFC', q or '').strip()
    if len(q) > 200 or not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError('Invalid person search query or pagination')
    result = {'items': [], 'total': 0, 'limit': limit, 'offset': offset}
    if len(q) < 3:
        return result
    words = q.lower().translate(_LATVIAN).split()
    tokens = dict.fromkeys(words)
    exact_names = [' '.join(words)]
    if len(words) == 2:
        exact_names.append(' '.join(reversed(words)))
    params = {'limit': limit, 'offset': offset, 'exact_names': exact_names}
    conditions = []
    for i, token in enumerate(tokens):
        # A percent/underscore typed by the user is literal, never a wildcard.
        escaped = token.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        params[f'token{i}'] = f'%{escaped}%'
        conditions.append(f"{PERSON_SEARCH_SQL} LIKE :token{i} ESCAPE '\\'")
    matches = ' AND '.join(conditions)
    matched = f'''SELECT DISTINCT resolved_ref FROM atlas_private.person_evidence
                  WHERE {matches}'''
    folded_name = PERSON_SEARCH_SQL.replace('display_name', 'min(e.display_name)')
    with engine().connect() as conn:
        result['total'] = conn.execute(text(f'SELECT count(*) FROM ({matched}) matched'), params).scalar_one()
        if not result['total'] or offset >= result['total']:
            return result
        # Rejoin ALL evidence in each matched group: a spelling match must not
        # truncate the person's other companies/roles or merge namesakes.
        rows = conn.execute(text(f'''
            WITH matched AS ({matched})
            SELECT e.resolved_ref AS reference, min(e.display_name) AS name,
                   min(e.match_method) AS match_method,
                   count(DISTINCT e.company_number) AS company_count,
                   count(*) AS role_count,
                   array_agg(DISTINCT e.table_name ORDER BY e.table_name) AS role_kinds
            FROM atlas_private.person_evidence e
            JOIN matched m ON m.resolved_ref=e.resolved_ref
            GROUP BY e.resolved_ref
            ORDER BY regexp_replace(btrim({folded_name}), '[[:space:]]+', ' ', 'g')=ANY(:exact_names) DESC,
                     {folded_name},
                     min(e.display_name),e.resolved_ref
            LIMIT :limit OFFSET :offset
        '''), params).mappings().all()
        result['items'] = add_company_context(conn, rows)
    return result


def person_summaries(conn, references):
    """Fetch only selected resolved groups for shared cross-source discovery."""
    if not references:
        return []
    rows = conn.execute(text("""
        SELECT resolved_ref AS reference,min(display_name) AS name,
               min(match_method) AS match_method,count(DISTINCT company_number) AS company_count,
               count(*) AS role_count,array_agg(DISTINCT table_name ORDER BY table_name) AS role_kinds
        FROM atlas_private.person_evidence WHERE resolved_ref=ANY(:references)
        GROUP BY resolved_ref
    """), {'references': references}).mappings().all()
    return add_company_context(conn, rows)


def add_company_context(conn, rows):
    items = [{**dict(row), 'companies': []} for row in rows]
    by_ref = {item['reference']: item for item in items}
    contexts = conn.execute(text('''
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
    '''), {'references': list(by_ref)}).mappings()
    for company in contexts:
        by_ref[company['resolved_ref']]['companies'].append({
            'registration_number': company['registration_number'], 'name': company['name']})
    return items
