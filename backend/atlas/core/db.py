import os
from functools import lru_cache

from sqlalchemy import create_engine

DEFAULT_URL = "postgresql+psycopg://atlas:atlas-local-dev@127.0.0.1:55432/atlas"


def database_url():
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


@lru_cache
def engine():
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        pool_size=8,
        max_overflow=8,
        hide_parameters=True,
        isolation_level="REPEATABLE READ",
    )


def psycopg_url():
    return database_url().replace("postgresql+psycopg://", "postgresql://")


# Index specs are (name, table, definition). Staged builds create every index on
# ``{table}{suffix}`` as ``{name}{suffix}`` and rename it after the table swap, so
# published names stay stable and ``python -m atlas.persons.index`` can add the
# same indexes to an older snapshot by name.
def create_indexes(conn, specs, suffix=""):
    for name, table, definition in specs:
        conn.execute(f"CREATE INDEX {name}{suffix} ON {table}{suffix} {definition}")


def rename_staged_indexes(conn, specs, suffix):
    for name, table, _ in specs:
        schema = table.rpartition(".")[0] or "public"
        conn.execute(f"ALTER INDEX {schema}.{name}{suffix} RENAME TO {name}")
