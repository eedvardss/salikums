"""Official register facts about companies: supervisory decisions, lists and statuses.

Register adapters (``vid_registers``, ``ptac_records``, ``iub_complaints``,
``ur_interest_representatives``) hand over validated records keyed on an exact
Latvian legal-entity registration number. Natural persons are never stored:
rows without such a number are counted in diagnostics and dropped.

Publication follows ``atlas.licences``: everything is validated before a
transaction opens, a register replaces only its own sources, a source losing
more than half of its rows is refused, and each publication is appended to
``register_fact_snapshots``. Monthly lists that only show the latest period
(VID minimum-wage employers) accumulate instead: earlier periods stay stored and
``in_latest`` marks the rows of the newest publication.

A listed fact states only that an authority published it on that date. It is
not a verdict about the company.
"""

import json
from datetime import UTC, datetime

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import text

from .db import engine
from .licences import (
    _SOURCE_DEFINITION,
    MAX_DROP,
    SOURCE_COLUMNS,
    LicenceSnapshotError,
    lv_identifier,
)
from .publication import require_publication

# Registers, their sources and whether a source accumulates earlier periods.
REGISTERS = {
    'vid': ('vid:min_wage', 'vid:public_benefit'),
    'ptac': ('ptac:blacklist', 'ptac:decisions', 'ptac:commitments'),
    'iub': ('iub:complaints',),
    'ur': ('ur:interest_representatives',),
}
ACCUMULATING = {'vid:min_wage'}
LOCK = 621916

FACT_COLUMNS = (
    'id', 'source_key', 'register', 'family', 'record_number', 'company_number', 'subject_name', 'role',
    'event_on', 'start_on', 'end_on', 'status', 'status_label', 'title', 'amount', 'currency', 'url',
    'details', 'in_latest',
)  # fmt: skip
TABLE_DEFINITIONS = {
    'register_fact_sources': f'source_key text PRIMARY KEY, {_SOURCE_DEFINITION}',
    'register_fact_snapshots': f'id bigserial PRIMARY KEY, source_key text NOT NULL, {_SOURCE_DEFINITION}',
    'register_facts': '''id text PRIMARY KEY,
        source_key text NOT NULL REFERENCES register_fact_sources (source_key),
        register text NOT NULL, family text NOT NULL, record_number text NOT NULL,
        company_number text NOT NULL, subject_name text NOT NULL, role text,
        event_on date, start_on date, end_on date, status text, status_label text, title text,
        amount numeric, currency text, url text, details jsonb NOT NULL, in_latest boolean NOT NULL,
        UNIQUE (source_key, record_number)''',
}
INDEXES = (
    ('register_facts_company_idx', 'register_facts', '(company_number, family)'),
    # Discovery filters: companies with a fact of one family in the newest list.
    ('register_facts_family_idx', 'register_facts', '(family, company_number) WHERE in_latest'),
    ('register_fact_snapshots_source_idx', 'register_fact_snapshots', '(source_key, published_at)'),
)


class FactSnapshotError(LicenceSnapshotError):
    """A snapshot that must not replace the published one."""


def ensure_schema(conn, schema='public'):
    for table, definition in TABLE_DEFINITIONS.items():
        conn.execute(
            sql.SQL('CREATE TABLE IF NOT EXISTS {} ({})').format(sql.Identifier(schema, table), sql.SQL(definition))
        )
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL('CREATE INDEX IF NOT EXISTS {} ON {} {}').format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


def validate_snapshot(register, snapshot):
    """Structural checks before any database work; raises FactSnapshotError."""
    allowed = REGISTERS.get(register)
    if not allowed:
        raise FactSnapshotError('Unknown register')
    sources, records = snapshot['sources'], snapshot['facts']
    keys = [source['source_key'] for source in sources]
    if sorted(keys) != sorted(allowed):
        raise FactSnapshotError('Snapshot must contain every source of its register')
    counts = dict.fromkeys(keys, 0)
    ids = set()
    for record in records:
        key = record['source_key']
        if key not in counts or record['register'] != register:
            raise FactSnapshotError('Record outside its register namespace')
        if record['id'] != f"{key}:{record['record_number']}" or record['id'] in ids:
            raise FactSnapshotError('Duplicate or misplaced record ID')
        if not lv_identifier(record['company_number']):
            raise FactSnapshotError('Record without a Latvian legal-entity number')
        if not record['subject_name']:
            raise FactSnapshotError('Record without a published name')
        ids.add(record['id'])
        counts[key] += 1
    for source in sources:
        if source['register'] != register:
            raise FactSnapshotError('Source outside its register namespace')
        # An empty list can be genuine (e.g. no open commitments) but never for a whole register.
        if source['row_count'] != counts[source['source_key']]:
            raise FactSnapshotError('Source row count does not match its records')
    if not any(counts.values()):
        raise FactSnapshotError('Empty register publication')
    return counts


def publish_register(conn, register, snapshot, *, allow_drop=False, schema='public'):
    """Replace (or, for accumulating sources, extend) one register's facts atomically."""
    counts = validate_snapshot(register, snapshot)
    published_at = datetime.now(UTC)
    keys = list(counts)
    replaced = [key for key in keys if key not in ACCUMULATING]
    accumulated = [key for key in keys if key in ACCUMULATING]
    facts_table = sql.Identifier(schema, 'register_facts')
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
        ensure_schema(conn, schema)
        sources_table = sql.Identifier(schema, 'register_fact_sources')
        previous = dict(
            conn.execute(
                sql.SQL('SELECT source_key,row_count FROM {} WHERE source_key=ANY(%s)').format(sources_table),
                (keys,),
            ).fetchall()
        )
        if not allow_drop:
            for key, count in counts.items():
                if previous.get(key) and count < previous[key] * MAX_DROP:
                    raise FactSnapshotError(f'{key}: {count} rows against {previous[key]} previously published')
        conn.execute(
            sql.SQL('CREATE TEMP TABLE register_facts_staging (LIKE {} INCLUDING ALL) ON COMMIT DROP').format(
                facts_table
            )
        )
        columns = sql.SQL(',').join(map(sql.Identifier, FACT_COLUMNS))
        with conn.cursor().copy(sql.SQL('COPY register_facts_staging ({}) FROM STDIN').format(columns)) as copy:
            for record in snapshot['facts']:
                copy.write_row(
                    tuple(
                        json.dumps(record[c], ensure_ascii=False, default=str)
                        if c == 'details'
                        else True
                        if c == 'in_latest'
                        else record.get(c)
                        for c in FACT_COLUMNS
                    )
                )
        staged = dict(conn.execute('SELECT source_key,count(*) FROM register_facts_staging GROUP BY 1').fetchall())
        if staged != {key: count for key, count in counts.items() if count}:
            raise FactSnapshotError('Staged rows differ from the validated snapshot')
        source_columns = sql.SQL(',').join(map(sql.Identifier, SOURCE_COLUMNS))
        placeholders = sql.SQL(',').join(sql.Placeholder() * len(SOURCE_COLUMNS))
        updates = sql.SQL(',').join(sql.SQL('{0}=EXCLUDED.{0}').format(sql.Identifier(c)) for c in SOURCE_COLUMNS[1:])
        for source in snapshot['sources']:
            values = tuple(
                published_at
                if column == 'published_at'
                else Jsonb(source[column])
                if column == 'labels'
                else source[column]
                for column in SOURCE_COLUMNS
            )
            conn.execute(
                sql.SQL('INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (source_key) DO UPDATE SET {}').format(
                    sources_table, source_columns, placeholders, updates
                ),
                values,
            )
            conn.execute(
                sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(
                    sql.Identifier(schema, 'register_fact_snapshots'), source_columns, placeholders
                ),
                values,
            )
        conn.execute(sql.SQL('DELETE FROM {} WHERE source_key=ANY(%s)').format(facts_table), (replaced,))
        if accumulated:
            # Earlier periods stay; rows republished now replace their stored version.
            conn.execute(
                sql.SQL('DELETE FROM {} f USING register_facts_staging s WHERE f.id=s.id').format(facts_table)
            )
            conn.execute(
                sql.SQL('UPDATE {} SET in_latest=false WHERE source_key=ANY(%s) AND in_latest').format(facts_table),
                (accumulated,),
            )
        conn.execute(
            sql.SQL('INSERT INTO {} ({}) SELECT {} FROM register_facts_staging').format(facts_table, columns, columns)
        )
        conn.execute('DROP TABLE register_facts_staging')
        conn.execute(sql.SQL('ANALYZE {}').format(facts_table))
        stored = dict(
            conn.execute(
                sql.SQL('SELECT source_key,count(*) FROM {} WHERE register=%s GROUP BY 1').format(facts_table),
                (register,),
            ).fetchall()
        )
        matched = None
        if conn.execute('SELECT to_regclass(%s)', (f'{schema}.companies',)).fetchone()[0]:
            matched = conn.execute(
                sql.SQL(
                    """SELECT count(DISTINCT f.company_number), count(DISTINCT c.registration_number) FROM {} f
                    LEFT JOIN {} c ON c.registration_number=f.company_number WHERE f.register=%s AND f.in_latest"""
                ).format(facts_table, sql.Identifier(schema, 'companies')),
                (register,),
            ).fetchone()
    return {
        'register': register,
        'published_at': published_at.isoformat(),
        'rows': counts,
        'stored_rows': stored,
        'previous_rows': previous,
        'companies': matched[0] if matched else None,
        'companies_in_register': matched[1] if matched else None,
    }


# --- Read side -----------------------------------------------------------------

NOTES = [
    ('Ieraksts nozīmē tikai to, ka iestāde to publicējusi savā atvērto datu kopā norādītajā datumā. '
    'Tas nav Salikuma vērtējums par uzņēmumu.'),
    ('Ieraksti sasaistīti ar uzņēmumu tikai pēc precīza reģistrācijas numura (IUB sūdzībās — pēc '
    'precīza, viennozīmīga nosaukuma). Fiziskas personas netiek rādītas.'),
    ('Ieraksta neesamība nenozīmē, ka lēmumu, sūdzību vai statusa izmaiņu nav bijis: datu kopās ir tikai '
    'iestāžu publicētie ieraksti un periodi.'),
]
# Families shown on the overview (highlights, wage card, statuses): small by nature.
OVERVIEW_FAMILIES = ('min_wage', 'blacklist', 'decisions', 'commitments', 'public_benefit', 'interest_representatives')
MAX_ITEMS = 200
_DATE_FIELDS = ('event_on', 'start_on', 'end_on')
_ITEM_COLUMNS = ', '.join(c for c in FACT_COLUMNS if c not in ('register', 'company_number'))
_ORDER = 'in_latest DESC, coalesce(event_on, start_on) DESC NULLS LAST, id'


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('register_facts') IS NOT NULL AND to_regclass('register_fact_sources') IS NOT NULL"
            )
        ).scalar()
    )


def source_view(row):
    return {
        'key': row['source_key'],
        'register': row['register'],
        'family': row['family'],
        'title': row['title'],
        'publisher': row['publisher'],
        'dataset_url': row['dataset_url'],
        'licence_id': row['licence_id'],
        'source_modified_at': row['source_modified_at'].isoformat() if row['source_modified_at'] else None,
        'acquired_at': row['acquired_at'].isoformat(),
        'published_at': row['published_at'].isoformat(),
        'row_count': row['row_count'],
        'labels': row['labels'],
    }


def item_view(row):
    item = dict(row)
    for key in _DATE_FIELDS:
        item[key] = item[key].isoformat() if item[key] else None
    if item['amount'] is not None:
        item['amount'] = float(item['amount'])
    item['source'] = item.pop('source_key')
    return item


def sources(conn):
    return [
        source_view(row)
        for row in conn.execute(text('SELECT * FROM register_fact_sources ORDER BY register, source_key')).mappings()
    ]


def company_facts(conn, registration_number, families=None):
    """Item views for one company, newest first, at most MAX_ITEMS per family."""
    rows = conn.execute(
        text(
            f"""SELECT {_ITEM_COLUMNS} FROM (
                SELECT *, row_number() OVER (PARTITION BY family ORDER BY {_ORDER}) AS position
                FROM register_facts WHERE company_number=:reg
                    AND (CAST(:families AS text[]) IS NULL OR family=ANY(CAST(:families AS text[])))) ranked
            WHERE position<=:limit ORDER BY {_ORDER}"""
        ),
        {'reg': registration_number, 'families': list(families) if families else None, 'limit': MAX_ITEMS},
    ).mappings()
    return [item_view(row) for row in rows]


def family_counts(conn, registration_number):
    return dict(
        conn.execute(
            text('SELECT family,count(*) FROM register_facts WHERE company_number=:reg GROUP BY family'),
            {'reg': registration_number},
        ).all()
    )


def overview(conn, registration_number):
    """Small overview payload: counts per family and the overview families' items."""
    if not tables_available(conn):
        return {'available': False, 'counts': {}, 'items': [], 'sources': []}
    counts = family_counts(conn, registration_number)
    items = company_facts(conn, registration_number, OVERVIEW_FAMILIES) if counts else []
    used = {item['source'] for item in items}
    return {
        'available': True,
        'counts': counts,
        'items': items,
        'sources': [source for source in sources(conn) if source['key'] in used],
    }


def company_records(registration_number):
    require_publication()
    empty = {
        'available': False,
        'registration_number': registration_number,
        'counts': {},
        'items': [],
        'sources': [],
        'notes': NOTES,
    }
    with engine().connect() as conn:
        if not tables_available(conn):
            return empty
        counts = family_counts(conn, registration_number)
        items = company_facts(conn, registration_number) if counts else []
        return {**empty, 'available': True, 'counts': counts, 'items': items, 'sources': sources(conn)}


def catalogue(conn):
    """Register-fact and licence sources in the snapshot source shape, for the sources page."""
    entries = []
    for table in ('register_fact_sources', 'licence_sources'):
        if not conn.execute(text('SELECT to_regclass(:t)'), {'t': table}).scalar():
            continue
        entries += [
            {
                'name': row['source_key'],
                'url': row['dataset_url'],
                'observed_at': (row['source_modified_at'] or row['acquired_at']).isoformat(),
                'description': f"{row['publisher']} · {row['licence_id']} · kopija iegūta "
                f"{row['acquired_at'].date().isoformat()}",
            }
            for row in conn.execute(text(f'SELECT * FROM {table} ORDER BY source_key')).mappings()
        ]
    return entries


def batch_facts(conn, numbers, families):
    """{company number: [item views]} for screening; the caller checks tables_available."""
    if not numbers:
        return {}
    rows = conn.execute(
        text(
            f"""SELECT company_number, {_ITEM_COLUMNS} FROM register_facts
            WHERE company_number=ANY(CAST(:numbers AS text[])) AND family=ANY(CAST(:families AS text[]))
            ORDER BY company_number, {_ORDER}"""
        ),
        {'numbers': list(numbers), 'families': list(families)},
    ).mappings()
    result = {}
    for row in rows:
        row = dict(row)
        result.setdefault(row.pop('company_number'), []).append(item_view(row))
    return result
