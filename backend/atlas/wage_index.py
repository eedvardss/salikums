"""Sortable latest VID estimates, calculated by the same method as displayed wages."""
from collections import defaultdict
from itertools import groupby

from fastapi import HTTPException
from sqlalchemy import text

from .wages import ANNUAL_TAX, QUARTERLY_TAX, wage_history


def sortable_estimate(records):
    grouped = defaultdict(list)
    for _, table, data in records:
        grouped[table].append(data)
    latest = wage_history(grouped[ANNUAL_TAX], grouped[QUARTERLY_TAX], None)['latest']
    return latest['estimated_monthly_gross_eur'] if latest else None


def rebuild(conn):
    """Atomic snapshot index; stream source groups rather than hold the registry in memory."""
    conn.execute('DROP TABLE IF EXISTS discovery_wages_next, discovery_wage_state_next')
    conn.execute('CREATE TABLE discovery_wages_next(company_number text PRIMARY KEY, monthly_gross numeric)')
    with conn.cursor(name='discovery_wage_sources') as source:
        source.execute('''SELECT company_number,table_name,jsonb_build_object(
            'Taksacijas_gads',data->'Taksacijas_gads',
            'Taksacijas_gads_ceturksnis',data->'Taksacijas_gads_ceturksnis',
            'Videjais_nodarbinato_personu_skaits_cilv',data->'Videjais_nodarbinato_personu_skaits_cilv',
            'Taja_skaita_VSAOI',data->'Taja_skaita_VSAOI',
            'Taja_skaita_VSAOI_summa',data->'Taja_skaita_VSAOI_summa')
            FROM source_records WHERE table_name IN (%s,%s)
            ORDER BY company_number,table_name,source_id''', (ANNUAL_TAX, QUARTERLY_TAX))
        # A COPY on the same connection cannot run while fetching the server cursor.
        batch = []
        for company, records in groupby(source, key=lambda row: row[0]):
            value = sortable_estimate(records)
            if value is not None:
                batch.append((company, value))
            if len(batch) >= 1000:
                with conn.cursor() as writer:
                    writer.executemany('INSERT INTO discovery_wages_next VALUES (%s,%s)', batch)
                batch.clear()
        if batch:
            with conn.cursor() as writer:
                writer.executemany('INSERT INTO discovery_wages_next VALUES (%s,%s)', batch)
    conn.execute('CREATE INDEX ON discovery_wages_next(monthly_gross DESC,company_number)')
    conn.execute('CREATE TABLE discovery_wage_state_next AS SELECT imported_at FROM snapshots WHERE id=1')
    for name in ('discovery_wages', 'discovery_wage_state'):
        conn.execute(f'DROP TABLE IF EXISTS {name}')
        conn.execute(f'ALTER TABLE {name}_next RENAME TO {name}')
        conn.execute(f'ANALYZE {name}')


def ready(conn):
    if not conn.execute(text("SELECT to_regclass('discovery_wage_state')")).scalar():
        raise HTTPException(503, 'Vidējās algas kārtošana tiek sagatavota. Mēģini vēlreiz.')
    if not conn.execute(text('''SELECT 1 FROM discovery_wage_state w
            JOIN snapshots s ON s.imported_at=w.imported_at WHERE s.id=1''')).scalar():
        raise HTTPException(503, 'Vidējās algas kārtošana tiek atjaunota. Mēģini vēlreiz.')


if __name__ == '__main__':
    import psycopg
    from .db import psycopg_url
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(621913)')
        rebuild(conn)
    print('Latest VID wage sorting index published.')
