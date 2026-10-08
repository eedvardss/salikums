"""Bring an existing import's read-path indexes in line with the importer, without reimporting.

Run: python -m atlas.person_index
Creates the importer's named indexes concurrently (including the private person
search indexes), then drops the unnamed copies older imports created and the
retired person-name expression index. Future snapshot imports build the same set.
"""

import psycopg

from .db import psycopg_url
from .identity_store import EVIDENCE_INDEXES
from .importer import INDEXES

SPECS = (*INDEXES, *EVIDENCE_INDEXES)
# Expression index for a retired source_records person-name lookup (no query uses it).
LEGACY_INDEXES = {"source_records_person_name_idx"}
SEARCH_INDEX = "person_evidence_search_name_idx"


def superseded_indexes(conn):
    """Legacy indexes the importer used to create unnamed (``<table>_staging_*``) or by hand."""
    tables = sorted({table if "." in table else f"public.{table}" for _, table, _ in SPECS})
    rows = conn.execute(
        """SELECT n.nspname, c.relname, t.relname FROM pg_index i
        JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_class t ON t.oid=i.indrelid JOIN pg_namespace tn ON tn.oid=t.relnamespace
        WHERE tn.nspname || '.' || t.relname = ANY(%s)
          AND NOT EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid=i.indexrelid)""",
        (tables,),
    ).fetchall()
    names = {name for name, _, _ in SPECS}
    return [
        f"{schema}.{index}"
        for schema, index, table in rows
        if index not in names and (index.startswith(f"{table}_staging_") or index in LEGACY_INDEXES)
    ]


def main():
    with psycopg.connect(psycopg_url(), autocommit=True) as conn:
        # Older installations used lower() in a C locale, leaving uppercase
        # Latvian letters unfolded. Retire only that obsolete search expression.
        existing = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE schemaname='atlas_private' AND indexname=%s",
            (SEARCH_INDEX,),
        ).fetchone()
        if existing and "ĀČĒĢĪĶĻŅŠŪŽ" not in existing[0]:
            conn.execute(f"DROP INDEX CONCURRENTLY atlas_private.{SEARCH_INDEX}")
        for name, table, definition in SPECS:
            conn.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {name} ON {table} {definition}")
        for index in superseded_indexes(conn):
            conn.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {index}")
        for table in sorted({table for _, table, _ in SPECS}):
            conn.execute(f"ANALYZE {table}")
    print("Read-path indexes match the importer.")


if __name__ == "__main__":
    main()
