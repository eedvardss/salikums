"""Source-labelled wage estimates from same-period VID paid contributions.

The public files contain paid VSAOI, not declared wages. Dividing those cash
payments by the standard combined contribution rate is an estimate only; it
does not resolve payroll timing, different insurance rates or minimum top-ups.
"""

import calendar
import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import bindparam, text

from .domain import clean, number
from .publication import wage_min_employees

ANNUAL_TAX = 'pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata'
QUARTERLY_TAX = 'pdb_samaksato_nodoklu_kopsummas_cet'
METHOD = 'vid_vsaoi_standard_rate'
RATE_SOURCE = 'https://www.vid.gov.lv/lv/valsts-socialas-apdrosinasanas-obligato-iemaksu-likmes'
# Deliberately bounded to reviewed years represented in this feature. Do not
# silently apply today's rate to newly imported historical or future periods.
STANDARD_RATES = {year: Decimal('0.3409') for year in range(2023, 2027)}
# The minimum headcount is a product privacy convention, not an asserted legal
# threshold; publication.wage_min_employees() holds it (default 3).
SOURCE_URLS = {
    ANNUAL_TAX: 'https://data.gov.lv/dati/dataset/komersantu-ieprieksejos-tris-taksacijas-gados-samaksato-vid-administreto-nodoklu-kopsummas',
    QUARTERLY_TAX: 'https://data.gov.lv/dati/dataset/nodoklu-maksataju-taksacijas-ceturksni-samaksato-vid-administreto-nodoklu-kopsummas',
}


def parse_period(value, kind):
    value = (clean(value) or '').replace('\u00a0', ' ')
    if kind == 'annual':
        match = re.fullmatch(r'(\d{4})', value)
        year, quarter = (int(match[1]), None) if match else (None, None)
    else:
        match = re.fullmatch(r'(\d{4})\.\s*gada\s*([1-4])\.\s*ceturksnis', value, re.IGNORECASE)
        if not match:
            match = re.fullmatch(r'(\d{4})-Q([1-4])', value, re.IGNORECASE)
        year, quarter = (int(match[1]), int(match[2])) if match else (None, None)
    return (year, quarter) if year is not None and 1900 <= year <= 2200 else None


def rounded(value):
    return float(value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def numeric(value, multiplier=1):
    # VID exports use ordinary, non-breaking and sometimes narrow spaces.
    # Treat all Unicode whitespace as grouping separators, not parse failures.
    if isinstance(value, str):
        value = re.sub(r'\s+', '', value)
    return number(value, multiplier)


def _point(row, kind, period, snapshot_at, sources):
    year, quarter = period
    first_month = (quarter - 1) * 3 + 1 if quarter else 1
    last_month = first_month + 2 if quarter else 12
    table = QUARTERLY_TAX if quarter else ANNUAL_TAX
    source = sources.get(table, {})
    rate = STANDARD_RATES.get(year)
    employees = numeric(row.get('Videjais_nodarbinato_personu_skaits_cilv'))
    minimum = wage_min_employees()
    # Both source files express their tax amounts in thousands of EUR.
    contribution_key = 'Taja_skaita_VSAOI_summa' if quarter else 'Taja_skaita_VSAOI'
    contributions = numeric(row.get(contribution_key), 1000)
    estimate = None
    if rate is None:
        status = 'unsupported_year'
    elif employees is None or employees <= 0:
        status = 'invalid_employees'
    elif employees < minimum:
        status = 'small_group'
    elif contributions is None:
        status = 'missing_contributions'
    elif contributions < 0:
        status = 'negative_contributions'
    else:
        status = 'estimated'
        estimate = rounded(
            Decimal(str(contributions)) / rate / Decimal(str(employees)) / (3 if quarter else 12)
        )
    return {
        'period': f'{year}-Q{quarter}' if quarter else str(year),
        'period_kind': kind,
        'year': year,
        'quarter': quarter,
        'period_start': date(year, first_month, 1).isoformat(),
        'period_end': date(year, last_month, calendar.monthrange(year, last_month)[1]).isoformat(),
        'months': 3 if quarter else 12,
        'estimated_monthly_gross_eur': estimate,
        'status': status,
        'employees': employees,
        'minimum_employees': minimum,
        'social_insurance_paid_eur': contributions,
        'standard_contribution_rate': float(rate) if rate is not None else None,
        'change_from': None,
        'change_amount_eur': None,
        'change_percent': None,
        'source': 'VID samaksātie nodokļi',
        'source_url': clean(source.get('url')) or SOURCE_URLS[table],
        'source_observed_at': clean(source.get('observed_at')),
        'snapshot_at': snapshot_at,
        'method': METHOD,
        'method_source_url': RATE_SOURCE,
    }


def wage_history(annual_rows, quarterly_rows, snapshot_at, sources=()):
    """Retain published unavailable periods; never bridge gaps or mix series."""
    source_by_name = {source['name']: source for source in sources}
    grouped = defaultdict(list)
    invalid_period_records = 0
    for kind, rows, key in (
        ('annual', annual_rows, 'Taksacijas_gads'),
        ('quarter', quarterly_rows, 'Taksacijas_gads_ceturksnis'),
    ):
        for row in rows:
            period = parse_period(row.get(key), kind)
            if period is None:
                invalid_period_records += 1
                continue
            grouped[(kind, *period)].append(_point(row, kind, period, snapshot_at, source_by_name))
    points = {}
    for key, entries in grouped.items():
        point = dict(entries[0])
        inputs = {(entry['employees'], entry['social_insurance_paid_eur']) for entry in entries}
        if len(inputs) > 1:
            # Source IDs are occurrence IDs, not a reliable revision sequence.
            point.update(
                status='conflicting_records',
                estimated_monthly_gross_eur=None,
                employees=None,
                social_insurance_paid_eur=None,
            )
        points[key] = point
    for (kind, year, quarter), point in points.items():
        previous_key = (
            ('annual', year - 1, None)
            if kind == 'annual'
            else ('quarter', year if quarter > 1 else year - 1, quarter - 1 if quarter > 1 else 4)
        )
        previous = points.get(previous_key)
        if previous is None:
            continue
        point['change_from'] = previous['period']
        value, baseline = point['estimated_monthly_gross_eur'], previous['estimated_monthly_gross_eur']
        if value is not None and baseline is not None:
            change = Decimal(str(value)) - Decimal(str(baseline))
            point['change_amount_eur'] = rounded(change)
            if baseline > 0:
                point['change_percent'] = rounded(change / Decimal(str(baseline)) * 100)
    history = sorted(
        points.values(), key=lambda p: (p['period_end'], p['period_kind'] == 'quarter'), reverse=True
    )
    return {
        'latest': history[0] if history else None,
        'history': history,
        'invalid_period_records': invalid_period_records,
    }


def latest_for_companies(conn, company_numbers, snapshot_at):
    """One indexed batch for returned discovery rows; no per-company queries."""
    numbers = list(dict.fromkeys(company_numbers))
    if not numbers:
        return {}
    query = text('''WITH source_info AS (
        SELECT DISTINCT ON (entry->>'name') entry->>'name' AS table_name,
            entry->>'url' AS source_url,entry->>'observed_at' AS source_observed_at
        FROM snapshots s CROSS JOIN LATERAL jsonb_array_elements(s.sources) entry
        WHERE s.id=1 AND entry->>'name' IN :tables
        ORDER BY entry->>'name',entry->>'observed_at' DESC NULLS LAST,entry->>'url'
    )
    SELECT r.company_number,r.table_name,r.data,i.source_url,i.source_observed_at
    FROM source_records r LEFT JOIN source_info i ON i.table_name=r.table_name
    WHERE r.company_number IN :numbers AND r.table_name IN :tables
    ORDER BY r.company_number,r.table_name,r.source_id''').bindparams(
        bindparam('numbers', expanding=True), bindparam('tables', expanding=True)
    )
    grouped = defaultdict(lambda: defaultdict(list))
    sources = {}
    for row in conn.execute(query, {'numbers': numbers, 'tables': [ANNUAL_TAX, QUARTERLY_TAX]}).mappings():
        grouped[row['company_number']][row['table_name']].append(row['data'])
        sources[row['table_name']] = {
            'name': row['table_name'],
            'url': row['source_url'],
            'observed_at': row['source_observed_at'],
        }
    return {
        company: wage_history(
            grouped[company][ANNUAL_TAX], grouped[company][QUARTERLY_TAX], snapshot_at, sources.values()
        )['latest']
        for company in numbers
    }
