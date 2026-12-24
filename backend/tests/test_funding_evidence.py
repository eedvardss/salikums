import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas.api import app
from atlas.companies import events
from atlas.core.db import engine
from atlas.funding import indicators, projects, published_projects

integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Imported snapshot required"
)


def test_indicator_projection_preserves_zero_missing_units_and_source():
    row = {
        "ProjektaNumurs": "fixture/1",
        "Nosaukums": "Fixture output",
        "PlanotaVertiba": "0",
        "SasniegtaVertiba": "3,5",
        "Mervieniba": "km",
        "RaditajaVeids": "Iznākuma",
        "contact_email": "private@example.invalid",
        "SasniegtaVertibaSievietem": "10",
    }
    result = indicators.indicator_record("2127", row, 1, "2026-09-30T00:00:00+00:00")
    assert result["planned"] == 0 and result["achieved"] == 3.5 and result["unit"] == "km"
    assert result["project_id"] == projects.project_key("2127", "fixture/1")
    assert not {"contact_email", "SasniegtaVertibaSievietem"} & result.keys()
    assert result["source_url"].endswith(indicators.RESOURCES["2127"])


def test_older_source_does_not_publish_achieved_values():
    row = {
        "ProjektaNumurs": "fixture/1",
        "Nosaukums": "Fixture output",
        "PlanotaVertiba": "5",
        "SasniegtaVertiba": "0",
        "Mervieniba": "km",
    }
    result = indicators.indicator_record("1420", row, 1, "2026-09-30T00:00:00+00:00")
    assert result["achieved"] is None and result["achieved_published"] is False
    newer = indicators.indicator_record(
        "2127", {**row, "SasniegtaVertiba": ""}, 1, "2026-09-30T00:00:00+00:00"
    )
    assert newer["achieved"] is None and newer["achieved_published"] is True


@pytest.mark.parametrize("value", ["NaN", "Infinity", "not a number"])
def test_invalid_indicator_values_stop_import(value):
    with pytest.raises(ValueError):
        indicators.indicator_record(
            "2127",
            {"ProjektaNumurs": "fixture", "Nosaukums": "label", "PlanotaVertiba": value},
            1,
            "2026-09-30",
        )


def test_funding_agreement_date_uses_its_explicit_source_field():
    result = projects.project_record(
        "2127",
        {
            "ProjektaNumurs": "fixture",
            "ProjektaNosaukums": "label",
            "LigumaNoslegsanasDatums": "2021-02-03",
        },
        "2026-09-30T00:00:00+00:00",
    )
    assert result["agreement_signed_on"] == "2021-02-03"
    assert result["start"] is None


def test_new_evidence_endpoints_keep_publication_gate(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    with TestClient(app) as client:
        for path in [
            "/api/v1/funding/fixture/trail",
            "/api/v1/funding/fixture/indicators",
            "/api/v1/companies/00000000001/before-after",
        ]:
            assert client.get(path).status_code == 503


@pytest.mark.parametrize("report_type", ["UGP", "UKGP", "individual", "consolidated", "legacy"])
def test_before_after_accepts_existing_report_type_aliases(monkeypatch, report_type):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    monkeypatch.setattr(events, "load", lambda registration_number, **kwargs: kwargs)
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/companies/00000000001/before-after", params={"report_type": report_type}
        )
    assert response.status_code == 200
    assert response.json()["report_type"] == report_type


@pytest.mark.parametrize(
    "url,allowed",
    [
        ("https://data.gov.lv/dati/source.csv", True),
        ("https://data.gov.lv:443/dati/source.csv", True),
        ("http://data.gov.lv/source.csv", False),
        ("https://data.gov.lv.example.invalid/source.csv", False),
        ("https://other.example.invalid/source.csv", False),
        ("https://name@data.gov.lv/source.csv", False),
        ("https://data.gov.lv:444/source.csv", False),
        ("https://data.gov.lv:bad/source.csv", False),
    ],
)
def test_indicator_downloads_remain_on_the_official_https_host(url, allowed):
    assert indicators.official_download_url(url) is allowed


def test_oversized_local_indicator_file_stops_before_parsing_or_database(tmp_path, monkeypatch):
    (tmp_path / "sources.json").write_text("{}", encoding="utf-8")
    with (tmp_path / "indicators_1420.csv").open("wb") as source:
        source.truncate(indicators.MAX_BYTES + 1)
    monkeypatch.setattr(
        indicators.psycopg,
        "connect",
        lambda *a, **kw: pytest.fail("Must preserve imported snapshot"),
    )
    with pytest.raises(ValueError, match="exceeds maximum size"):
        indicators.import_indicators(tmp_path)


@integration
def test_trail_payment_scope_participant_counts_and_pagination():
    with engine().connect() as conn:
        reference = conn.execute(
            text("""SELECT f.project_id FROM funding_participants f
            JOIN companies c ON c.registration_number=f.company_number
            GROUP BY f.project_id HAVING count(DISTINCT f.company_number)>4
            ORDER BY f.project_id LIMIT 1""")
        ).scalar_one()
        expected = conn.execute(
            text("""SELECT count(DISTINCT f.company_number) FROM funding_participants f
            JOIN companies c ON c.registration_number=f.company_number WHERE f.project_id=:id"""),
            {"id": reference},
        ).scalar_one()
    first = published_projects.trail(reference, 2, 0)
    second = published_projects.trail(reference, 2, 2)
    assert first["participants"]["total"] == expected == second["participants"]["total"]
    assert not {p["registration_number"] for p in first["participants"]["items"]} & {
        p["registration_number"] for p in second["participants"]["items"]
    }
    assert first["payments"]["payee_identified"] is False
    assert first["contracts"]["amounts_are_payments"] is False
    assert all(p["roles"] for p in first["participants"]["items"])


@integration
def test_imported_indicators_link_only_exact_existing_projects():
    with engine().connect() as conn:
        assert (
            conn.execute(
                text("""SELECT count(*) FROM funding_indicators i
            LEFT JOIN funding_projects p ON p.id=i.project_id WHERE p.id IS NULL""")
            ).scalar_one()
            == 0
        )
        reference = conn.execute(
            text(
                "SELECT project_id FROM funding_indicators GROUP BY project_id HAVING count(*)>2 ORDER BY project_id LIMIT 1"
            )
        ).scalar_one()
    first = indicators.load(reference, 2, 0)
    second = indicators.load(reference, 2, 2)
    assert first["available"] and first["total"] == second["total"]
    assert not {p["id"] for p in first["items"]} & {p["id"] for p in second["items"]}
