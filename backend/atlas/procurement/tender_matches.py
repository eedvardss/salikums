"""Open tenders that match the CPV classes a company has worked in.

A company's CPV profile comes from two official records only: IUB result notices that name it as the
supplier (contracts won), and EIS bid openings where it bid on a procurement whose result notices state a
CPV code. An open tender matches when its main or an additional CPV code shares at least the class (first
four digits) with that profile. The match is a pointer to read the tender, not a judgement that the
company qualifies.
"""

import math
from datetime import datetime

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication
from .notice_sources import source_list, tables_available
from .open_tenders import RIGA, TENDER_SELECT, present_tender

MAX_LIMIT = 50
MATCH_NOTE = (
    "Atbilstība balstās tikai uz oficiāliem ierakstiem: IUB rezultātu paziņojumiem, kuros uzņēmums ir "
    "piegādātājs, un EIS piedāvājumu atvēršanām iepirkumos, kuru rezultātu paziņojumos norādīts CPV kods. "
    "Konkurss atbilst, ja tā galvenajam vai papildu CPV kodam sakrīt vismaz klase (pirmie četri cipari). "
    "Tā ir norāde, ko izskatīt, nevis vērtējums, vai uzņēmums atbilst prasībām."
)
# Precision of the shared code: category (5 digits) before class (4 digits).
LEVELS = {5: "kategorija", 4: "klase"}

_PROFILE = """
    WITH codes AS (
        SELECT DISTINCT eis_procurement_id, cpv_code FROM procurement_awards
        WHERE eis_procurement_id IS NOT NULL AND cpv_code IS NOT NULL
    ), history AS (
        SELECT a.cpv_code AS code, coalesce(a.eis_procurement_id, a.id::text) AS procurement,
               a.decided_on AS on_date, true AS won
        FROM procurement_awards a
        WHERE a.supplier_number = :reg AND a.cpv_code IS NOT NULL
        UNION ALL
        SELECT codes.cpv_code, b.procurement_id, b.opened_on, false
        FROM procurement_bids b JOIN codes ON codes.eis_procurement_id = b.procurement_id
        WHERE b.bidder_number = :reg
    )
    SELECT left(code, 5) AS category, left(code, 4) AS class, count(DISTINCT procurement) AS procurements,
           count(DISTINCT procurement) FILTER (WHERE won) AS won, max(on_date) AS last_on
    FROM history GROUP BY GROUPING SETS ((left(code, 5)), (left(code, 4)))
"""


def profile(conn, registration_number):
    """({5-digit category: counts}, {4-digit class: counts}) from the company's own official records.

    Each procurement counts once per category and once per class, whatever the number of its codes."""
    categories, classes = {}, {}
    for row in conn.execute(text(_PROFILE), {"reg": registration_number}).mappings():
        key, target = (row["category"], categories) if row["category"] else (row["class"], classes)
        # A division-level code (79000000 "business services") is too broad to match on.
        if key and key.isdigit() and key[2:].strip("0"):
            target[key] = {
                "procurements": row["procurements"],
                "won": row["won"],
                "last_on": row["last_on"],
            }
    return categories, classes


def tender_codes(row):
    codes = [row["cpv_code"]] if row["cpv_code"] else []
    codes += [item.get("code") for item in row["cpv_additional"] or [] if item.get("code")]
    return codes


def best_match(codes, categories, classes):
    """The most specific shared CPV level of a tender with the profile, with its weight, or None."""
    best = None
    for code in codes:
        digits = code[:5]
        for level, key, source in ((5, digits, categories), (4, digits[:4], classes)):
            hit = source.get(key)
            if hit:
                weight = level * 10 + math.log2(1 + hit["procurements"])
                if best is None or weight > best["weight"]:
                    best = {
                        "level": level,
                        "code": key,
                        "tender_code": code,
                        "weight": weight,
                        **hit,
                    }
                break
    return best


def _labels(conn, prefixes):
    """Official CPV texts for class/category prefixes (the code padded with zeros)."""
    if not prefixes:
        return {}
    padded = {prefix: prefix.ljust(8, "0") for prefix in prefixes}
    rows = conn.execute(
        text(
            "SELECT left(code, 8) AS code, label FROM procurement_cpv_labels WHERE left(code, 8) = ANY(:codes)"
        ),
        {"codes": list(padded.values())},
    ).mappings()
    by_code = {row["code"]: row["label"] for row in rows}
    return {prefix: by_code.get(code) for prefix, code in padded.items()}


def _matching_tenders(conn, categories, classes, now):
    """(tender, match) for every open tender in the company's fields, the strongest match first."""
    rows = conn.execute(
        text(f"{TENDER_SELECT} WHERE t.deadline_at > :now ORDER BY t.deadline_at, t.id"),
        {"now": now},
    ).mappings()
    found = []
    for row in rows:
        match = best_match(tender_codes(row), categories, classes)
        if match:
            found.append((row, match))
    found.sort(key=lambda pair: (-pair[1]["weight"], pair[0]["deadline_at"]))
    return found


def _match_view(match, labels):
    return {
        "level": LEVELS[match["level"]],
        "code": match["code"],
        "label": labels.get(match["code"]),
        "procurements": match["procurements"],
        "won": match["won"],
    }


def matches(registration_number, limit=20, *, now=None):
    require_publication()
    limit = max(1, min(int(limit), MAX_LIMIT))
    now = now or datetime.now(RIGA)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not tables_available(conn):
            return {"available": False, "items": [], "total": 0, "profile": [], "note": MATCH_NOTE}
        categories, classes = profile(conn, registration_number)
        if not classes:
            return {"available": True, "items": [], "total": 0, "profile": [], "note": MATCH_NOTE}
        found = _matching_tenders(conn, categories, classes, now)
        shown = found[:limit]
        top_classes = sorted(classes.items(), key=lambda item: -item[1]["procurements"])[:8]
        labels = _labels(conn, {m["code"] for _, m in shown} | {code for code, _ in top_classes})
        sources = source_list(conn)
        name = conn.execute(
            text(f"SELECT {public_name_sql()} FROM companies WHERE registration_number = :reg"),
            {"reg": registration_number},
        ).scalar_one_or_none()
    today = now.astimezone(RIGA).date()
    return {
        "available": True,
        "company": {"registration_number": registration_number, "name": name},
        "items": [
            {**present_tender(row, today), "match": _match_view(match, labels)}
            for row, match in shown
        ],
        "total": len(found),
        "profile": [
            {
                "code": code,
                "label": labels.get(code),
                "procurements": v["procurements"],
                "won": v["won"],
            }
            for code, v in top_classes
        ],
        "as_of": now.astimezone(RIGA).isoformat(),
        "sources": sources,
        "note": MATCH_NOTE,
    }
