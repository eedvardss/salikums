"""Sortable latest VID estimates, calculated by the same method as displayed wages."""

from collections import defaultdict
from itertools import groupby

from fastapi import HTTPException
from psycopg import sql
from sqlalchemy import text

from ..core.publication import wage_min_employees
from .wages import ANNUAL_TAX, QUARTERLY_TAX, parse_period, wage_history


def sortable_estimate(records, period=None):
    """The latest displayed estimate; with ``period``, only when the latest point is that period."""
    grouped = defaultdict(list)
    for _, table, data in records:
        grouped[table].append(data)
    latest = wage_history(grouped[ANNUAL_TAX], grouped[QUARTERLY_TAX], None)["latest"]
    if latest is None or (period is not None and latest["period"] != period):
        return None
    return latest["estimated_monthly_gross_eur"]


def newest_period(annual_values, quarter_values):
    """The newest published VID period label ('2026-Q2' or '2024'); a quarter wins a shared end date.

    One sort compares estimates of this period only: older quarters or an
    annual figure are not ranked against the current quarter.
    """
    periods = [parse_period(v, "annual") for v in annual_values]
    periods = [p for p in periods + [parse_period(v, "quarter") for v in quarter_values] if p]
    if not periods:
        return None
    # A quarter ends in month 3*q; a year in month 12 (sorted like wages.wage_history).
    year, quarter = max(periods, key=lambda p: (p[0], 3 * p[1] if p[1] else 12, p[1] is not None))
    return f"{year}-Q{quarter}" if quarter else str(year)


def rebuild(conn):
    """Atomic snapshot index; stream source groups rather than hold the registry in memory."""
    conn.execute("DROP TABLE IF EXISTS discovery_wages_next, discovery_wage_state_next")
    # The headcount minimum hides estimates; the index records the one it applied.
    minimum = int(wage_min_employees())
    period = newest_period(
        *(
            [
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT data->>%s FROM source_records WHERE table_name=%s",
                    (key, table),
                )
            ]
            for key, table in (
                ("Taksacijas_gads", ANNUAL_TAX),
                ("Taksacijas_gads_ceturksnis", QUARTERLY_TAX),
            )
        )
    )
    # The primary key serves the discovery join; the wage sort orders the joined rows.
    conn.execute(
        "CREATE TABLE discovery_wages_next(company_number text PRIMARY KEY, monthly_gross numeric)"
    )
    estimates = []
    with conn.cursor(name="discovery_wage_sources") as source:
        source.execute(
            """SELECT company_number,table_name,jsonb_build_object(
            'Taksacijas_gads',data->'Taksacijas_gads',
            'Taksacijas_gads_ceturksnis',data->'Taksacijas_gads_ceturksnis',
            'Videjais_nodarbinato_personu_skaits_cilv',data->'Videjais_nodarbinato_personu_skaits_cilv',
            'Taja_skaita_VSAOI',data->'Taja_skaita_VSAOI',
            'Taja_skaita_VSAOI_summa',data->'Taja_skaita_VSAOI_summa')
            FROM source_records WHERE table_name IN (%s,%s)
            ORDER BY company_number,table_name,source_id""",
            (ANNUAL_TAX, QUARTERLY_TAX),
        )
        for company, records in groupby(source, key=lambda row: row[0]):
            value = sortable_estimate(records, period)
            if value is not None:
                estimates.append((company, value))
    # A COPY on the same connection cannot run while fetching the server cursor;
    # the (company, value) pairs are small, so copy them once the cursor closes.
    with conn.cursor().copy("COPY discovery_wages_next FROM STDIN") as copy:
        for row in estimates:
            copy.write_row(row)
    # Utility statements take no bind parameters: client-side literals.
    conn.execute(
        sql.SQL(
            "CREATE TABLE discovery_wage_state_next AS SELECT imported_at, {}::integer AS min_employees,"
            " {}::text AS period FROM snapshots WHERE id=1"
        ).format(sql.Literal(minimum), sql.Literal(period))
    )
    for name in ("discovery_wages", "discovery_wage_state"):
        conn.execute(f"DROP TABLE IF EXISTS {name}")
        conn.execute(f"ALTER TABLE {name}_next RENAME TO {name}")
        conn.execute(f"ANALYZE {name}")


def ready(conn):
    if not conn.execute(text("SELECT to_regclass('discovery_wage_state')")).scalar():
        raise HTTPException(503, "Vidējās algas kārtošana tiek sagatavota. Mēģini vēlreiz.")
    # to_jsonb reads an index built before the column existed as NULL (not ready).
    applied = conn.execute(
        text("""SELECT to_jsonb(w)->>'min_employees' FROM discovery_wage_state w
            JOIN snapshots s ON s.imported_at=w.imported_at WHERE s.id=1""")
    ).first()
    # An index built under another headcount minimum would sort on hidden estimates.
    if applied is None or applied[0] != str(wage_min_employees()):
        raise HTTPException(503, "Vidējās algas kārtošana tiek atjaunota. Mēģini vēlreiz.")


if __name__ == "__main__":
    import psycopg

    from ..core.db import psycopg_url

    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(621913)")
        rebuild(conn)
    print("Latest VID wage sorting index published.")
