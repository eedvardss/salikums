"""Procurement market overview for one CPV division, group or class, from IUB result notices.

Every figure is a count or sum over official notices; nothing is scored.

* A contract part (procedure + lot) counts once, in the first year it has an award, at its largest
  published contract value. A supplier is credited the value of its own award in the part, never the
  part's largest one. Joint bidders share one award value and are each listed with it, so a supplier's
  figures include parts it won together with others; supplier shares can add up to over 100 %.
* Values are the published contract values (``amount_kind = 'tender'``) in EUR. Framework maximums are
  ceilings, not purchases, and are counted but never summed.
* Offers per part come from EIS bid openings, or the offer count in IUB result notices.
"""

import re
import time
from datetime import date

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication

FIRST_YEAR = 2023  # IUB eForms result notices in the open-data feed start here
CACHE_SECONDS = 600
_CACHE = {}
NOTE = (
    "Avots: IUB rezultātu paziņojumi (eForms) kopš 2023. gada. Līguma daļa (procedūra un daļa) skaitīta "
    "vienreiz; summa ir publicētā līgumcena EUR, nevis samaksātā summa. Vispārīgo vienošanos maksimālās "
    "summas ir griesti, tās netiek saskaitītas. Apvienības dalībnieki katrs norādīti ar pilnu daļas summu, "
    "tāpēc piegādātāju īpatsvaru summa var pārsniegt 100 %. Piedāvājumu skaits: EIS piedāvājumu atvēršana "
    "vai IUB paziņojumā norādītais saņemto piedāvājumu skaits. Uzņēmumi nosaukti tikai, ja tie ir UR kopijā."
)

_TENDER_EUR = "a.amount_kind = 'tender' AND coalesce(a.currency, 'EUR') = 'EUR'"
# One row per part: awards of one part in two years or of two amount kinds stay one part.
_PARTS = f"""
    SELECT a.procedure_id, coalesce(a.lot, '1') AS lot, min(a.year) AS year,
           CASE WHEN bool_or(a.amount_kind = 'tender') THEN 'tender'
                WHEN bool_or(a.amount_kind = 'framework_maximum') THEN 'framework_maximum' END AS amount_kind,
           max(a.amount) FILTER (WHERE {_TENDER_EUR}) AS amount,
           min(a.buyer_number) AS buyer_number, min(a.buyer_name) AS buyer_name,
           min(a.eis_procurement_id) AS eis_procurement_id
    FROM procurement_awards a
    WHERE a.cpv_code LIKE :prefix AND a.year >= :first
    GROUP BY 1, 2
"""


def _prefix(cpv):
    cpv = (cpv or "").strip()
    if not re.fullmatch(r"[0-9]{2,5}", cpv):
        raise ValueError("CPV must be 2-5 leading digits")
    return cpv


def divisions(conn):
    """CPV divisions with their number of contract parts since FIRST_YEAR, for the selector."""
    rows = conn.execute(
        text("""SELECT left(a.cpv_code, 2) AS code, count(DISTINCT (a.procedure_id, a.lot)) AS parts, min(l.label) AS label
            FROM procurement_awards a
            LEFT JOIN procurement_cpv_labels l ON left(l.code, 8) = rpad(left(a.cpv_code, 2), 8, '0')
            WHERE a.year >= :first AND a.cpv_code ~ '^[0-9]{2}'
            GROUP BY 1 ORDER BY 1"""),
        {"first": FIRST_YEAR},
    ).mappings()
    return [dict(row) for row in rows]


def _children(conn, prefix):
    """The next CPV level under the prefix (division → group, group → class), with part counts."""
    width = len(prefix) + 1 if len(prefix) < 5 else None
    if width is None:
        return []
    rows = conn.execute(
        text(f"""SELECT left(a.cpv_code, {width}) AS code, count(DISTINCT (a.procedure_id, a.lot)) AS parts,
                min(l.label) AS label
            FROM procurement_awards a
            LEFT JOIN procurement_cpv_labels l ON left(l.code, 8) = rpad(left(a.cpv_code, {width}), 8, '0')
            WHERE a.cpv_code LIKE :prefix AND a.year >= :first
            GROUP BY 1 HAVING left(min(a.cpv_code), {width}) !~ '0$' OR {width} = 3
            ORDER BY 2 DESC LIMIT 12"""),
        {"prefix": prefix + "%", "first": FIRST_YEAR},
    ).mappings()
    return [dict(row) for row in rows if row["code"][len(prefix) :].strip("0")]


def overview(cpv, *, today=None):
    require_publication()
    prefix = _prefix(cpv)
    key = (prefix, today)
    cached = _CACHE.get(key)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    result = _overview(prefix, today or date.today())
    if len(_CACHE) > 128:
        _CACHE.clear()
    _CACHE[key] = (time.monotonic() + CACHE_SECONDS, result)
    return result


def _overview(prefix, today):
    params = {"prefix": prefix + "%", "first": FIRST_YEAR}
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        label = conn.execute(
            text("SELECT label FROM procurement_cpv_labels WHERE left(code, 8) = :code"),
            {"code": prefix.ljust(8, "0")},
        ).scalar_one_or_none()
        years = [
            dict(row)
            for row in conn.execute(
                text(f"""SELECT year, count(*) AS parts,
                        count(*) FILTER (WHERE amount_kind = 'framework_maximum') AS frameworks,
                        coalesce(sum(amount), 0) AS amount
                    FROM ({_PARTS}) p GROUP BY year ORDER BY year"""),
                params,
            ).mappings()
        ]
        if not years:
            return {
                "available": False,
                "cpv": prefix,
                "label": label,
                "children": _children(conn, prefix),
            }
        total = sum(float(y["amount"]) for y in years)
        suppliers = [
            dict(row)
            for row in conn.execute(
                text(f"""WITH won AS (
                        -- The supplier's own award value in each part it won.
                        SELECT a.supplier_number, a.procedure_id, coalesce(a.lot, '1') AS lot,
                               max(a.amount) FILTER (WHERE {_TENDER_EUR}) AS amount
                        FROM procurement_awards a
                        WHERE a.cpv_code LIKE :prefix AND a.year >= :first AND a.supplier_number IS NOT NULL
                        GROUP BY 1, 2, 3)
                    SELECT w.supplier_number AS registration_number, {public_name_sql("c")} AS name,
                           count(*) AS parts, coalesce(sum(w.amount), 0) AS amount
                    FROM won w
                    JOIN companies c ON c.registration_number = w.supplier_number
                    GROUP BY 1, 2 ORDER BY 4 DESC, 3 DESC LIMIT 10"""),
                params,
            ).mappings()
        ]
        buyers = [
            dict(row)
            for row in conn.execute(
                text(f"""SELECT p.buyer_number AS registration_number,
                        coalesce({public_name_sql("c")}, min(p.buyer_name)) AS name, c.registration_number IS NOT NULL AS linked,
                        count(*) AS parts, coalesce(sum(p.amount), 0) AS amount
                    FROM ({_PARTS}) p LEFT JOIN companies c ON c.registration_number = p.buyer_number
                    GROUP BY p.buyer_number, c.registration_number, c.name, c.data ORDER BY 5 DESC, 4 DESC LIMIT 10"""),
                params,
            ).mappings()
        ]
        competition = (
            conn.execute(
                text(f"""WITH parts AS ({_PARTS}),
                offers AS (
                    SELECT DISTINCT ON (p.procedure_id, p.lot) p.procedure_id, p.lot, o.offers
                    FROM parts p JOIN procurement_lot_offers o
                      ON o.procurement_id IN (p.eis_procurement_id, p.procedure_id) AND coalesce(o.lot, '1') = p.lot
                    ORDER BY p.procedure_id, p.lot, o.source
                )
                SELECT count(*) FILTER (WHERE offers > 0) AS parts, avg(offers) FILTER (WHERE offers > 0) AS average,
                       count(*) FILTER (WHERE offers = 1) AS single FROM offers"""),
                params,
            )
            .mappings()
            .one()
        )
        open_tenders = conn.execute(
            text("""SELECT count(*) FROM procurement_tenders t WHERE t.deadline_at > now() AND (t.cpv_code LIKE :prefix
                OR EXISTS (SELECT 1 FROM jsonb_array_elements(t.cpv_additional) e WHERE e->>'code' LIKE :prefix))"""),
            {"prefix": prefix + "%"},
        ).scalar_one()
        children = _children(conn, prefix)
    top5 = sum(float(s["amount"]) for s in suppliers[:5])
    with_offers = competition["parts"] or 0
    return {
        "available": True,
        "cpv": prefix,
        "label": label,
        "from_year": FIRST_YEAR,
        "years": [
            {
                "year": y["year"],
                "parts": y["parts"],
                "frameworks": y["frameworks"],
                "amount": round(float(y["amount"]), 2),
            }
            for y in years
        ],
        "total_amount": round(total, 2),
        "total_parts": sum(y["parts"] for y in years),
        "suppliers": [
            {
                **s,
                "amount": round(float(s["amount"]), 2),
                "share": round(float(s["amount"]) / total, 3) if total else None,
            }
            for s in suppliers
        ],
        "top5_share": round(top5 / total, 3) if total else None,
        "buyers": [
            {
                **b,
                "amount": round(float(b["amount"]), 2),
                "share": round(float(b["amount"]) / total, 3) if total else None,
            }
            for b in buyers
        ],
        "competition": {
            "parts": with_offers,
            "average_offers": round(float(competition["average"]), 1) if with_offers else None,
            "single_offer_share": round(competition["single"] / with_offers, 3)
            if with_offers
            else None,
        },
        "open_tenders": open_tenders,
        "children": children,
        "note": NOTE,
    }


def options():
    require_publication()
    with engine().connect() as conn:
        return {"divisions": divisions(conn)}
