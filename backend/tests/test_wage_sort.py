import os

import pytest
from fastapi.testclient import TestClient

from atlas import discovery, wage_index
from atlas.api import app
from atlas.wages import QUARTERLY_TAX


def record(period, employees=10, contributions=10.227):
    return ('company', QUARTERLY_TAX, {
        'Taksacijas_gads_ceturksnis': period,
        'Videjais_nodarbinato_personu_skaits_cilv': employees,
        'Taja_skaita_VSAOI_summa': contributions,
    })


def test_sort_value_uses_latest_period_not_highest_historical_salary():
    assert wage_index.sortable_estimate([record('2025-Q4', contributions=20.454), record('2026-Q1')]) == 1000


@pytest.mark.parametrize('latest', [record('2026-Q1', employees=2), record('2026-Q1', contributions=None)])
def test_latest_unavailable_salary_does_not_sort_on_an_older_available_value(latest):
    assert wage_index.sortable_estimate([record('2025-Q4'), latest]) is None


def test_conflicts_are_not_ranked_but_a_published_zero_is():
    assert wage_index.sortable_estimate([record('2026-Q1'), record('2026-Q1', employees=11)]) is None
    assert wage_index.sortable_estimate([record('2026-Q1', contributions=0)]) == 0
    assert wage_index.sortable_estimate([]) is None


def test_salary_sort_route_preserves_pagination_and_filters(monkeypatch):
    monkeypatch.setenv('ATLAS_PUBLIC_MODE', 'false')
    seen = []
    monkeypatch.setattr(discovery, 'discover', lambda *args: seen.append(args) or {'items': []})
    response = TestClient(app).get('/api/v1/discovery?sort=wage&year=2024&industry=6110&limit=10&offset=20')
    assert response.status_code == 200
    assert seen[0][2:4] == ('6110', 2024)
    assert seen[0][9:12] == ('wage', 10, 20)


@pytest.mark.skipif(os.getenv('ATLAS_INTEGRATION') != '1', reason='requires local salary sorting index')
def test_salary_order_matches_displayed_values_across_pages_and_all_results():
    from sqlalchemy import text

    from atlas.db import engine
    first = discovery.discover(year=2025, sort='wage', limit=25)
    second = discovery.discover(year=2025, sort='wage', limit=25, offset=25)
    rows = first['items'] + second['items']
    values = [r['wage_estimate']['estimated_monthly_gross_eur'] for r in rows]
    assert values == sorted(values, reverse=True)
    assert len({r['registration_number'] for r in rows}) == 50
    with engine().connect() as conn:
        expected = conn.execute(text('''SELECT c.registration_number FROM discovery_companies c
            LEFT JOIN discovery_wages w ON w.company_number=c.registration_number
            WHERE c.status='active' ORDER BY w.monthly_gross DESC NULLS LAST,c.registration_number LIMIT 50''')).scalars().all()
    assert [r['registration_number'] for r in rows] == expected
    filtered = discovery.discover(year=2024, industry='6110', sort='wage', limit=50)
    # Missing estimates must follow all available values, including published zero.
    last = float('inf')
    for row in filtered['items']:
        point = row['wage_estimate']
        current = point['estimated_monthly_gross_eur'] if point else None
        value = float('-inf') if current is None else current
        assert value <= last
        last = value
