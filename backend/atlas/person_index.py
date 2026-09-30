"""Add the person-name index to an existing import without reimporting its data.

Run: python -m atlas.person_index
Future snapshot imports create the same index on staging before publication.
"""
import psycopg
from .db import psycopg_url
from .person_lookup import PERSON_NAME_SQL, PERSON_PREDICATE
from .person_search import PERSON_SEARCH_SQL

def main():
    with psycopg.connect(psycopg_url(), autocommit=True) as conn:
        conn.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS source_records_person_name_idx ON source_records (({PERSON_NAME_SQL})) WHERE {PERSON_PREDICATE}")
        conn.execute("ANALYZE source_records")
        # Older installations used lower() in a C locale, leaving uppercase
        # Latvian letters unfolded. Retire only that obsolete search expression.
        existing = conn.execute("SELECT indexdef FROM pg_indexes WHERE schemaname='atlas_private' AND indexname='person_evidence_search_name_idx'").fetchone()
        if existing and 'ĀČĒĢĪĶĻŅŠŪŽ' not in existing[0]:
            conn.execute('DROP INDEX CONCURRENTLY atlas_private.person_evidence_search_name_idx')
        conn.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS person_evidence_search_name_idx ON atlas_private.person_evidence USING gin (({PERSON_SEARCH_SQL}) gin_trgm_ops)")
        conn.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS person_evidence_source_record_idx ON atlas_private.person_evidence (company_number,table_name,source_id)")
        conn.execute("ANALYZE atlas_private.person_evidence")
    print("Person-name lookup index ready.")

if __name__ == "__main__":
    main()
