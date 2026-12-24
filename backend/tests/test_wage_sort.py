import os

import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.companies import discovery, wage_index
from atlas.companies.wages import QUARTERLY_TAX


def record(period, employees=10, contributions=10.227):
    return (
        "company",
        QUARTERLY_TAX,
        {
            "Taksacijas_gads_ceturksnis": period,
            "Videjais_nodarbinato_personu_skaits_cilv": employees,
            "Taja_skaita_VSAOI_summa": contributions,
        },
    )


def test_sort_value_uses_latest_period_not_highest_historical_salary():
    assert (
        wage_index.sortable_estimate([record("2025-Q4", contributions=20.454), record("2026-Q1")])
        == 1000
    )


@pytest.mark.parametrize(
    "latest", [record("2026-Q1", employees=2), record("2026-Q1", contributions=None)]
)
def test_latest_unavailable_salary_does_not_sort_on_an_older_available_value(latest):
    assert wage_index.sortable_estimate([record("2025-Q4"), latest]) is None


def test_conflicts_and_zero_contributions_are_not_ranked():
    assert (
        wage_index.sortable_estimate([record("2026-Q1"), record("2026-Q1", employees=11)]) is None
    )
    # Zero paid contributions with staff is not a wage of 0 EUR.
    assert wage_index.sortable_estimate([record("2026-Q1", contributions=0)]) is None
    assert wage_index.sortable_estimate([]) is None


def test_sort_compares_one_period_only():
    """An older latest quarter or an annual figure is not ranked against the newest quarter."""
    assert (
        wage_index.newest_period(
            [2023, 2024],
            ["2025. gada 4. ceturksnis", "2026. gada 2. ceturksnis", "2026. gada 1. ceturksnis"],
        )
        == "2026-Q2"
    )
    # A quarter wins the shared end date of its year.
    assert wage_index.newest_period(["2024"], ["2024-Q4", "2024-Q3"]) == "2024-Q4"
    assert wage_index.newest_period(["2024"], []) == "2024"
    assert wage_index.newest_period([], ["garbage"]) is None
    stale = [record("2026-Q1")]
    assert wage_index.sortable_estimate(stale) == 1000
    assert wage_index.sortable_estimate(stale, "2026-Q2") is None
    assert wage_index.sortable_estimate([record("2026-Q1"), record("2026-Q2")], "2026-Q2") == 1000


class _StateConn:
    def __init__(self, applied):
        self.applied = applied

    def execute(self, statement, *args):
        sql = str(statement)
        result = type("Result", (), {})()
        result.scalar = lambda: "discovery_wage_state"
        result.first = lambda: None if self.applied is False else (self.applied,)
        assert "to_regclass" in sql or "min_employees" in sql
        return result


@pytest.mark.parametrize(
    "applied,minimum,ok",
    [
        ("3", "3", True),
        ("3", "5", False),
        (None, "3", False),
        (False, "3", False),
        ("5", "5", True),
    ],
)
def test_sort_index_is_ready_only_for_the_current_headcount_minimum(
    monkeypatch, applied, minimum, ok
):
    from fastapi import HTTPException

    monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", minimum)
    if ok:
        wage_index.ready(_StateConn(applied))
    else:
        with pytest.raises(HTTPException) as error:
            wage_index.ready(_StateConn(applied))
        assert error.value.status_code == 503


def test_salary_sort_route_preserves_pagination_and_filters(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    seen = []
    monkeypatch.setattr(
        discovery, "discover", lambda filters, **page: seen.append((filters, page)) or {"items": []}
    )
    response = TestClient(app).get(
        "/api/v1/discovery?sort=wage&year=2024&industry=6110&limit=10&offset=20"
    )
    assert response.status_code == 200
    filters, page = seen[0]
    assert filters.industry == "6110" and filters.year == 2024
    assert filters.sort == "wage" and page["limit"] == 10 and page["offset"] == 20


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local salary sorting index"
)
def test_salary_order_matches_displayed_values_across_pages_and_all_results():
    from sqlalchemy import text

    from atlas.core.db import engine

    first = discovery.discover(discovery.DiscoveryFilters(year=2025, sort="wage"), limit=25)
    second = discovery.discover(
        discovery.DiscoveryFilters(year=2025, sort="wage"), limit=25, offset=25
    )
    rows = first["items"] + second["items"]
    values = [r["wage_estimate"]["estimated_monthly_gross_eur"] for r in rows]
    assert values == sorted(values, reverse=True)
    assert len({r["registration_number"] for r in rows}) == 50
    with engine().connect() as conn:
        expected = (
            conn.execute(
                text("""SELECT c.registration_number FROM discovery_companies c
            LEFT JOIN discovery_wages w ON w.company_number=c.registration_number
            WHERE c.status='active' ORDER BY w.monthly_gross DESC NULLS LAST,c.registration_number LIMIT 50""")
            )
            .scalars()
            .all()
        )
    assert [r["registration_number"] for r in rows] == expected
    filtered = discovery.discover(
        discovery.DiscoveryFilters(year=2024, industry="6110", sort="wage"), limit=50
    )
    # Missing estimates must follow all available values, including published zero.
    last = float("inf")
    for row in filtered["items"]:
        point = row["wage_estimate"]
        current = point["estimated_monthly_gross_eur"] if point else None
        value = float("-inf") if current is None else current
        assert value <= last
        last = value
