import os
import sqlite3
import pytest
from atlas.identity_store import stage_identity
from atlas.domain import public_record


@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'),reason='Requires local PostgreSQL')
def test_private_store_roundtrip_mismatched_snapshot_rollback_and_public_redaction():
    import psycopg
    from psycopg.types.json import Jsonb
    from atlas.db import psycopg_url
    src=sqlite3.connect(':memory:')
    src.row_factory=sqlite3.Row
    src.execute('''CREATE TABLE officers (id integer,at_legal_entity_registration_number text,
        name text,entity_type text,latvian_identity_number_masked text,birth_date text)''')
    src.executemany('INSERT INTO officers VALUES (?,?,?,?,?,?)',[(1,'40000000001','Anna Testiņa','NATURAL_PERSON','010190-*****',None),(2,'40000000002','Anna Testiņa','NATURAL_PERSON','010190-*****',None)])
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(621913)')
        conn.execute('CREATE TEMP TABLE source_records_staging (company_number text,table_name text,source_id text,data jsonb) ON COMMIT DROP')
        for row in src.execute('SELECT * FROM officers'):
            conn.execute('INSERT INTO source_records_staging VALUES (%s,%s,%s,%s)',(row['at_legal_entity_registration_number'],'officers',str(row['id']),Jsonb(public_record(dict(row)))))
        try:
            with conn.transaction():
                counts=stage_identity(conn,src,'source_records_staging')
                assert counts['records']==2 and counts['groups']==1
                assert conn.execute('SELECT count(DISTINCT resolved_ref) FROM atlas_private.person_evidence').fetchone()[0]==1
                assert conn.execute("SELECT count(*) FROM source_records_staging WHERE data ? 'latvian_identity_number_masked'").fetchone()[0]==0
                raise RuntimeError('rollback successful fixture publication')
        except RuntimeError:
            pass
        src.execute("UPDATE officers SET name='Changed source' WHERE id=1")
        with pytest.raises(ValueError,match='do not match'):
            with conn.transaction():
                stage_identity(conn,src,'source_records_staging')
        # Neither a test import nor the rejected stale snapshot replaces real data.
        assert conn.execute('SELECT count(*) FROM atlas_private.person_evidence').fetchone()[0]>600000
        conn.rollback()
    src.close()
