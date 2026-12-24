"""Read-only, same-year, sortable industry comparison."""

import re

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import financial_view
from .discovery import INDUSTRY_CODE_SQL, ready
from .peer_benchmarks import peer_benchmarks

SORTS = ("turnover", "profit_after_tax", "margin", "employees")
PAGE_SIZE = 10


def present(row):
    result = {key: row[key] for key in ("registration_number", "name", "industry", "industry_year")}
    if row.get("metadata"):
        report = financial_view(row)
        result.update({key: report[key] for key in ("turnover", "profit_after_tax", "employees")})
        result["report_id"] = report["id"]
    else:
        result.update(turnover=None, profit_after_tax=None, employees=None, report_id=None)
    turnover, profit = result["turnover"], result["profit_after_tax"]
    result["margin"] = (
        profit / turnover * 100
        if profit is not None and turnover is not None and turnover > 0
        else None
    )
    return result


def select_peers(rows, turnover, sort, direction, similar):
    # A size range remains a filter; column sorting applies to the full filtered set.
    if similar:
        rows = [
            r
            for r in rows
            if turnover is not None
            and turnover > 0
            and r["turnover"] is not None
            and turnover / 2 <= r["turnover"] <= turnover * 2
        ]
    sign = -1 if direction == "desc" else 1
    return sorted(
        rows, key=lambda r: (r[sort] is None, sign * (r[sort] or 0), r["registration_number"])
    )


def rank_population(company, peers, sort, direction, similar, company_eligible=True):
    """Rank the full filtered population while pagination still counts other companies.

    Positions use the same metric/null/tie ordering for everyone. An inactive
    company or one without a comparable report remains available as context,
    but has no invented position in the eligible industry population.
    """
    candidates = [*peers, company] if company_eligible else peers
    ordered = select_peers(candidates, company["turnover"], sort, direction, similar)
    own = dict(company, rank=None)
    others = []
    for rank, row in enumerate(ordered, start=1):
        ranked = dict(row, rank=rank)
        if row["registration_number"] == company["registration_number"]:
            own = ranked
        else:
            others.append(ranked)
    return own, others, len(ordered)


# Displayed and sorted values are normalized through the same domain transformer. Only the
# financial fields used here are fetched, not the balance/cash-flow documents.
_COMPANY_REPORT_SQL = """SELECT c.registration_number,c.name,c.industry,c.industry_year,c.status,
      r.metadata,r.income
    FROM discovery_companies c
    LEFT JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
    LEFT JOIN financial_reports r
      ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id"""


def _validate_query(reg, year, scope, sort, direction, similar, offset):
    if (
        not re.fullmatch(r"\d{11}", reg)
        or not 1900 <= year <= 2200
        or scope not in ("division", "class")
        or sort not in SORTS
        or direction not in ("asc", "desc")
        or not isinstance(similar, bool)
        or not isinstance(offset, int)
        or not 0 <= offset <= 1000000
    ):
        raise ValueError("Invalid industry query")


def _company_report(conn, reg, year):
    return (
        conn.execute(
            text(f"{_COMPANY_REPORT_SQL} WHERE c.registration_number=:reg"),
            {"reg": reg, "year": year},
        )
        .mappings()
        .first()
    )


def _active_peers(conn, reg, year, scope, prefix):
    """Other active companies of the industry that filed a comparable report for the year."""
    operator, pattern = ("LIKE", prefix + "%") if scope == "division" else ("=", prefix)
    rows = conn.execute(
        text(f"""{_COMPANY_REPORT_SQL} WHERE c.registration_number<>:reg AND c.status='active'
            AND {INDUSTRY_CODE_SQL} {operator} :industry AND r.source_id IS NOT NULL"""),
        {"reg": reg, "year": year, "industry": pattern},
    ).mappings()
    return [present(row) for row in rows]


def _unranked_reason(status, company):
    if status != "active":
        return "inactive"
    return "missing_report" if company["report_id"] is None else "missing_size_reference"


def load(reg, year, scope="class", sort="turnover", direction="desc", similar=False, offset=0):
    _validate_query(reg, year, scope, sort, direction, similar, offset)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '12s'"))
        snapshot = ready(conn)
        own = _company_report(conn, reg, year)
        if own is None:
            return None
        company = dict(present(own), rank=None)
        industry = (own["industry"] or "").replace(".", "")
        prefix = industry[:2] if scope == "division" else industry
        response = {
            "company": company,
            "items": [],
            "total": 0,
            "ranked_total": 0,
            "year": year,
            "industry": prefix,
            "snapshot_at": snapshot.isoformat(),
            "offset": offset,
            "has_more": False,
            "sort": sort,
            "direction": direction,
            "similar": similar,
            "benchmarks": peer_benchmarks([], company),
        }
        if not re.fullmatch(r"\d{2,4}", industry):
            return dict(response, reason="missing_industry")
        peers = _active_peers(conn, reg, year, scope, prefix)
    eligible = own["status"] == "active" and company["report_id"] is not None
    company, rows, ranked_total = rank_population(
        company, peers, sort, direction, similar, eligible
    )
    response.update(
        company=company,
        ranked_total=ranked_total,
        total=len(rows),
        items=rows[offset : offset + PAGE_SIZE],
        has_more=offset + PAGE_SIZE < len(rows),
        benchmarks=peer_benchmarks(rows, company),
    )
    if company["rank"] is None:
        response["company_rank_reason"] = _unranked_reason(own["status"], company)
    return response
