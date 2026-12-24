"""Industry positioning: ratio distributions across a company's comparable peers.

The cohort is the industry comparison's population (competitors.py): other
active companies with the same NACE class (or division) and the discovery
filing for the selected calendar year (the last individual EUR report covering
exactly that year), optionally narrowed to 50–200% of this company's turnover.
Consolidated and non-calendar-year reports are never mixed in, and the
company's own values use the same filing rule, so both sides are comparable.

Each metric has one definition (`metric_values`) used for the company and for
every peer. A value is computed only when every input is reported and the
denominator is valid; otherwise the company or peer is counted as missing with
a reason, never as zero. Year-over-year indicators use the discovery filing of
the previous calendar year, so both periods are adjacent whole calendar years
of the same report kind and currency.

Distributions exclude the selected company and use the same methods as the
existing peer benchmarks: linear interpolation at (n-1)*p for quantiles and a
mid-rank percentile. Quartiles and the company's percentile are reported only
when at least MIN_DISTRIBUTION peers have a value.
"""

import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import text

from ..core.db import engine
from .discovery import INDUSTRY_CODE_SQL, ready
from .filings import sql_amount
from .peer_benchmarks import finite, midrank_percentile, quantile

MIN_DISTRIBUTION = 4
# The largest NACE division holds about 10 000 filing companies a year; a
# larger cohort means the classification is unusable for positioning.
MAX_COHORT = 30000
STATEMENT_TIMEOUT = "12s"
# A growth rate needs a base clearly above the source rounding unit (as in "Svarīgākais").
GROWTH_BASE_UNITS = 10


@dataclass(frozen=True)
class Metric:
    key: str
    group: str
    # 'EUR', 'persons', 'percent', 'times' (a multiple) or 'pp' (percentage points).
    unit: str


METRICS = (
    Metric("turnover", "size", "EUR"),
    Metric("profit_after_tax", "size", "EUR"),
    Metric("employees", "size", "persons"),
    Metric("margin", "profitability", "percent"),
    Metric("return_on_assets", "profitability", "percent"),
    Metric("current_ratio", "liquidity", "times"),
    Metric("cash_ratio", "liquidity", "times"),
    Metric("equity_ratio", "capital", "percent"),
    Metric("receivables_vs_turnover_growth", "earnings_quality", "pp"),
    Metric("gross_margin_change", "earnings_quality", "pp"),
    Metric("cash_conversion", "earnings_quality", "times"),
)
KEYS = tuple(metric.key for metric in METRICS)

# Normalized EUR amounts (unknown rounding scale stays NULL), one per input.
INPUTS = {
    "profit_after_tax": ("r", "income", "income_after_income_taxes"),
    "assets": ("r", "balance", "total_assets"),
    "equity": ("r", "balance", "equity"),
    "current_assets": ("r", "balance", "total_current_assets"),
    "current_liabilities": ("r", "balance", "current_liabilities"),
    "cash": ("r", "balance", "cash"),
    "receivables": ("r", "balance", "accounts_receivable"),
    # Present only in the income statement by function (cost of sales format).
    "gross_profit": ("r", "income", "by_function_gross_profit"),
    "cost_of_sales": ("r", "income", "by_function_cost_of_goods_sold"),
    "previous_receivables": ("pr", "balance", "accounts_receivable"),
    "previous_gross_profit": ("pr", "income", "by_function_gross_profit"),
    "previous_cost_of_sales": ("pr", "income", "by_function_cost_of_goods_sold"),
}
UNIT = "CASE {0}.metadata->>'rounded_to_nearest' WHEN 'ONES' THEN 1 WHEN 'THOUSANDS' THEN 1000 END"


def _amount(alias, document, field):
    return sql_amount(f"{alias}.{document}->>'{field}'", f"{alias}.metadata")


def _columns():
    amounts = ",\n        ".join(f"{_amount(*source)} AS {name}" for name, source in INPUTS.items())
    # Direct-method operating cash flow first, then indirect (as financial_view).
    cfo = (
        f"coalesce({_amount('r', 'cash_flow', 'cfo_dm_net_operating_cash_flow')},"
        f"{_amount('r', 'cash_flow', 'cfo_im_net_operating_cash_flow')})"
    )
    return f"""c.registration_number, c.status,
        r.metadata->>'id' AS report_id, f.turnover, f.employees, {UNIT.format("r")} AS unit,
        {amounts},
        {cfo} AS operating_cash_flow,
        pr.metadata->>'id' AS previous_report_id, pf.turnover AS previous_turnover,
        {UNIT.format("pr")} AS previous_unit"""


def _joins(required):
    kind = "JOIN" if required else "LEFT JOIN"
    return f"""FROM discovery_companies c
      {kind} discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
      {kind} financial_reports r
        ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id
      LEFT JOIN discovery_financials pf ON pf.company_number=c.registration_number AND pf.year=:previous_year
      LEFT JOIN financial_reports pr
        ON pr.company_number=pf.company_number AND pr.year=pf.year AND pr.source_id=pf.source_id"""


OWN_SQL = f"SELECT {_columns()}, c.industry {_joins(False)} WHERE c.registration_number=:reg"


def cohort_sql(scope, similar):
    operator = "LIKE" if scope == "division" else "="
    size = " AND f.turnover BETWEEN :size_min AND :size_max" if similar else ""
    return f"""SELECT {_columns()} {_joins(True)}
      WHERE c.registration_number<>:reg AND c.status='active'
        AND {INDUSTRY_CODE_SQL} {operator} :industry{size}
      LIMIT :cap"""


def _plain(value):
    """Decimal → int/float; anything non-finite stays unknown."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return int(value) if value == value.to_integral_value() else float(value)
    return value if finite(value) else None


def _known(get, *names):
    return all(get.get(name) is not None for name in names)


def _direct(get, name):
    return (get[name], None) if _known(get, name) else (None, "missing_input")


def _ratio(get, numerator, denominator, factor=1.0, nonnegative_numerator=False):
    if not _known(get, numerator, denominator):
        return None, "missing_input"
    if get[denominator] <= 0:
        return None, "invalid_denominator"
    if nonnegative_numerator and get[numerator] < 0:
        return None, "invalid_input"
    return get[numerator] / get[denominator] * factor, None


def _receivables_vs_turnover_growth(get, has_previous, unit):
    """Receivables growth minus turnover growth, both against the previous calendar year."""
    if not has_previous:
        return None, "missing_previous"
    if not _known(get, "receivables", "previous_receivables", "turnover", "previous_turnover"):
        return None, "missing_input"
    if min(get["previous_receivables"], get["previous_turnover"]) < unit * GROWTH_BASE_UNITS:
        return None, "base_too_small"
    receivables = get["receivables"] / get["previous_receivables"] - 1
    turnover = get["turnover"] / get["previous_turnover"] - 1
    return (receivables - turnover) * 100, None


def _gross_margin_change(get, has_previous):
    """Gross margin is defined only for the income statement by function, and
    only when a cost of sales is reported: a zero cost of sales makes gross
    profit equal turnover (a 100% margin that reflects the filing layout)."""
    if not has_previous:
        return None, "missing_previous"
    if not _known(get, "gross_profit", "previous_gross_profit"):
        return None, "no_gross_profit"
    if not _known(get, "turnover", "previous_turnover", "cost_of_sales", "previous_cost_of_sales"):
        return None, "missing_input"
    if get["turnover"] <= 0 or get["previous_turnover"] <= 0:
        return None, "invalid_denominator"
    if get["cost_of_sales"] <= 0 or get["previous_cost_of_sales"] <= 0:
        return None, "no_cost_of_sales"
    current = get["gross_profit"] / get["turnover"]
    previous = get["previous_gross_profit"] / get["previous_turnover"]
    return (current - previous) * 100, None


def _cash_conversion(get):
    """Operating cash flow per euro of positive profit after tax."""
    if not _known(get, "operating_cash_flow"):
        return None, "no_cash_flow"
    if not _known(get, "profit_after_tax"):
        return None, "missing_input"
    if get["profit_after_tax"] <= 0:
        return None, "non_positive_profit"
    return get["operating_cash_flow"] / get["profit_after_tax"], None


def metric_values(row):
    """{metric: (value, reason)}: value None exactly when reason explains why."""
    get = {
        key: _plain(value)
        for key, value in row.items()
        if key not in ("registration_number", "status")
    }
    if not row.get("report_id"):
        return dict.fromkeys(KEYS, (None, "missing_report"))
    has_previous = bool(row.get("previous_report_id"))
    unit = max(get.get("unit") or 1, get.get("previous_unit") or 1)
    return {
        "turnover": _direct(get, "turnover"),
        "profit_after_tax": _direct(get, "profit_after_tax"),
        "employees": _direct(get, "employees"),
        "margin": _ratio(get, "profit_after_tax", "turnover", 100),
        "return_on_assets": _ratio(get, "profit_after_tax", "assets", 100),
        "current_ratio": _ratio(get, "current_assets", "current_liabilities"),
        # A negative cash balance is not a cash holding.
        "cash_ratio": _ratio(get, "cash", "current_liabilities", nonnegative_numerator=True),
        "equity_ratio": _ratio(get, "equity", "assets", 100),
        "receivables_vs_turnover_growth": _receivables_vs_turnover_growth(get, has_previous, unit),
        "gross_margin_change": _gross_margin_change(get, has_previous),
        "cash_conversion": _cash_conversion(get),
    }


def distribution(values, own, population):
    """values: known peer values; own: the company's value or None."""
    ordered = sorted(values)
    enough = len(ordered) >= MIN_DISTRIBUTION

    def q(fraction):
        return quantile(ordered, fraction) if enough else None

    return {
        "count": len(ordered),
        "missing_count": population - len(ordered),
        "p10": q(0.1),
        "q1": q(0.25),
        "median": quantile(ordered, 0.5),
        "q3": q(0.75),
        "p90": q(0.9),
        "selected_percentile": midrank_percentile(ordered, own)
        if enough and own is not None
        else None,
    }


def summarize(own_row, peer_rows):
    own = metric_values(own_row)
    peers = [metric_values(row) for row in peer_rows]
    metrics = []
    for metric in METRICS:
        values, reasons = [], Counter()
        for peer in peers:
            value, reason = peer[metric.key]
            if value is None:
                reasons[reason] += 1
            else:
                values.append(value)
        value, reason = own[metric.key]
        metrics.append(
            {
                "key": metric.key,
                "group": metric.group,
                "unit": metric.unit,
                **distribution(values, value, len(peers)),
                "missing_reasons": dict(sorted(reasons.items())),
                "selected_value": value,
                "selected_reason": reason,
            }
        )
    return metrics


def company_inputs(row):
    names = ("turnover", "employees", *INPUTS, "operating_cash_flow", "previous_turnover")
    return {name: _plain(row.get(name)) for name in names}


def _check_query(reg, year, scope, similar):
    if (
        not re.fullmatch(r"\d{11}", reg)
        or not isinstance(year, int)
        or not 1900 <= year <= 2200
        or scope not in ("division", "class")
        or not isinstance(similar, bool)
    ):
        raise ValueError("Invalid industry ratio query")


def _reference_turnover(own):
    """The turnover the similar-size range is built around, or None without a usable one."""
    turnover = _plain(own.get("turnover")) if own.get("report_id") else None
    return turnover if turnover is not None and turnover > 0 else None


def _peer_rows(conn, params, scope, similar, turnover):
    """(peer rows, None), or ([], reason) when no comparable cohort exists."""
    if similar and turnover is None:
        return [], "missing_size_reference"
    query = {**params, "cap": MAX_COHORT + 1}
    if scope == "division":
        query["industry"] += "%"
    if similar:
        exact = Decimal(str(turnover))
        query.update(size_min=exact / 2, size_max=exact * 2)
    rows = conn.execute(text(cohort_sql(scope, similar)), query).mappings().all()
    if len(rows) > MAX_COHORT:
        return [], "cohort_too_large"
    return rows, None


def load(reg, year, scope="class", similar=False):
    _check_query(reg, year, scope, similar)
    params = {"reg": reg, "year": year, "previous_year": year - 1}
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
        snapshot = ready(conn)
        own = conn.execute(text(OWN_SQL), params).mappings().first()
        if own is None:
            return None
        own = dict(own)
        industry = (own.pop("industry") or "").replace(".", "")
        prefix = industry[:2] if scope == "division" else industry
        turnover = _reference_turnover(own) if similar else None
        if re.fullmatch(r"\d{2,4}", industry):
            cohort = {**params, "industry": prefix}
            rows, reason = _peer_rows(conn, cohort, scope, similar, turnover)
        else:
            rows, reason = [], "missing_industry"
    response = {
        "registration_number": reg,
        "year": year,
        "previous_year": year - 1,
        "scope": scope,
        "industry": prefix,
        "similar": similar,
        "size_range": {"min": turnover / 2, "max": turnover * 2} if turnover else None,
        "snapshot_at": snapshot.isoformat(),
        "basis": "individual_calendar_year_EUR",
        "status": "active",
        "selected_excluded": True,
        "quantile_method": "linear_n_minus_1",
        "percentile_method": "midrank",
        "min_distribution_count": MIN_DISTRIBUTION,
        "population_count": len(rows),
        "company": {
            "status": own["status"],
            "report_id": own.get("report_id"),
            "previous_report_id": own.get("previous_report_id"),
            "inputs": company_inputs(own),
        },
        "metrics": summarize(own, rows),
    }
    if reason:
        response["reason"] = reason
    return response
