"""Sanctions-list storage: schema, snapshot validation and atomic per-list publication.

Each list version replaces that list's entries and match keys in one
transaction, under an advisory lock; other lists are untouched. A version that
fails validation, or loses over ``MAX_DROP`` of the previously published
entries without ``allow_drop``, is refused and readers keep the last good
version. Every published version's provenance is appended to
``sanctions_source_snapshots``.
"""

import json
from datetime import UTC, datetime

from psycopg import sql
from psycopg.types.json import Jsonb

from .sanctions_names import entry_keys
from .sanctions_sources import SOURCES

LOCK = 621931
MAX_DROP = 0.5

SOURCE_COLUMNS = (
    'source_key', 'title', 'short_title', 'publisher', 'list_url', 'licence', 'licence_url', 'version',
    'source_published_at', 'acquired_at', 'published_at', 'sha256', 'byte_size', 'entry_count', 'files',
)  # fmt: skip
ENTRY_COLUMNS = (
    'id', 'source_key', 'entry_id', 'subject_type', 'name', 'aliases', 'weak_aliases', 'identifiers',
    'birth_dates', 'nationalities', 'regimes', 'legal_reference', 'listed_on', 'url', 'details',
)  # fmt: skip
JSON_COLUMNS = {
    "aliases",
    "weak_aliases",
    "identifiers",
    "birth_dates",
    "nationalities",
    "regimes",
    "details",
    "files",
}
KEY_COLUMNS = ("entry", "source_key", "kind", "key", "name")
_SOURCE_DEFINITION = """title text NOT NULL, short_title text NOT NULL, publisher text NOT NULL,
    list_url text NOT NULL, licence text NOT NULL, licence_url text NOT NULL, version text,
    source_published_at timestamptz, acquired_at timestamptz NOT NULL, published_at timestamptz NOT NULL,
    sha256 text NOT NULL, byte_size bigint NOT NULL, entry_count integer NOT NULL, files jsonb NOT NULL"""
TABLE_DEFINITIONS = {
    "sanctions_sources": f"source_key text PRIMARY KEY, {_SOURCE_DEFINITION}",
    # Append-only: the provenance of every list version ever published.
    "sanctions_source_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {_SOURCE_DEFINITION}",
    "sanctions_entries": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES {sources} (source_key),
        entry_id text NOT NULL, subject_type text NOT NULL, name text NOT NULL, aliases jsonb NOT NULL,
        weak_aliases jsonb NOT NULL, identifiers jsonb NOT NULL, birth_dates jsonb NOT NULL,
        nationalities jsonb NOT NULL, regimes jsonb NOT NULL, legal_reference text, listed_on date, url text,
        details jsonb NOT NULL""",
    "sanctions_keys": """entry text NOT NULL, source_key text NOT NULL, kind text NOT NULL, key text NOT NULL,
        name text""",
}
INDEXES = (
    ("sanctions_keys_key_idx", "sanctions_keys", "(key)"),
    ("sanctions_keys_source_idx", "sanctions_keys", "(source_key)"),
    ("sanctions_entries_source_idx", "sanctions_entries", "(source_key)"),
)


class SanctionsSnapshotError(ValueError):
    """A list version that must not replace the published one."""


def ensure_schema(conn, schema="public"):
    for table, definition in TABLE_DEFINITIONS.items():
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(schema, table),
                sql.SQL(definition).format(
                    sources=sql.Identifier(schema, "sanctions_sources")
                ),
            )
        )
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} {}").format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )



def validate(snapshot):
    """Entry count of a snapshot; SanctionsSnapshotError when it must not be published."""
    source, entries = snapshot["source"], snapshot["entries"]
    if source["source_key"] not in SOURCES:
        raise SanctionsSnapshotError("Unknown sanctions list")
    _validate_entries(source["source_key"], entries)
    if not entries or source["entry_count"] != len(entries):
        raise SanctionsSnapshotError("Entry count does not match the list")
    return len(entries)


def _validate_entries(key, entries):
    """Every entry is named, unique and inside its list's ID namespace."""
    ids = set()
    for item in entries:
        if item["source_key"] != key or not item["id"].startswith(key + ":"):
            raise SanctionsSnapshotError("Entry outside its list namespace")
        if item["id"] in ids:
            raise SanctionsSnapshotError(f"Duplicate entry ID {item['id']}")
        if not item["name"]:
            raise SanctionsSnapshotError("Entry without a name")
        ids.add(item["id"])


def publish_source(conn, snapshot, *, allow_drop=False, schema="public"):
    """Replace one list's entries and keys in one transaction; other lists are untouched.

    Any failure rolls back, so readers keep the last good version of this list.
    """
    count = validate(snapshot)
    source = snapshot["source"]
    key = source["source_key"]
    published_at = datetime.now(UTC)
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        previous = _previous_count(conn, schema, key)
        if previous and not allow_drop and count < previous[0] * MAX_DROP:
            raise SanctionsSnapshotError(
                f"{key}: {count} entries against {previous[0]} previously published"
            )
        _record_source(conn, schema, source, published_at)
        _delete_list(conn, schema, key)
        _copy_entries(conn, schema, snapshot["entries"])
        keys = _copy_keys(conn, schema, key, snapshot["entries"])
        _check_stored(conn, schema, key, count)
        for name in ("sanctions_entries", "sanctions_keys"):
            conn.execute(sql.SQL("ANALYZE {}").format(_table(schema, name)))
    return {
        "source": key,
        "published_at": published_at.isoformat(),
        "entries": count,
        "keys": keys,
        "previous_entries": previous[0] if previous else None,
    }


def _table(schema, name):
    return sql.Identifier(schema, name)


def _previous_count(conn, schema, key):
    """(entry_count,) of the currently published version, or None."""
    return conn.execute(
        sql.SQL("SELECT entry_count FROM {} WHERE source_key=%s").format(
            _table(schema, "sanctions_sources")
        ),
        (key,),
    ).fetchone()


def _record_source(conn, schema, source, published_at):
    """Upsert the list's current version and append it to the snapshot history."""
    source_columns = sql.SQL(",").join(map(sql.Identifier, SOURCE_COLUMNS))
    placeholders = sql.SQL(",").join(sql.Placeholder() * len(SOURCE_COLUMNS))
    values = tuple(
        published_at
        if column == "published_at"
        else Jsonb(source[column])
        if column in JSON_COLUMNS
        else source[column]
        for column in SOURCE_COLUMNS
    )
    updates = sql.SQL(",").join(
        sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(c))
        for c in SOURCE_COLUMNS[1:]
    )
    conn.execute(
        sql.SQL(
            "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (source_key) DO UPDATE SET {}"
        ).format(_table(schema, "sanctions_sources"), source_columns, placeholders, updates),
        values,
    )
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            _table(schema, "sanctions_source_snapshots"), source_columns, placeholders
        ),
        values,
    )


def _delete_list(conn, schema, key):
    for name in ("sanctions_keys", "sanctions_entries"):
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE source_key=%s").format(_table(schema, name)),
            (key,),
        )


def _copy_entries(conn, schema, entries):
    columns = sql.SQL(",").join(map(sql.Identifier, ENTRY_COLUMNS))
    with conn.cursor().copy(
        sql.SQL("COPY {} ({}) FROM STDIN").format(
            _table(schema, "sanctions_entries"), columns
        )
    ) as copy:
        for item in entries:
            copy.write_row(
                tuple(
                    json.dumps(item[c], ensure_ascii=False)
                    if c in JSON_COLUMNS
                    else item[c]
                    for c in ENTRY_COLUMNS
                )
            )


def _copy_keys(conn, schema, key, entries):
    """Write every entry's match keys; returns how many were written."""
    key_columns = sql.SQL(",").join(map(sql.Identifier, KEY_COLUMNS))
    written = 0
    with conn.cursor().copy(
        sql.SQL("COPY {} ({}) FROM STDIN").format(
            _table(schema, "sanctions_keys"), key_columns
        )
    ) as copy:
        for item in entries:
            for kind, match_key, name in entry_keys(item):
                copy.write_row((item["id"], key, kind, match_key, name))
                written += 1
    return written


def _check_stored(conn, schema, key, count):
    stored = conn.execute(
        sql.SQL("SELECT count(*) FROM {} WHERE source_key=%s").format(
            _table(schema, "sanctions_entries")
        ),
        (key,),
    ).fetchone()[0]
    if stored != count:
        raise SanctionsSnapshotError("Stored entries differ from the validated list")
