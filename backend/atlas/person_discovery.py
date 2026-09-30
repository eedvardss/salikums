"""One bounded directory, grouping uniquely associated professional records for display."""
import unicodedata
from sqlalchemy import text
from .db import engine
from .domain import search_text
from .person_search import PERSON_SEARCH_SQL, _LATVIAN, person_summaries
from .professional_service import PROFILE_COLUMNS, available as professional_available


def _conditions(expression, words, namespace, params):
    if not words:
        return 'FALSE'
    conditions = []
    for i, word in enumerate(dict.fromkeys(words)):
        parameter = f'{namespace}{i}'
        escaped = word.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        params[parameter] = f'%{escaped}%'
        conditions.append(f"{expression} LIKE :{parameter} ESCAPE '\\'")
    return ' AND '.join(conditions)


def search_person_directory(q, limit=20, offset=0):
    if len(q or '') > 200 or not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError('Invalid person directory query or pagination')
    q = unicodedata.normalize('NFC', q or '').strip()
    result = {'items': [], 'total': 0, 'limit': limit, 'offset': offset}
    if len(q) < 3:
        return result
    ur_words = q.lower().translate(_LATVIAN).split()
    professional_words = search_text(q).split()
    # Keep source-specific discovery normalization without using it as identity evidence.
    exact_names = set()
    for words in (ur_words, professional_words):
        exact_names.add(' '.join(words))
        if len(words) == 2:
            exact_names.add(' '.join(reversed(words)))
    params = {'limit': limit, 'offset': offset, 'exact_names': sorted(exact_names)}
    ur_where = _conditions(PERSON_SEARCH_SQL, ur_words, 'ur', params)
    professional_where = _conditions('p.search_key', professional_words, 'pro', params)
    folded_ur_name = PERSON_SEARCH_SQL.replace('display_name', 'min(e.display_name)')
    matched_ur = f'SELECT DISTINCT resolved_ref FROM atlas_private.person_evidence WHERE {ur_where}'
    ur_candidates = f'''
        SELECT e.resolved_ref AS reference,'ur' AS origin,min(e.display_name) AS name,
               regexp_replace(btrim({folded_ur_name}),'[[:space:]]+',' ','g') AS sort_name
        FROM atlas_private.person_evidence e
        JOIN ({{matched_ur}}) matched ON matched.resolved_ref=e.resolved_ref
        GROUP BY e.resolved_ref
    '''
    with engine().execution_options(isolation_level="REPEATABLE READ").connect() as conn:
        has_professionals = professional_available(conn)
        ctes = ''
        if has_professionals:
            # This is presentation grouping, never identity resolution. Check ALL
            # company/name candidates, not just this query or result page. Multiple
            # resolved people remain separate even if only one matched the query.
            ctes = f'''WITH matched_professionals AS MATERIALIZED (
                SELECT p.reference,p.name,p.kind,p.search_key,p.name_keys
                FROM professional_profiles p WHERE {professional_where}
            ), professional_links AS MATERIALIZED (
                SELECT p.reference,min(e.resolved_ref) AS resolved_ref
                FROM matched_professionals p
                JOIN professional_affiliations a ON a.profile_reference=p.reference
                JOIN atlas_private.person_evidence e
                  ON e.company_number=a.company_registration_number
                 AND p.name_keys && e.name_keys
                GROUP BY p.reference
                HAVING count(DISTINCT e.resolved_ref)=1
                   AND NOT bool_or(e.invalid_evidence)
            ) '''
            matched_ur += ' UNION SELECT resolved_ref FROM professional_links'
        candidates = ur_candidates.format(matched_ur=matched_ur)
        if has_professionals:
            candidates += ''' UNION ALL
                SELECT p.reference,'professional' AS origin,p.name,p.search_key AS sort_name
                FROM matched_professionals p
                WHERE NOT EXISTS (SELECT 1 FROM professional_links l WHERE l.reference=p.reference)
            '''
        # Count and paginate the grouped directory once; original source records
        # and confirmed UR company/role counts remain unchanged.
        result['total'] = conn.execute(text(f'{ctes} SELECT count(*) FROM ({candidates}) directory'), params).scalar_one()
        if offset >= result['total']:
            return result
        page = conn.execute(text(f'''
            {ctes} SELECT reference,origin FROM ({candidates}) directory
            ORDER BY sort_name=ANY(:exact_names) DESC,sort_name,name,origin,reference
            LIMIT :limit OFFSET :offset
        '''), params).mappings().all()
        ur_refs = [row['reference'] for row in page if row['origin'] == 'ur']
        pro_refs = [row['reference'] for row in page if row['origin'] == 'professional']
        selected = {('ur', item['reference']): item for item in person_summaries(conn, ur_refs)}
        if has_professionals and ur_refs:
            grouped = conn.execute(text(f'''{ctes}
                SELECT l.resolved_ref,count(*) AS match_count,
                       array_agg(DISTINCT p.kind ORDER BY p.kind) AS kinds
                FROM professional_links l JOIN matched_professionals p USING(reference)
                WHERE l.resolved_ref=ANY(:references) GROUP BY l.resolved_ref
            '''), {**params, 'references': ur_refs}).mappings()
            for row in grouped:
                selected[('ur', row['resolved_ref'])].update(
                    professional_match_count=row['match_count'], professional_match_kinds=row['kinds'])
        if pro_refs:
            profiles = conn.execute(text(f'SELECT {PROFILE_COLUMNS} FROM professional_profiles p WHERE p.reference=ANY(:references)'),
                                    {'references': pro_refs}).mappings()
            selected.update({('professional', row['reference']): dict(row) for row in profiles})
        result['items'] = [selected[(row['origin'], row['reference'])] for row in page]
    return result
