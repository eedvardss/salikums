"""One company's tenders, bids and competition over imported EIS/IUB data.

Tables come from ``atlas.procurement.import_notices``. Participation and wins are matched only by the
EIS procurement ID, lot number and the bidder's registration number; a win is
an EIS contract record for that same procurement, lot and supplier number.
Only bidders present in the UR company copy are named; personal codes and
foreign identifiers were discarded on import.
"""

from datetime import datetime

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication
from .documents import source_field
from .notice_sources import source_list, tables_available
from .open_tenders import RIGA, TENDER_NOTE, TENDER_SELECT, present_tender

COMPETITION_YEARS = 3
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


# The counts published as they are, in response order.
_BIDDING_COUNTS = (
    "procurements",
    "lots",
    "won_procurements",
    "won_lots",
    "first_year",
    "last_year",
)
_COMPETITION_COUNTS = (
    "lots",
    "with_offers",
    "no_offers",
    "single_offer",
    "from_iub",
    "first_year",
    "last_year",
)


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
# The company's bids as `mine` and the lots it won as `won`. The won lots are fetched once and
# passed back as arrays: the planner cannot estimate the jsonb filters above, and joined inline
# they were re-scanned per bid (0.8 s for the largest bidders).
_MINE_AND_WON = """mine AS (SELECT * FROM procurement_bids WHERE bidder_number = :reg),
    won AS (SELECT * FROM unnest(CAST(:won_ids AS text[]), CAST(:won_lots AS text[])) AS w(procurement_id, lot))"""
_BIDS_WITH_WINS = "mine m LEFT JOIN won w ON w.procurement_id = m.procurement_id AND w.lot = m.lot"


def _won_lots(conn, reg):
    won = conn.execute(text(_WON), {"reg": reg}).all()
    return {"won_ids": [w.procurement_id for w in won], "won_lots": [w.lot for w in won]}


def _bid_counts(conn, params):
    return (
        conn.execute(
            text(f"""WITH {_MINE_AND_WON}
            SELECT count(DISTINCT m.procurement_id) AS procurements, count(*) AS lots,
                count(DISTINCT m.procurement_id) FILTER (WHERE w.procurement_id IS NOT NULL) AS won_procurements,
                count(*) FILTER (WHERE w.procurement_id IS NOT NULL) AS won_lots,
                min(m.year) AS first_year, max(m.year) AS last_year
            FROM {_BIDS_WITH_WINS}"""),
            params,
        )
        .mappings()
        .one()
    )


def _co_bidders(conn, reg):
    """The companies that most often bid for the same lots."""
    rows = conn.execute(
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
        {"reg": reg},
    ).mappings()
    return [
        {
            "company": {"registration_number": r["bidder_number"], "name": r["name"]}
            if r["name"]
            else None,
            "shared_procurements": r["shared"],
        }
        for r in rows
    ]


def _present_buyer(row):
    """The register's name of a buyer when the company copy holds it, else the published one."""
    return {
        "registration_number": row["buyer_number"],
        "name": row["name"] or row["buyer_name"],
        "linked": row["name"] is not None,
    }


def _most_frequent_buyers(conn, params):
    rows = conn.execute(
        text(f"""WITH {_MINE_AND_WON},
            buyers AS (
                SELECT m.buyer_number, max(m.buyer_name) AS buyer_name,
                    count(DISTINCT m.procurement_id) AS procurements,
                    count(DISTINCT m.procurement_id) FILTER (WHERE w.procurement_id IS NOT NULL) AS won
                FROM {_BIDS_WITH_WINS}
                WHERE m.buyer_number IS NOT NULL GROUP BY m.buyer_number
                ORDER BY procurements DESC, m.buyer_number LIMIT 10)
            SELECT b.*, {public_name_sql("c")} AS name
            FROM buyers b LEFT JOIN companies c ON c.registration_number = b.buyer_number
            ORDER BY b.procurements DESC, b.buyer_number"""),
        params,
    ).mappings()
    return [
        {"buyer": _present_buyer(r), "procurements": r["procurements"], "won": r["won"]}
        for r in rows
    ]


def _company_names(conn, numbers):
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


def _recent_bids(conn, params):
    rows = (
        conn.execute(
            text(f"""WITH {_MINE_AND_WON}
            SELECT m.procurement_id, max(m.title) AS title, max(m.reference) AS reference,
                max(m.buyer_number) AS buyer_number, max(m.buyer_name) AS buyer_name,
                max(m.opened_on) AS opened_on, max(m.year) AS year,
                count(*) AS lots, count(w.procurement_id) AS won_lots
            FROM {_BIDS_WITH_WINS}
            GROUP BY m.procurement_id
            ORDER BY max(m.opened_on) DESC NULLS LAST, max(m.year) DESC, m.procurement_id::bigint DESC LIMIT 8"""),
            params,
        )
        .mappings()
        .all()
    )
    names = _company_names(conn, {r["buyer_number"] for r in rows if r["buyer_number"]})
    return [
        {
            "procurement_id": r["procurement_id"],
            "title": r["title"],
            "reference": r["reference"],
            "buyer": _present_buyer({**r, "name": names.get(r["buyer_number"])})
            if r["buyer_number"]
            else None,
            "opened_on": r["opened_on"].isoformat() if r["opened_on"] else None,
            "year": r["year"],
            "lots": r["lots"],
            "won_lots": r["won_lots"],
            "eis_url": f"https://www.eis.gov.lv/EKEIS/Supplier/Procurement/{r['procurement_id']}",
        }
        for r in rows
    ]


def _bidding(conn, reg):
    """The company as a bidder; None when it never bid in EIS."""
    params = {"reg": reg, **_won_lots(conn, reg)}
    counts = _bid_counts(conn, params)
    if not counts["procurements"]:
        return None
    return {
        **{key: counts[key] for key in _BIDDING_COUNTS},
        "co_bidders": _co_bidders(conn, reg),
        "buyers": _most_frequent_buyers(conn, params),
        "recent": _recent_bids(conn, params),
    }


def _competition(conn, reg, from_year):
    """How many offers the company's own procurements attract; None when it bought nothing."""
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
        **{key: row[key] for key in _COMPETITION_COUNTS},
        "average_offers": round(float(row["average_offers"]), 1) if with_offers else None,
        "single_offer_share": round(row["single_offer"] / with_offers, 3) if with_offers else None,
    }


def _open_tenders(conn, reg, now):
    """The company's own open tenders: the total and the first few by deadline."""
    rows = conn.execute(
        text(f"{TENDER_SELECT} WHERE t.buyer_number = :reg AND t.deadline_at > :now ORDER BY t.deadline_at, t.id LIMIT 6"),
        {"reg": reg, "now": now},
    ).mappings()  # fmt: skip
    total = conn.execute(
        text(
            "SELECT count(*) FROM procurement_tenders WHERE buyer_number=:reg AND deadline_at > :now"
        ),
        {"reg": reg, "now": now},
    ).scalar_one()
    today = now.astimezone(RIGA).date()
    return {"total": total, "items": [present_tender(row, today) for row in rows]}


def company_activity(registration_number, *, now=None):
    require_publication()
    now = now or datetime.now(RIGA)
    reg = registration_number
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not tables_available(conn):
            return {"available": False, "registration_number": reg}
        return {
            "available": True,
            "registration_number": reg,
            "as_of": now.astimezone(RIGA).isoformat(),
            "open_tenders": _open_tenders(conn, reg, now),
            "competition": _competition(conn, reg, now.year - COMPETITION_YEARS + 1),
            "bidding": _bidding(conn, reg),
            "sources": source_list(conn),
            "notes": {
                "tenders": TENDER_NOTE,
                "bidding": BIDDING_NOTE,
                "competition": COMPETITION_NOTE,
            },
        }
