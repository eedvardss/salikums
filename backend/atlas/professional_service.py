"""Source-qualified professional facts. Name/company overlaps are candidates only."""
import re
from sqlalchemy import text
from .db import engine
from .domain import search_text
from .person_lookup import PersonNotFound, parse_reference


class ProfessionalNotFound(Exception):
    pass


PROFILE_COLUMNS = '''p.reference,p.kind,p.source_id,p.name,p.status,p.issued_on,p.ended_on,
    p.source_url,p.source_updated_at,p.acquired_at'''


def available(conn):
    return conn.execute(text("SELECT to_regclass('professional_profiles') IS NOT NULL")).scalar_one()


def bounds(limit, offset):
    if not 1 <= limit <= 50 or not 0 <= offset <= 10000:
        raise ValueError('Invalid professional pagination')


def search_professionals(q, limit=20, offset=0):
    bounds(limit, offset)
    if len(q or '') > 200:
        raise ValueError('Search query too long')
    result = {'items': [], 'total': 0, 'limit': limit, 'offset': offset}
    q = search_text(q).strip()
    if len(q) < 3:
        return result
    words = q.split()
    params = {'limit': limit, 'offset': offset, 'exact': [' '.join(words), ' '.join(reversed(words))]}
    conditions = []
    for index, word in enumerate(dict.fromkeys(words)):
        params[f'q{index}'] = '%' + word.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        conditions.append(f"p.search_key LIKE :q{index} ESCAPE '\\'")
    where = ' AND '.join(conditions)
    with engine().connect() as conn:
        if not available(conn):
            return result
        result['total'] = conn.execute(text(f'SELECT count(*) FROM professional_profiles p WHERE {where}'), params).scalar_one()
        result['items'] = [dict(row) for row in conn.execute(text(f'''
            SELECT {PROFILE_COLUMNS} FROM professional_profiles p WHERE {where}
            ORDER BY p.search_key=ANY(:exact) DESC,p.search_key,p.reference
            LIMIT :limit OFFSET :offset'''), params).mappings()]
    return result


def professional_matches(conn, resolved_ref, limit=20, offset=0):
    bounds(limit, offset)
    result = {'items': [], 'total': 0, 'limit': limit, 'offset': offset}
    if not available(conn):
        return result
    # Exact, accent-preserving name AND explicit legal registration-number link.
    # Professional employment is not proof of the same person as a UR role.
    matching = '''SELECT DISTINCT p.reference,a.company_registration_number
        FROM professional_profiles p JOIN professional_affiliations a ON a.profile_reference=p.reference
        JOIN atlas_private.person_evidence e ON e.company_number=a.company_registration_number
            AND p.name_keys && e.name_keys
        WHERE e.resolved_ref=:resolved_ref'''
    params = {'resolved_ref': resolved_ref, 'limit': limit, 'offset': offset}
    result['total'] = conn.execute(text(f'SELECT count(DISTINCT reference) FROM ({matching}) m'), params).scalar_one()
    profiles = conn.execute(text(f'''WITH matching AS ({matching})
        SELECT {PROFILE_COLUMNS} FROM professional_profiles p
        WHERE p.reference IN (SELECT reference FROM matching)
        ORDER BY p.kind,p.name,p.reference LIMIT :limit OFFSET :offset'''), params).mappings().all()
    for profile in profiles:
        company_count = conn.execute(text(f'''WITH matching AS ({matching})
            SELECT count(*) FROM matching WHERE reference=:professional_ref'''), {**params, 'professional_ref':profile['reference']}).scalar_one()
        companies = conn.execute(text(f'''WITH matching AS ({matching})
            SELECT c.registration_number,c.name FROM companies c JOIN matching m
            ON m.company_registration_number=c.registration_number WHERE m.reference=:professional_ref
            ORDER BY c.name,c.registration_number LIMIT 5'''), {**params, 'professional_ref': profile['reference']}).mappings()
        result['items'].append({**dict(profile), 'match_status': 'candidate',
                                'evidence': ['exact_name', 'shared_company'],
                                'shared_company_count': company_count, 'companies': [dict(company) for company in companies]})
    return result


def get_professional_matches(reference, limit=20, offset=0):
    parse_reference(reference)
    with engine().connect() as conn:
        seed = conn.execute(text('SELECT resolved_ref FROM atlas_private.person_evidence WHERE reference=:ref'), {'ref': reference}).scalar_one_or_none()
        if seed is None:
            raise PersonNotFound(reference)
        return professional_matches(conn, seed, limit, offset)


def get_professional(reference, limit=50, affiliation_offset=0, credential_offset=0, history_offset=0):
    for offset in (affiliation_offset, credential_offset, history_offset):
        bounds(limit, offset)
    if len(reference) > 200 or not re.fullmatch(r'(?:bis:(?:specialist|inspector|energy)|lzra:auditor|lmb:surveyor|vid:accountant|lad:livestock):[^\s/\\]{1,150}', reference):
        raise ProfessionalNotFound(reference)
    with engine().connect() as conn:
        if not available(conn):
            raise ProfessionalNotFound(reference)
        profile = conn.execute(text(f'SELECT {PROFILE_COLUMNS} FROM professional_profiles p WHERE p.reference=:ref'), {'ref': reference}).mappings().first()
        if not profile:
            raise ProfessionalNotFound(reference)
        result = {'profile': dict(profile)}
        fields = {
            'credentials': ('id,scope_number,scope,status,issued_on,issuer_name,issuer_registration_number,certificate_status,certificate_issued_on,valid_until,source_url,source_updated_at,acquired_at', 'scope_number NULLS LAST,id', credential_offset),
            'affiliations': ('a.id,a.employer_name,a.employer_country,a.employer_registration_number,a.company_registration_number,(c.registration_number IS NOT NULL) AS company_available,a.scope_number,a.scope,a.started_on,a.ended_on,a.source_url,a.source_updated_at,a.acquired_at', 'a.started_on DESC NULLS LAST,a.id', affiliation_offset),
            'status_history': ('id,kind,scope_number,scope,status,changed_on,decision_on,source_url,source_updated_at,acquired_at', 'changed_on DESC NULLS LAST,id', history_offset),
        }
        for key, (columns, order, offset) in fields.items():
            total = conn.execute(text(f'SELECT count(*) FROM professional_{key} WHERE profile_reference=:ref'), {'ref': reference}).scalar_one()
            table = f'professional_{key}'
            if key == 'affiliations':
                table += ' a LEFT JOIN companies c ON c.registration_number=a.company_registration_number'
            rows = conn.execute(text(f'SELECT {columns} FROM {table} WHERE profile_reference=:ref ORDER BY {order} LIMIT :limit OFFSET :offset'), {'ref': reference, 'limit': limit, 'offset': offset}).mappings()
            result[key] = {'items': [dict(row) for row in rows], 'total': total, 'limit': limit, 'offset': offset}
        return result
