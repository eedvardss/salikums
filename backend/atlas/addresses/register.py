"""Persistent, atomically published VZD address snapshot for exact-code lookups."""

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from ..core.paths import RUNTIME

DEFAULT_PATH = RUNTIME / "address-register/addresses.sqlite"
SCHEMA_VERSION = 1


class SnapshotUnavailable(Exception):
    pass


def snapshot_path():
    return Path(os.environ.get("ATLAS_ADDRESS_REGISTER_PATH", str(DEFAULT_PATH)))


@contextmanager
def open_snapshot():
    """One connection pins all parts of a lookup to the same published snapshot."""
    db = None
    try:
        db = sqlite3.connect(snapshot_path().resolve().as_uri() + "?mode=ro", uri=True)
        db.execute("PRAGMA query_only=ON")
        row = db.execute("SELECT value FROM metadata WHERE key=?", ("snapshot",)).fetchone()
        metadata = json.loads(row[0]) if row else {}
        if metadata.get("schema_version") != SCHEMA_VERSION or not metadata.get("imported_at"):
            raise SnapshotUnavailable("No complete address snapshot")
        yield db, metadata
    except (sqlite3.Error, OSError, ValueError, TypeError) as error:
        raise SnapshotUnavailable("Address snapshot unavailable") from error
    finally:
        if db is not None:
            db.close()


def records(db, resource, code):
    row = db.execute(
        "SELECT data FROM addresses WHERE resource=? AND code=?", (resource, code)
    ).fetchone()
    return [json.loads(row[0])] if row else []


def build_spatial_index(db):
    """Derived indexes only; source rows remain intact and retain their provenance."""
    db.executescript("""
        CREATE TABLE address_points(id INTEGER PRIMARY KEY, code TEXT UNIQUE, lng REAL, lat REAL);
        CREATE VIRTUAL TABLE address_spatial USING rtree(id,minx,maxx,miny,maxy);
        CREATE INDEX address_parent ON addresses(resource,json_extract(data,'$.VKUR_CD'));
        INSERT INTO address_points(code,lng,lat)
        SELECT code,CAST(json_extract(data,'$.DD_E') AS REAL),CAST(json_extract(data,'$.DD_N') AS REAL)
        FROM addresses WHERE json_extract(data,'$.TIPS_CD')='108'
          AND json_extract(data,'$.STATUSS')='EKS' AND coalesce(json_extract(data,'$.DAT_BEIG'),'')=''
          AND CAST(json_extract(data,'$.DD_E') AS REAL) BETWEEN 20 AND 29
          AND CAST(json_extract(data,'$.DD_N') AS REAL) BETWEEN 55 AND 59;
        INSERT INTO address_spatial SELECT id,lng,lng,lat,lat FROM address_points;
    """)
