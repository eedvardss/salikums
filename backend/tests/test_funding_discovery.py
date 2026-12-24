"""Source mapping and read-only checks against the imported local snapshot."""

import os
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas.api import app
from atlas.companies import discovery
from atlas.core.db import engine
from atlas.core.domain import contains_pattern
from atlas.funding import projects, published_projects

client = TestClient(app)
integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Imported snapshot required"
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", None),
        (None, None),
        ("0", Decimal(0)),
        ("1 234,50", Decimal("1234.50")),
        ("-45.20", Decimal("-45.20")),
    ],
)
def test_source_amounts_preserve_zero_missing_and_reversals(raw, expected):
    assert projects.amount(raw) == expected


@pytest.mark.parametrize("raw", ["NaN", "Infinity", "unknown"])
def test_invalid_amounts_stop_import(raw):
    with pytest.raises(ValueError):
        projects.amount(raw)


@pytest.mark.parametrize(
    ("program", "total", "eu"),
    [
        ("2127", "ProjektaKopejasIzmaksas", "ProjektamPieskirtaisESFonduLidzfinansejums"),
        ("1420", "KopejaisFinansejums", "EsFonduLidzfinansejums"),
        ("af", "KopejaisFinansejums", "EsFonduLidzfinansejums"),
    ],
)
def test_project_source_fields_are_allowlisted(program, total, eu):
    row = {
        "ProjektaNumurs": "test/1",
        "ProjektaNosaukums": "Fixture project",
        total: "100,50",
        eu: "0",
        "PedejasDatuAtjauninasanasDatums": "2024-01-01",
        "contact_email": "private@example.invalid",
        "personal_identifier": "not-public",
    }
    data = projects.project_record(program, row, "2024-02-01T00:00:00+00:00")
    assert data["total_cost"] == 100.5 and data["eu_funding"] == 0
    assert data["updated_at"] == "2024-01-01"
    assert not {"contact_email", "personal_identifier"} & data.keys()
    assert data["id"] == projects.project_key(program, "test/1")
    assert projects.project_key("af", "test/1") != projects.project_key("2127", "test/1")


def test_future_source_date_is_preserved_but_not_used_as_freshness():
    row = {
        "ProjektaNumurs": "test/2",
        "ProjektaNosaukums": "Future metadata",
        "PedejasDatuAtjauninasanasDatums": "2099-01-01",
    }
    data = projects.project_record("af", row, "2024-02-01T00:00:00+00:00")
    assert data["source_updated_at"] == "2099-01-01" and data["updated_at"] is None
    assert data["eu_funding"] is None


def test_changed_source_schema_rejected(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text("wrong\nvalue\n")
    with pytest.raises(ValueError, match="Changed schema"):
        projects.read_rows(path, {"ProjektaNumurs"})


@pytest.mark.parametrize(
    "query",
    [
        "year=1800",
        "limit=1000",
        "offset=-1",
        "turnover_min=NaN",
        "industry=abc",
        "status=unknown",
        "sort=sql",
        "employees_min=-1",
        "turnover_min=50&turnover_max=10",
    ],
)
def test_discovery_invalid_input(query):
    assert client.get("/api/v1/discovery?" + query).status_code == 422


@pytest.mark.parametrize("query", ["company=123", "program=unknown", "role=owner", "limit=999"])
def test_funding_invalid_input(query):
    assert client.get("/api/v1/funding?" + query).status_code == 422


def test_search_wildcards_are_literals():
    assert contains_pattern("RĪGA_%") == r"%riga\_\%%"


@integration
def test_discovery_ranges_and_pagination():
    opts = discovery.options()
    assert opts["default_year"] in opts["years"]
    filtered = discovery.discover(
        discovery.DiscoveryFilters(
            year=opts["default_year"], turnover_min=1000000, employees_min=10
        ),
        limit=10,
    )
    assert filtered["items"]
    assert all(r["turnover"] >= 1000000 and r["employees"] >= 10 for r in filtered["items"])
    a = discovery.discover(limit=10)
    b = discovery.discover(limit=10, offset=10)
    assert a["total"] == b["total"]
    assert not {r["registration_number"] for r in a["items"]} & {
        r["registration_number"] for r in b["items"]
    }
    place = opts["places"][0]["municipality"]
    assert discovery.discover(discovery.DiscoveryFilters(location=place))["total"] > 0
    assert (
        discovery.discover(discovery.DiscoveryFilters(q="nonexistent-company-fixture-zzzz"))[
            "total"
        ]
        == 0
    )


@integration
def test_project_payment_totals_do_not_multiply_with_participants():
    with engine().connect() as c:
        bad = c.execute(
            text("""SELECT count(*) FROM funding_projects p JOIN
          (SELECT project_id,count(*) AS n,sum(amount) AS total,bool_and(amount IS NOT NULL) AS complete
           FROM funding_payments GROUP BY project_id) m ON m.project_id=p.id
          WHERE (p.data->>'payment_count')::int != m.n
          OR (m.complete AND (p.data->>'payments_total')::numeric IS DISTINCT FROM m.total)
          OR (NOT m.complete AND p.data->>'payments_total' IS NOT NULL)""")
        ).scalar_one()
        assert bad == 0
        reg = c.execute(
            text(
                "SELECT company_number FROM funding_participants GROUP BY company_number HAVING count(DISTINCT role)>1 ORDER BY company_number LIMIT 1"
            )
        ).scalar_one()
    results = published_projects.search(company=reg, limit=50)
    assert published_projects.search(q=reg)["total"] == results["total"]
    assert published_projects.search(q=reg)["matched_company"]["registration_number"] == reg
    assert len({r["id"] for r in results["items"]}) == len(results["items"])
    for role in ("recipient", "partner", "contractor"):
        subset = published_projects.search(company=reg, role=role)
        assert all(role in p["roles"] for p in subset["items"])
    project = published_projects.detail(results["items"][0]["id"], limit=2)
    assert len(project["payments"]["items"]) <= 2 and len(project["contracts"]["items"]) <= 2
    assert project["payment_count"] == project["payments"]["total"]


def test_overview_states_that_it_covers_only_projects_with_an_identified_participant():
    from atlas.funding import overview

    assert "reģistrācijas numur" in overview.NOTE
