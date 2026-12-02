"""CSV export of a complete company-discovery selection.

Selects through the same rules as ``discovery.discover`` (one shared WHERE/ORDER
builder), counts first inside the same repeatable-read transaction, refuses a
selection above ``EXPORT_LIMIT`` instead of truncating it, then streams the rows
through a server-side cursor in batches. Unknown values stay empty, never 0.
"""

import csv
import io
from decimal import Decimal
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import bindparam, text

from ..core.db import engine
from .discovery import build_selection, ready, require_flag, sorted_join
from .discovery_signals import SIGNALS
from .wages import latest_for_companies

EXPORT_LIMIT = 50_000
BATCH = 1_000
STATEMENT_TIMEOUT = '30s'
# Spreadsheet applications evaluate cells starting with these as formulas.
FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')
FILTERS = (
    'q', 'location', 'industry', 'turnover_min', 'turnover_max', 'employees_min', 'employees_max',
)  # fmt: skip
FINANCIAL_SOURCES = ('financial_statements', 'income_statements')
COLUMNS = (
    'registration_number',
    'name',
    'status',
    'legal_address',
    'vid_territory',
    'registered_on',
    'nace_code',
    'nace_vid_year',
    'reporting_year',
    'financial_basis',
    'report_id',
    'report_created_on',
    'turnover_eur',
    'employees',
    'wage_estimate_monthly_gross_eur',
    'wage_period',
    'wage_status',
    'financial_source_file_date',
    'wage_source_file_date',
    'snapshot_date',
    'profile_path',
    'selection',
)


def csv_number(value):
    """Plain dot-decimal digits (no exponent or grouping); unknown stays empty."""
    if value is None:
        return ''
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    if not number.is_finite():
        return ''
    formatted = format(number.normalize(), 'f')
    return '0' if formatted == '-0' else formatted


def csv_text(value):
    """Source text kept verbatim, except a leading apostrophe defusing formula cells."""
    if value is None:
        return ''
    value = str(value)
    return "'" + value if value.startswith(FORMULA_PREFIXES) else value


def csv_date(value):
    """The ISO date part of a source date/timestamp; anything else stays as recorded."""
    if value is None:
        return ''
    value = value.isoformat() if hasattr(value, 'isoformat') else str(value)
    return value[:10] if len(value) >= 10 and value[4] == '-' and value[7] == '-' else value


def selection_path(filters, year, status, sort, signals):
    """A /companies link reproducing the exported selection, year always explicit."""
    pairs = [
        (key, csv_number(value) if isinstance(value, int | float | Decimal) else value.strip())
        for key, value in filters.items()
        if value is not None and value != ''
    ]
    pairs = [(key, value) for key, value in pairs if value]
    if year is not None:
        pairs.append(('year', str(year)))
    if status != 'active':
        pairs.append(('status', status))
    if sort != 'turnover':
        pairs.append(('sort', sort))
    pairs.extend((key, 'true') for key, value in signals.items() if value)
    query = '&'.join(f'{key}={_iri(value)}' for key, value in pairs)
    return '/companies' + ('?' + query if query else '')


def _iri(value):
    # Percent-encode ASCII delimiters but keep Latvian letters readable in a spreadsheet.
    return ''.join(char if ord(char) > 127 else quote(char, safe='') for char in value)


def financial_basis(year):
    if year is None:
        return ''
    return f'individual EUR annual report, calendar year {year} ({year}-01-01..{year}-12-31)'


def export_row(row, wage, context):
    """One CSV record; ``context`` carries the per-file provenance values."""
    estimated = wage is not None and wage.get('status') == 'estimated'
    return [
        row['registration_number'],
        csv_text(row['name']),
        row['status'] or '',
        csv_text(row['address']),
        csv_text(row['municipality']),
        csv_date(row['registered_on']),
        csv_text(row['industry']),
        csv_text(row['industry_year']),
        '' if context['year'] is None else str(context['year']),
        financial_basis(context['year']),
        csv_text(row['report_id']),
        csv_date(row['report_created_at']),
        csv_number(row['turnover']),
        csv_number(row['employees']),
        csv_number(wage.get('estimated_monthly_gross_eur')) if estimated else '',
        (wage or {}).get('period') or '',
        (wage or {}).get('status') or '',
        context['financial_source_date'],
        csv_date((wage or {}).get('source_observed_at')),
        context['snapshot_date'],
        f"/company/{row['registration_number']}",
        context['selection'],
    ]


def encode(rows):
    output = io.StringIO()
    csv.writer(output, lineterminator='\r\n').writerows(rows)
    return output.getvalue()


def _grouped(value):
    return f'{value:,}'.replace(',', ' ')


def _financial_source_date(conn):
    # The oldest of the local source-file copies the selected filings came from.
    value = conn.execute(
        text('''SELECT min(entry->>'observed_at') FROM snapshots s
            CROSS JOIN LATERAL jsonb_array_elements(s.sources) entry
            WHERE s.id=1 AND entry->>'name' IN :names''').bindparams(bindparam('names', expanding=True)),
        {'names': list(FINANCIAL_SOURCES)},
    ).scalar()
    return csv_date(value)


def export(
    q='',
    location='',
    industry='',
    year=None,
    turnover_min=None,
    turnover_max=None,
    employees_min=None,
    employees_max=None,
    status='active',
    sort='turnover',
    profitable_3y=False,
    turnover_growing=False,
    employees_growing=False,
    margin_falling=False,
    flag='',
):
    """Validate, count and open the selection; returns (total, filename, CSV chunks, close)."""
    flags = (profitable_3y, turnover_growing, employees_growing, margin_falling)
    signals = dict(zip(SIGNALS, flags, strict=True))
    join, where, params, year = build_selection(
        q, location, industry, year, turnover_min, turnover_max, employees_min, employees_max, status,
        *signals.values(), flag,
    )  # fmt: skip
    conn = engine().connect()
    try:
        conn.execute(text(f"SET LOCAL statement_timeout='{STATEMENT_TIMEOUT}'"))
        at = ready(conn)
        require_flag(conn, flag)
        total = conn.execute(text(f'SELECT count(*) {join} WHERE {where}'), params).scalar_one()
        if total > EXPORT_LIMIT:
            raise HTTPException(
                422,
                f'Atlasē ir {_grouped(total)} uzņēmumi. CSV var lejupielādēt līdz '
                f'{_grouped(EXPORT_LIMIT)} uzņēmumiem — sašaurini filtrus.',
            )
        join, ordering = sorted_join(conn, join, sort)
        values = (q, location, industry, turnover_min, turnover_max, employees_min, employees_max)
        filters = {**dict(zip(FILTERS, values, strict=True)), 'flag': flag}
        context = {
            'year': year,
            'snapshot_date': csv_date(at),
            'financial_source_date': _financial_source_date(conn),
            'selection': selection_path(filters, year, status, sort, signals),
        }
    except BaseException:
        conn.close()
        raise
    query = text(f'''SELECT c.registration_number,c.name,c.status,c.address,c.municipality,
            c.registered_on,c.industry,c.industry_year,f.turnover,f.employees,f.source_id AS report_id,
            r.metadata->>'created_at' AS report_created_at
        {join}
        LEFT JOIN financial_reports r ON r.company_number=f.company_number AND r.year=f.year
            AND r.source_id=f.source_id
        WHERE {where} ORDER BY {ordering} LIMIT :export_limit''').execution_options(
        stream_results=True, yield_per=BATCH
    )

    def chunks():
        try:
            yield '﻿' + encode([COLUMNS])
            result = conn.execute(query, {**params, 'export_limit': EXPORT_LIMIT}).mappings()
            for batch in result.partitions(BATCH):
                # Wage estimates use the list's own per-company rule, one query per batch.
                numbers = [row['registration_number'] for row in batch]
                wages = latest_for_companies(conn, numbers, at.isoformat())
                yield encode(export_row(row, wages.get(row['registration_number']), context) for row in batch)
        finally:
            conn.close()

    filename = f"uznemumu-atlase-{year if year is not None else 'gads'}-dati-{context['snapshot_date']}.csv"
    return total, filename, chunks(), conn.close
