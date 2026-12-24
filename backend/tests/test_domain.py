import itertools

from atlas.core.domain import (
    financial_view,
    latest_reports,
    number,
    person_node_id,
    public_record,
    report_type,
)


def report(
    id="1", year=2025, created="2026-01-01", type="UGP", scale="ONES", currency="EUR", profit=None
):
    return {
        "metadata": {
            "id": id,
            "year": year,
            "created_at": created,
            "source_type": type,
            "rounded_to_nearest": scale,
            "currency": currency,
            "employees": 7,
        },
        "income": {"net_turnover": 0, "net_income": profit},
        "balance": {"current_liabilities": 0},
        "cash_flow": {},
    }


def test_missing_and_zero_remain_distinct_and_unknown_total_stays_unknown():
    r = financial_view(report())
    assert r["turnover"] == 0
    assert r["profit"] is None
    assert r["liabilities"] is None


def test_scale_converts_money_but_not_employees_or_currency():
    r = financial_view(report(scale="THOUSANDS", currency="LVL", profit=-1.25))
    assert r["profit"] == -1250
    assert r["employees"] == 7
    assert r["currency"] == "LVL"


def test_latest_revision_and_consolidated_are_distinct():
    rows = [
        report("2", created="2026-02-01", profit=20),
        report("1", profit=10),
        report("3", type="UKGP", profit=30),
    ]
    result = [financial_view(r) for r in latest_reports(rows)]
    assert [(r["id"], r["profit"]) for r in result] == [("2", 20), ("3", 30)]


def test_periods_not_collapsed_and_older_schemas_have_type():
    a, b = report("1"), report("2")
    a["metadata"]["year_started_on"] = "2025-01-01"
    b["metadata"]["year_started_on"] = "2025-07-01"
    assert len(latest_reports([a, b])) == 2
    assert report_type({"source_schema": "DokUKGP2008v1"}) == "UKGP"


def test_identity_privacy_and_occurrences():
    r = {
        "id": "1",
        "name": "A B",
        "birth_date": "1990-01-01",
        "latvian_identity_number_masked": "private",
        "email": "private",
    }
    assert public_record(r) == {"id": "1", "name": "A B"}
    assert person_node_id("members", "123", r) != person_node_id("officers", "123", r)
    assert person_node_id("members", "123", r) != person_node_id("members", "456", r)


def test_decimal_parsing():
    assert number("482.28", 1000) == 482280
    assert number(" 1 204,50 ") == 1204.5
    assert number("") is None
    assert number("NaN") is None


def test_liabilities_include_provisions_and_no_unknown_scale_guess():
    r = report()
    r["balance"] = {
        "equity": 25,
        "total_equities": 100,
        "current_liabilities": 60,
        "non_current_liabilities": 10,
        "provisions": 5,
    }
    assert financial_view(r)["liabilities"] == 75
    r["metadata"]["rounded_to_nearest"] = "UNKNOWN"
    assert financial_view(r)["liabilities"] is None
    assert financial_view(r)["turnover"] is None


def test_latest_period_first_with_same_year_and_type():
    early, late = report("1"), report("2")
    early["metadata"]["year_ended_on"] = "2025-03-31"
    late["metadata"]["year_ended_on"] = "2025-12-31"
    assert [r["metadata"]["id"] for r in latest_reports([early, late])] == ["2", "1"]


def test_profit_measures_are_separate_scaled_and_missing_is_not_zero():
    row = report(scale="THOUSANDS", profit=100.973)
    row["income"].update(income_after_income_taxes=117.173, extra_dividends=16.2)
    result = financial_view(row)
    assert result["profit"] == 100973
    assert result["profit_after_tax"] == 117173
    assert result["extraordinary_dividends"] == 16200
    row["income"].pop("income_after_income_taxes")
    row["income"]["extra_dividends"] = 0
    assert financial_view(row)["profit_after_tax"] is None
    assert financial_view(row)["extraordinary_dividends"] == 0
    row["metadata"]["rounded_to_nearest"] = "UNKNOWN"
    assert financial_view(row)["extraordinary_dividends"] is None


def test_report_order_is_total_and_independent_of_database_row_order():
    # 40003900035, 2023: a full year and a 2023-11-10..2023-12-31 period share year and end date.
    full, short = report("1935155", year=2023), report("1782802", year=2023)
    eur, lvl = report("30", year=2013), report("31", year=2013)
    full["metadata"].update(year_started_on="2023-01-01", year_ended_on="2023-12-31")
    short["metadata"].update(year_started_on="2023-11-10", year_ended_on="2023-12-31")
    for r in (eur, lvl):
        r["metadata"].update(year_started_on="2013-01-01", year_ended_on="2013-12-31")
    lvl["metadata"]["currency"] = "LVL"
    rows = [full, short, eur, lvl]
    expected = [r["metadata"]["id"] for r in latest_reports(rows)]
    assert expected[:2] == ["1782802", "1935155"]
    for permutation in itertools.permutations(rows):
        assert [r["metadata"]["id"] for r in latest_reports(list(permutation))] == expected
