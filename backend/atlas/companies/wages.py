"""Source-labelled wage estimates from same-period VID paid contributions.

The public files contain paid VSAOI, not declared wages. Dividing those cash
payments by the standard combined contribution rate is an estimate only; it
does not resolve payroll timing, different insurance rates or minimum top-ups.

``net_from_gross`` turns that estimated gross into an approximate monthly net
with the employee-side rules of the same tax year (see ``NET_RULES``).
"""

import calendar
import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple

from sqlalchemy import bindparam, text

from ..core.domain import clean, number
from ..core.publication import wage_min_employees

ANNUAL_TAX = "pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata"
QUARTERLY_TAX = "pdb_samaksato_nodoklu_kopsummas_cet"
METHOD = "vid_vsaoi_standard_rate"
RATE_SOURCE = "https://www.vid.gov.lv/lv/valsts-socialas-apdrosinasanas-obligato-iemaksu-likmes"
# Deliberately bounded to reviewed years represented in this feature. Do not
# silently apply today's rate to newly imported historical or future periods.
STANDARD_RATES = {year: Decimal("0.3409") for year in range(2023, 2027)}


class NetRules(NamedTuple):
    """Employee-side rules for one tax year, all in EUR or as fractions.

    ``brackets`` are (upper limit of the annual taxable base, rate), the last
    limit being None. ``differentiated_minimum`` marks years in which employers
    actually applied a lower, income-dependent non-taxable minimum to higher
    pay; the estimate still uses the standard amount (see ``NET_ASSUMPTIONS``).
    """

    employee_rate: Decimal
    contribution_ceiling: Decimal
    non_taxable_minimum: Decimal
    brackets: tuple
    differentiated_minimum: bool


# Sources (checked 10 October 2026), all for wage income of Latvian residents:
# * Employee social insurance 10.5 % of pay up to the annual ceiling: likums
#   "Par valsts sociālo apdrošināšanu" (employer 23.59 % + employee 10.5 % =
#   34.09 %, the rate in STANDARD_RATES). Ceiling EUR 78 100 for 2023-2024 and
#   EUR 105 300 for 2025-2027 (VID, "Izmaiņas IIN no 2025. gada", 12.12.2024).
# * Income tax rates: likums "Par iedzīvotāju ienākuma nodokli", 15. pants.
#   2023-2024: 20 % up to EUR 20 004 a year (EUR 1 667 a month), 23 % up to
#   EUR 78 100, 31 % above. From 1 Jan 2025 (grozījumi 04.12.2024, LV 240/2024):
#   25.5 % up to EUR 105 300, 33 % above (the extra 3 % above EUR 200 000 is
#   ignored).
# * Non-taxable minimum, same law 12. pants and MK noteikumi Nr. 676: EUR 500 a
#   month in 2023-2024 (but "diferencētais": falling to 0 between EUR 500 and
#   EUR 1 800 of monthly income), fixed EUR 510 for 2025 and EUR 550 for 2026
#   (EUR 570 for 2027) without any income test from 2025.
# Compiled in the VID/ifinanses table "Nodokļu likmes 2022-2026".
_PRE_2025 = (
    (Decimal(20004), Decimal("0.20")),
    (Decimal(78100), Decimal("0.23")),
    (None, Decimal("0.31")),
)
_FROM_2025 = ((Decimal(105300), Decimal("0.255")), (None, Decimal("0.33")))
NET_RULES = {
    2023: NetRules(Decimal("0.105"), Decimal(78100), Decimal(500), _PRE_2025, True),
    2024: NetRules(Decimal("0.105"), Decimal(78100), Decimal(500), _PRE_2025, True),
    2025: NetRules(Decimal("0.105"), Decimal(105300), Decimal(510), _FROM_2025, False),
    2026: NetRules(Decimal("0.105"), Decimal(105300), Decimal(550), _FROM_2025, False),
}
NET_SOURCE_URL = "https://www.vid.gov.lv/lv/media/27931/download"
NET_ASSUMPTIONS = (
    "Aprēķins no vidējās (nevis mediānas) bruto algas, kas ir aplēse.",
    "Nav apgādājamo un citu atvieglojumu; piemērots standarta neapliekamais minimums.",
    "Visu gadu tāda pati alga, viens darba devējs; nav pensionāra, ārzemnieka vai īpašu režīmu.",
)


def net_from_gross(gross_monthly, year):
    """Approximate monthly net pay for an average monthly gross, or None for an unreviewed year.

    Works on one year of equal months: employee VSAOI up to the ceiling, then
    income tax on (pay - VSAOI - non-taxable minimum) through the year's
    progressive brackets. The brackets apply to that taxable base, which is how
    employers split the 20 % / 23 % bands of 2023-2024; this is the one point
    the sources do not state outright and only matters near a bracket limit.
    """
    rules = NET_RULES.get(year)
    if rules is None or gross_monthly is None:
        return None
    annual = Decimal(str(gross_monthly)) * 12
    insurance = rules.employee_rate * min(annual, rules.contribution_ceiling)
    base = max(annual - insurance - rules.non_taxable_minimum * 12, Decimal(0))
    tax, lower = Decimal(0), Decimal(0)
    for upper, rate in rules.brackets:
        top = base if upper is None else min(base, upper)
        if top > lower:
            tax += rate * (top - lower)
        if upper is not None:
            lower = upper
    return rounded((annual - insurance - tax) / 12)


# The minimum headcount is a product privacy convention, not an asserted legal
# threshold; publication.wage_min_employees() holds it (default 3).
# Both VID files publish thousands of EUR with two decimals: a EUR 10 step, so +-5 EUR of rounding.
# Below EUR 500 that rounding exceeds 1% of the paid sum and the estimate is mostly rounding noise.
MIN_PRECISE_CONTRIBUTIONS = 500
SOURCE_URLS = {
    ANNUAL_TAX: "https://data.gov.lv/dati/dataset/komersantu-ieprieksejos-tris-taksacijas-gados-samaksato-vid-administreto-nodoklu-kopsummas",
    QUARTERLY_TAX: "https://data.gov.lv/dati/dataset/nodoklu-maksataju-taksacijas-ceturksni-samaksato-vid-administreto-nodoklu-kopsummas",
}


def parse_period(value, kind):
    value = (clean(value) or "").replace("\u00a0", " ")
    if kind == "annual":
        match = re.fullmatch(r"(\d{4})", value)
        year, quarter = (int(match[1]), None) if match else (None, None)
    else:
        match = re.fullmatch(r"(\d{4})\.\s*gada\s*([1-4])\.\s*ceturksnis", value, re.IGNORECASE)
        if not match:
            match = re.fullmatch(r"(\d{4})-Q([1-4])", value, re.IGNORECASE)
        year, quarter = (int(match[1]), int(match[2])) if match else (None, None)
    return (year, quarter) if year is not None and 1900 <= year <= 2200 else None


def annual_tax_newest_first(rows):
    """Annual VID rows, newest tax year first; within a year the last source occurrence first.

    ``rows`` arrive in source_id order (as stored); this is the order of
    ``discovery.LATEST_TAX``, so profile and discovery read the same row.
    """

    def key(item):
        position, row = item
        year = number(row.get("Taksacijas_gads"))
        return (year is None, -(year or 0), -position)

    return [row for _, row in sorted(enumerate(rows), key=key)]


def rounded(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def numeric(value, multiplier=1):
    # VID exports use ordinary, non-breaking and sometimes narrow spaces.
    # Treat all Unicode whitespace as grouping separators, not parse failures.
    if isinstance(value, str):
        value = re.sub(r"\s+", "", value)
    return number(value, multiplier)


def net_rules_view(year):
    """The year's rules behind the net estimate, for display; None when not reviewed."""
    rules = NET_RULES.get(year)
    if rules is None:
        return None
    return {
        "employee_insurance_rate": float(rules.employee_rate),
        "contribution_ceiling_eur": float(rules.contribution_ceiling),
        "non_taxable_minimum_eur": float(rules.non_taxable_minimum),
        "income_tax_brackets": [
            {"up_to_eur": None if upper is None else float(upper), "rate": float(rate)}
            for upper, rate in rules.brackets
        ],
        "differentiated_minimum_applied": rules.differentiated_minimum,
        "assumptions": list(NET_ASSUMPTIONS),
        "source_url": NET_SOURCE_URL,
    }


def _point(row, kind, period, snapshot_at, sources):
    year, quarter = period
    first_month = (quarter - 1) * 3 + 1 if quarter else 1
    last_month = first_month + 2 if quarter else 12
    table = QUARTERLY_TAX if quarter else ANNUAL_TAX
    source = sources.get(table, {})
    rate = STANDARD_RATES.get(year)
    employees = numeric(row.get("Videjais_nodarbinato_personu_skaits_cilv"))
    minimum = wage_min_employees()
    # Both source files express their tax amounts in thousands of EUR.
    contribution_key = "Taja_skaita_VSAOI_summa" if quarter else "Taja_skaita_VSAOI"
    contributions = numeric(row.get(contribution_key), 1000)
    estimate = None
    if rate is None:
        status = "unsupported_year"
    elif employees is None or employees <= 0:
        status = "invalid_employees"
    elif employees < minimum:
        status = "small_group"
    elif contributions is None:
        status = "missing_contributions"
    elif contributions < 0:
        status = "negative_contributions"
    elif contributions == 0:
        # A published zero stays visible below; zero paid contributions with staff
        # reflect payment timing, not a wage of 0, so no estimate is made from it.
        status = "zero_contributions"
    elif contributions < MIN_PRECISE_CONTRIBUTIONS:
        # VID rounds to EUR 10, so a small paid sum can be off by up to half its own size.
        status = "imprecise_contributions"
    else:
        status = "estimated"
        estimate = rounded(
            Decimal(str(contributions)) / rate / Decimal(str(employees)) / (3 if quarter else 12)
        )
    return {
        "period": f"{year}-Q{quarter}" if quarter else str(year),
        "period_kind": kind,
        "year": year,
        "quarter": quarter,
        "period_start": date(year, first_month, 1).isoformat(),
        "period_end": date(year, last_month, calendar.monthrange(year, last_month)[1]).isoformat(),
        "months": 3 if quarter else 12,
        "estimated_monthly_gross_eur": estimate,
        "estimated_monthly_net_eur": net_from_gross(estimate, year),
        "net_rules": net_rules_view(year),
        "status": status,
        "employees": employees,
        "minimum_employees": minimum,
        "social_insurance_paid_eur": contributions,
        "standard_contribution_rate": float(rate) if rate is not None else None,
        "change_from": None,
        "change_amount_eur": None,
        "change_percent": None,
        "source": "VID samaksātie nodokļi",
        "source_url": clean(source.get("url")) or SOURCE_URLS[table],
        "source_observed_at": clean(source.get("observed_at")),
        "snapshot_at": snapshot_at,
        "method": METHOD,
        "method_source_url": RATE_SOURCE,
    }


# Paid personal income tax and social contributions of a period; for a few staff they reveal personal pay.
PAY_TAX_FIELDS = (
    "Taja_skaita_IIN",
    "Taja_skaita_VSAOI",
    "Taja_skaita_IIN_summa",
    "Taja_skaita_VSAOI_summa",
)
PAY_TAXES_WITHHELD = "pay_taxes_withheld"


def withhold_small_group_pay_taxes(row):
    """A VID tax row without IIN and VSAOI when its headcount is under the wage minimum or unknown.

    The same minimum hides the wage estimate; VSAOI / rate / staff would rebuild it, and IIN tracks pay too.
    Total tax paid, VAT and the headcount stay. The flag tells a withheld value from an unpublished one.
    """
    employees = numeric(row.get("Videjais_nodarbinato_personu_skaits_cilv"))
    if employees is not None and employees >= wage_min_employees():
        return row
    if not any(field in row for field in PAY_TAX_FIELDS):
        return row
    kept = {key: value for key, value in row.items() if key not in PAY_TAX_FIELDS}
    return {**kept, PAY_TAXES_WITHHELD: True}


def _group_points(annual_rows, quarterly_rows, snapshot_at, source_by_name):
    """Points per (kind, year, quarter) period, plus the count of rows without a valid period."""
    grouped = defaultdict(list)
    invalid_period_records = 0
    for kind, rows, key in (
        ("annual", annual_rows, "Taksacijas_gads"),
        ("quarter", quarterly_rows, "Taksacijas_gads_ceturksnis"),
    ):
        for row in rows:
            period = parse_period(row.get(key), kind)
            if period is None:
                invalid_period_records += 1
                continue
            grouped[(kind, *period)].append(_point(row, kind, period, snapshot_at, source_by_name))
    return grouped, invalid_period_records


def _merged_point(entries):
    """One point for a period; differing published inputs make it a conflict, never a pick."""
    point = dict(entries[0])
    inputs = {(entry["employees"], entry["social_insurance_paid_eur"]) for entry in entries}
    if len(inputs) > 1:
        # Source IDs are occurrence IDs, not a reliable revision sequence.
        point.update(
            status="conflicting_records",
            estimated_monthly_gross_eur=None,
            employees=None,
            social_insurance_paid_eur=None,
        )
    if point["status"] == "small_group":
        # Contributions / rate / employees would rebuild the hidden estimate.
        point["social_insurance_paid_eur"] = None
    return point


def _previous_period(kind, year, quarter):
    if kind == "annual":
        return ("annual", year - 1, None)
    return ("quarter", year if quarter > 1 else year - 1, quarter - 1 if quarter > 1 else 4)


def _add_change(point, previous):
    """Change from the directly preceding period of the same series (no bridging of gaps)."""
    point["change_from"] = previous["period"]
    value, baseline = point["estimated_monthly_gross_eur"], previous["estimated_monthly_gross_eur"]
    if value is None or baseline is None:
        return
    change = Decimal(str(value)) - Decimal(str(baseline))
    point["change_amount_eur"] = rounded(change)
    if baseline > 0:
        point["change_percent"] = rounded(change / Decimal(str(baseline)) * 100)


def wage_history(annual_rows, quarterly_rows, snapshot_at, sources=()):
    """Retain published unavailable periods; never bridge gaps or mix series."""
    source_by_name = {source["name"]: source for source in sources}
    grouped, invalid_period_records = _group_points(
        annual_rows, quarterly_rows, snapshot_at, source_by_name
    )
    points = {key: _merged_point(entries) for key, entries in grouped.items()}
    for key, point in points.items():
        previous = points.get(_previous_period(*key))
        if previous is not None:
            _add_change(point, previous)
    history = sorted(
        points.values(),
        key=lambda p: (p["period_end"], p["period_kind"] == "quarter"),
        reverse=True,
    )
    return {
        "latest": history[0] if history else None,
        "history": history,
        "invalid_period_records": invalid_period_records,
    }


def latest_for_companies(conn, company_numbers, snapshot_at):
    """One indexed batch for returned discovery rows; no per-company queries."""
    numbers = list(dict.fromkeys(company_numbers))
    if not numbers:
        return {}
    query = text("""WITH source_info AS (
        SELECT DISTINCT ON (entry->>'name') entry->>'name' AS table_name,
            entry->>'url' AS source_url,entry->>'observed_at' AS source_observed_at
        FROM snapshots s CROSS JOIN LATERAL jsonb_array_elements(s.sources) entry
        WHERE s.id=1 AND entry->>'name' IN :tables
        ORDER BY entry->>'name',entry->>'observed_at' DESC NULLS LAST,entry->>'url'
    )
    SELECT r.company_number,r.table_name,r.data,i.source_url,i.source_observed_at
    FROM source_records r LEFT JOIN source_info i ON i.table_name=r.table_name
    WHERE r.company_number IN :numbers AND r.table_name IN :tables
    ORDER BY r.company_number,r.table_name,r.source_id""").bindparams(
        bindparam("numbers", expanding=True), bindparam("tables", expanding=True)
    )
    grouped = defaultdict(lambda: defaultdict(list))
    sources = {}
    for row in conn.execute(
        query, {"numbers": numbers, "tables": [ANNUAL_TAX, QUARTERLY_TAX]}
    ).mappings():
        grouped[row["company_number"]][row["table_name"]].append(row["data"])
        sources[row["table_name"]] = {
            "name": row["table_name"],
            "url": row["source_url"],
            "observed_at": row["source_observed_at"],
        }
    return {
        company: wage_history(
            grouped[company][ANNUAL_TAX],
            grouped[company][QUARTERLY_TAX],
            snapshot_at,
            sources.values(),
        )["latest"]
        for company in numbers
    }
