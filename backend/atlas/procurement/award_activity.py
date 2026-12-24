"""Read-only contract awards from IUB result notices that EIS does not already publish.

Rows come from ``atlas.procurement.import_awards``. An award is hidden when EIS
holds a contract record for the same EIS procurement ID, or, for the viewed
company, an EIS record whose IUB link points at one of the same notice versions,
so a contract is never listed twice. Amounts are the winning tender value;
framework agreements only publish a shared ceiling, which is shown as such and
never summed. Natural persons and foreign winners were dropped on import.
"""

import re

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication
from .documents import source_field
from .notice_sources import source_list

MAX_LIMIT = 50
SOURCE_KEYS = ("iub_awards",)
UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
# EIS already holds the contract: same procurement ID, or same IUB notice for this company.
# The OR keeps the ID check a per-award probe of the expression index; as a plain NOT EXISTS
# the planner hashed every EIS row (1.5 s for the largest suppliers instead of 50 ms).
NOT_IN_EIS = f"""(a.eis_procurement_id IS NULL OR NOT EXISTS (SELECT 1 FROM source_records r
        WHERE r.table_name = 'eis_contracts' AND {source_field("Iepirkuma_ID", "r")} = a.eis_procurement_id))
    AND NOT (a.notice_ids && CAST(:eis_notices AS text[]))"""
# IUB notice IDs linked from the company's EIS contracts; fetched once per request, not per query.
EIS_NOTICES = f"""SELECT DISTINCT substring(r.data->>'Hipersaite_uz_IUB_publikaciju' FROM '{UUID}') AS notice
    FROM source_records r WHERE r.table_name = 'eis_contracts' AND r.company_number = :reg"""
NOTE = (
    "IUB rezultātu paziņojumi par līgumiem, kas nav atrodami EIS līgumu datos pēc iepirkuma ID vai "
    "paziņojuma. Summa ir uzvarējušā piedāvājuma vērtība, nevis maksājums; ietvara līgumam avots "
    "publicē kopīgu maksimālo summu, kas netiek summēta. Kopīgu piedāvājumu summa norādīta katram dalībniekam. "
    "Fiziskas personas un ārvalstu uzvarētāji netiek identificēti."
)


def table_ready(conn):
    return bool(conn.execute(text("SELECT to_regclass('procurement_awards')")).scalar())


def not_in_eis_params(conn, registration_number):
    """Bind parameters for NOT_IN_EIS."""
    notices = conn.execute(text(EIS_NOTICES), {"reg": registration_number}).scalars()
    return {"reg": registration_number, "eis_notices": [n for n in notices if n]}


def counts(conn, registration_number):
    """Awards outside EIS where the company is supplier or buyer; None when not imported."""
    if not table_ready(conn):
        return None
    return conn.execute(
        text(f"""SELECT count(*) AS awards FROM procurement_awards a
            WHERE (a.supplier_number = :reg OR a.buyer_number = :reg) AND {NOT_IN_EIS}"""),
        not_in_eis_params(conn, registration_number),
    ).scalar_one()


def _party(number, names, published=None):
    return {
        "registration_number": number,
        "name": names.get(number) or published,
        "linked": number in names,
    }


def _present(row, reg, names):
    supplier = row["supplier_number"] == reg
    other = row["buyer_number"] if supplier else row["supplier_number"]
    when = row["concluded_on"] or row["decided_on"] or row["published_on"]
    return {
        "id": row["id"],
        "role": "supplier" if supplier else "buyer",
        "source": "iub",
        "title": row["title"],
        "reference": row["reference"],
        "lot": row["lot"] or None,
        "contract_reference": row["contract_reference"],
        "counterparty": _party(other, names, row["buyer_name"] if supplier else None)
        if (names.get(other) or supplier)
        else None,
        "amount": float(row["amount"]) if row["amount"] is not None else None,
        "amount_kind": row["amount_kind"],
        "currency": row["currency"],
        "framework": row["framework"],
        "date": when.isoformat() if when else None,
        "ends_on": row["ends_on"].isoformat() if row["ends_on"] else None,
        "subject_type": row["subject_type"],
        "cpv_code": row["cpv_code"],
        "iub_url": row["iub_url"],
        "eis_url": row["eis_url"],
    }


_SIDES = {
    "all": "(a.supplier_number = :reg OR a.buyer_number = :reg)",
    "supplier": "a.supplier_number = :reg",
    "buyer": "a.buyer_number = :reg",
}
_SUMMARY_COUNTS = ("awards", "tender_awards", "framework_awards", "first_year", "last_year")


def _summary_by_role(conn, params):
    rows = conn.execute(
        text(f"""SELECT CASE WHEN a.supplier_number = :reg THEN 'supplier' ELSE 'buyer' END AS role,
            count(*) AS awards, count(*) FILTER (WHERE a.amount_kind = 'tender') AS tender_awards,
            count(*) FILTER (WHERE a.framework) AS framework_awards,
            sum(a.amount) FILTER (WHERE a.amount_kind = 'tender' AND NOT a.framework) AS tender_sum,
            min(a.year) AS first_year, max(a.year) AS last_year
            FROM procurement_awards a WHERE {_SIDES["all"]} AND {NOT_IN_EIS}
            GROUP BY 1"""),
        params,
    ).mappings()
    return {
        row["role"]: {
            **{key: row[key] for key in _SUMMARY_COUNTS},
            "tender_sum": float(row["tender_sum"] or 0),
        }
        for row in rows
    }


def _award_page(conn, side, params):
    """(total, one page of awards, newest first)."""
    total = conn.execute(
        text(f"SELECT count(*) FROM procurement_awards a WHERE {side} AND {NOT_IN_EIS}"), params
    ).scalar_one()
    rows = conn.execute(
        text(f"""SELECT a.* FROM procurement_awards a WHERE {side} AND {NOT_IN_EIS}
            ORDER BY coalesce(a.concluded_on, a.decided_on, a.published_on) DESC NULLS LAST, a.id
            LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return total, rows.all()


def _counterparty_names(conn, awards, registration_number):
    numbers = {n for r in awards for n in (r["buyer_number"], r["supplier_number"])}
    numbers.discard(registration_number)
    if not numbers:
        return {}
    return dict(
        conn.execute(
            text(
                f"SELECT registration_number, {public_name_sql()} FROM companies WHERE registration_number = ANY(:n)"
            ),
            {"n": sorted(numbers)},
        ).all()
    )


def company_awards(registration_number, role="all", limit=10, offset=0):
    require_publication()
    if not re.fullmatch(r"[0-9]{11}", registration_number or ""):
        raise ValueError("Company must be an exact 11-digit registration number")
    if role not in _SIDES:
        raise ValueError("Unknown role")
    limit, offset = max(1, min(int(limit), MAX_LIMIT)), max(0, min(int(offset), 10_000))
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not table_ready(conn):
            return {
                "available": False,
                "registration_number": registration_number,
                "items": [],
                "total": 0,
            }
        params = {
            **not_in_eis_params(conn, registration_number),
            "limit": limit,
            "offset": offset,
        }
        summary = _summary_by_role(conn, params)
        total, awards = _award_page(conn, _SIDES[role], params)
        names = _counterparty_names(conn, awards, registration_number)
        sources = source_list(conn, SOURCE_KEYS)
    return {
        "available": True,
        "registration_number": registration_number,
        "summary": summary,
        "items": [_present(award, registration_number, names) for award in awards],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(awards) < total,
        "sources": sources,
        "note": NOTE,
    }
