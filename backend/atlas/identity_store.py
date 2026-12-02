"""Atomic private evidence import/backfill from the SAME immutable SQLite snapshot.

Run: python -m atlas.identity_store PATH/ur_data.db
Only aggregates are logged. Source personal codes and birth fields never enter
public source_records, API responses, MCP results, URLs or public identifiers.
"""

import argparse
import sqlite3
from dataclasses import asdict
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from sqlalchemy import text

from .db import create_indexes, psycopg_url, rename_staged_indexes
from .domain import clean, public_record
from .people import PERSON_TABLES, parse_reference
from .person_identity import Evidence, extract_evidence, resolve_records
from .person_search import PERSON_SEARCH_SQL
from .suppress import drop_staged

STAGING = '_staging'
RESOLUTION_COLUMNS = (
    'resolved_ref',
    'display_name',
    'name_keys',
    'match_method',
    'resolution_reason',
    'resolver_version',
)
# (name, table, definition); see db.create_indexes.
EVIDENCE_INDEXES = (
    # Company pages, occurrence joins with source_records, professional matches.
    (
        'person_evidence_source_record_idx',
        'atlas_private.person_evidence',
        '(company_number,table_name,source_id)',
    ),
    # Whole-group reads: person overview, search summaries, graph expansion.
    ('person_evidence_resolved_ref_idx', 'atlas_private.person_evidence', '(resolved_ref)'),
    # Same-name candidates (name_keys && ...).
    ('person_evidence_name_keys_idx', 'atlas_private.person_evidence', 'USING gin (name_keys)'),
    # Accent-folded person search (LIKE '%...%').
    (
        'person_evidence_search_name_idx',
        'atlas_private.person_evidence',
        f'USING gin (({PERSON_SEARCH_SQL}) gin_trgm_ops)',
    ),
)


def stage_identity(conn, src, source_table='source_records'):
    if source_table not in ('source_records', 'source_records_staging'):
        raise ValueError('Invalid source table')
    conn.execute('CREATE SCHEMA IF NOT EXISTS atlas_private')
    conn.execute('REVOKE ALL ON SCHEMA atlas_private FROM PUBLIC')
    conn.execute('''CREATE TABLE IF NOT EXISTS atlas_private.person_separations
                    (reference text PRIMARY KEY, reason text NOT NULL, created_at timestamptz DEFAULT now())''')
    conn.execute('DROP TABLE IF EXISTS atlas_private.person_evidence_staging')
    conn.execute('''CREATE TABLE atlas_private.person_evidence_staging (
        reference text PRIMARY KEY, company_number text NOT NULL, table_name text NOT NULL,
        source_id text NOT NULL,
        source_name text NOT NULL, forename text NOT NULL, surname text NOT NULL,
        masked_code text, birth_month text, nationality text, residence text,
        invalid_evidence boolean NOT NULL,
        source_payload jsonb, resolved_ref text, display_name text, name_keys text[], match_method text,
        resolution_reason text, resolver_version text)''')
    tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    columns = ','.join(Evidence.__dataclass_fields__)
    with conn.cursor().copy(
        f'COPY atlas_private.person_evidence_staging ({columns},source_payload) FROM STDIN'
    ) as copy:
        for table in PERSON_TABLES:
            if table not in tables:
                continue
            company_key = (
                'legal_entity_registration_number'
                if table == 'beneficial_owners'
                else 'at_legal_entity_registration_number'
            )
            for raw in src.execute(f'SELECT * FROM {table}'):
                row = dict(raw)
                company = clean(row.get(company_key))
                evidence = extract_evidence(table, company, row) if company else None
                if evidence:
                    copy.write_row((*asdict(evidence).values(), Jsonb(public_record(row))))
    # Check every source field before attaching evidence. Stale snapshots cannot
    # enrich a reused row ID, and rows outside the imported company set are dropped.
    conn.execute(f'''DELETE FROM atlas_private.person_evidence_staging e WHERE NOT EXISTS
        (SELECT 1 FROM {source_table} s WHERE s.company_number=e.company_number
         AND s.table_name=e.table_name AND s.source_id=e.source_id AND s.data=e.source_payload)''')
    missing = conn.execute(f'''SELECT count(*) FROM {source_table} s
        WHERE (s.table_name='beneficial_owners' OR (s.table_name IN ('officers','members','stockholders')
               AND s.data->>'entity_type'='NATURAL_PERSON'))
        AND coalesce(nullif(btrim(s.data->>'name'),''),nullif(btrim(s.data->>'forename'),''),
                     nullif(btrim(s.data->>'surname'),'')) IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM atlas_private.person_evidence_staging e
          WHERE s.company_number=e.company_number AND s.table_name=e.table_name
            AND s.source_id=e.source_id)''')
    if missing := missing.fetchone()[0]:
        raise ValueError(
            f'{missing} person records do not match the imported snapshot; publication cancelled'
        )
    conn.execute('ALTER TABLE atlas_private.person_evidence_staging DROP COLUMN source_payload')
    records = [
        Evidence(*row) for row in conn.execute(f'SELECT {columns} FROM atlas_private.person_evidence_staging')
    ]
    separated = [r[0] for r in conn.execute('SELECT reference FROM atlas_private.person_separations')]
    # Rights requests and the special-category switch apply before anything is resolved or published.
    dropped = drop_staged(conn, records, 'atlas_private.person_evidence_staging', source_table, separated)
    records = [r for r in records if r.reference not in dropped]
    resolutions = resolve_records(records, separated)
    conn.execute('''CREATE TEMP TABLE person_resolution_updates
        (reference text, resolved_ref text, display_name text, name_keys text[], match_method text,
         resolution_reason text, resolver_version text) ON COMMIT DROP''')
    with conn.cursor().copy('COPY person_resolution_updates FROM STDIN') as copy:
        for reference, resolution in resolutions.items():
            copy.write_row((reference, *resolution.values()))
    conn.execute('''UPDATE atlas_private.person_evidence_staging e SET
        resolved_ref=u.resolved_ref,display_name=u.display_name,name_keys=u.name_keys,
        match_method=u.match_method,resolution_reason=u.resolution_reason,resolver_version=u.resolver_version
        FROM person_resolution_updates u WHERE e.reference=u.reference''')
    # One ALTER validates every resolution column in a single table scan.
    conn.execute(
        'ALTER TABLE atlas_private.person_evidence_staging '
        + ', '.join(f'ALTER COLUMN {column} SET NOT NULL' for column in RESOLUTION_COLUMNS)
    )
    create_indexes(conn, EVIDENCE_INDEXES, STAGING)
    conn.execute('DROP TABLE IF EXISTS atlas_private.person_evidence')
    conn.execute('ALTER TABLE atlas_private.person_evidence_staging RENAME TO person_evidence')
    rename_staged_indexes(conn, EVIDENCE_INDEXES, STAGING)
    conn.execute('REVOKE ALL ON ALL TABLES IN SCHEMA atlas_private FROM PUBLIC')
    conn.execute('ANALYZE atlas_private.person_evidence')
    return {
        'records': len(records),
        'groups': len({r['resolved_ref'] for r in resolutions.values()}),
        'corroborated_records': sum(r['match_method'] == 'name_mask' for r in resolutions.values()),
        'separated_records': len(separated),
        'suppressed_records': len(dropped),
    }


def company_resolutions(conn, company):
    # Deliberate public-safe projection. Matching evidence must not leak into raw rows.
    return {
        row['reference']: dict(row)
        for row in conn.execute(
            text('''
        SELECT reference,resolved_ref,display_name,match_method FROM atlas_private.person_evidence
        WHERE company_number=:company'''),
            {'company': company},
        ).mappings()
    }


def backfill(path, separate=None, reason=None, clear=None):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as src, psycopg.connect(psycopg_url()) as conn:
        src.row_factory = sqlite3.Row
        conn.execute('SELECT pg_advisory_xact_lock(621913)')
        snapshot_path = conn.execute('SELECT source_path FROM snapshots WHERE id=1').fetchone()[0]
        if Path(snapshot_path).resolve() != path:
            raise ValueError('Use the input file of the currently imported snapshot')
        if separate or clear:
            reference = separate or clear
            table, company, source_id = parse_reference(reference)
            if not conn.execute(
                'SELECT 1 FROM source_records WHERE table_name=%s AND company_number=%s AND source_id=%s',
                (table, company, source_id),
            ).fetchone():
                raise ValueError('Unknown source occurrence')
            if separate:
                if not reason or not reason.strip():
                    raise ValueError('A reason is required for a separation')
                conn.execute(
                    '''INSERT INTO atlas_private.person_separations (reference,reason) VALUES (%s,%s)
                    ON CONFLICT (reference) DO UPDATE SET reason=excluded.reason''',
                    (separate, reason),
                )
            else:
                conn.execute('DELETE FROM atlas_private.person_separations WHERE reference=%s', (clear,))
        counts = stage_identity(conn, src)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--separate', help='Keep one reviewed source occurrence out of automatic groups')
    group.add_argument('--clear-separation', help='Remove an earlier separation and rebuild')
    parser.add_argument('--reason')
    args = parser.parse_args()
    print(backfill(args.source, args.separate, args.reason, args.clear_separation))


if __name__ == '__main__':
    main()
