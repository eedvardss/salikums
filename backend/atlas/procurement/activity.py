"""Read-only open tenders, bidding and competition views over imported EIS/IUB data.

Tables come from ``atlas.procurement.import_notices``. A tender is listed only
while its deadline is ahead. Participation and wins are matched only by the
EIS procurement ID, lot number and the bidder's registration number; a win is
an EIS contract record for that same procurement, lot and supplier number.
Only bidders present in the UR company copy are named; personal codes and
foreign identifiers were discarded on import.
"""

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import contains_pattern, public_name_sql, search_text
from ..core.publication import require_publication
from .documents import source_field

RIGA = ZoneInfo("Europe/Riga")
MAX_LIMIT = 50
MAX_OFFSET = 10_000
COMPETITION_YEARS = 3
TABLES = (
    "procurement_tenders",
    "procurement_bids",
    "procurement_lot_offers",
    "procurement_cpv_labels",
    "procurement_notice_sources",
)
TENDER_NOTE = (
    "Atvērti ir EIS iepirkumi ar statusu “Izsludināts” un IUB paziņojumi, kuriem nav rezultātu "
    "paziņojuma, ja piedāvājumu iesniegšanas termiņš vēl nav pagājis. Termiņš ir Latvijas laikā; "
    "jaunākie EIS grozījumi un jaunākā IUB paziņojuma versija aizstāj sākotnējo termiņu. "
    "Paredzamā līgumcena parādīta tikai, ja to publicē avots. Pirms piedāvājuma iesniegšanas "
    "pārbaudi iepirkuma dokumentus EIS vai IUB."
)
BIDDING_NOTE = (
    "Dalība ir EIS piedāvājumu atvēršanas ieraksti. Uzvara ir EIS līguma ieraksts ar to pašu "
    "iepirkuma ID, daļas numuru un piegādātāja reģistrācijas numuru. Konkurenti ir uzņēmumi, kas "
    "iesniedza piedāvājumu tajā pašā iepirkuma daļā; fiziskas personas un ārvalstu pretendenti netiek "
    "identificēti. Dinamiskās iepirkumu sistēmas neiekļauj konkurentu skaitā."
)
COMPETITION_NOTE = (
    "Piedāvājumu skaits uz iepirkuma daļu: EIS piedāvājumu atvēršana, bet iepirkumiem ārpus EIS — "
    "IUB rezultātu paziņojumos norādītais saņemto piedāvājumu skaits. Vidējais un viena piedāvājuma "
    "īpatsvars ir rēķināts daļām ar vismaz vienu piedāvājumu."
)


def tables_available(conn):
    return all(
        conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar() for table in TABLES
    )


def _company(number, name):
    return {"registration_number": number, "name": name} if number and name else None


def _number(value):
    return float(value) if value is not None else None


def _value(row):
    if not row["value_kind"]:
        return None
    return {
        "kind": row["value_kind"],
        "amount": _number(row["value"]),
        "min": _number(row["value_min"]),
        "max": _number(row["value_max"]),
        "currency": row["currency"],
    }


def present_tender(row, today):
    deadline = row["deadline_at"].astimezone(RIGA)
    return {
        "id": row["id"],
        "source": row["source"],
        "title": row["title"],
        "reference": row["reference"],
        "buyer": {
            "registration_number": row["buyer_number"],
            "name": row["company_name"] or row["buyer_name"],
            "linked": row["company_name"] is not None,
        },
        "cpv": {"code": row["cpv_code"], "label": row["cpv_label"]} if row["cpv_code"] else None,
        "cpv_additional": row["cpv_additional"],
        "subject_type": row["subject_type"],
        "procedure": row["procedure"],
        "legal_framework": row["legal_framework"],
        "published_on": row["published_on"].isoformat() if row["published_on"] else None,
        "deadline_at": deadline.isoformat(),
        "deadline_date": deadline.date().isoformat(),
        "deadline_time": deadline.strftime("%H:%M"),
        "days_left": (deadline.date() - today).days,
        "deadline_changed_on": row["deadline_changed_on"].isoformat()
        if row["deadline_changed_on"]
        else None,
        "lot_count": row["lot_count"],
        "value": _value(row),
        "eis_url": row["eis_url"],
        "iub_url": row["iub_url"],
    }


TENDER_SELECT = f"""SELECT t.*, {public_name_sql("c")} AS company_name
    FROM procurement_tenders t LEFT JOIN companies c ON c.registration_number = t.buyer_number"""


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


# Deadline windows by whole Riga days left: the rail's buckets and the URL's ``due`` values.
DUE_WINDOWS = {"1": (0, 1), "7": (2, 7), "14": (8, 14), "later": (15, None)}
VALUE_FILTERS = {
    "published": "t.value_kind IS NOT NULL",
    "1m": "coalesce(t.value, t.value_max) >= 1000000",
}


def _due_sql(window):
    low, high = DUE_WINDOWS[window]
    days = "((t.deadline_at AT TIME ZONE 'Europe/Riga')::date - :today)"
    return f"{days} >= {low}" + (f" AND {days} <= {high}" if high is not None else "")


def _check_tender_filters(cpv, buyer, due, day, value):
    if cpv and not re.fullmatch(r"[0-9]{2,8}", cpv):
        raise ValueError("CPV filter must be 2–8 leading digits of a CPV code")
    if buyer and not re.fullmatch(r"[0-9]{11}", buyer):
        raise ValueError("Buyer must be an exact 11-digit registration number")
    if due and due not in DUE_WINDOWS:
        raise ValueError("Deadline window must be one of: " + ", ".join(DUE_WINDOWS))
    if day and not re.fullmatch(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]", day):
        raise ValueError("Deadline day must be YYYY-MM-DD")
    if day:
        try:
            date.fromisoformat(day)
        except ValueError as exc:
            raise ValueError("Deadline day must be a calendar date") from exc
    if value and value not in VALUE_FILTERS:
        raise ValueError("Value filter must be one of: " + ", ".join(VALUE_FILTERS))


def _tender_filters(q, cpv, buyer, due, day, value):
    """SQL conditions by facet, plus their parameters.

    Each facet is kept apart so it can be counted without its own filter."""
    params = {}
    filters = {"base": ["t.deadline_at > :now"]}
    if buyer:
        filters["base"].append("t.buyer_number = :buyer")
        params["buyer"] = buyer
    for index, term in enumerate(search_text(q).split()[:12]):
        filters["base"].append(f"t.search_text LIKE :term{index} ESCAPE '\\'")
        params[f"term{index}"] = contains_pattern(term)
    if cpv:
        filters["cpv"] = [
            """(t.cpv_code LIKE :cpv OR EXISTS (SELECT 1 FROM jsonb_array_elements(t.cpv_additional) e
            WHERE e->>'code' LIKE :cpv))"""
        ]
        params["cpv"] = cpv + "%"
    if day:
        filters["due"] = ["(t.deadline_at AT TIME ZONE 'Europe/Riga')::date = CAST(:day AS date)"]
        params["day"] = day
    elif due:
        filters["due"] = [_due_sql(due)]
    if value:
        filters["value"] = [VALUE_FILTERS[value]]
    return filters, params


def _where(filters, *without):
    return " WHERE " + " AND ".join(
        c for key, conds in filters.items() if key not in without for c in conds
    )


def _due_counts(days, today):
    """Open tenders per deadline window, from the per-day calendar."""
    counts = {}
    for window, (low, high) in DUE_WINDOWS.items():
        counts[window] = sum(
            d["total"] for d in days
            if (left := (date.fromisoformat(d["date"]) - today).days) >= low and (high is None or left <= high)
        )  # fmt: skip
    return counts


def _tender_facets(conn, filters, params, today):
    """Counts for each filter control, each computed without that control's own filter."""
    # Divisions among the open tenders matching every filter except the CPV one.
    options = conn.execute(
        text(f"""SELECT d.division, count(*) AS total, l.label
            FROM (SELECT left(t.cpv_code, 2) AS division FROM procurement_tenders t
                  {_where(filters, "cpv")} AND t.cpv_code IS NOT NULL) d
            LEFT JOIN procurement_cpv_labels l ON l.code LIKE d.division || '000000-_'
            GROUP BY d.division, l.label ORDER BY d.division"""),
        params,
    ).mappings()
    calendar = conn.execute(
        text(f"""SELECT (t.deadline_at AT TIME ZONE 'Europe/Riga')::date AS day, count(*) AS total
            FROM procurement_tenders t{_where(filters, "due")} GROUP BY 1 ORDER BY 1"""),
        params,
    ).mappings()
    days = [{"date": r["day"].isoformat(), "total": r["total"]} for r in calendar]
    value_counts = conn.execute(
        text(f"""SELECT count(*) FILTER (WHERE {VALUE_FILTERS["published"]}) AS published,
                count(*) FILTER (WHERE {VALUE_FILTERS["1m"]}) AS "1m"
            FROM procurement_tenders t{_where(filters, "value")}"""),
        params,
    ).mappings().one()  # fmt: skip
    return {
        "cpv_options": [
            {"value": r["division"], "label": r["label"], "total": r["total"]} for r in options
        ],
        "days": days,
        "due_counts": _due_counts(days, today),
        "value_counts": dict(value_counts),
    }


def tenders(q="", cpv="", buyer="", limit=20, offset=0, *, due="", day="", value="", now=None):
    require_publication()
    q = (q or "").strip()[:200]
    _check_tender_filters(cpv, buyer, due, day, value)
    limit, offset = max(1, min(int(limit), MAX_LIMIT)), max(0, min(int(offset), MAX_OFFSET))
    now = now or datetime.now(RIGA)
    today = now.astimezone(RIGA).date()
    filters, params = _tender_filters(q, cpv, buyer, due, day, value)
    params |= {"now": now, "today": today, "limit": limit, "offset": offset}
    where = _where(filters)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not tables_available(conn):
            return {"available": False, "items": [], "total": 0, "limit": limit, "offset": offset,
                    "cpv_options": [], "sources": [], "coverage_note": TENDER_NOTE}  # fmt: skip
        summary = conn.execute(
            text(f"""SELECT count(*) AS total,
                    count(*) FILTER (WHERE t.value_kind IN ('estimated', 'lots_sum')) AS priced,
                    coalesce(sum(t.value) FILTER (WHERE t.value_kind IN ('estimated', 'lots_sum')), 0) AS amount
                FROM procurement_tenders t{where}"""),
            params,
        ).mappings().one()  # fmt: skip
        rows = conn.execute(
            text(
                f"{TENDER_SELECT}{where} ORDER BY t.deadline_at, t.id LIMIT :limit OFFSET :offset"
            ),
            params,
        ).mappings()
        items = [present_tender(row, today) for row in rows]
        facets = _tender_facets(conn, filters, params, today)
        buyer_name = None
        if buyer:
            buyer_name = conn.execute(
                text(f"SELECT {public_name_sql()} FROM companies WHERE registration_number=:buyer"),
                params,
            ).scalar_one_or_none()
        sources = source_list(conn)
    total = summary["total"]
    return {
        "available": True,
        "items": items,
        "total": total,
        "priced": summary["priced"],
        "priced_amount": round(float(summary["amount"]), 2),
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
        "as_of": now.astimezone(RIGA).isoformat(),
        "today": today.isoformat(),
        "buyer": _company(buyer, buyer_name) if buyer else None,
        **facets,
        "sources": sources,
        "coverage_note": TENDER_NOTE,
    }


def activity_counts(conn, registration_number, *, now=None):
    """Open tenders as buyer and bids as bidder; None when nothing is imported."""
    if not tables_available(conn):
        return None
    row = conn.execute(
        text("""SELECT
            (SELECT count(*) FROM procurement_tenders WHERE buyer_number=:reg AND deadline_at > :now) AS open_tenders,
            (SELECT count(DISTINCT procurement_id) FROM procurement_bids WHERE bidder_number=:reg) AS bids,
            (SELECT count(*) FROM procurement_lot_offers WHERE buyer_number=:reg) AS offer_lots"""),
        {"reg": registration_number, "now": now or datetime.now(RIGA)},
    ).mappings().one()  # fmt: skip
    return dict(row)


_WON = f"""SELECT DISTINCT {source_field("Iepirkuma_ID", "r")} AS procurement_id,
        coalesce({source_field("Iepirkuma_dalas_nr", "r")}, '') AS lot
    FROM source_records r
    WHERE r.company_number = :reg AND r.table_name = 'eis_contracts' AND r.data->>'role' = 'Piegādātājs'
      AND {source_field("Uzvaretaja_registracijas_numurs", "r")} = :reg"""
# The won lots, fetched once and passed back as arrays: the planner cannot estimate the jsonb
# filters above, and joined inline they were re-scanned per bid (0.8 s for the largest bidders).
_WON_LOTS = "SELECT * FROM unnest(CAST(:won_ids AS text[]), CAST(:won_lots AS text[])) AS w(procurement_id, lot)"


def _buyer(number, published, names):
    return {
        "registration_number": number,
        "name": names.get(number) or published,
        "linked": number in names,
    }


def _won_lots(conn, reg):
    won = conn.execute(text(_WON), {"reg": reg}).all()
    return {"won_ids": [w.procurement_id for w in won], "won_lots": [w.lot for w in won]}


def _bidding(conn, reg):
    params = {"reg": reg, **_won_lots(conn, reg)}
    summary = conn.execute(
        text(f"""WITH mine AS (SELECT * FROM procurement_bids WHERE bidder_number = :reg),
            won AS ({_WON_LOTS})
            SELECT count(DISTINCT m.procurement_id) AS procurements, count(*) AS lots,
                count(DISTINCT m.procurement_id) FILTER (WHERE w.procurement_id IS NOT NULL) AS won_procurements,
                count(*) FILTER (WHERE w.procurement_id IS NOT NULL) AS won_lots,
                min(m.year) AS first_year, max(m.year) AS last_year
            FROM mine m LEFT JOIN won w ON w.procurement_id = m.procurement_id AND w.lot = m.lot"""),
        params,
    ).mappings().one()  # fmt: skip
    if not summary["procurements"]:
        return None
    co_bidders = conn.execute(
        text(f"""WITH shared AS (
                SELECT o.bidder_number, count(DISTINCT o.procurement_id) AS shared
                FROM procurement_bids m
                JOIN procurement_bids o ON o.procurement_id = m.procurement_id AND o.lot = m.lot
                    AND o.bidder_number IS NOT NULL AND o.bidder_number <> m.bidder_number AND NOT o.dps
                WHERE m.bidder_number = :reg AND NOT m.dps
                GROUP BY o.bidder_number)
            SELECT s.bidder_number, {public_name_sql("c")} AS name, s.shared
            FROM shared s JOIN companies c ON c.registration_number = s.bidder_number
            ORDER BY s.shared DESC, s.bidder_number LIMIT 10"""),
        params,
    ).mappings()  # fmt: skip
    buyers = conn.execute(
        text(f"""WITH mine AS (SELECT * FROM procurement_bids WHERE bidder_number = :reg),
            won AS ({_WON_LOTS}),
            buyers AS (
                SELECT m.buyer_number, max(m.buyer_name) AS buyer_name,
                    count(DISTINCT m.procurement_id) AS procurements,
                    count(DISTINCT m.procurement_id) FILTER (WHERE w.procurement_id IS NOT NULL) AS won
                FROM mine m LEFT JOIN won w ON w.procurement_id = m.procurement_id AND w.lot = m.lot
                WHERE m.buyer_number IS NOT NULL GROUP BY m.buyer_number
                ORDER BY procurements DESC, m.buyer_number LIMIT 10)
            SELECT b.*, {public_name_sql("c")} AS name
            FROM buyers b LEFT JOIN companies c ON c.registration_number = b.buyer_number
            ORDER BY b.procurements DESC, b.buyer_number"""),
        params,
    ).mappings()  # fmt: skip
    recent = conn.execute(
        text(f"""WITH mine AS (SELECT * FROM procurement_bids WHERE bidder_number = :reg),
            won AS ({_WON_LOTS})
            SELECT m.procurement_id, max(m.title) AS title, max(m.reference) AS reference,
                max(m.buyer_number) AS buyer_number, max(m.buyer_name) AS buyer_name,
                max(m.opened_on) AS opened_on, max(m.year) AS year,
                count(*) AS lots, count(w.procurement_id) AS won_lots
            FROM mine m LEFT JOIN won w ON w.procurement_id = m.procurement_id AND w.lot = m.lot
            GROUP BY m.procurement_id
            ORDER BY max(m.opened_on) DESC NULLS LAST, max(m.year) DESC, m.procurement_id::bigint DESC LIMIT 8"""),
        params,
    ).mappings().all()  # fmt: skip
    names = {}
    numbers = sorted({r["buyer_number"] for r in recent if r["buyer_number"]})
    if numbers:
        names = dict(
            conn.execute(
                text(
                    f"SELECT registration_number, {public_name_sql()} FROM companies WHERE registration_number = ANY(:n)"
                ),
                {"n": numbers},
            ).all()
        )
    return {
        **{
            k: summary[k]
            for k in (
                "procurements",
                "lots",
                "won_procurements",
                "won_lots",
                "first_year",
                "last_year",
            )
        },
        "co_bidders": [
            {"company": _company(r["bidder_number"], r["name"]), "shared_procurements": r["shared"]}
            for r in co_bidders
        ],
        "buyers": [
            {
                "buyer": {
                    "registration_number": r["buyer_number"],
                    "name": r["name"] or r["buyer_name"],
                    "linked": r["name"] is not None,
                },
                "procurements": r["procurements"],
                "won": r["won"],
            }
            for r in buyers
        ],
        "recent": [
            {
                "procurement_id": r["procurement_id"],
                "title": r["title"],
                "reference": r["reference"],
                "buyer": _buyer(r["buyer_number"], r["buyer_name"], names)
                if r["buyer_number"]
                else None,
                "opened_on": r["opened_on"].isoformat() if r["opened_on"] else None,
                "year": r["year"],
                "lots": r["lots"],
                "won_lots": r["won_lots"],
                "eis_url": f"https://www.eis.gov.lv/EKEIS/Supplier/Procurement/{r['procurement_id']}",
            }
            for r in recent
        ],
    }


def _competition(conn, reg, from_year):
    row = conn.execute(
        text("""SELECT count(*) AS lots, count(*) FILTER (WHERE offers > 0) AS with_offers,
                count(*) FILTER (WHERE offers = 0) AS no_offers, count(*) FILTER (WHERE offers = 1) AS single_offer,
                avg(offers) FILTER (WHERE offers > 0) AS average_offers,
                count(*) FILTER (WHERE source = 'iub') AS from_iub, min(year) AS first_year, max(year) AS last_year
            FROM procurement_lot_offers WHERE buyer_number = :reg AND year >= :from_year"""),
        {"reg": reg, "from_year": from_year},
    ).mappings().one()  # fmt: skip
    if not row["lots"]:
        return None
    with_offers = row["with_offers"]
    return {
        **{
            k: row[k]
            for k in (
                "lots",
                "with_offers",
                "no_offers",
                "single_offer",
                "from_iub",
                "first_year",
                "last_year",
            )
        },
        "average_offers": round(float(row["average_offers"]), 1) if with_offers else None,
        "single_offer_share": round(row["single_offer"] / with_offers, 3) if with_offers else None,
    }


def company_activity(registration_number, *, now=None):
    require_publication()
    now = now or datetime.now(RIGA)
    reg = registration_number
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not tables_available(conn):
            return {"available": False, "registration_number": reg}
        rows = conn.execute(
            text(f"{TENDER_SELECT} WHERE t.buyer_number = :reg AND t.deadline_at > :now ORDER BY t.deadline_at, t.id LIMIT 6"),
            {"reg": reg, "now": now},
        ).mappings()  # fmt: skip
        open_items = [present_tender(row, now.astimezone(RIGA).date()) for row in rows]
        open_total = conn.execute(
            text(
                "SELECT count(*) FROM procurement_tenders WHERE buyer_number=:reg AND deadline_at > :now"
            ),
            {"reg": reg, "now": now},
        ).scalar_one()
        from_year = now.year - COMPETITION_YEARS + 1
        result = {
            "available": True,
            "registration_number": reg,
            "as_of": now.astimezone(RIGA).isoformat(),
            "open_tenders": {"total": open_total, "items": open_items},
            "competition": _competition(conn, reg, from_year),
            "bidding": _bidding(conn, reg),
            "sources": source_list(conn),
            "notes": {
                "tenders": TENDER_NOTE,
                "bidding": BIDDING_NOTE,
                "competition": COMPETITION_NOTE,
            },
        }
    return result
