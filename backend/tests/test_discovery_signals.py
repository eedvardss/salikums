"""Execute growth predicates on source-shaped CTE fixtures, without DB writes."""

import itertools
import json
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas import api
from atlas.companies import discovery, filings
from atlas.companies.discovery_signals import SIGNALS, growth_predicates
from atlas.core.db import engine

integration = pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local PostgreSQL"
)


def test_no_signals_preserve_ordinary_discovery_query():
    assert growth_predicates() == ("", [])


@pytest.mark.parametrize("bad", ["1", 1, None, [], {}])
def test_internal_signal_validation(bad):
    with pytest.raises(ValueError):
        growth_predicates(profitable_3y=bad)


def test_api_boolean_contract_and_existing_pagination_are_forwarded(monkeypatch):
    seen = []
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    monkeypatch.setattr(
        discovery,
        "discover",
        lambda filters, **page: seen.append((filters, page)) or {"items": [], "total": 0},
    )
    client = TestClient(api.app)
    response = client.get(
        "/api/v1/discovery?year=2025&offset=25&limit=25&profitable_3y=1&turnover_growing=true&employees_growing=0&margin_falling=false"
    )
    assert response.status_code == 200
    expected = discovery.DiscoveryFilters(year=2025, profitable_3y=True, turnover_growing=True)
    assert seen == [(expected, {"limit": 25, "offset": 25})]
    seen.clear()
    assert client.get("/api/v1/discovery?profitable_3y=maybe").status_code == 422
    assert seen == []


def fixture_query():
    # Each tuple is (turnover, employees, after-tax profit). No artificial
    # company numbers or source records are inserted into the real snapshot.
    source = {
        "growing": [(100, 2, 10), (110, 3, 11), (120, 4, 12)],
        "squeezed": [(100, 2, 20), (100, 3, 20), (200, 4, 10)],
        "lost": [(100, 2, 10), (100, 3, 20), (200, 4, -5)],
        "zero_profit": [(100, 2, 0), (100, 3, 10), (120, 4, 10)],
        "missing_middle": [(100, 2, 10), None, (120, 4, 10)],
        "unknown_profit": [(100, 2, 10), (100, 3, 10), (120, 4, None)],
        "unknown_scale": [(100, 2, 10), (100, 3, 10), (120, 4, 10)],
        "zero_base": [(0, 2, 10), (0, 3, 10), (120, 4, 10)],
        "negative_base": [(100, 2, 10), (-100, 3, 10), (120, 4, 10)],
        "flat": [(100, 2, 10), (100, 3, 10), (100, 3, 10)],
        "falling": [(100, 4, 10), (120, 4, 10), (100, 3, 10)],
        "negative_staff": [(100, 2, 10), (100, -1, 10), (120, 4, 10)],
        "thousands": [(1000, 2, 100), (1000, 3, 200), (2000, 4, 100)],
    }
    params = {"year": 2025}
    finance, reports, companies = [], [], []

    def add_report(key, year, turnover, employees, profit, selected=True, scale="ONES"):
        source_id = f"{key}-{year}" if selected else f"{key}-{year}-ignored"
        index = len(reports)
        metadata = {
            "rounded_to_nearest": scale,
            "source_type": "UGP" if selected else "UKGP",
            "currency": "EUR",
            "year_started_on": f"{year}-01-01",
            "year_ended_on": f"{year}-12-31",
        }
        income = {"income_after_income_taxes": profit, "net_income": "999999"}
        params.update(
            {
                f"reg{index}": key,
                f"y{index}": year,
                f"id{index}": source_id,
                f"t{index}": turnover,
                f"e{index}": employees,
                f"m{index}": json.dumps(metadata),
                f"i{index}": json.dumps(income),
            }
        )
        if selected:
            finance.append(
                f"(:reg{index},CAST(:y{index} AS int),:id{index},CAST(:t{index} AS numeric),CAST(:e{index} AS numeric))"
            )
        reports.append(
            f"(:reg{index},CAST(:y{index} AS int),:id{index},CAST(:m{index} AS jsonb),CAST(:i{index} AS jsonb))"
        )

    for i, (key, years) in enumerate(source.items()):
        params[f"company{i}"] = key
        companies.append(f"(:company{i})")
        for year, values in zip((2023, 2024, 2025), years):
            if values is None:
                continue
            turnover, employees, profit = values
            scale = (
                "UNKNOWN"
                if key == "unknown_scale" and year == 2025
                else "THOUSANDS"
                if key == "thousands"
                else "ONES"
            )
            # Thousand-scaled and comma-decimal reports exercise EUR conversion.
            stored_profit = (
                None
                if profit is None
                else str(profit / 1000).replace(".", ",")
                if scale == "THOUSANDS"
                else str(profit)
            )
            add_report(key, year, turnover, employees, stored_profit, scale=scale)
        # A raw revision/consolidated report must not rescue a chosen missing,
        # negative or zero profit. Only index-selected filing IDs qualify.
        add_report(key, 2025, 999999, 99, "999999", selected=False)
    cte = f"""WITH discovery_companies(registration_number) AS (VALUES {",".join(companies)}),
        discovery_financials(company_number,year,source_id,turnover,employees) AS (VALUES {",".join(finance)}),
        reports(company_number,year,source_id,metadata,income) AS (VALUES {",".join(reports)}),
        financial_reports AS (SELECT *, '{{}}'::jsonb AS balance FROM reports)"""
    return cte, params


@integration
def test_projection_selects_one_revision_before_scaling_all_metrics():
    query = f"""WITH revisions(company_number,source_id,kind,scale,profit) AS (VALUES
        ('selected','9','UGP','ONES','99'),
        ('selected','10','UGP','THOUSANDS','-1,5'),
        ('selected','11','UKGP','ONES','77'),
        ('unknown','1','individual','OTHER','0')),
        financial_reports AS (
            SELECT company_number, 2025 AS year, source_id,
                jsonb_build_object('source_type',kind,'currency','EUR','employees','0',
                    'year_started_on','2025-01-01','year_ended_on','2025-12-31',
                    'rounded_to_nearest',scale) AS metadata,
                jsonb_build_object('income_after_income_taxes',profit,'net_turnover','2') AS income,
                jsonb_build_object('total_assets','3','equity','0') AS balance
            FROM revisions), projected AS ({filings.PROJECTION})
        SELECT company_number,source_id,turnover,employees,profit_after_tax,assets,equity
        FROM projected ORDER BY company_number"""
    with engine().connect() as conn:
        assert conn.execute(text(query)).all() == [
            ("selected", "10", 2000, 0, -1500, 3000, 0),
            ("unknown", "1", None, 0, None, None, None),
        ]


@integration
def test_all_signal_combinations_use_exact_periods_selected_filings_and_and_semantics():
    expected = {
        "profitable_3y": {
            "growing",
            "squeezed",
            "zero_base",
            "negative_base",
            "flat",
            "falling",
            "negative_staff",
            "thousands",
        },
        "turnover_growing": {
            "growing",
            "squeezed",
            "lost",
            "zero_profit",
            "unknown_profit",
            "unknown_scale",
            "zero_base",
            "negative_staff",
            "thousands",
        },
        "employees_growing": {
            "growing",
            "squeezed",
            "lost",
            "zero_profit",
            "unknown_profit",
            "unknown_scale",
            "zero_base",
            "negative_base",
            "thousands",
        },
        "margin_falling": {"squeezed", "lost", "zero_profit", "negative_staff", "thousands"},
    }
    cte, params = fixture_query()
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        for flags in itertools.product((False, True), repeat=4):
            enabled = [key for key, flag in zip(SIGNALS, flags) if flag]
            if not enabled:
                continue
            joins, predicates = growth_predicates(*flags, source=filings.LEGACY_SOURCE)
            query = f"""{cte} SELECT c.registration_number FROM discovery_companies c
                LEFT JOIN {filings.LEGACY_SOURCE} f ON f.company_number=c.registration_number AND f.year=:year
                {joins} WHERE {" AND ".join(f"({p})" for p in predicates)}"""
            actual = set(conn.execute(text(query), params).scalars())
            assert actual == set.intersection(*(expected[key] for key in enabled)), enabled


@integration
@pytest.mark.parametrize(
    "flags",
    [
        {"profitable_3y": True},
        {"turnover_growing": True},
        {"employees_growing": True},
        {"margin_falling": True},
        {
            "profitable_3y": True,
            "turnover_growing": True,
            "employees_growing": True,
            "margin_falling": True,
        },
    ],
)
def test_snapshot_results_independently_match_source_reports_and_pagination(flags):
    from atlas.core.domain import financial_view

    first = discovery.discover(discovery.DiscoveryFilters(year=2025, **flags), limit=5)
    second = discovery.discover(discovery.DiscoveryFilters(year=2025, **flags), limit=5, offset=5)
    assert first["items"] and second["items"]
    assert first["total"] == second["total"]
    assert not {r["registration_number"] for r in first["items"]} & {
        r["registration_number"] for r in second["items"]
    }
    assert first["growth_basis"]["profit_years"] == [2023, 2024, 2025]
    assert all(first["growth_filters"][key] is flags.get(key, False) for key in SIGNALS)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        for item in first["items"] + second["items"]:
            raw = (
                conn.execute(
                    text("""SELECT r.* FROM financial_reports r JOIN discovery_financials f
                ON f.company_number=r.company_number AND f.year=r.year AND f.source_id=r.source_id
                WHERE f.company_number=:reg AND f.year BETWEEN 2023 AND 2025 ORDER BY f.year"""),
                    {"reg": item["registration_number"]},
                )
                .mappings()
                .all()
            )
            reports = {row["year"]: financial_view(row) for row in raw}
            current, previous = reports[2025], reports[2024]
            for report in reports.values():
                assert report["type"] in ("UGP", "individual") and report["currency"] == "EUR"
                assert report["period_start"] == f"{report['year']}-01-01"
                assert report["period_end"] == f"{report['year']}-12-31"
            if flags.get("profitable_3y"):
                assert all(reports[y]["profit_after_tax"] > 0 for y in (2023, 2024, 2025))
            if flags.get("turnover_growing") or flags.get("margin_falling"):
                assert current["turnover"] > previous["turnover"] >= 0
            if flags.get("employees_growing"):
                assert current["employees"] > previous["employees"] >= 0
            if flags.get("margin_falling"):
                assert previous["turnover"] > 0
                assert (
                    current["profit_after_tax"] / current["turnover"]
                    < previous["profit_after_tax"] / previous["turnover"]
                )
