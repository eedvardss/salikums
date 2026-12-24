from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from atlas.companies.events import (
    annual_basis,
    choose_comparison,
    comparable_pair,
    contract_identity,
    event_record,
)


def report(financial_year, **changes):
    return {
        "id": str(financial_year),
        "year": financial_year,
        "period_start": f"{financial_year}-01-01",
        "period_end": f"{financial_year}-12-31",
        "type": "UGP",
        "currency": "EUR",
        "turnover": 100,
        "profit_after_tax": 10,
        "assets": 200,
        "employees": 5,
        **changes,
    }


def event(day="2020-06-15", identity="test-source-event"):
    return event_record(
        "project_start",
        identity,
        "Fixture project",
        day,
        "https://data.gov.lv/dati/dataset/fixture",
        "2026-09-30T00:00:00+00:00",
    )


def test_event_period_is_not_used_as_a_full_after_period():
    rows = [report(2019), report(2020, turnover=9000), report(2021, turnover=150)]
    pair = comparable_pair(rows, "2020-06-15")
    assert pair["before"]["year"] == 2019 and pair["after"]["year"] == 2021
    assert pair["metrics"][0]["delta"] == 50 and pair["metrics"][0]["change_percent"] == 50


def test_event_on_first_day_can_use_the_complete_following_year():
    pair = comparable_pair([report(2019), report(2020)], "2020-01-01")
    assert pair["after"]["year"] == 2020


@pytest.mark.parametrize(
    "changes",
    [
        {"type": "UKGP"},
        {"currency": "LVL"},
        {"period_start": "2021-04-01", "period_end": "2022-03-31"},
    ],
)
def test_reports_with_different_basis_are_not_compared(changes):
    assert comparable_pair([report(2019), report(2021, **changes)], "2020-06-15") is None


def test_matching_fiscal_years_are_supported_without_calendar_year_guessing():
    left = report(2020, period_start="2019-04-01", period_end="2020-03-31")
    right = report(2022, period_start="2021-04-01", period_end="2022-03-31")
    pair = comparable_pair([left, right], "2020-06-15")
    assert pair["before"]["period_end"] == "2020-03-31"
    assert pair["after"]["period_start"] == "2021-04-01"


@pytest.mark.parametrize(
    "changes",
    [
        {"period_start": None},
        {"period_end": None},
        {"period_start": "2020-07-01"},
        {"period_end": "2020-09-30"},
    ],
)
def test_partial_or_undated_reports_do_not_become_annual(changes):
    assert annual_basis(report(2020, **changes)) is None


def test_null_zero_and_negative_bases_keep_distinct_meaning():
    pair = comparable_pair(
        [
            report(2019, turnover=None, profit_after_tax=-10, employees=0),
            report(2021, turnover=0, profit_after_tax=10, employees=3),
        ],
        "2020-06-15",
    )
    metrics = {m["key"]: m for m in pair["metrics"]}
    assert metrics["turnover"]["before"] is None and metrics["turnover"]["after"] == 0
    assert metrics["turnover"]["delta"] is None
    assert (
        metrics["profit_after_tax"]["delta"] == 20
        and metrics["profit_after_tax"]["change_percent"] is None
    )
    assert metrics["employees"]["delta"] == 3 and metrics["employees"]["change_percent"] is None


def test_auto_selection_prefers_an_actual_event_with_comparable_reports():
    selected = event()
    latest_unusable = event("2025-01-01", "latest")
    data = choose_comparison([report(2019), report(2021)], [latest_unusable, selected])
    assert data["event"]["id"] == selected["id"] and data["comparison"] is not None


def test_no_source_event_does_not_invent_a_user_chosen_reference_year():
    data = choose_comparison([report(2019), report(2021)], [])
    assert data["mode"] == "awaiting_reference_year"
    assert data["reference_year"] is None and data["comparison"] is None
    manual = choose_comparison([report(2019), report(2021)], [], reference_year=2021)
    assert manual["mode"] == "reference_year" and manual["event"] is None
    assert manual["comparison"]["after"]["year"] == 2021


def test_year_values_from_raw_json_are_normalized():
    data = choose_comparison(
        [report(2019, year="2019"), report(2021, year="2021")], [], reference_year=2021
    )
    assert data["reference_years"] == [2021, 2019]
    assert data["comparison"]["years_apart"] == 2


def test_event_and_manual_reference_cannot_be_combined():
    with pytest.raises(HTTPException) as exc:
        choose_comparison([], [], event_id="unknown", reference_year=2020)
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as exc:
        choose_comparison([], [], event_id="unknown")
    assert exc.value.status_code == 404


def test_missing_invalid_or_unobserved_dates_are_not_events():
    assert event(None) is None and event("not a date") is None
    assert (
        event_record("project_start", "identity", "title", "2021-01-01", "source", "2020-12-31")
        is None
    )
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert event_record("project_start", "identity", "title", tomorrow, "source", tomorrow) is None


def test_reused_document_ids_in_different_lots_remain_separate():
    row = {
        "Iepirkuma_ID": "procurement",
        "Iepirkuma_dalas_nr": "1",
        "Pasutitaja_registracijas_numurs": "00000000001",
        "Uzvaretaja_registracijas_numurs": "00000000002",
        "Noslegta_liguma_dok_ID": "reused-id",
    }
    first = contract_identity("00000000002", "file:1", row)
    other_lot = contract_identity("00000000002", "file:2", {**row, "Iepirkuma_dalas_nr": "2"})
    assert first != other_lot
    assert contract_identity("00000000002", "file:1", {}) != contract_identity(
        "00000000002", "file:2", {}
    )


def test_a_natural_persons_code_never_feeds_the_event_identity():
    row = {
        "Iepirkuma_ID": "procurement",
        "Iepirkuma_dalas_nr": "1",
        "Pasutitaja_registracijas_numurs": "90000012345",
        "Uzvaretaja_registracijas_numurs": "010190-12345",
        "Noslegta_liguma_dok_ID": "doc",
    }
    identity = contract_identity("90000012345", "file:7", row)
    assert "010190" not in identity
    assert identity == contract_identity(
        "90000012345", "file:7", {**row, "Uzvaretaja_registracijas_numurs": "020202-54321"}
    )


@pytest.mark.skipif(
    not __import__("os").environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL"
)
def test_event_menu_draws_on_the_newest_signed_documents():
    """Read-only: a buyer with thousands of documents still shows its newest signing dates."""
    from sqlalchemy import text

    from atlas.companies import events
    from atlas.core.db import engine
    from atlas.procurement.documents import source_date

    with engine().connect() as conn:
        reg = conn.execute(
            text("""SELECT company_number FROM source_records
            WHERE table_name='eis_contracts' AND data->>'role'='Pasūtītājs'
            GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""")
        ).scalar_one()
        signed = (
            conn.execute(
                text("""SELECT data->>'Liguma_dok_noslegsanas_datums' FROM source_records
            WHERE company_number=:reg AND table_name='eis_contracts' AND data->>'role'='Pasūtītājs'
              AND trim(data->>'Pasutitaja_registracijas_numurs')=:reg"""),
                {"reg": reg},
            )
            .scalars()
            .all()
        )
    result = events.load(reg)
    assert result["candidate_limit_reached"]
    shown = {e["date"] for e in result["events"] if e["kind"] == "contract_document_signed"}
    newest = {d for d in map(source_date, signed) if d and d <= result["snapshot_at"][:10]}
    # Every signing date newer than the oldest one shown is in the menu: the window is chronological.
    assert {d for d in newest if d > min(shown)} <= shown
