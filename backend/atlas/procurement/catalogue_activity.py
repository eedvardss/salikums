"""Read-only EIS e-catalogue order and delivery totals per supplier and per buyer.

Rows come from ``atlas.procurement.import_catalogue_orders``. Orders (approved purchase
orders) and deliveries (qualified deliveries) are two stages of the same
purchases: they are reported side by side, never added together, and never added
to procurement contracts. Amounts exclude VAT.
"""

import re

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication
from .activity import source_list

SOURCE_KEYS = ("eis_catalogue_orders", "eis_catalogue_deliveries")
TOP = 10
NOTE = (
    "EIS e-kataloga pasūtījumi ir atsevišķi no iepirkumu līgumiem un nav tiem pieskaitāmi. "
    "Pasūtījumi un piegādes ir viena un tā paša pirkuma divi posmi, tāpēc tie netiek summēti. "
    "Summas ir bez PVN; pasūtījumi pēc apstiprināšanas datuma, piegādes pēc kvalificēšanas datuma. "
    "Izbeigtie pasūtījumi, fiziskas personas un ārvalstu puses nav iekļautas."
)
SIDES = {
    "supplier": ("supplier_number", "buyer_number"),
    "buyer": ("buyer_number", "supplier_number"),
}


def tables_ready(conn):
    return bool(
        conn.execute(text("SELECT to_regclass('catalogue_order_totals')")).scalar()
    )


def counts(conn, registration_number):
    """Line counts as supplier and as buyer; None when the totals are not imported."""
    if not tables_ready(conn):
        return None
    row = conn.execute(
        text("""SELECT coalesce(sum(order_lines) FILTER (WHERE supplier_number = :reg), 0) AS as_supplier,
            coalesce(sum(order_lines) FILTER (WHERE buyer_number = :reg), 0) AS as_buyer
            FROM catalogue_order_totals WHERE supplier_number = :reg OR buyer_number = :reg"""),
        {"reg": registration_number},
    ).mappings().one()  # fmt: skip
    return {
        "catalogue_supplier": int(row["as_supplier"]),
        "catalogue_buyer": int(row["as_buyer"]),
    }


def _number(value):
    return float(value) if value is not None else None


def _totals(row):
    return {
        "order_sum": _number(row["order_sum"]),
        "orders": row["orders"],
        "order_lines": row["order_lines"],
        "delivery_sum": _number(row["delivery_sum"]),
    }


def _sums(alias=""):
    p = f"{alias}." if alias else ""
    return (f"sum({p}order_sum) AS order_sum, sum({p}orders) AS orders, sum({p}order_lines) AS order_lines, "
            f"sum({p}delivery_sum) AS delivery_sum")  # fmt: skip


def _side(conn, reg, side):
    own, other = SIDES[side]
    params = {"reg": reg}
    years = conn.execute(
        text(f"SELECT year, {_sums()} FROM catalogue_order_totals WHERE {own} = :reg GROUP BY year ORDER BY year"), params
    ).mappings().all()  # fmt: skip
    if not years:
        return None
    whole = conn.execute(
        text(f"""SELECT {_sums()}, count(DISTINCT {other}) AS parties, min(year) AS first_year, max(year) AS last_year
            FROM catalogue_order_totals WHERE {own} = :reg"""),
        params,
    ).mappings().one()  # fmt: skip
    catalogues = conn.execute(
        text(f"""SELECT t.catalogue AS code, l.label, {_sums("t")}
            FROM catalogue_order_totals t LEFT JOIN catalogue_labels l ON l.code = t.catalogue
            WHERE t.{own} = :reg GROUP BY t.catalogue, l.label
            ORDER BY sum(t.order_sum) DESC NULLS LAST, t.catalogue LIMIT {TOP}"""),
        params,
    ).mappings().all()  # fmt: skip
    parties = conn.execute(
        text(f"""WITH top AS (SELECT {other} AS number, {_sums()} FROM catalogue_order_totals WHERE {own} = :reg
                GROUP BY {other} ORDER BY sum(order_sum) DESC NULLS LAST, {other} LIMIT {TOP})
            SELECT top.*, {public_name_sql("c")} AS company_name, p.name AS published_name
            FROM top LEFT JOIN companies c ON c.registration_number = top.number
            LEFT JOIN catalogue_parties p ON p.number = top.number
            ORDER BY top.order_sum DESC NULLS LAST, top.number"""),
        params,
    ).mappings().all()  # fmt: skip
    return {
        "years": [{"year": r["year"], **_totals(r)} for r in years],
        "totals": {
            **_totals(whole),
            "first_year": whole["first_year"],
            "last_year": whole["last_year"],
            "parties": whole["parties"],
        },
        "catalogues": [
            {"code": r["code"], "label": r["label"], **_totals(r)} for r in catalogues
        ],
        "parties": [
            {
                "company": {
                    "registration_number": r["number"],
                    "name": r["company_name"] or r["published_name"],
                    "linked": r["company_name"] is not None,
                },
                **_totals(r),
            }
            for r in parties
        ],
    }


def company_catalogue(registration_number):
    require_publication()
    if not re.fullmatch(r"[0-9]{11}", registration_number or ""):
        raise ValueError("Company must be an exact 11-digit registration number")
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not tables_ready(conn):
            return {"available": False, "registration_number": registration_number}
        result = {
            "available": True,
            "registration_number": registration_number,
            "as_supplier": _side(conn, registration_number, "supplier"),
            "as_buyer": _side(conn, registration_number, "buyer"),
            "sources": source_list(conn, SOURCE_KEYS),
            "note": NOTE,
        }
    return result
