"""Open tenders: search, filter counts and presentation over imported EIS/IUB notices.

Tables come from ``atlas.procurement.import_notices``. A tender is listed only
while its deadline is ahead.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import contains_pattern, public_name_sql, search_text
from ..core.publication import require_publication
from .notice_sources import source_list, tables_available

RIGA = ZoneInfo("Europe/Riga")
MAX_LIMIT = 50
MAX_OFFSET = 10_000
TENDER_NOTE = (
    "Atvērti ir EIS iepirkumi ar statusu “Izsludināts” un IUB paziņojumi, kuriem nav rezultātu "
    "paziņojuma, ja piedāvājumu iesniegšanas termiņš vēl nav pagājis. Termiņš ir Latvijas laikā; "
    "jaunākie EIS grozījumi un jaunākā IUB paziņojuma versija aizstāj sākotnējo termiņu. "
    "Paredzamā līgumcena parādīta tikai, ja to publicē avots. Pirms piedāvājuma iesniegšanas "
    "pārbaudi iepirkuma dokumentus EIS vai IUB."
)
TENDER_SELECT = f"""SELECT t.*, {public_name_sql("c")} AS company_name
    FROM procurement_tenders t LEFT JOIN companies c ON c.registration_number = t.buyer_number"""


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


@dataclass(frozen=True)
class TenderFilters:
    """What the visitor narrowed the list by; an empty string means "any"."""

    q: str = ""
    cpv: str = ""
    buyer: str = ""
    due: str = ""
    day: str = ""
    value: str = ""

    def check(self):
        """Raise ValueError for a value the filter controls cannot produce."""
        if self.cpv and not re.fullmatch(r"[0-9]{2,8}", self.cpv):
            raise ValueError("CPV filter must be 2–8 leading digits of a CPV code")
        if self.buyer and not re.fullmatch(r"[0-9]{11}", self.buyer):
            raise ValueError("Buyer must be an exact 11-digit registration number")
        if self.due and self.due not in DUE_WINDOWS:
            raise ValueError("Deadline window must be one of: " + ", ".join(DUE_WINDOWS))
        if self.day and not re.fullmatch(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]", self.day):
            raise ValueError("Deadline day must be YYYY-MM-DD")
        if self.day:
            try:
                date.fromisoformat(self.day)
            except ValueError as exc:
                raise ValueError("Deadline day must be a calendar date") from exc
        if self.value and self.value not in VALUE_FILTERS:
            raise ValueError("Value filter must be one of: " + ", ".join(VALUE_FILTERS))


def _filter_conditions(filters):
    """SQL conditions by facet, plus their parameters.

    Each facet is kept apart so it can be counted without its own filter."""
    params = {}
    conditions = {"base": ["t.deadline_at > :now"]}
    if filters.buyer:
        conditions["base"].append("t.buyer_number = :buyer")
        params["buyer"] = filters.buyer
    query = (filters.q or "").strip()[:200]
    for index, term in enumerate(search_text(query).split()[:12]):
        conditions["base"].append(f"t.search_text LIKE :term{index} ESCAPE '\\'")
        params[f"term{index}"] = contains_pattern(term)
    if filters.cpv:
        conditions["cpv"] = [
            """(t.cpv_code LIKE :cpv OR EXISTS (SELECT 1 FROM jsonb_array_elements(t.cpv_additional) e
            WHERE e->>'code' LIKE :cpv))"""
        ]
        params["cpv"] = filters.cpv + "%"
    if filters.day:
        conditions["due"] = [
            "(t.deadline_at AT TIME ZONE 'Europe/Riga')::date = CAST(:day AS date)"
        ]
        params["day"] = filters.day
    elif filters.due:
        conditions["due"] = [_due_sql(filters.due)]
    if filters.value:
        conditions["value"] = [VALUE_FILTERS[filters.value]]
    return conditions, params


def _where(conditions, *without):
    return " WHERE " + " AND ".join(
        condition
        for facet, facet_conditions in conditions.items()
        if facet not in without
        for condition in facet_conditions
    )


def _due_counts(days, today):
    """Open tenders per deadline window, from the per-day calendar."""
    counts = dict.fromkeys(DUE_WINDOWS, 0)
    for day in days:
        days_left = (date.fromisoformat(day["date"]) - today).days
        for window, (low, high) in DUE_WINDOWS.items():
            if days_left >= low and (high is None or days_left <= high):
                counts[window] += day["total"]
    return counts


def _tender_facets(conn, conditions, params, today):
    """Counts for each filter control, each computed without that control's own filter."""
    # Divisions among the open tenders matching every filter except the CPV one.
    options = conn.execute(
        text(f"""SELECT d.division, count(*) AS total, l.label
            FROM (SELECT left(t.cpv_code, 2) AS division FROM procurement_tenders t
                  {_where(conditions, "cpv")} AND t.cpv_code IS NOT NULL) d
            LEFT JOIN procurement_cpv_labels l ON l.code LIKE d.division || '000000-_'
            GROUP BY d.division, l.label ORDER BY d.division"""),
        params,
    ).mappings()
    calendar = conn.execute(
        text(f"""SELECT (t.deadline_at AT TIME ZONE 'Europe/Riga')::date AS day, count(*) AS total
            FROM procurement_tenders t{_where(conditions, "due")} GROUP BY 1 ORDER BY 1"""),
        params,
    ).mappings()
    days = [{"date": r["day"].isoformat(), "total": r["total"]} for r in calendar]
    value_counts = conn.execute(
        text(f"""SELECT count(*) FILTER (WHERE {VALUE_FILTERS["published"]}) AS published,
                count(*) FILTER (WHERE {VALUE_FILTERS["1m"]}) AS "1m"
            FROM procurement_tenders t{_where(conditions, "value")}"""),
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


def _tender_totals(conn, where, params):
    """Matching tenders, how many publish an estimated value, and the sum of those values."""
    return (
        conn.execute(
            text(f"""SELECT count(*) AS total,
                    count(*) FILTER (WHERE t.value_kind IN ('estimated', 'lots_sum')) AS priced,
                    coalesce(sum(t.value) FILTER (WHERE t.value_kind IN ('estimated', 'lots_sum')), 0) AS amount
                FROM procurement_tenders t{where}"""),
            params,
        )
        .mappings()
        .one()
    )


def _selected_buyer(conn, number):
    """The buyer filter's label; None without the filter or when the company copy lacks the number."""
    if not number:
        return None
    name = conn.execute(
        text(f"SELECT {public_name_sql()} FROM companies WHERE registration_number=:buyer"),
        {"buyer": number},
    ).scalar_one_or_none()
    return {"registration_number": number, "name": name} if name else None


def search(filters=TenderFilters(), limit=20, offset=0, *, now=None):
    require_publication()
    filters.check()
    limit, offset = max(1, min(int(limit), MAX_LIMIT)), max(0, min(int(offset), MAX_OFFSET))
    now = now or datetime.now(RIGA)
    today = now.astimezone(RIGA).date()
    conditions, params = _filter_conditions(filters)
    params |= {"now": now, "today": today, "limit": limit, "offset": offset}
    where = _where(conditions)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not tables_available(conn):
            return {"available": False, "items": [], "total": 0, "limit": limit, "offset": offset,
                    "cpv_options": [], "sources": [], "coverage_note": TENDER_NOTE}  # fmt: skip
        totals = _tender_totals(conn, where, params)
        rows = conn.execute(
            text(
                f"{TENDER_SELECT}{where} ORDER BY t.deadline_at, t.id LIMIT :limit OFFSET :offset"
            ),
            params,
        ).mappings()
        items = [present_tender(row, today) for row in rows]
        facets = _tender_facets(conn, conditions, params, today)
        buyer = _selected_buyer(conn, filters.buyer)
        sources = source_list(conn)
    return {
        "available": True,
        "items": items,
        "total": totals["total"],
        "priced": totals["priced"],
        "priced_amount": round(float(totals["amount"]), 2),
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < totals["total"],
        "as_of": now.astimezone(RIGA).isoformat(),
        "today": today.isoformat(),
        "buyer": buyer,
        **facets,
        "sources": sources,
        "coverage_note": TENDER_NOTE,
    }
