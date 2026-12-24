"""Industry ratio definitions, distributions and the bounded cohort query."""

import os
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas import api
from atlas.companies import api as companies_api
from atlas.companies import competitors
from atlas.companies import industry_ratios as module

AT = datetime(2026, 10, 1, 12, 0)


def filing(reg="1", **values):
    base = {
        'registration_number': reg, 'status': 'active', 'report_id': 'r' + reg, 'previous_report_id': 'p' + reg,
        'unit': 1, 'previous_unit': 1, 'turnover': Decimal(1000), 'previous_turnover': Decimal(800),
        'employees': Decimal(4), 'profit_after_tax': Decimal(50), 'assets': Decimal(500), 'equity': Decimal(200),
        'current_assets': Decimal(300), 'current_liabilities': Decimal(150), 'cash': Decimal(60),
        'receivables': Decimal(240), 'previous_receivables': Decimal(160), 'gross_profit': Decimal(400),
        'cost_of_sales': Decimal(600), 'previous_gross_profit': Decimal(240), 'previous_cost_of_sales': Decimal(560),
        'operating_cash_flow': Decimal(75),
    }  # fmt: skip
    base.update(values)
    return base


def test_definitions_use_valid_inputs_and_consistent_scales():
    values = module.metric_values(filing())
    assert {key: value for key, (value, _) in values.items()} == {
        'turnover': 1000, 'profit_after_tax': 50, 'employees': 4,
        'margin': 5.0, 'return_on_assets': 10.0,
        'current_ratio': 2.0, 'cash_ratio': 0.4, 'equity_ratio': 40.0,
        # Receivables +50%, turnover +25%.
        'receivables_vs_turnover_growth': 25.0,
        # 40% gross margin against 30%.
        'gross_margin_change': pytest.approx(10.0),
        'cash_conversion': 1.5,
    }  # fmt: skip
    assert all(reason is None for _, reason in values.values())
    assert set(values) == set(module.KEYS)


@pytest.mark.parametrize(
    "change,metric,reason",
    [
        ({"current_liabilities": Decimal(0)}, "current_ratio", "invalid_denominator"),
        ({"current_liabilities": None}, "cash_ratio", "missing_input"),
        ({"cash": Decimal(-5)}, "cash_ratio", "invalid_input"),
        ({"assets": Decimal(0)}, "equity_ratio", "invalid_denominator"),
        ({"assets": Decimal(-1)}, "return_on_assets", "invalid_denominator"),
        ({"turnover": Decimal(0)}, "margin", "invalid_denominator"),
        ({"previous_report_id": None}, "receivables_vs_turnover_growth", "missing_previous"),
        ({"previous_receivables": Decimal(0)}, "receivables_vs_turnover_growth", "base_too_small"),
        # 10 x the rounding unit: a THOUSANDS report needs at least 10 000 EUR as a base.
        ({"previous_unit": 1000}, "receivables_vs_turnover_growth", "base_too_small"),
        ({"receivables": None}, "receivables_vs_turnover_growth", "missing_input"),
        ({"previous_report_id": None}, "gross_margin_change", "missing_previous"),
        ({"gross_profit": None}, "gross_margin_change", "no_gross_profit"),
        ({"previous_cost_of_sales": Decimal(0)}, "gross_margin_change", "no_cost_of_sales"),
        ({"previous_turnover": Decimal(0)}, "gross_margin_change", "invalid_denominator"),
        ({"operating_cash_flow": None}, "cash_conversion", "no_cash_flow"),
        ({"profit_after_tax": Decimal(0)}, "cash_conversion", "non_positive_profit"),
        ({"profit_after_tax": Decimal(-3)}, "cash_conversion", "non_positive_profit"),
        ({"employees": None}, "employees", "missing_input"),
    ],
)
def test_missing_or_invalid_inputs_are_unknown_with_a_reason(change, metric, reason):
    assert module.metric_values(filing(**change))[metric] == (None, reason)


def test_zero_values_stay_values_and_no_report_is_unknown_everywhere():
    zero = module.metric_values(
        filing(profit_after_tax=Decimal(0), equity=Decimal(0), cash=Decimal(0))
    )
    assert zero["profit_after_tax"] == (0, None) and zero["equity_ratio"] == (0, None)
    assert zero["cash_ratio"] == (0, None) and zero["margin"] == (0, None)
    missing = module.metric_values(filing(report_id=None))
    assert set(missing.values()) == {(None, "missing_report")}
    assert module.metric_values(filing(cash=Decimal("NaN")))["cash_ratio"] == (
        None,
        "missing_input",
    )


def test_distribution_reports_quartiles_and_position_only_with_enough_peers():
    small = module.distribution([1, 2, 3], 2, 5)
    assert (small["count"], small["missing_count"], small["median"]) == (3, 2, 2)
    assert small["q1"] is small["q3"] is small["p10"] is small["selected_percentile"] is None
    full = module.distribution([4, 1, 3, 2], 2, 4)
    assert (full["q1"], full["median"], full["q3"]) == (1.75, 2.5, 3.25)
    assert full["p10"] == pytest.approx(1.3) and full["p90"] == pytest.approx(3.7)
    assert full["selected_percentile"] == 37.5
    assert module.distribution([4, 1, 3, 2], None, 4)["selected_percentile"] is None
    assert module.distribution([], 2, 0)["median"] is None


def test_summary_counts_missing_reasons_and_never_positions_a_missing_company():
    peers = [filing(str(i), cash=Decimal(i * 10)) for i in range(5)]
    peers.append(filing("9", operating_cash_flow=None, current_liabilities=Decimal(0)))
    metrics = {
        m["key"]: m for m in module.summarize(filing("own", current_liabilities=None), peers)
    }
    cash = metrics["cash_ratio"]
    assert (cash["count"], cash["missing_count"], cash["missing_reasons"]) == (
        5,
        1,
        {"invalid_denominator": 1},
    )
    assert cash["selected_value"] is None and cash["selected_reason"] == "missing_input"
    assert cash["selected_percentile"] is None
    conversion = metrics["cash_conversion"]
    assert (
        conversion["missing_reasons"] == {"no_cash_flow": 1}
        and conversion["selected_percentile"] == 50
    )
    assert [m["key"] for m in module.summarize(filing(), [])] == list(module.KEYS)


class Result:
    def __init__(self, rows=(), scalar=None):
        self.rows, self.value = list(rows), scalar

    def mappings(self):
        return self

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self):
        return self.rows


class Connection:
    def __init__(self, own, peers=()):
        self.own, self.peers, self.statements = own, list(peers), []

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split())
        self.statements.append((sql, params))
        if "WHERE c.registration_number=:reg" in sql:
            return Result([self.own] if self.own else [])
        if "LIMIT :cap" in sql:
            return Result(self.peers[: params["cap"]])
        return Result()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


@pytest.fixture
def fake(monkeypatch):
    def install(own, peers=()):
        conn = Connection(own, peers)
        monkeypatch.setattr(
            module, "engine", lambda: type("Engine", (), {"connect": lambda self: conn})()
        )
        monkeypatch.setattr(module, "ready", lambda _conn: AT)
        return conn

    return install


def test_load_queries_the_bounded_cohort_with_the_size_range(fake):
    conn = fake(dict(filing("40003900012"), industry="47.11"), [filing(str(i)) for i in range(4)])
    result = module.load("40003900012", 2024, "division", True)
    assert result["industry"] == "47" and result["population_count"] == 4 and "reason" not in result
    assert result["size_range"] == {"min": 500, "max": 2000} and result["previous_year"] == 2023
    assert (
        result["company"]["inputs"]["current_assets"] == 300
        and result["company"]["report_id"] == "r40003900012"
    )
    sql, params = next(s for s in conn.statements if "LIMIT :cap" in s[0])
    assert params["industry"] == "47%" and params["cap"] == module.MAX_COHORT + 1
    assert (params["size_min"], params["size_max"], params["previous_year"]) == (500, 2000, 2023)
    assert "f.turnover BETWEEN :size_min AND :size_max" in sql and "c.status='active'" in sql
    assert "c.registration_number<>:reg" in sql and "LIKE :industry" in sql
    assert any("READ ONLY" in s for s, _ in conn.statements)
    current = next(m for m in result["metrics"] if m["key"] == "current_ratio")
    assert current["count"] == 4 and current["selected_percentile"] == 50


def test_load_explains_unusable_cohorts(fake, monkeypatch):
    fake(dict(filing("40003900012"), industry=None))
    assert module.load("40003900012", 2024)["reason"] == "missing_industry"
    conn = fake(dict(filing("40003900012", turnover=Decimal(0)), industry="4711"), [filing("1")])
    result = module.load("40003900012", 2024, similar=True)
    assert result["reason"] == "missing_size_reference" and result["population_count"] == 0
    assert not any("LIMIT :cap" in s for s, _ in conn.statements)
    monkeypatch.setattr(module, "MAX_COHORT", 2)
    fake(dict(filing("40003900012"), industry="4711"), [filing(str(i)) for i in range(5)])
    result = module.load("40003900012", 2024)
    assert result["reason"] == "cohort_too_large" and result["metrics"][0]["count"] == 0
    fake(None)
    assert module.load("40003900012", 2024) is None


@pytest.mark.parametrize(
    "args", [("invalid", 2024), ("40003900012", 1800), ("40003900012", 2024, "group")]
)
def test_load_validates_before_data_access(args, monkeypatch):
    monkeypatch.setattr(module, "engine", lambda: pytest.fail("database used"))
    with pytest.raises(ValueError):
        module.load(*args)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    return TestClient(api.app)


@pytest.mark.parametrize(
    "query", ["year=2024&scope=group", "year=1800", "scope=class", "year=2024&similar=maybe"]
)
def test_endpoint_validates_parameters(monkeypatch, client, query):
    monkeypatch.setattr(companies_api, "load_industry_ratios", lambda *args: pytest.fail("loaded"))
    assert client.get(f"/api/v1/companies/40003900012/industry-ratios?{query}").status_code == 422
    assert client.get("/api/v1/companies/invalid/industry-ratios?year=2024").status_code == 422


def test_endpoint_forwards_parameters_and_maps_unknown_company(monkeypatch, client):
    seen = []
    monkeypatch.setattr(
        companies_api, "load_industry_ratios", lambda *args: seen.append(args) or {"metrics": []}
    )
    response = client.get(
        "/api/v1/companies/40003900012/industry-ratios?year=2024&scope=division&similar=1"
    )
    assert response.status_code == 200 and seen == [("40003900012", 2024, "division", True)]
    monkeypatch.setattr(companies_api, "load_industry_ratios", lambda *args: None)
    assert client.get("/api/v1/companies/40003900012/industry-ratios?year=2024").status_code == 404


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
@pytest.mark.parametrize("year,low,high", [(2024, 100, 200), (2024, 800, 1200), (2024, 2000, 3000)])
def test_real_cohort_matches_the_industry_comparison(year, low, high):
    reg = pick_company(competitors.engine, year, low, high)
    for scope, similar in [("class", False), ("division", False), ("class", True)]:
        ratios = module.load(reg, year, scope, similar)
        comparison = competitors.load(reg, year, scope, similar=similar)
        assert ratios["industry"] == comparison["industry"]
        assert ratios["population_count"] == comparison["benchmarks"]["population_count"]
        own = {m["key"]: m for m in ratios["metrics"]}
        for key, expected in comparison["benchmarks"]["metrics"].items():
            assert own[key]["count"] == expected["count"]
            assert own[key]["median"] == pytest.approx(expected["median"])
            assert own[key]["selected_value"] == pytest.approx(expected["selected_value"])
