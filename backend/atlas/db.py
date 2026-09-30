import os
from functools import lru_cache
from sqlalchemy import create_engine

DEFAULT_URL = "postgresql+psycopg://atlas:atlas-local-dev@127.0.0.1:55432/atlas"

@lru_cache
def engine():
    return create_engine(os.environ.get("DATABASE_URL", DEFAULT_URL), pool_pre_ping=True, pool_size=8, max_overflow=8, hide_parameters=True, isolation_level="REPEATABLE READ")

def psycopg_url():
    return os.environ.get("DATABASE_URL", DEFAULT_URL).replace("postgresql+psycopg://", "postgresql://")
