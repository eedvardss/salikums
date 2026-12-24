"""Atomic private evidence import/backfill from the SAME immutable SQLite snapshot.

Run: python -m atlas.persons.identity_store PATH/ur_data.db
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

from ..core.db import create_indexes, psycopg_url, rename_staged_indexes
from ..core.domain import clean, public_record
from .identity import Evidence, extract_evidence, resolve_records
from .presentation import PERSON_TABLES, parse_reference
from .search import SEARCH_NAMES, search_names_sql
from .suppress import drop_staged

STAGING = "_staging"
RESOLUTION_COLUMNS = (
    "resolved_ref",
    "display_name",
    "name_keys",
    "match_method",
    "resolution_reason",
    "resolver_version",
)
# (name, table, definition); see db.create_indexes.
EVIDENCE_INDEXES = (
    # Company pages, occurrence joins with source_records, professional matches.
    (
        "person_evidence_source_record_idx",
        "atlas_private.person_evidence",
        "(company_number,table_name,source_id)",
    ),
    # Whole-group reads: person overview, search summaries, graph expansion.
    ("person_evidence_resolved_ref_idx", "atlas_private.person_evidence", "(resolved_ref)"),
    # Same-name candidates (name_keys && ...).
    ("person_evidence_name_keys_idx", "atlas_private.person_evidence", "USING gin (name_keys)"),
)


EVIDENCE = "atlas_private.person_evidence"
STAGED_EVIDENCE = f"{EVIDENCE}{STAGING}"
_EVIDENCE_COLUMNS = ",".join(Evidence.__dataclass_fields__)
SEARCH_NAME_INDEXES = (
    # Accent-folded person search (LIKE '%...%') over one row per group spelling.
    ("person_search_names_search_idx", SEARCH_NAMES, "USING gin (search_name gin_trgm_ops)"),
    # Groups reached through a professional affiliation.
    ("person_search_names_ref_idx", SEARCH_NAMES, "(resolved_ref)"),
)
# Statement triggers recompute only the groups an edit touches (rights-request
# deletions, display-label backfills), so search never shows a removed or renamed
# person. Bulk builds stage the table without them and install them on publication.
SEARCH_NAMES_REFRESH = f"""CREATE OR REPLACE FUNCTION atlas_private.refresh_person_search_names()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE refs text[];
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT array_agg(DISTINCT resolved_ref) INTO refs FROM new_rows;
    ELSIF TG_OP = 'DELETE' THEN
        SELECT array_agg(DISTINCT resolved_ref) INTO refs FROM old_rows;
    ELSE
        SELECT array_agg(DISTINCT resolved_ref) INTO refs
        FROM (SELECT resolved_ref FROM old_rows UNION ALL SELECT resolved_ref FROM new_rows) changed;
    END IF;
    DELETE FROM {SEARCH_NAMES} WHERE resolved_ref = ANY(refs);
    INSERT INTO {SEARCH_NAMES} (resolved_ref, search_name, name, sort_name)
    {search_names_sql(EVIDENCE, "refs")};
    RETURN NULL;
END $$"""
# PostgreSQL allows transition tables on single-event triggers only.
SEARCH_NAMES_TRIGGERS = {
    "INSERT": "REFERENCING NEW TABLE AS new_rows",
    "UPDATE": "REFERENCING OLD TABLE AS old_rows NEW TABLE AS new_rows",
    "DELETE": "REFERENCING OLD TABLE AS old_rows",
}


def stage_search_names(conn, evidence):
    """Build ``SEARCH_NAMES`` + STAGING from ``evidence`` (staged or published) with its indexes."""
    conn.execute(f"DROP TABLE IF EXISTS {SEARCH_NAMES}{STAGING}")
    conn.execute(f"CREATE TABLE {SEARCH_NAMES}{STAGING} AS {search_names_sql(evidence)}")
    create_indexes(conn, SEARCH_NAME_INDEXES, STAGING)


def publish_search_names(conn):
    """Swap the staged search names in and keep them in step with the published evidence."""
    conn.execute(f"DROP TABLE IF EXISTS {SEARCH_NAMES}")
    conn.execute(f"ALTER TABLE {SEARCH_NAMES}{STAGING} RENAME TO {SEARCH_NAMES.partition('.')[2]}")
    rename_staged_indexes(conn, SEARCH_NAME_INDEXES, STAGING)
    conn.execute(SEARCH_NAMES_REFRESH)
    conn.execute("REVOKE ALL ON FUNCTION atlas_private.refresh_person_search_names() FROM PUBLIC")
    for event, transition in SEARCH_NAMES_TRIGGERS.items():
        conn.execute(f"""CREATE OR REPLACE TRIGGER person_search_names_{event.lower()}
            AFTER {event} ON {EVIDENCE} {transition}
            FOR EACH STATEMENT EXECUTE FUNCTION atlas_private.refresh_person_search_names()""")
    conn.execute(f"REVOKE ALL ON {SEARCH_NAMES} FROM PUBLIC")
    conn.execute(f"ANALYZE {SEARCH_NAMES}")


def rebuild_search_names(conn):
    """Rebuild search names from the published evidence (``python -m atlas.persons.index``)."""
    stage_search_names(conn, EVIDENCE)
    publish_search_names(conn)


def _create_staging(conn):
    conn.execute("CREATE SCHEMA IF NOT EXISTS atlas_private")
    conn.execute("REVOKE ALL ON SCHEMA atlas_private FROM PUBLIC")
    conn.execute("""CREATE TABLE IF NOT EXISTS atlas_private.person_separations
                    (reference text PRIMARY KEY, reason text NOT NULL, created_at timestamptz DEFAULT now())""")
    conn.execute(f"DROP TABLE IF EXISTS {STAGED_EVIDENCE}")
    conn.execute(f"""CREATE TABLE {STAGED_EVIDENCE} (
        reference text PRIMARY KEY, company_number text NOT NULL, table_name text NOT NULL,
        source_id text NOT NULL,
        source_name text NOT NULL, forename text NOT NULL, surname text NOT NULL,
        masked_code text, birth_month text, nationality text, residence text,
        invalid_evidence boolean NOT NULL,
        source_payload jsonb, resolved_ref text, display_name text, name_keys text[], match_method text,
        resolution_reason text, resolver_version text)""")


def _snapshot_evidence(src):
    """(evidence, public source row) for every natural person in the SQLite snapshot."""
    available = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in PERSON_TABLES:
        if table not in available:
            continue
        company_key = (
            "legal_entity_registration_number"
            if table == "beneficial_owners"
            else "at_legal_entity_registration_number"
        )
        for raw in src.execute(f"SELECT * FROM {table}"):
            row = dict(raw)
            company = clean(row.get(company_key))
            evidence = extract_evidence(table, company, row) if company else None
            if evidence:
                yield evidence, public_record(row)


def _load_evidence(conn, src):
    with conn.cursor().copy(
        f"COPY {STAGED_EVIDENCE} ({_EVIDENCE_COLUMNS},source_payload) FROM STDIN"
    ) as copy:
        for evidence, public_row in _snapshot_evidence(src):
            copy.write_row((*asdict(evidence).values(), Jsonb(public_row)))


def _match_imported_snapshot(conn, source_table):
    """Keep only evidence of imported rows; refuse when an imported person has none.

    Checks every source field before attaching evidence. Stale snapshots cannot
    enrich a reused row ID, and rows outside the imported company set are dropped.
    """
    conn.execute(f"""DELETE FROM {STAGED_EVIDENCE} e WHERE NOT EXISTS
        (SELECT 1 FROM {source_table} s WHERE s.company_number=e.company_number
         AND s.table_name=e.table_name AND s.source_id=e.source_id AND s.data=e.source_payload)""")
    missing = conn.execute(f"""SELECT count(*) FROM {source_table} s
        WHERE (s.table_name='beneficial_owners' OR (s.table_name IN ('officers','members','stockholders')
               AND s.data->>'entity_type'='NATURAL_PERSON'))
        AND coalesce(nullif(btrim(s.data->>'name'),''),nullif(btrim(s.data->>'forename'),''),
                     nullif(btrim(s.data->>'surname'),'')) IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM {STAGED_EVIDENCE} e
          WHERE s.company_number=e.company_number AND s.table_name=e.table_name
            AND s.source_id=e.source_id)""").fetchone()[0]
    if missing:
        raise ValueError(
            f"{missing} person records do not match the imported snapshot; publication cancelled"
        )
    conn.execute(f"ALTER TABLE {STAGED_EVIDENCE} DROP COLUMN source_payload")


def _store_resolutions(conn, resolutions):
    """Write each record's resolved group next to its evidence."""
    conn.execute("""CREATE TEMP TABLE person_resolution_updates
        (reference text, resolved_ref text, display_name text, name_keys text[], match_method text,
         resolution_reason text, resolver_version text) ON COMMIT DROP""")
    with conn.cursor().copy("COPY person_resolution_updates FROM STDIN") as copy:
        for reference, resolution in resolutions.items():
            copy.write_row((reference, *resolution.values()))
    conn.execute(f"""UPDATE {STAGED_EVIDENCE} e SET
        resolved_ref=u.resolved_ref,display_name=u.display_name,name_keys=u.name_keys,
        match_method=u.match_method,resolution_reason=u.resolution_reason,resolver_version=u.resolver_version
        FROM person_resolution_updates u WHERE e.reference=u.reference""")
    # One ALTER validates every resolution column in a single table scan.
    conn.execute(
        f"ALTER TABLE {STAGED_EVIDENCE} "
        + ", ".join(f"ALTER COLUMN {column} SET NOT NULL" for column in RESOLUTION_COLUMNS)
    )


def _publish_evidence(conn):
    """Swap the staged evidence in, together with the search names built from it."""
    create_indexes(conn, EVIDENCE_INDEXES, STAGING)
    stage_search_names(conn, STAGED_EVIDENCE)
    conn.execute(f"DROP TABLE IF EXISTS {EVIDENCE}")
    conn.execute(f"ALTER TABLE {STAGED_EVIDENCE} RENAME TO person_evidence")
    rename_staged_indexes(conn, EVIDENCE_INDEXES, STAGING)
    publish_search_names(conn)
    conn.execute("REVOKE ALL ON ALL TABLES IN SCHEMA atlas_private FROM PUBLIC")
    conn.execute(f"ANALYZE {EVIDENCE}")


def stage_identity(conn, src, source_table="source_records"):
    if source_table not in ("source_records", "source_records_staging"):
        raise ValueError("Invalid source table")
    _create_staging(conn)
    _load_evidence(conn, src)
    _match_imported_snapshot(conn, source_table)
    records = [
        Evidence(*row) for row in conn.execute(f"SELECT {_EVIDENCE_COLUMNS} FROM {STAGED_EVIDENCE}")
    ]
    separated = [
        r[0] for r in conn.execute("SELECT reference FROM atlas_private.person_separations")
    ]
    # Rights requests and the special-category switch apply before anything is resolved or published.
    dropped = drop_staged(conn, records, STAGED_EVIDENCE, source_table, separated)
    records = [r for r in records if r.reference not in dropped]
    resolutions = resolve_records(records, separated)
    _store_resolutions(conn, resolutions)
    _publish_evidence(conn)
    return {
        "records": len(records),
        "groups": len({r["resolved_ref"] for r in resolutions.values()}),
        "corroborated_records": sum(r["match_method"] == "name_mask" for r in resolutions.values()),
        "separated_records": len(separated),
        "suppressed_records": len(dropped),
    }


def company_resolutions(conn, company):
    # Deliberate public-safe projection. Matching evidence must not leak into raw rows.
    return {
        row["reference"]: dict(row)
        for row in conn.execute(
            text("""
        SELECT reference,resolved_ref,display_name,match_method FROM atlas_private.person_evidence
        WHERE company_number=:company"""),
            {"company": company},
        ).mappings()
    }


def _change_separation(conn, separate, reason, clear):
    """Record or remove an operator's decision to keep one source occurrence on its own."""
    table, company, source_id = parse_reference(separate or clear)
    if not conn.execute(
        "SELECT 1 FROM source_records WHERE table_name=%s AND company_number=%s AND source_id=%s",
        (table, company, source_id),
    ).fetchone():
        raise ValueError("Unknown source occurrence")
    if not separate:
        conn.execute("DELETE FROM atlas_private.person_separations WHERE reference=%s", (clear,))
        return
    if not reason or not reason.strip():
        raise ValueError("A reason is required for a separation")
    conn.execute(
        """INSERT INTO atlas_private.person_separations (reference,reason) VALUES (%s,%s)
        ON CONFLICT (reference) DO UPDATE SET reason=excluded.reason""",
        (separate, reason),
    )


def backfill(path, separate=None, reason=None, clear=None):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with (
        sqlite3.connect(f"file:{path}?mode=ro", uri=True) as src,
        psycopg.connect(psycopg_url()) as conn,
    ):
        src.row_factory = sqlite3.Row
        conn.execute("SELECT pg_advisory_xact_lock(621913)")
        snapshot_path = conn.execute("SELECT source_path FROM snapshots WHERE id=1").fetchone()[0]
        if Path(snapshot_path).resolve() != path:
            raise ValueError("Use the input file of the currently imported snapshot")
        if separate or clear:
            _change_separation(conn, separate, reason, clear)
        counts = stage_identity(conn, src)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--separate", help="Keep one reviewed source occurrence out of automatic groups"
    )
    group.add_argument("--clear-separation", help="Remove an earlier separation and rebuild")
    parser.add_argument("--reason")
    args = parser.parse_args()
    print(backfill(args.source, args.separate, args.reason, args.clear_separation))


if __name__ == "__main__":
    main()
