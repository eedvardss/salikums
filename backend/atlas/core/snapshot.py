"""The published import every page belongs to."""

from sqlalchemy import text


def snapshot(conn):
    row = (
        conn.execute(text("SELECT observed_at,counts,sources FROM snapshots WHERE id=1"))
        .mappings()
        .one()
    )
    return dict(row)
