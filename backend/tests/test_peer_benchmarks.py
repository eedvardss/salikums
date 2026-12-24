"""Metric distributions and read-only checks against the full selected cohort."""

import os
from statistics import median

import pytest
from sqlalchemy import text

from atlas.companies.peer_benchmarks import peer_benchmarks


def company(reg, **metrics):
    return dict(registration_number=reg, **metrics)


def test_reference_excludes_selected_and_preserves_zero_losses_and_missing():
    own = company("own", turnover=10, profit_after_tax=0, employees=None)
    peers = [
        company(str(i), turnover=v, profit_after_tax=p, employees=e)
        for i, (v, p, e) in enumerate([(0, -10, 0), (10, 0, 5), (20, 10, None), (30, None, 10)])
    ]
    result = peer_benchmarks([own, *peers], own)
    assert result["population_count"] == 4 and result["selected_excluded"] is True
    turnover = result["metrics"]["turnover"]
    assert (turnover["count"], turnover["missing_count"]) == (4, 0)
    assert (turnover["q1"], turnover["median"], turnover["q3"], turnover["iqr"]) == (
        7.5,
        15,
        22.5,
        15,
    )
    assert turnover["selected_percentile"] == 37.5
    profit = result["metrics"]["profit_after_tax"]
    assert (
        profit["count"],
        profit["missing_count"],
        profit["median"],
        profit["selected_percentile"],
    ) == (3, 1, 0, 50)
    employees = result["metrics"]["employees"]
    assert (employees["count"], employees["median"], employees["selected_percentile"]) == (
        3,
        5,
        None,
    )
    assert result["metrics"]["margin"]["count"] == 0
    assert result["report_basis"] == "individual_calendar_year_EUR"
    assert set(result["metrics"]) == {"turnover", "profit_after_tax", "margin", "employees"}


@pytest.mark.parametrize("value", [None, True, float("nan"), float("inf"), float("-inf"), "100"])
def test_unknown_metric_and_selected_value_are_not_zero(value):
    result = peer_benchmarks([company("peer", turnover=value)], company("own", turnover=value))
    assert result["metrics"]["turnover"] == {
        "count": 0,
        "missing_count": 1,
        "q1": None,
        "median": None,
        "q3": None,
        "iqr": None,
        "selected_value": None,
        "selected_percentile": None,
    }


@pytest.mark.parametrize("selected,percentile", [(-1, 0), (0, 25), (1, 50), (2, 75), (3, 100)])
def test_percentile_uses_half_of_equal_values(selected, percentile):
    peers = [company(str(i), margin=v) for i, v in enumerate([0, 0, 2, 2])]
    data = peer_benchmarks(peers, company("own", margin=selected))["metrics"]["margin"]
    assert data["selected_percentile"] == percentile
    assert data["median"] == 1


def test_singleton_and_empty_populations_are_explicit():
    own = company("own", employees=12)
    one = peer_benchmarks([company("peer", employees=12)], own)["metrics"]["employees"]
    assert (one["q1"], one["median"], one["q3"], one["iqr"]) == (12, 12, 12, 0)
    assert one["selected_percentile"] == 50
    empty = peer_benchmarks([], own)["metrics"]["employees"]
    assert empty["count"] == empty["missing_count"] == 0
    assert empty["median"] is None and empty["selected_percentile"] is None
    assert empty["selected_value"] == 12


# Run-time pick: the largest-turnover active company of the first NACE class whose same-year cohort
# (active, with a report) has a size in the range and whose division also has other classes.
COHORT_PICK = text("""WITH peers AS (
        SELECT replace(c.industry,'.','') AS industry, count(*) AS peers
        FROM discovery_companies c
        JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
        JOIN financial_reports r ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id
        WHERE c.status='active' AND replace(c.industry,'.','') ~ '^[0-9]{4}$'
        GROUP BY 1
    ), cohort AS (
        SELECT industry, peers, sum(peers) OVER (PARTITION BY left(industry,2)) AS division_peers FROM peers
    )
    SELECT c.registration_number FROM cohort k
    JOIN discovery_companies c ON replace(c.industry,'.','')=k.industry AND c.status='active'
    JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year AND f.turnover>0
    JOIN financial_reports r ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id
    WHERE k.peers BETWEEN :low AND :high AND k.division_peers>k.peers
    ORDER BY k.industry,f.turnover DESC,c.registration_number LIMIT 1""")


def pick_company(engine, year, low, high):
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        reg = conn.execute(COHORT_PICK, {"year": year, "low": low, "high": high}).scalar()
    if reg is None:
        pytest.skip(f"no {year} NACE class with {low}-{high} reporting peers in the snapshot")
    return reg


@pytest.mark.skipif(os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local snapshot")
@pytest.mark.parametrize("year,low,high", [(2025, 100, 200), (2024, 800, 1200), (2025, 2000, 3000)])
def test_real_benchmarks_use_all_peers_not_only_sorted_loaded_page(year, low, high):
    from atlas.companies import competitors

    reg = pick_company(competitors.engine, year, low, high)
    first = competitors.load(reg, year)
    with competitors.engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        raw = (
            conn.execute(
                text("""SELECT c.registration_number,c.name,c.industry,c.industry_year,r.metadata,r.income
            FROM discovery_companies c JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=:year
            JOIN financial_reports r ON r.company_number=f.company_number AND r.year=f.year AND r.source_id=f.source_id
            WHERE c.status='active' AND c.registration_number<>:reg AND replace(c.industry,'.','')=:industry"""),
                {"reg": reg, "year": year, "industry": first["industry"]},
            )
            .mappings()
            .all()
        )
    population = [competitors.present(row) for row in raw]
    assert len(population) > len(first["items"])
    assert first["benchmarks"]["population_count"] == first["total"] == len(population)
    for metric, distribution in first["benchmarks"]["metrics"].items():
        values = [row[metric] for row in population if row[metric] is not None]
        assert distribution["count"] == len(values)
        assert distribution["missing_count"] == len(population) - len(values)
        assert distribution["median"] == median(values)
    late = competitors.load(
        reg, year, sort="employees", direction="asc", offset=len(population) - 1
    )
    assert late["benchmarks"] == first["benchmarks"]
    similar = competitors.load(reg, year, similar=True)
    own_turnover = first["company"]["turnover"]
    filtered = [
        row
        for row in population
        if row["turnover"] is not None and own_turnover / 2 <= row["turnover"] <= own_turnover * 2
    ]
    assert similar["benchmarks"]["population_count"] == len(filtered)
    for metric in ("turnover", "employees"):
        values = [row[metric] for row in filtered if row[metric] is not None]
        assert similar["benchmarks"]["metrics"][metric]["median"] == (
            median(values) if values else None
        )
