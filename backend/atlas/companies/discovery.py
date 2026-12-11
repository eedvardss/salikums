"""Indexed company discovery. All financial filters use one calendar year, individual EUR reports."""

import copy
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg
from fastapi import HTTPException
from sqlalchemy import text

from ..core.db import engine, psycopg_url
from ..core.domain import contains_pattern, search_text
from ..webpresence.publication import lookup as web_lookup
from . import wage_index
from .discovery_signals import (
    REGISTER_FLAGS,
    growth_predicates,
    register_flag_predicate,
    sql_amount,
    sql_number,
)
from .industry_catalogue import (
    CLASSIFICATION,
    NACE_CODE_PATTERN,
    SOURCE_URL,
    industry_options,
)
from .wages import ANNUAL_TAX, latest_for_companies

TABLES = ('discovery_companies', 'discovery_financials', 'discovery_state')
# Industry filters compare dot-free NACE codes: equality (peers) or prefix (discovery).
INDUSTRY_CODE = "replace({}industry,'.','')"
INDUSTRY_CODE_SQL = INDUSTRY_CODE.format('c.')
ORDERING = {
    'turnover': 'f.turnover DESC NULLS LAST',
    'employees': 'f.employees DESC NULLS LAST',
    'wage': 'w.monthly_gross DESC NULLS LAST',
    'name': 'c.name ASC',
}
# One entry: (snapshot imported_at, calendar year) -> aggregate filter options.
_options_cache = {}
# Each company's newest VID annual tax record: the source of its NACE code and of
# its legal address territory (ATVK code and name). Rankings read the same row, and
# the profile picks it by the same order (wages.annual_tax_newest_first): numeric
# tax year, newest first and unknown last, then the last source occurrence.
LATEST_TAX = f'''SELECT DISTINCT ON (company_number) company_number, data
        FROM source_records WHERE table_name='{ANNUAL_TAX}'
        ORDER BY company_number, {sql_number("data->>'Taksacijas_gads'")} DESC NULLS LAST, source_id DESC'''


def rebuild(conn):
    # Called under the snapshot importer lock, or by the standalone backfill below.
    conn.execute('DROP TABLE IF EXISTS ' + ', '.join(f'{name}_next' for name in TABLES))
    conn.execute(
        f'''CREATE TEMP TABLE discovery_base ON COMMIT DROP AS
      WITH tax AS ({LATEST_TAX})
      SELECT c.registration_number, coalesce(nullif(c.data->>'name_in_quotes',''), c.name) AS name,
        c.search_name,c.status,c.address, c.registered_on,
        CASE WHEN trim(tax.data->>'Pamatdarbibas_NACE_kods') ~ '{NACE_CODE_PATTERN}'
          THEN trim(tax.data->>'Pamatdarbibas_NACE_kods') END AS industry,
        tax.data->>'Taksacijas_gads' AS industry_year,
        nullif(trim(tax.data->>'Juridiska_adrese_ATVK_nosaukums'),'') AS municipality,
        nullif(trim(tax.data->>'Juridiska_adrese_ATVK_kods'),'') AS municipality_code
      FROM companies c LEFT JOIN tax ON tax.company_number=c.registration_number'''
    )
    # Normalize once while building (Python accent folding); runtime filters use the column.
    # Joining instead of UPDATE-ing the published table keeps it free of dead tuples.
    conn.execute(
        'CREATE TEMP TABLE discovery_addresses(reg text PRIMARY KEY, normalized text) ON COMMIT DROP'
    )
    rows = conn.execute('SELECT registration_number,address,municipality FROM discovery_base').fetchall()
    with conn.cursor().copy('COPY discovery_addresses FROM STDIN') as copy_rows:
        for reg, address, municipality in rows:
            copy_rows.write_row((reg, search_text(' '.join(filter(None, (address, municipality))))))
    del rows
    conn.execute('''CREATE TABLE discovery_companies_next AS
        SELECT b.*, coalesce(a.normalized, '') AS search_address
        FROM discovery_base b LEFT JOIN discovery_addresses a ON a.reg=b.registration_number''')
    # Select the last filing for each exact calendar year, preserving zeros and unknowns.
    conn.execute(f'''CREATE TABLE discovery_financials_next AS
      WITH filings AS (SELECT DISTINCT ON (company_number,year) company_number,year,source_id,metadata,income
        FROM financial_reports
        WHERE coalesce(nullif(metadata->>'source_type',''), CASE
          WHEN metadata->>'source_schema' LIKE '%%UKGP%%' THEN 'UKGP'
          WHEN metadata->>'source_schema' LIKE '%%BNAGP%%' THEN 'BNAGP'
          WHEN metadata->>'source_schema' LIKE '%%UGP%%' THEN 'UGP' END) IN ('UGP','individual')
          AND metadata->>'currency'='EUR'
          AND metadata->>'year_started_on'=year::text||'-01-01'
          AND metadata->>'year_ended_on'=year::text||'-12-31'
        ORDER BY company_number,year,coalesce(metadata->>'created_at','') DESC,
          CASE WHEN source_id ~ '^[0-9]+$' THEN source_id::numeric END DESC NULLS LAST,source_id DESC)
      SELECT company_number,year,source_id,
        {sql_amount("income->>'net_turnover'")} AS turnover,
        {sql_number("metadata->>'employees'")} AS employees
      FROM filings''')
    for definition in (
        'UNIQUE INDEX ON discovery_companies_next(registration_number)',
        # Industry equality/prefix filters (discovery, competitors) on dot-free codes.
        f"INDEX ON discovery_companies_next(({INDUSTRY_CODE.format('')}) text_pattern_ops)",
        'INDEX ON discovery_companies_next USING gin(search_address gin_trgm_ops)',
        'INDEX ON discovery_companies_next USING gin(search_name gin_trgm_ops)',
        # Municipality cohorts (rankings): VID ATVK code prefix.
        'INDEX ON discovery_companies_next(municipality_code text_pattern_ops)',
        'UNIQUE INDEX ON discovery_financials_next(company_number,year)',
        'INDEX ON discovery_financials_next(year,turnover DESC NULLS LAST)',
        'INDEX ON discovery_financials_next(year,employees DESC NULLS LAST)',
    ):
        conn.execute('CREATE ' + definition)
    conn.execute(
        'CREATE TABLE discovery_state_next AS SELECT observed_at,imported_at FROM snapshots WHERE id=1'
    )
    for name in TABLES:
        conn.execute(f'DROP TABLE IF EXISTS {name}')
        conn.execute(f'ALTER TABLE {name}_next RENAME TO {name}')
        conn.execute(f'ANALYZE {name}')
    wage_index.rebuild(conn)


def _published_state(conn):
    if not conn.execute(text("SELECT to_regclass('discovery_state')")).scalar():
        raise HTTPException(503, 'Uzņēmumu atlase īslaicīgi nav pieejama.')
    state = conn.execute(
        text('''SELECT d.observed_at, d.imported_at FROM discovery_state d
            JOIN snapshots s ON d.imported_at=s.imported_at''')
    ).first()
    if not state or not state.observed_at:
        raise HTTPException(503, 'Uzņēmumu atlase tiek atjaunota. Mēģini vēlreiz.')
    return state


def ready(conn):
    return _published_state(conn).observed_at


def _aggregate_options(conn):
    def counts(sql):
        return conn.execute(text(sql)).mappings().all()

    years = counts('SELECT year,count(*) AS count FROM discovery_financials GROUP BY year ORDER BY year DESC')
    industries = counts('''SELECT industry,count(*) AS count FROM discovery_companies
        WHERE industry IS NOT NULL AND status='active' GROUP BY industry ORDER BY industry''')
    places = counts('''SELECT municipality,count(*) AS count FROM discovery_companies
        WHERE municipality IS NOT NULL AND status='active'
        GROUP BY municipality ORDER BY count(*) DESC LIMIT 100''')
    # Prefer the newest completed year with meaningful filing coverage; no record-specific dates.
    eligible = [r for r in years if r['year'] < datetime.now(UTC).year]
    peak = max([r['count'] for r in eligible], default=0)
    return {
        'years': [r['year'] for r in years],
        'default_year': next((r['year'] for r in eligible if r['count'] >= peak * 0.5), None),
        'industries': industry_options(industries),
        'industry_classification': CLASSIFICATION,
        'industry_source_url': SOURCE_URL,
        'places': [dict(r) for r in places],
    }


def flag_options(conn):
    """Official register flags, available once their source has been imported."""
    tables = {table for _, table, _ in REGISTER_FLAGS.values()}
    present = {t for t in tables if conn.execute(text('SELECT to_regclass(:t)'), {'t': t}).scalar()}
    return [
        {'value': key, 'label': label, 'available': table in present}
        for key, (label, table, _) in REGISTER_FLAGS.items()
    ]


def require_flag(conn, flag):
    _, table = register_flag_predicate(flag)
    if table and not conn.execute(text('SELECT to_regclass(:t)'), {'t': table}).scalar():
        raise HTTPException(503, 'Šis filtrs vēl nav pieejams: avota dati nav importēti.')


def clear_options_cache():
    """Drop the cached filter-option aggregates."""
    _options_cache.clear()


def options():
    """Filter options; the aggregates are computed once per published snapshot and year."""
    with engine().connect() as c:
        state = _published_state(c)
        flags = flag_options(c)
        key = (state.imported_at, datetime.now(UTC).year)
        cached = _options_cache.get(key)
        if cached is None:
            cached = _aggregate_options(c)
            _options_cache.clear()
            _options_cache[key] = cached
    return {**copy.deepcopy(cached), 'flags': flags, 'snapshot_at': state.observed_at.isoformat()}


def _check_ranges(turnover_min, turnover_max, employees_min, employees_max):
    if (turnover_min is not None and turnover_max is not None and turnover_min > turnover_max) or (
        employees_min is not None and employees_max is not None and employees_min > employees_max
    ):
        raise HTTPException(422, 'Diapazona sākums pārsniedz beigas.')


def _text_conditions(status, q, location, industry, params):
    """Status, name/number, address and industry-prefix conditions; their values go into ``params``."""
    conditions = []
    if status != 'all':
        conditions.append('c.status=:status')
        params['status'] = status
    if q.strip():
        conditions.append("(c.search_name LIKE :q ESCAPE '\\' OR c.registration_number=:reg)")
        params.update(q=contains_pattern(q.strip()), reg=q.strip())
    if location.strip():
        conditions.append("c.search_address LIKE :location ESCAPE '\\'")
        params['location'] = contains_pattern(location.strip())
    if industry:
        conditions.append(f"{INDUSTRY_CODE_SQL} LIKE :industry")
        params['industry'] = industry.replace('.', '') + '%'
    return conditions


def _range_conditions(ranges, params):
    """Turnover/employee bounds that are set, as conditions on the selected year's financials."""
    conditions = []
    for key, value, op in ranges:
        if value is not None:
            conditions.append(f"f.{key.split('_')[0]} {op} :{key}")
            params[key] = value
    return conditions


def _flag_conditions(flag):
    try:
        flag_condition, _ = register_flag_predicate(flag)
    except ValueError:
        raise HTTPException(422, 'Nezināms filtrs.') from None
    return [flag_condition] if flag_condition else []


@dataclass(frozen=True)
class Selection:
    join: str
    where: str
    params: dict
    year: int | None
    sort: str
    signals: dict[str, bool]
    flag: str

    def count(self, conn):
        require_flag(conn, self.flag)
        return conn.execute(
            text(f'SELECT count(*) {self.join} WHERE {self.where}'), self.params
        ).scalar_one()

    def ordered_join(self, conn):
        join = self.join
        if self.sort == 'wage':
            wage_index.ready(conn)
            join += ' LEFT JOIN discovery_wages w ON w.company_number=c.registration_number'
        return join, f'{ORDERING[self.sort]},c.registration_number'

    def page(self, conn, limit, offset):
        """A full page of known values is also the exact NULLS LAST page.

        On broad listings the non-null predicate lets PostgreSQL walk the year/metric
        index. For a short page, repeat with the original outer join to interleave
        missing filings and missing values in registration-number order.
        """
        join, ordering = self.ordered_join(conn)
        params = {**self.params, 'limit': limit, 'offset': offset}

        def fetch(extra=''):
            query = text(f'''SELECT c.*,f.turnover,f.employees,f.source_id AS report_id
                {join} WHERE {self.where} {extra}
                ORDER BY {ordering} LIMIT :limit OFFSET :offset''')
            return list(conn.execute(query, params).mappings())

        broad = not self.flag and not any(self.signals.values()) and self.params.keys() <= {'status', 'year'}
        if broad and self.sort in ('turnover', 'employees') and self.year is not None:
            rows = fetch(f'AND f.{self.sort} IS NOT NULL')
            if len(rows) == limit:
                return rows
        return fetch()


def build_selection(
    *,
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
    """Compile the list and export filters once, before applying pagination."""
    _check_ranges(turnover_min, turnover_max, employees_min, employees_max)
    if year is None:
        year = options()['default_year']
    params = {'year': year}
    conditions = _text_conditions(status, q, location, industry, params)
    conditions += _range_conditions(
        [
            ('turnover_min', turnover_min, '>='),
            ('turnover_max', turnover_max, '<='),
            ('employees_min', employees_min, '>='),
            ('employees_max', employees_max, '<='),
        ],
        params,
    )
    signals = {
        'profitable_3y': profitable_3y,
        'turnover_growing': turnover_growing,
        'employees_growing': employees_growing,
        'margin_falling': margin_falling,
    }
    growth_joins, growth_conditions = growth_predicates(**signals)
    conditions.extend(growth_conditions)
    conditions += _flag_conditions(flag)
    where = ' AND '.join(f'({condition})' for condition in conditions) or 'TRUE'
    join = (
        '''FROM discovery_companies c
        LEFT JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year'''
        + growth_joins
    )
    return Selection(join, where, params, year, sort, signals, flag)


def discover(*, limit=25, offset=0, **filters):
    selection = build_selection(**filters)
    year = selection.year
    with engine().connect() as conn:
        at = ready(conn)
        total = selection.count(conn)
        rows = selection.page(conn, limit, offset)
        items = [
            {k: v for k, v in dict(r).items() if k not in ('search_name', 'search_address')} for r in rows
        ]
        wages = latest_for_companies(conn, [item['registration_number'] for item in items], at.isoformat())
        for item in items:
            item["web_presence"] = web_lookup(item["registration_number"])
            item['wage_estimate'] = wages[item['registration_number']]
        return {
            'items': items,
            'total': total,
            'year': year,
            'limit': limit,
            'offset': offset,
            'snapshot_at': at.isoformat(),
            'growth_filters': selection.signals,
            'flag': selection.flag or None,
            'growth_basis': {
                'report_type': 'individual',
                'currency': 'EUR',
                'period': 'calendar_year',
                'year': year,
                'previous_year': year - 1 if year else None,
                'profit_years': list(range(year - 2, year + 1)) if year else [],
                'profit_measure': 'profit_after_tax',
            },
        }


if __name__ == '__main__':
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(621913)')
        rebuild(conn)
    print('Discovery index published.')
