"""Publishing side of the official register facts: validation, tables and atomic replacement.

Register adapters (``vid_registers``, ``ptac_records``, ``iub_complaints``,
``ur_interest_representatives``) hand over validated records keyed on an exact
Latvian legal-entity registration number. Natural persons are never stored:
rows without such a number are counted in diagnostics and dropped.

Publication follows ``atlas.registers.licences``: everything is validated before a
transaction opens, a register replaces only its own sources, a source losing
more than half of its rows is refused, and each publication is appended to
``register_fact_snapshots``. Monthly lists that only show the latest period
(VID minimum-wage employers) accumulate instead: earlier periods stay stored and
``in_latest`` marks the rows of the newest publication.
"""

import json
from datetime import UTC, datetime

from psycopg import sql

from ..registers.licences import (
    MAX_DROP,
    SOURCE_DEFINITION,
    LicenceSnapshotError,
    create_tables,
    lv_identifier,
    publish_sources,
)
from .register_facts import FACT_COLUMNS

# Registers, their sources and whether a source accumulates earlier periods.
REGISTERS = {
    "vid": ("vid:min_wage", "vid:public_benefit"),
    "ptac": ("ptac:blacklist", "ptac:decisions", "ptac:commitments"),
    "iub": ("iub:complaints",),
    "ur": ("ur:interest_representatives",),
}
ACCUMULATING = {"vid:min_wage"}
LOCK = 621916
_FACT_COLUMN_LIST = sql.SQL(",").join(map(sql.Identifier, FACT_COLUMNS))

TABLE_DEFINITIONS = {
    "register_fact_sources": f"source_key text PRIMARY KEY, {SOURCE_DEFINITION}",
    "register_fact_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {SOURCE_DEFINITION}",
    "register_facts": """id text PRIMARY KEY,
        source_key text NOT NULL REFERENCES register_fact_sources (source_key),
        register text NOT NULL, family text NOT NULL, record_number text NOT NULL,
        company_number text NOT NULL, subject_name text NOT NULL, role text,
        event_on date, start_on date, end_on date, status text, status_label text, title text,
        amount numeric, currency text, url text, details jsonb NOT NULL, in_latest boolean NOT NULL,
        UNIQUE (source_key, record_number)""",
}
INDEXES = (
    ("register_facts_company_idx", "register_facts", "(company_number, family)"),
    # Discovery filters: companies with a fact of one family in the newest list.
    ("register_facts_family_idx", "register_facts", "(family, company_number) WHERE in_latest"),
    ("register_fact_snapshots_source_idx", "register_fact_snapshots", "(source_key, published_at)"),
)


class FactSnapshotError(LicenceSnapshotError):
    """A snapshot that must not replace the published one."""


def ensure_schema(conn, schema="public"):
    create_tables(conn, schema, TABLE_DEFINITIONS, INDEXES)


def _check_record(register, record, counts, ids):
    """Raise FactSnapshotError for a record outside its register, a misplaced or repeated ID, or bad fields."""
    key = record["source_key"]
    if key not in counts or record["register"] != register:
        raise FactSnapshotError("Record outside its register namespace")
    if record["id"] != f"{key}:{record['record_number']}" or record["id"] in ids:
        raise FactSnapshotError("Duplicate or misplaced record ID")
    if not lv_identifier(record["company_number"]):
        raise FactSnapshotError("Record without a Latvian legal-entity number")
    if not record["subject_name"]:
        raise FactSnapshotError("Record without a published name")


def _check_source_counts(register, sources, counts):
    for source in sources:
        if source["register"] != register:
            raise FactSnapshotError("Source outside its register namespace")
        # An empty list can be genuine (e.g. no open commitments) but never for a whole register.
        if source["row_count"] != counts[source["source_key"]]:
            raise FactSnapshotError("Source row count does not match its records")
    if not any(counts.values()):
        raise FactSnapshotError("Empty register publication")


def validate_snapshot(register, snapshot):
    """Structural checks before any database work; raises FactSnapshotError.

    Malformed input (missing keys, None where text is expected, unsortable keys) is reported as
    the same snapshot error instead of a raw Python exception."""
    try:
        return _validate(register, snapshot)
    except (AttributeError, KeyError, TypeError) as exc:
        raise FactSnapshotError("Malformed register fact snapshot") from exc


def _validate(register, snapshot):
    allowed = REGISTERS.get(register)
    if not allowed:
        raise FactSnapshotError("Unknown register")
    sources, records = snapshot["sources"], snapshot["facts"]
    keys = [source["source_key"] for source in sources]
    if sorted(keys) != sorted(allowed):
        raise FactSnapshotError("Snapshot must contain every source of its register")
    counts = dict.fromkeys(keys, 0)
    ids = set()
    for record in records:
        _check_record(register, record, counts, ids)
        ids.add(record["id"])
        counts[record["source_key"]] += 1
    _check_source_counts(register, sources, counts)
    return counts


def _refuse_large_drops(previous, counts):
    for key, count in counts.items():
        if previous.get(key) and count < previous[key] * MAX_DROP:
            raise FactSnapshotError(
                f"{key}: {count} rows against {previous[key]} previously published"
            )


def _staged_value(record, column):
    if column == "details":
        return json.dumps(record[column], ensure_ascii=False, default=str)
    if column == "in_latest":
        return True
    return record.get(column)


def _stage_facts(conn, facts_table, records, counts):
    """Copy the records into a temporary table and check that every one arrived."""
    conn.execute(
        sql.SQL(
            "CREATE TEMP TABLE register_facts_staging (LIKE {} INCLUDING ALL) ON COMMIT DROP"
        ).format(facts_table)
    )
    with conn.cursor().copy(
        sql.SQL("COPY register_facts_staging ({}) FROM STDIN").format(_FACT_COLUMN_LIST)
    ) as copy:
        for record in records:
            copy.write_row(tuple(_staged_value(record, column) for column in FACT_COLUMNS))
    staged = dict(
        conn.execute("SELECT source_key,count(*) FROM register_facts_staging GROUP BY 1").fetchall()
    )
    if staged != {key: count for key, count in counts.items() if count}:
        raise FactSnapshotError("Staged rows differ from the validated snapshot")


def _publish_staged_facts(conn, facts_table, keys):
    """Move the staged facts in; accumulating sources keep their earlier periods."""
    replaced = [key for key in keys if key not in ACCUMULATING]
    accumulated = [key for key in keys if key in ACCUMULATING]
    conn.execute(
        sql.SQL("DELETE FROM {} WHERE source_key=ANY(%s)").format(facts_table), (replaced,)
    )
    if accumulated:
        # Earlier periods stay; rows republished now replace their stored version.
        conn.execute(
            sql.SQL("DELETE FROM {} f USING register_facts_staging s WHERE f.id=s.id").format(
                facts_table
            )
        )
        conn.execute(
            sql.SQL("UPDATE {} SET in_latest=false WHERE source_key=ANY(%s) AND in_latest").format(
                facts_table
            ),
            (accumulated,),
        )
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) SELECT {} FROM register_facts_staging").format(
            facts_table, _FACT_COLUMN_LIST, _FACT_COLUMN_LIST
        )
    )
    conn.execute("DROP TABLE register_facts_staging")
    conn.execute(sql.SQL("ANALYZE {}").format(facts_table))


def _stored_rows(conn, facts_table, register):
    return dict(
        conn.execute(
            sql.SQL("SELECT source_key,count(*) FROM {} WHERE register=%s GROUP BY 1").format(
                facts_table
            ),
            (register,),
        ).fetchall()
    )


def _company_coverage(conn, facts_table, register, schema):
    """(companies with a current fact, those also in the company register); Nones without one."""
    if not conn.execute("SELECT to_regclass(%s)", (f"{schema}.companies",)).fetchone()[0]:
        return None, None
    return conn.execute(
        sql.SQL(
            """SELECT count(DISTINCT f.company_number), count(DISTINCT c.registration_number) FROM {} f
            LEFT JOIN {} c ON c.registration_number=f.company_number WHERE f.register=%s AND f.in_latest"""
        ).format(facts_table, sql.Identifier(schema, "companies")),
        (register,),
    ).fetchone()


def publish_register(conn, register, snapshot, *, allow_drop=False, schema="public"):
    """Replace (or, for accumulating sources, extend) one register's facts atomically."""
    counts = validate_snapshot(register, snapshot)
    published_at = datetime.now(UTC)
    facts_table = sql.Identifier(schema, "register_facts")
    sources_table = sql.Identifier(schema, "register_fact_sources")
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        previous = dict(
            conn.execute(
                sql.SQL("SELECT source_key,row_count FROM {} WHERE source_key=ANY(%s)").format(
                    sources_table
                ),
                (list(counts),),
            ).fetchall()
        )
        if not allow_drop:
            _refuse_large_drops(previous, counts)
        _stage_facts(conn, facts_table, snapshot["facts"], counts)
        publish_sources(
            conn,
            sources_table,
            sql.Identifier(schema, "register_fact_snapshots"),
            snapshot["sources"],
            published_at,
        )
        _publish_staged_facts(conn, facts_table, list(counts))
        stored = _stored_rows(conn, facts_table, register)
        companies, companies_in_register = _company_coverage(conn, facts_table, register, schema)
    return {
        "register": register,
        "published_at": published_at.isoformat(),
        "rows": counts,
        "stored_rows": stored,
        "previous_rows": previous,
        "companies": companies,
        "companies_in_register": companies_in_register,
    }
