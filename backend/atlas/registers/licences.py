"""Shared company licence/permit storage, atomic per-register publication and reads.

Register adapters (first: ``atlas.registers.ptac_licences``) hand over validated, normalized
records. Each record keeps its source record number, the holder exactly as
published (name, identifier and the identifier's country only where its format
establishes it), the holder's address separately from a premises/service address,
the published status label with its dates, and source provenance. Publication
replaces only the adapter's own register namespace inside one transaction: a
failed validation or an unexpected coverage drop keeps the previous snapshot.
Every successful publication is also appended to ``licence_source_snapshots``.

Holders are linked to companies only by an exact country-qualified registration
number; unmatched holders stay stored with their published identifier and name.
A licence or registration is not evidence of misconduct, emissions or
creditworthiness.
"""

import json
from datetime import UTC, datetime

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import text

from ..core.db import engine
from ..core.publication import require_publication
from ..core.registration_numbers import legal_entity_number

# Registers and the only source keys each may publish. Adapters add theirs here.
REGISTERS = {
    "ptac": (
        "ptac:consumer_credit",
        "ptac:debt_recovery",
        "ptac:mortgage_credit_intermediaries",
        "ptac:tourism",
    ),
    "vid": ("vid:excise",),
    # One ZVA file, three families; one PVD establishments file; SPRK sectors.
    "zva": ("zva:pharmacy", "zva:wholesale", "zva:manufacturing"),
    "pvd": ("pvd:establishments",),
    "sprk": ("sprk:utilities", "sprk:electronic_communications", "sprk:post"),
}
KINDS = ("licence", "registration")
# Normalized status codes; the published label is always stored alongside.
STATUSES = ("active", "registered", "approved", "suspended", "inactive", "cancelled", "removed")
MAX_DROP = 0.5  # Refuse a refresh that loses over half of a source's rows.
LOCK = 621915

SOURCE_COLUMNS = (
    'source_key', 'register', 'family', 'kind', 'title', 'publisher', 'dataset_url', 'package_name',
    'resource_id', 'resource_url', 'licence_id', 'source_modified_at', 'metadata_modified_at',
    'acquired_at', 'published_at', 'sha256', 'byte_size', 'row_count', 'labels',
)  # fmt: skip
LICENCE_COLUMNS = (
    'id', 'source_key', 'register', 'family', 'kind', 'record_number', 'source_row', 'holder_name',
    'holder_identifier', 'holder_country', 'holder_address', 'premises_address', 'status',
    'status_label', 'granted_on', 'valid_until', 'suspended_on', 'cancelled_on', 'restored_on',
    'removed_on', 'scope', 'details',
)  # fmt: skip
SOURCE_DEFINITION = """register text NOT NULL, family text NOT NULL, kind text NOT NULL,
    title text NOT NULL, publisher text NOT NULL, dataset_url text NOT NULL, package_name text NOT NULL,
    resource_id text NOT NULL, resource_url text NOT NULL, licence_id text NOT NULL,
    source_modified_at timestamptz, metadata_modified_at timestamptz, acquired_at timestamptz NOT NULL,
    published_at timestamptz NOT NULL, sha256 text NOT NULL, byte_size integer NOT NULL,
    row_count integer NOT NULL, labels jsonb NOT NULL"""
TABLE_DEFINITIONS = {
    "licence_sources": f"source_key text PRIMARY KEY, {SOURCE_DEFINITION}",
    # Append-only publication log: the provenance of every snapshot ever published.
    "licence_source_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {SOURCE_DEFINITION}",
    "licences": """id text PRIMARY KEY,
        source_key text NOT NULL REFERENCES licence_sources (source_key),
        register text NOT NULL, family text NOT NULL,
        kind text NOT NULL CHECK (kind IN ('licence', 'registration')),
        record_number text NOT NULL, source_row integer NOT NULL, holder_name text NOT NULL,
        holder_identifier text, holder_country text, holder_address text, premises_address text,
        status text NOT NULL, status_label text NOT NULL, granted_on date, valid_until date,
        suspended_on date, cancelled_on date, restored_on date, removed_on date, scope text,
        details jsonb NOT NULL,
        UNIQUE (source_key, record_number)""",
}
INDEXES = (
    # Company profile reads: exact country-qualified holder identifier.
    ("licences_holder_idx", "licences", "(holder_country, holder_identifier)"),
    (
        "licence_source_snapshots_source_idx",
        "licence_source_snapshots",
        "(source_key, published_at)",
    ),
)


class LicenceSnapshotError(ValueError):
    """A snapshot that must not replace the published one."""


def lv_identifier(value):
    """The identifier when its format is a Latvian legal-entity number, else None (see registration_numbers)."""
    return legal_entity_number(value)


def create_tables(conn, schema, definitions, indexes):
    for table, definition in definitions.items():
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(schema, table), sql.SQL(definition)
            )
        )
    for name, table, expression in indexes:
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} {}").format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


def ensure_schema(conn, schema="public"):
    # The weekly PVD import uses a role that may only fill these tables (deploy/database-roles.sql).
    if not conn.execute("SELECT has_schema_privilege(%s,'CREATE')", (schema,)).fetchone()[0]:
        return
    sources = sql.Identifier(schema, "licence_sources").as_string(conn)
    # The foreign key follows the schema, so a test schema never depends on public tables.
    definitions = {
        table: definition.replace("REFERENCES licence_sources", f"REFERENCES {sources}")
        for table, definition in TABLE_DEFINITIONS.items()
    }
    create_tables(conn, schema, definitions, INDEXES)


def previous_row_counts(conn, sources_table, keys):
    """Rows each source had at its last publication; sources never published are absent."""
    return dict(
        conn.execute(
            sql.SQL("SELECT source_key,row_count FROM {} WHERE source_key=ANY(%s)").format(
                sources_table
            ),
            (keys,),
        ).fetchall()
    )


def refuse_large_drop(counts, previous, error_type):
    """Raise ``error_type`` when a source would lose over half of its published rows."""
    for key, count in counts.items():
        if key in previous and count < previous[key] * MAX_DROP:
            raise error_type(f"{key}: {count} rows against {previous[key]} previously published")


def column_list(columns):
    return sql.SQL(",").join(map(sql.Identifier, columns))


def excluded_assignments(columns):
    """``a=EXCLUDED.a,b=EXCLUDED.b`` for an ON CONFLICT ... DO UPDATE SET clause."""
    return sql.SQL(",").join(
        sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(column)) for column in columns
    )


def source_values(source, published_at, columns=SOURCE_COLUMNS):
    """One provenance row in column order."""
    return tuple(
        published_at
        if column == "published_at"
        else Jsonb(source[column])
        if column == "labels"
        else source[column]
        for column in columns
    )


def upsert_source(conn, sources_table, values, columns=SOURCE_COLUMNS):
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (source_key) DO UPDATE SET {}").format(
            sources_table,
            column_list(columns),
            sql.SQL(",").join(sql.Placeholder() * len(columns)),
            excluded_assignments(columns[1:]),
        ),
        values,
    )


def publish_sources(
    conn, sources_table, snapshots_table, sources, published_at, columns=SOURCE_COLUMNS
):
    """Upsert each source row and append it to the publication log."""
    append_to_log = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        snapshots_table,
        column_list(columns),
        sql.SQL(",").join(sql.Placeholder() * len(columns)),
    )
    for source in sources:
        values = source_values(source, published_at, columns)
        upsert_source(conn, sources_table, values, columns)
        conn.execute(append_to_log, values)


def _check_record(register, record, counts, ids, numbers):
    """Raise LicenceSnapshotError for a record outside its register, a repeated ID or number, or bad fields."""
    key = record["source_key"]
    if key not in counts or record["register"] != register:
        raise LicenceSnapshotError("Licence record outside its register namespace")
    if not record["id"].startswith(key + ":") or record["id"] in ids:
        raise LicenceSnapshotError("Duplicate or misplaced licence record ID")
    if (key, record["record_number"]) in numbers:
        raise LicenceSnapshotError("Duplicate source record number")
    if record["kind"] not in KINDS or record["status"] not in STATUSES:
        raise LicenceSnapshotError("Unexpected licence kind or status")
    if not record["holder_name"]:
        raise LicenceSnapshotError("Licence holder without a published name")
    if record["holder_country"] == "LV" and not lv_identifier(record["holder_identifier"]):
        raise LicenceSnapshotError("Invalid Latvian holder identifier")


def _check_source_counts(register, sources, counts):
    """Every source belongs to the register, has records and states their number."""
    for source in sources:
        if source["register"] != register or not counts[source["source_key"]]:
            raise LicenceSnapshotError("Empty licence source")
        if source["row_count"] != counts[source["source_key"]]:
            raise LicenceSnapshotError("Licence source row count does not match its records")


def validate_snapshot(register, snapshot):
    """Structural checks before any database work; raises LicenceSnapshotError.

    Malformed input (missing keys, None where text is expected, unsortable keys) is reported as
    the same snapshot error instead of a raw Python exception."""
    try:
        return _validate(register, snapshot)
    except (AttributeError, KeyError, TypeError) as exc:
        raise LicenceSnapshotError("Malformed licence snapshot") from exc


def _validate(register, snapshot):
    allowed = REGISTERS.get(register)
    if not allowed:
        raise LicenceSnapshotError("Unknown licence register")
    sources, records = snapshot["sources"], snapshot["licences"]
    keys = [source["source_key"] for source in sources]
    # Each register publishes all of its sources together; a partial payload
    # must never erase a source that was not refreshed.
    if sorted(keys) != sorted(allowed):
        raise LicenceSnapshotError("Licence snapshot must contain every source of its register")
    counts = dict.fromkeys(keys, 0)
    ids, numbers = set(), set()
    for record in records:
        _check_record(register, record, counts, ids, numbers)
        ids.add(record["id"])
        numbers.add((record["source_key"], record["record_number"]))
        counts[record["source_key"]] += 1
    _check_source_counts(register, sources, counts)
    return counts


def _stage_licences(conn, licences_table, records, counts):
    """Copy the records into a transaction-local table and check that every row arrived."""
    conn.execute(
        sql.SQL("CREATE TEMP TABLE licences_staging (LIKE {} INCLUDING ALL) ON COMMIT DROP").format(
            licences_table
        )
    )
    with conn.cursor().copy(
        sql.SQL("COPY licences_staging ({}) FROM STDIN").format(column_list(LICENCE_COLUMNS))
    ) as copy:
        for record in records:
            copy.write_row(
                tuple(
                    json.dumps(record[c], ensure_ascii=False) if c == "details" else record.get(c)
                    for c in LICENCE_COLUMNS
                )
            )
    staged = dict(
        conn.execute("SELECT source_key,count(*) FROM licences_staging GROUP BY 1").fetchall()
    )
    if staged != counts:
        raise LicenceSnapshotError("Staged licence rows differ from the validated snapshot")


def _replace_licences(conn, licences_table, keys):
    """Swap the published rows of these sources for the staged ones."""
    columns = column_list(LICENCE_COLUMNS)
    conn.execute(sql.SQL("DELETE FROM {} WHERE source_key=ANY(%s)").format(licences_table), (keys,))
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) SELECT {} FROM licences_staging").format(
            licences_table, columns, columns
        )
    )
    # Explicit drop: inside a caller's open transaction this block is a savepoint.
    conn.execute("DROP TABLE licences_staging")
    conn.execute(sql.SQL("ANALYZE {}").format(licences_table))


def _company_match_counts(conn, schema, register):
    """(records with an LV holder, those matching a company); (None, None) without a readable companies table.

    Diagnostics only: the exact-number join is repeated at read time.
    """
    # NULL when the table does not exist, false for the weekly PVD import's own role.
    readable = "SELECT has_table_privilege(to_regclass(%s),'SELECT')"
    if not conn.execute(readable, (f"{schema}.companies",)).fetchone()[0]:
        return None, None
    return conn.execute(
        sql.SQL(
            """SELECT count(*), count(c.registration_number) FROM {} l
            LEFT JOIN {} c ON c.registration_number=l.holder_identifier
            WHERE l.register=%s AND l.holder_country='LV'"""
        ).format(sql.Identifier(schema, "licences"), sql.Identifier(schema, "companies")),
        (register,),
    ).fetchone()


def publish_register(conn, register, snapshot, *, allow_drop=False, schema="public"):
    """Replace one register's published licences atomically; return counts.

    Records are copied into a transaction-local staging table and checked
    there before the register's rows are swapped. Any failure rolls back the
    whole transaction, so readers keep seeing the previous snapshot.
    """
    counts = validate_snapshot(register, snapshot)
    published_at = datetime.now(UTC)
    keys = list(counts)
    sources_table = sql.Identifier(schema, "licence_sources")
    licences_table = sql.Identifier(schema, "licences")
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        previous = previous_row_counts(conn, sources_table, keys)
        if not allow_drop:
            refuse_large_drop(counts, previous, LicenceSnapshotError)
        _stage_licences(conn, licences_table, snapshot["licences"], counts)
        publish_sources(
            conn,
            sources_table,
            sql.Identifier(schema, "licence_source_snapshots"),
            snapshot["sources"],
            published_at,
        )
        _replace_licences(conn, licences_table, keys)
        lv_records, matched_records = _company_match_counts(conn, schema, register)
    return {
        "register": register,
        "published_at": published_at.isoformat(),
        "rows": counts,
        "previous_rows": previous,
        "lv_holder_records": lv_records,
        "lv_holder_records_matched_to_companies": matched_records,
    }


# --- Read side -----------------------------------------------------------------

NOTES = [
    (
        "Licence vai reģistrācija apliecina tikai ierakstu iestādes reģistrā. Tā neraksturo "
        "uzņēmuma maksātspēju, darbības kvalitāti vai pārkāpumus."
    ),
    "Ieraksti sasaistīti ar uzņēmumu tikai pēc precīza reģistrācijas numura, ko publicējusi iestāde.",
]
CURRENT = ("active", "registered", "approved")
_HELD_BY = "holder_country='LV' AND holder_identifier=:reg"
_STATUS_ORDER = f"CASE WHEN status IN {CURRENT} THEN 0 WHEN status = 'suspended' THEN 1 ELSE 2 END"
_ORDER = f"{_STATUS_ORDER}, granted_on DESC NULLS LAST, record_number"
_ITEM_COLUMNS = ", ".join(c for c in LICENCE_COLUMNS if c not in ("source_row", "register"))
PAGE = 10  # records shown per source before "more" is requested
MAX_PAGE = 100
_DATES = ("granted_on", "valid_until", "suspended_on", "cancelled_on", "restored_on", "removed_on")


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('licences') IS NOT NULL AND to_regclass('licence_sources') IS NOT NULL"
            )
        ).scalar()
    )


def licence_count(conn, registration_number):
    """Records held under this exact LV number; None when no register is imported."""
    if not tables_available(conn):
        return None
    return conn.execute(
        text("SELECT count(*) FROM licences WHERE holder_country='LV' AND holder_identifier=:reg"),
        {"reg": registration_number},
    ).scalar_one()


def _source_view(row):
    return {
        "key": row["source_key"],
        "register": row["register"],
        "family": row["family"],
        "kind": row["kind"],
        "title": row["title"],
        "publisher": row["publisher"],
        "dataset_url": row["dataset_url"],
        "resource_url": row["resource_url"],
        "licence_id": row["licence_id"],
        "source_modified_at": row["source_modified_at"].isoformat()
        if row["source_modified_at"]
        else None,
        "acquired_at": row["acquired_at"].isoformat(),
        "published_at": row["published_at"].isoformat(),
        "row_count": row["row_count"],
        "labels": row["labels"],
    }


def _date(value):
    return value.isoformat() if value else None


def _item(row):
    item = dict(row)
    for key in _DATES:
        item[key] = _date(item[key])
    item["source"] = item.pop("source_key")
    return item


def _published_sources(conn):
    rows = conn.execute(text("SELECT * FROM licence_sources ORDER BY register, title")).mappings()
    return {row["source_key"]: _source_view(row) for row in rows}


def _family_counts(conn, registration_number, sources):
    """Every stored record of the holder counted per source and status."""
    counts = {}
    for row in conn.execute(
        text(
            f"""SELECT source_key, status, count(*) AS n, min(status_label) AS label FROM licences
            WHERE {_HELD_BY} GROUP BY 1, 2"""
        ),
        {"reg": registration_number},
    ).mappings():
        counts.setdefault(row["source_key"], []).append(
            {"status": row["status"], "status_label": row["label"], "count": row["n"]}
        )
    families = [
        {"source": key, "total": sum(s["count"] for s in by_status), "statuses": by_status}
        for key, by_status in counts.items()
    ]
    # Families with current records first, licences before registrations, then the larger ones.
    families.sort(
        key=lambda f: (
            not any(s["status"] in CURRENT for s in f["statuses"]),
            sources.get(f["source"], {}).get("kind") != "licence",
            -f["total"],
            f["source"],
        )
    )
    return families


def _source_page(conn, registration_number, source, offset, limit):
    """One page of a single source's records."""
    return conn.execute(
        text(
            f"""SELECT {_ITEM_COLUMNS} FROM licences WHERE {_HELD_BY} AND source_key=:source
            ORDER BY {_ORDER}, id LIMIT :limit OFFSET :offset"""
        ),
        {"reg": registration_number, "source": source, "limit": limit, "offset": offset},
    ).mappings()


def _first_of_every_source(conn, registration_number, limit):
    return conn.execute(
        text(
            f"""SELECT {_ITEM_COLUMNS} FROM (
                SELECT *, row_number() OVER (PARTITION BY source_key ORDER BY {_ORDER}, id) AS rank
                FROM licences WHERE {_HELD_BY}) ranked
            WHERE rank <= :page ORDER BY source_key, rank"""
        ),
        {"reg": registration_number, "page": limit},
    ).mappings()


def company_licences(registration_number, source=None, offset=0, limit=PAGE):
    """Licence records under this exact number: per-source counts plus a page of items.

    Without ``source`` the first ``limit`` records of every source are returned (current
    ones first); with ``source`` the requested page of that source only. ``total`` and
    ``families`` always cover every stored record, so a holder with hundreds of premises
    is summarised rather than truncated silently.
    """
    require_publication()
    empty = {
        "available": False,
        "registration_number": registration_number,
        "total": 0,
        "families": [],
        "items": [],
        "sources": [],
        "notes": NOTES,
    }
    limit = max(1, min(limit, MAX_PAGE))
    with engine().connect() as conn:
        if not tables_available(conn):
            return empty
        sources = _published_sources(conn)
        families = _family_counts(conn, registration_number, sources)
        if source:
            rows = _source_page(conn, registration_number, source, max(offset, 0), limit)
        else:
            rows = _first_of_every_source(conn, registration_number, limit)
        items = [_item(row) for row in rows]
    return {
        **empty,
        "available": True,
        "total": sum(f["total"] for f in families),
        "families": families,
        "items": items,
        "sources": list(sources.values()),
    }
