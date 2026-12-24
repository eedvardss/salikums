"""The imported EIS/IUB notice tables and the catalogue entries they were imported from."""

from sqlalchemy import text

TABLES = (
    "procurement_tenders",
    "procurement_bids",
    "procurement_lot_offers",
    "procurement_cpv_labels",
    "procurement_notice_sources",
)


def tables_available(conn):
    return all(
        conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar() for table in TABLES
    )


NOTICE_SOURCES = ("eis_announced", "eis_amendments", "eis_openings", "iub_notices")


def source_list(conn, keys=NOTICE_SOURCES, table="procurement_notice_sources"):
    """Catalogue entries (licence, publisher, dates) of the imported datasets with these keys."""
    if not conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar():
        return []
    rows = conn.execute(
        text(f"SELECT * FROM {table} WHERE key = ANY(:keys) ORDER BY key"), {"keys": list(keys)}
    ).mappings()
    return [
        {
            "key": row["key"],
            "title": row["title"],
            "publisher": row["publisher"],
            "dataset_url": row["dataset_url"],
            "licence": row["licence"],
            "source_modified_at": row["source_modified_at"].isoformat()
            if row["source_modified_at"]
            else None,
            "acquired_at": row["acquired_at"].isoformat(),
        }
        for row in rows
    ]
