"""Backfill display-only given-name/surname order. Never recompute identity groups.

Run: python -m atlas.persons.labels
"""

from types import SimpleNamespace

import psycopg

from ..core.db import psycopg_url
from .identity import normalize_display_labels


def main():
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(621913)")
        rows = conn.execute("""SELECT reference,forename,surname,display_name,match_method
                               FROM atlas_private.person_evidence""").fetchall()
        records = [SimpleNamespace(reference=r[0], forename=r[1], surname=r[2]) for r in rows]
        resolved = {r[0]: {"display_name": r[3], "match_method": r[4]} for r in rows}
        normalize_display_labels(records, resolved)
        updates = [
            (r[0], resolved[r[0]]["display_name"])
            for r in rows
            if resolved[r[0]]["display_name"] != r[3]
        ]
        conn.execute(
            """CREATE TEMP TABLE person_label_updates (reference text PRIMARY KEY,display_name text)
            ON COMMIT DROP"""
        )
        with conn.cursor().copy("COPY person_label_updates FROM STDIN") as copy:
            for update in updates:
                copy.write_row(update)
        conn.execute("""UPDATE atlas_private.person_evidence e SET display_name=u.display_name
                        FROM person_label_updates u WHERE e.reference=u.reference""")
        conn.execute("ANALYZE atlas_private.person_evidence")
    print(f"Updated {len(updates)} display labels; identity grouping unchanged.")


if __name__ == "__main__":
    main()
