"""TOP companies: bounded rankings over the discovery index.

One metric, one exact calendar year and the discovery filing rule (the last
individual EUR filing covering exactly that calendar year). Cohorts are an
optional NACE prefix and an optional municipality. Municipality membership uses
the administrative territory code (ATVK) VID publishes for the legal address,
never address-text matching: the first three digits of VID's six-digit code
identify the municipality (state city or novads). Both the NACE code and the
ATVK code come from the company's newest VID annual tax record, the same row the
discovery index already uses for the industry and territory name.

Ranks use standard competition ranking ("1, 2, 2, 4"): a company's rank is one
plus the number of cohort companies with a strictly greater value, so the first
N rows of the value-ordered cohort carry their cohort-wide ranks. Equal values
are listed by registration number, which does not imply a higher position.
"""

import copy
import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import search_text
from . import filings
from .discovery import INDUSTRY_CODE_SQL, LATEST_TAX, default_year, options_for, ready
from .industry_catalogue import catalogue, industry_name

MAX_LIMIT = 100
STATEMENT_TIMEOUT = "15s"
RANKING_METHOD = "standard_competition"
# A municipality name is shown only when most of its companies' register
# addresses agree on it; otherwise the code stays unlabelled rather than guessed.
LABEL_AGREEMENT = 0.8
MUNICIPALITY_CODE = re.compile(r"^[0-9]{3}$")
ATVK_PATTERN = "^[0-9]{6}$"


@dataclass(frozen=True)
class Metric:
    label: str
    unit: str
    # Quantities whose cohort sum is meaningful (share of cohort). Sources still hold a
    # few negative values (turnover, assets); the total and shares use non-negative ones.
    additive: bool


METRICS = {
    "turnover": Metric("Apgrozījums", "EUR", additive=True),
    "profit_after_tax": Metric("Peļņa pēc nodokļiem", "EUR", additive=False),
    "employees": Metric("Darbinieki", "persons", additive=True),
    "assets": Metric("Aktīvi", "EUR", additive=True),
    "equity": Metric("Pašu kapitāls", "EUR", additive=False),
}
STATUSES = ("active", "all")

# Without the derived column (an index built before it existed) the same code is
# read from the same newest VID annual tax row in source_records: identical
# membership, only slower.
CODES_FROM_SOURCE = f"""LEFT JOIN (SELECT company_number,
        nullif(trim(data->>'Juridiska_adrese_ATVK_kods'),'') AS municipality_code
    FROM ({LATEST_TAX}) latest_tax) a ON a.company_number=c.registration_number"""

# (snapshot imported_at) -> municipality catalogue and classification years.
_catalogue_cache = {}


class RankingError(ValueError):
    pass


def standard_ranks(values):
    """Standard competition ranks for values already sorted from largest to smallest."""
    ranks = []
    for position, value in enumerate(values):
        ranks.append(ranks[-1] if position and value == values[position - 1] else position + 1)
    return ranks


def ranked_items(rows, limit):
    """Rank the first `limit` rows of a cohort ordered by value (one extra row may follow).

    Returns (items, tie_continues): `tied` marks a value shared with another
    listed or unlisted company; `tie_continues` that the last listed value is
    shared by a company beyond the list.
    """
    shown, following = rows[:limit], rows[limit : limit + 1]
    values = [row["value"] for row in shown]
    ranks = standard_ranks(values)
    after = following[0]["value"] if following else None
    items = []
    for position, row in enumerate(shown):
        neighbours = values[max(position - 1, 0) : position] + values[position + 1 : position + 2]
        if position == len(shown) - 1 and following:
            neighbours.append(after)
        items.append({**row, "rank": ranks[position], "tied": row["value"] in neighbours})
    return items, bool(shown and following and after == values[-1])


def with_shares(items, total, additive):
    """Each value's share of the cohort total, only where a sum of the metric is meaningful."""
    meaningful = additive and total is not None and total > 0
    return [
        {
            **item,
            "share": float(item["value"]) / float(total)
            if meaningful and item["value"] >= 0
            else None,
        }
        for item in items
    ]


def municipality_label(segment):
    """A register address's first segment as a municipality name ("Ogres nov." -> "Ogres novads")."""
    segment = " ".join((segment or "").split())
    if not segment:
        return None
    return segment[: -len(" nov.")] + " novads" if segment.endswith(" nov.") else segment


def municipality_catalogue(rows):
    """Municipality options from (code prefix, first address segment, companies, active) groups.

    Membership is the VID ATVK code; the name is only a label, taken from the
    register's own legal addresses and kept only when they largely agree.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[row["municipality"]].append(row)
    catalogue_rows = []
    for code, segments in groups.items():
        if not MUNICIPALITY_CODE.match(code or ""):
            continue
        total = sum(row["companies"] for row in segments)
        top = min(segments, key=lambda row: (-row["companies"], row["segment"] or ""))
        agreement = top["companies"] / total if total else 0
        name = municipality_label(top["segment"]) if agreement >= LABEL_AGREEMENT else None
        catalogue_rows.append(
            {
                "code": code,
                "name": name,
                "companies": total,
                "active_companies": sum(row["active"] for row in segments),
                "label_agreement": round(agreement, 4),
            }
        )
    # Accent-folded alphabetical order keeps "Ādažu novads" with the other A names.
    return sorted(
        catalogue_rows,
        key=lambda row: (row["name"] is None, search_text(row["name"] or ""), row["code"]),
    )


def _has_code_column(conn):
    return bool(
        conn.execute(
            text("""SELECT 1 FROM pg_attribute WHERE attrelid=to_regclass('discovery_companies')
                AND attname='municipality_code' AND NOT attisdropped""")
        ).first()
    )


def _code_source(conn):
    """(SQL join, code expression, method) for the municipality code of `c`."""
    if _has_code_column(conn):
        return "", "c.municipality_code", "discovery_index"
    return CODES_FROM_SOURCE, "a.municipality_code", "source_records"


def _aggregate_catalogue(conn):
    join, code, _method = _code_source(conn)
    rows = (
        conn.execute(
            text(f"""SELECT left({code},3) AS municipality, split_part(c.address, ',', 1) AS segment,
                count(*) AS companies, count(*) FILTER (WHERE c.status='active') AS active
            FROM discovery_companies c {join}
            WHERE {code} ~ '{ATVK_PATTERN}'
            GROUP BY 1, 2""")
        )
        .mappings()
        .all()
    )
    years = (
        conn.execute(
            text("""SELECT min(industry_year) AS first, max(industry_year) AS last
            FROM discovery_companies WHERE industry_year ~ '^[0-9]{4}$' """)
        )
        .mappings()
        .first()
    )
    return {
        "municipalities": municipality_catalogue(rows),
        "classification_years": [int(years["first"]), int(years["last"])] if years["first"] else [],
        "metric_years": metric_years(conn),
    }


def _legacy_years(conn, metric):
    """Stop at the first known value rather than parsing every historical report."""
    source = filings.LEGACY_SOURCE if metric in filings.ADDITIONAL_METRICS else filings.TABLE
    return [
        row[0]
        for row in conn.execute(
            text(f"""SELECT y.year FROM (SELECT DISTINCT year FROM discovery_financials) y
                WHERE EXISTS (SELECT 1 FROM {source} f WHERE f.year=y.year AND f.{metric} IS NOT NULL)
                ORDER BY y.year DESC""")
        ).all()
    ]


def metric_years(conn):
    """A filing year may have no known values for a particular metric."""
    if filings.source(conn) == filings.LEGACY_SOURCE:
        return {key: _legacy_years(conn, key) for key in METRICS}
    columns = ", ".join(f"count({key}) AS {key}" for key in METRICS)
    rows = (
        conn.execute(
            text(f"""SELECT year, {columns} FROM discovery_financials
        GROUP BY year ORDER BY year DESC""")
        )
        .mappings()
        .all()
    )
    return {key: [row["year"] for row in rows if row[key]] for key in METRICS}


def _published_catalogue(conn):
    at = ready(conn)
    state = conn.execute(text("SELECT imported_at FROM discovery_state")).scalar()
    cached = _catalogue_cache.get(state)
    if cached is None:
        cached = _aggregate_catalogue(conn)
        _catalogue_cache.clear()
        _catalogue_cache[state] = cached
    return at, copy.deepcopy(cached)


def options():
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout='{STATEMENT_TIMEOUT}'"))
        at, cached = _published_catalogue(conn)
        base = options_for(conn)
    years = cached.pop("metric_years")
    return {
        # Each metric lists only the years it can rank; `years` keeps every filing year.
        "metrics": [
            {"key": key, "label": m.label, "unit": m.unit, "share": m.additive, "years": years[key]}
            for key, m in METRICS.items()
        ],
        "years": base["years"],
        "default_year": base["default_year"],
        "industries": base["industries"],
        "industry_classification": base["industry_classification"],
        "industry_source_url": base["industry_source_url"],
        **cached,
        "max_limit": MAX_LIMIT,
        "ranking_method": RANKING_METHOD,
        "snapshot_at": at.isoformat(),
    }


def cohort_sql(metric, industry="", municipality="", status="active", code="c.municipality_code"):
    """(industry predicate, municipality predicate, status predicate, value expression, params)."""
    params = {}
    industry_condition = municipality_condition = "TRUE"
    if industry:
        industry_condition = f"{INDUSTRY_CODE_SQL} LIKE :industry"
        params["industry"] = industry + "%"
    if municipality:
        # The prefix LIKE can use the derived index; the pattern rejects malformed codes.
        municipality_condition = f"{code} LIKE :municipality AND {code} ~ '{ATVK_PATTERN}'"
        params["municipality"] = municipality + "%"
    status_condition = "c.status='active'" if status == "active" else "TRUE"
    return industry_condition, municipality_condition, status_condition, f"f.{metric}", params


def _joins(source, inner, code_join):
    kind = "JOIN" if inner else "LEFT JOIN"
    joins = f"""FROM discovery_companies c
        {kind} {source} f ON f.company_number=c.registration_number AND f.year=:year"""
    return joins + (" " + code_join if code_join else "")


def validate(metric, year, industry, municipality, status, limit):
    if metric not in METRICS:
        raise RankingError("Nezināms rādītājs.")
    if year is not None and not (isinstance(year, int) and 1900 <= year <= 2200):
        raise RankingError("Nederīgs pārskata gads.")
    industry = (industry or "").replace(".", "")
    if industry and not re.fullmatch(r"[0-9]{1,4}", industry):
        raise RankingError("Nederīgs NACE kods.")
    if municipality and not MUNICIPALITY_CODE.match(municipality):
        raise RankingError("Nederīgs pašvaldības kods.")
    if status not in STATUSES:
        raise RankingError("Nederīgs statuss.")
    if not (isinstance(limit, int) and 1 <= limit <= MAX_LIMIT):
        raise RankingError(f"Sarakstā var būt no 1 līdz {MAX_LIMIT} uzņēmumiem.")
    return industry, municipality or ""


@dataclass(frozen=True)
class Cohort:
    """The companies one ranking is about, as SQL fragments over `c` (company) and `f` (filing)."""

    value: str
    filings: str
    # Supplies the municipality code; empty when the discovery index already holds it.
    code_join: str
    has_municipality_code: str
    industry_condition: str
    municipality_condition: str
    status_condition: str
    params: dict

    @property
    def where(self):
        return (
            f"({self.status_condition}) AND ({self.industry_condition})"
            f" AND ({self.municipality_condition})"
        )

    def joins(self, *, require_report):
        code_join = self.code_join if "municipality" in self.params else ""
        return _joins(self.filings, require_report, code_join)


def _cohort(conn, metric, year, industry, municipality, status):
    """(cohort, how its municipality codes were read)."""
    source = filings.source(conn) if metric in filings.ADDITIONAL_METRICS else filings.TABLE
    code_join, code, method = _code_source(conn)
    industry_condition, municipality_condition, status_condition, value, params = cohort_sql(
        metric, industry, municipality, status, code
    )
    cohort = Cohort(
        value=value,
        filings=source,
        code_join=code_join,
        has_municipality_code=f"coalesce({code} ~ '{ATVK_PATTERN}', false)",
        industry_condition=industry_condition,
        municipality_condition=municipality_condition,
        status_condition=status_condition,
        params={**params, "year": year},
    )
    return cohort, method


def _cohort_stats(conn, cohort, additive):
    """Cohort size, companies with a report, companies with a value and the value total."""
    value = cohort.value
    # Shares divide by the sum of non-negative values (a negative turnover or assets
    # figure would shrink the total and push listed shares above 100%).
    total = f"sum({value}) FILTER (WHERE {value} >= 0)" if additive else "NULL"
    return (
        conn.execute(
            text(f"""SELECT count(*) AS cohort, count(f.company_number) AS with_report,
                count({value}) AS ranked, {total} AS total
            {cohort.joins(require_report=False)} WHERE {cohort.where}"""),
            cohort.params,
        )
        .mappings()
        .first()
    )


def _unclassified_companies(conn, cohort):
    """Companies the filters cannot place because VID publishes no industry or municipality for them."""
    has_code = cohort.has_municipality_code
    return (
        conn.execute(
            text(f"""SELECT
                count(*) FILTER (WHERE c.industry IS NULL AND {cohort.municipality_condition}) AS no_industry,
                count(f.company_number) FILTER (WHERE c.industry IS NULL AND {cohort.municipality_condition})
                    AS no_industry_reported,
                count(*) FILTER (WHERE NOT {has_code} AND {cohort.industry_condition}) AS no_municipality,
                count(f.company_number) FILTER (WHERE NOT {has_code} AND {cohort.industry_condition})
                    AS no_municipality_reported
            FROM discovery_companies c
            LEFT JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
            {cohort.code_join}
            WHERE ({cohort.status_condition}) AND (c.industry IS NULL OR NOT {has_code})"""),
            cohort.params,
        )
        .mappings()
        .first()
    )


def _top_companies(conn, cohort, limit):
    """The largest values, plus one row past the limit to detect a tie across it."""
    value = cohort.value
    rows = conn.execute(
        text(f"""SELECT c.registration_number, c.name, c.status, c.industry, c.industry_year,
            c.municipality AS territory, f.source_id AS report_id, {value} AS value
        {cohort.joins(require_report=True)}
        WHERE {cohort.where} AND {value} IS NOT NULL
        ORDER BY {value} DESC NULLS LAST, c.registration_number
        LIMIT :fetch"""),
        {**cohort.params, "fetch": limit + 1},
    ).mappings()
    return [dict(row) for row in rows.all()]


def _companies_with_value(conn, cohort, value):
    return conn.execute(
        text(f"""SELECT count(*) {cohort.joins(require_report=True)}
            WHERE {cohort.where} AND {cohort.value} = :boundary"""),
        {**cohort.params, "boundary": value},
    ).scalar_one()


def _coverage(stats, unclassified):
    return {
        "cohort": stats["cohort"],
        "with_report": stats["with_report"],
        "ranked": stats["ranked"],
        "without_report": stats["cohort"] - stats["with_report"],
        "without_value": stats["with_report"] - stats["ranked"],
        "without_industry": {
            "companies": unclassified["no_industry"],
            "with_report": unclassified["no_industry_reported"],
        },
        "without_municipality": {
            "companies": unclassified["no_municipality"],
            "with_report": unclassified["no_municipality_reported"],
        },
    }


def _basis(metric, year, code_source, classification_years):
    """How the figures were chosen, for the page's method note."""
    return {
        "report_type": "individual",
        "currency": "EUR",
        "period": "calendar_year",
        "year": year,
        "profit_measure": "profit_after_tax" if metric == "profit_after_tax" else None,
        "cohort_total": "sum_of_non_negative_values" if METRICS[metric].additive else None,
        "industry_source": "vid_annual_tax_nace",
        "municipality_method": "vid_atvk_code",
        "municipality_code_source": code_source,
        "classification_years": classification_years,
    }


def rank(
    metric="turnover", year=None, industry="", municipality="", status="active", limit=MAX_LIMIT
):
    industry, municipality = validate(metric, year, industry, municipality, status, limit)
    definition = METRICS[metric]
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout='{STATEMENT_TIMEOUT}'"))
        at, published = _published_catalogue(conn)
        if year is None:
            year = default_year(conn)
        municipality_names = {row["code"]: row["name"] for row in published["municipalities"]}
        if municipality and municipality not in municipality_names:
            raise RankingError("Nezināma pašvaldība.")
        cohort, code_source = _cohort(conn, metric, year, industry, municipality, status)
        stats = _cohort_stats(conn, cohort, definition.additive)
        unclassified = _unclassified_companies(conn, cohort)
        items, tie_continues = ranked_items(_top_companies(conn, cohort, limit), limit)
        boundary_ties = (
            _companies_with_value(conn, cohort, items[-1]["value"]) if tie_continues else None
        )
    for item in items:
        item["industry_name"] = industry_name(item["industry"], item.get("industry_year"))[0]
    return {
        "metric": {
            "key": metric,
            "label": definition.label,
            "unit": definition.unit,
            "share": definition.additive,
        },
        "year": year,
        "status": status,
        "limit": limit,
        "industry": {"code": industry, "name": (catalogue().get(industry) or {}).get("name")}
        if industry
        else None,
        "municipality": {"code": municipality, "name": municipality_names[municipality]}
        if municipality
        else None,
        "items": with_shares(items, stats["total"], definition.additive),
        "tie_continues": tie_continues,
        # Companies sharing the last listed value, listed or not (only when the tie continues).
        "boundary_ties": boundary_ties,
        "ranking_method": RANKING_METHOD,
        "coverage": _coverage(stats, unclassified),
        "cohort_total": stats["total"] if definition.additive else None,
        "basis": _basis(metric, year, code_source, published["classification_years"]),
        "snapshot_at": at.isoformat(),
    }
