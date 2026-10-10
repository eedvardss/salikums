"""Vacancy storage, snapshot log and company reads (source: ``atlas.nva_vacancies``).

Each import replaces nothing: a vacancy is upserted under its stable source ID
(``nva:vacancies:<vacancy number>``) with ``first_seen_on`` / ``last_seen_on``;
vacancies absent from the newest file keep their row with ``in_latest = false``
and ``closed_on`` (the first import that no longer listed them, which can mean
filled, withdrawn or expired). Every import also appends to ``vacancy_snapshots``
and stores the open count per employer in ``vacancy_company_counts``, so the
monthly open-vacancy history and later change events can be derived without
re-reading old files.

Rows hold employer registration numbers only, never people.
"""

from collections import Counter
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import text

from .db import engine
from .licences import _SOURCE_DEFINITION, MAX_DROP, SOURCE_COLUMNS, LicenceSnapshotError
from .nva_vacancies import SOURCE_KEY
from .publication import require_publication
from .register_facts import source_view

LOCK = 621917
MAX_ITEMS = 200
RIGA = ZoneInfo('Europe/Riga')

VACANCY_COLUMNS = (
    'id', 'source_key', 'record_number', 'company_number', 'title', 'category', 'salary_from', 'salary_to',
    'salary_unit', 'workload', 'schedule', 'hours_per_week', 'location', 'posted_on', 'updated_on',
    'valid_until', 'url',
)  # fmt: skip
TABLE_DEFINITIONS = {
    'vacancy_sources': f'source_key text PRIMARY KEY, {_SOURCE_DEFINITION}',
    # Append-only: one row per import with the file's provenance and totals.
    'vacancy_snapshots': f'''id bigserial PRIMARY KEY, source_key text NOT NULL, {_SOURCE_DEFINITION},
        snapshot_on date NOT NULL, open_count integer NOT NULL, employer_count integer NOT NULL''',
    'vacancies': '''id text PRIMARY KEY,
        source_key text NOT NULL REFERENCES vacancy_sources (source_key),
        record_number text NOT NULL, company_number text NOT NULL, title text NOT NULL, category text,
        salary_from numeric, salary_to numeric, salary_unit text CHECK (salary_unit IN ('month', 'hour')),
        workload text, schedule text, hours_per_week numeric, location text,
        posted_on date, updated_on date, valid_until date, url text,
        first_seen_on date NOT NULL, last_seen_on date NOT NULL, closed_on date, in_latest boolean NOT NULL,
        UNIQUE (source_key, record_number)''',
    'vacancy_company_counts': '''snapshot_id bigint NOT NULL REFERENCES vacancy_snapshots (id),
        company_number text NOT NULL, open_count integer NOT NULL, PRIMARY KEY (snapshot_id, company_number)''',
}
INDEXES = (
    ('vacancies_company_idx', 'vacancies', '(company_number) WHERE in_latest'),
    ('vacancies_company_all_idx', 'vacancies', '(company_number, first_seen_on)'),
    ('vacancy_snapshots_source_idx', 'vacancy_snapshots', '(source_key, snapshot_on)'),
)

NOTES = [
    'Dati: NVA atvērto datu kopa «Vakances» (CC0), ko NVA atjauno katru dienu. Tajā ir tikai tās vakances, '
    'kas publicētas NVA portālā; tā nav visu Latvijas darba piedāvājumu apkopojums.',
    'Alga ir norādīta tā, kā to publicējusi NVA; datu kopā nav norādīts, vai tā ir bruto. Summas līdz 100 € '
    'uzskatītas par stundas likmi.',
    'Izsludināšanas datums noteikts pēc vakances numura; vakances skaits pa mēnešiem sākas ar mūsu pirmo '
    'datu kopijas iegūšanas dienu.',
]


class VacancySnapshotError(LicenceSnapshotError):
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


def validate_snapshot(snapshot):
    """Structural checks before any database work; raises VacancySnapshotError."""
    sources, records = snapshot['sources'], snapshot['vacancies']
    if [source['source_key'] for source in sources] != [SOURCE_KEY]:
        raise VacancySnapshotError('Snapshot must contain exactly the NVA vacancies source')
    if not records:
        raise VacancySnapshotError('Empty vacancies publication')
    ids = set()
    for record in records:
        if record['source_key'] != SOURCE_KEY or record['id'] != f"{SOURCE_KEY}:{record['record_number']}":
            raise VacancySnapshotError('Misplaced vacancy ID')
        if record['id'] in ids:
            raise VacancySnapshotError('Duplicate vacancy ID')
        ids.add(record['id'])
    if sources[0]['row_count'] != len(records):
        raise VacancySnapshotError('Source row count does not match its records')
    return len(records)


def publish(conn, snapshot, *, allow_drop=False, schema='public'):
    """Record one import: upsert vacancies, close the missing ones, append the snapshot log."""
    count = validate_snapshot(snapshot)
    source = snapshot['sources'][0]
    published_at = datetime.now(UTC)
    snapshot_on = published_at.astimezone(RIGA).date()
    per_company = Counter(record['company_number'] for record in snapshot['vacancies'])
    vacancies = sql.Identifier(schema, 'vacancies')
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
        ensure_schema(conn, schema)
        sources_table = sql.Identifier(schema, 'vacancy_sources')
        previous = conn.execute(
            sql.SQL('SELECT row_count FROM {} WHERE source_key=%s').format(sources_table), (SOURCE_KEY,)
        ).fetchone()
        if previous and not allow_drop and count < previous[0] * MAX_DROP:
            raise VacancySnapshotError(f'{count} vacancies against {previous[0]} previously published')
        columns = sql.SQL(',').join(map(sql.Identifier, SOURCE_COLUMNS))
        placeholders = sql.SQL(',').join(sql.Placeholder() * len(SOURCE_COLUMNS))
        updates = sql.SQL(',').join(sql.SQL('{0}=EXCLUDED.{0}').format(sql.Identifier(c)) for c in SOURCE_COLUMNS[1:])
        values = tuple(
            published_at if c == 'published_at' else Jsonb(source[c]) if c == 'labels' else source[c]
            for c in SOURCE_COLUMNS
        )
        conn.execute(
            sql.SQL('INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (source_key) DO UPDATE SET {}').format(
                sources_table, columns, placeholders, updates
            ),
            values,
        )
        snapshot_id = conn.execute(
            sql.SQL(
                'INSERT INTO {} ({},snapshot_on,open_count,employer_count) VALUES ({},%s,%s,%s) RETURNING id'
            ).format(sql.Identifier(schema, 'vacancy_snapshots'), columns, placeholders),
            (*values, snapshot_on, count, len(per_company)),
        ).fetchone()[0]
        names = sql.SQL(',').join(map(sql.Identifier, VACANCY_COLUMNS))
        changes = sql.SQL(',').join(
            sql.SQL('{0}=EXCLUDED.{0}').format(sql.Identifier(c)) for c in VACANCY_COLUMNS[1:]
        )
        with conn.cursor() as cursor:
            cursor.executemany(
                sql.SQL(
                    '''INSERT INTO {t} ({n},first_seen_on,last_seen_on,closed_on,in_latest)
                    VALUES ({p},%s,%s,NULL,true) ON CONFLICT (id) DO UPDATE SET {c},
                    last_seen_on=EXCLUDED.last_seen_on,closed_on=NULL,in_latest=true'''
                ).format(t=vacancies, n=names, p=sql.SQL(',').join(sql.Placeholder() * len(VACANCY_COLUMNS)), c=changes),
                [(*(r[c] for c in VACANCY_COLUMNS), snapshot_on, snapshot_on) for r in snapshot['vacancies']],
            )
        closed = conn.execute(
            sql.SQL(
                'UPDATE {} SET in_latest=false,closed_on=%s WHERE source_key=%s AND in_latest AND id<>ALL(%s)'
            ).format(vacancies),
            (snapshot_on, SOURCE_KEY, [r['id'] for r in snapshot['vacancies']]),
        ).rowcount
        conn.cursor().executemany(
            sql.SQL('INSERT INTO {} (snapshot_id,company_number,open_count) VALUES (%s,%s,%s)').format(
                sql.Identifier(schema, 'vacancy_company_counts')
            ),
            [(snapshot_id, company, n) for company, n in per_company.items()],
        )
        conn.execute(sql.SQL('ANALYZE {}').format(vacancies))
    return {
        'published_at': published_at.isoformat(),
        'snapshot_id': snapshot_id,
        'snapshot_on': snapshot_on.isoformat(),
        'open_vacancies': count,
        'employers': len(per_company),
        'closed_since_previous': closed,
        'previous_rows': previous[0] if previous else None,
    }


# --- Read side -----------------------------------------------------------------

_OPEN = "v.in_latest AND (v.valid_until IS NULL OR v.valid_until >= (now() AT TIME ZONE 'Europe/Riga')::date)"
_ITEM_COLUMNS = ', '.join(
    f'v.{c}' for c in VACANCY_COLUMNS if c not in ('company_number', 'source_key')
) + ', v.first_seen_on'


def tables_available(conn):
    return bool(
        conn.execute(
            text("SELECT to_regclass('vacancies') IS NOT NULL AND to_regclass('vacancy_company_counts') IS NOT NULL")
        ).scalar()
    )


def item_view(row):
    item = dict(row)
    for key in ('posted_on', 'updated_on', 'valid_until', 'first_seen_on'):
        item[key] = item[key].isoformat() if item[key] else None
    for key in ('salary_from', 'salary_to', 'hours_per_week'):
        item[key] = float(item[key]) if item[key] is not None else None
    item['source'] = SOURCE_KEY
    return item


def open_count(conn, registration_number):
    """Currently open vacancies under this exact number; None when nothing is imported."""
    if not tables_available(conn):
        return None
    return conn.execute(
        text(f'SELECT count(*) FROM vacancies v WHERE v.company_number=:reg AND {_OPEN}'), {'reg': registration_number}
    ).scalar_one()


def monthly_history(conn, registration_number):
    """Open vacancies at the last import of each month; empty unless the employer ever had one."""
    rows = conn.execute(
        text(
            """WITH last AS (SELECT DISTINCT ON (date_trunc('month', snapshot_on)) id, snapshot_on
                FROM vacancy_snapshots WHERE source_key=:source
                ORDER BY date_trunc('month', snapshot_on), id DESC)
            SELECT to_char(l.snapshot_on,'YYYY-MM') AS month, l.snapshot_on, coalesce(c.open_count,0) AS open_vacancies
            FROM last l LEFT JOIN vacancy_company_counts c
                ON c.snapshot_id=l.id AND c.company_number=:reg ORDER BY l.snapshot_on"""
        ),
        {'source': SOURCE_KEY, 'reg': registration_number},
    ).mappings()
    history = [{**row, 'snapshot_on': row['snapshot_on'].isoformat()} for row in rows]
    return history if any(point['open_vacancies'] for point in history) else []


def catalogue(conn):
    """The vacancy source in the snapshot source shape, for the sources page."""
    if not conn.execute(text("SELECT to_regclass('vacancy_sources')")).scalar():
        return []
    return [
        {
            'name': row['source_key'],
            'url': row['dataset_url'],
            'observed_at': (row['source_modified_at'] or row['acquired_at']).isoformat(),
            'description': f"{row['publisher']} · {row['licence_id']} · kopija iegūta "
            f"{row['acquired_at'].date().isoformat()}",
        }
        for row in conn.execute(text('SELECT * FROM vacancy_sources ORDER BY source_key')).mappings()
    ]


def company_vacancies(registration_number):
    require_publication()
    empty = {
        'available': False,
        'registration_number': registration_number,
        'open_count': 0,
        'items': [],
        'history': [],
        'sources': [],
        'notes': NOTES,
    }
    with engine().connect() as conn:
        if not tables_available(conn):
            return empty
        total = open_count(conn, registration_number)
        rows = conn.execute(
            text(
                f"""SELECT {_ITEM_COLUMNS} FROM vacancies v WHERE v.company_number=:reg AND {_OPEN}
                ORDER BY v.posted_on DESC NULLS LAST, v.record_number LIMIT :limit"""
            ),
            {'reg': registration_number, 'limit': MAX_ITEMS},
        ).mappings()
        sources = [
            source_view(row)
            for row in conn.execute(text('SELECT * FROM vacancy_sources ORDER BY source_key')).mappings()
        ]
        as_of = conn.execute(
            text('SELECT max(snapshot_on) FROM vacancy_snapshots WHERE source_key=:s'), {'s': SOURCE_KEY}
        ).scalar()
        return {
            **empty,
            'available': True,
            'open_count': total,
            'items': [item_view(row) for row in rows],
            'history': monthly_history(conn, registration_number),
            'as_of': as_of.isoformat() if as_of else None,
            'sources': sources,
        }
