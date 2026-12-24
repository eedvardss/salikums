"""Wage estimates remain explicit, period-consistent and privacy bounded."""

import os
from datetime import UTC, datetime

import pytest
from sqlalchemy import event, text

from atlas.companies import wages
from atlas.models import WageHistory

SNAPSHOT = "2026-09-20T00:00:00+00:00"
SOURCES = [
    {
        "name": wages.ANNUAL_TAX,
        "url": wages.SOURCE_URLS[wages.ANNUAL_TAX],
        "observed_at": "2026-09-19T00:00:00Z",
    },
    {
        "name": wages.QUARTERLY_TAX,
        "url": wages.SOURCE_URLS[wages.QUARTERLY_TAX],
        "observed_at": "2026-09-20T00:00:00Z",
    },
]


def annual(year=2024, employees=10, contributions="40.908"):
    return {
        "Taksacijas_gads": year,
        "Videjais_nodarbinato_personu_skaits_cilv": employees,
        "Taja_skaita_VSAOI": contributions,
    }


def quarter(year=2026, q=2, employees=10, contributions="10.227"):
    return {
        "Taksacijas_gads_ceturksnis": f"{year}. gada {q}. ceturksnis",
        "Videjais_nodarbinato_personu_skaits_cilv": employees,
        "Taja_skaita_VSAOI_summa": contributions,
    }


def history(annual_rows=(), quarter_rows=()):
    return wages.wage_history(annual_rows, quarter_rows, SNAPSHOT, SOURCES)


def test_same_period_formula_units_and_provenance():
    data = history([annual()], [quarter()])
    annual_point = next(p for p in data["history"] if p["period_kind"] == "annual")
    quarterly_point = data["latest"]
    assert annual_point["estimated_monthly_gross_eur"] == 1000
    assert annual_point["social_insurance_paid_eur"] == 40908
    assert annual_point["months"] == 12
    assert quarterly_point["estimated_monthly_gross_eur"] == 1000
    assert quarterly_point["social_insurance_paid_eur"] == 10227
    assert quarterly_point["months"] == 3
    assert quarterly_point["period_start"] == "2026-04-01"
    assert quarterly_point["period_end"] == "2026-06-30"
    assert quarterly_point["standard_contribution_rate"] == 0.3409
    assert quarterly_point["method"] == "vid_vsaoi_standard_rate"
    assert quarterly_point["source_url"] == SOURCES[1]["url"]
    assert quarterly_point["source_observed_at"] == SOURCES[1]["observed_at"]
    assert quarterly_point["snapshot_at"] == SNAPSHOT
    WageHistory.model_validate(data)


def test_unicode_grouping_whitespace_and_decimal_comma():
    point = history(quarter_rows=[quarter(employees="1\u00a0253", contributions="3\u202f518,87")])[
        "latest"
    ]
    assert point["employees"] == 1253
    assert point["social_insurance_paid_eur"] == 3518870
    assert point["estimated_monthly_gross_eur"] == 2746.02
    assert wages.numeric(" \t1 234\n") == 1234
    assert history(quarter_rows=[quarter(employees="3,5")])["latest"]["status"] == "estimated"


@pytest.mark.parametrize(
    "employees,status",
    [
        (None, "invalid_employees"),
        ("", "invalid_employees"),
        ("NaN", "invalid_employees"),
        ("Infinity", "invalid_employees"),
        (-1, "invalid_employees"),
        (0, "invalid_employees"),
        (1, "small_group"),
        (2.999, "small_group"),
        (3, "estimated"),
    ],
)
def test_employee_count_and_small_group_suppression(employees, status):
    point = history(quarter_rows=[quarter(employees=employees)])["latest"]
    assert point["status"] == status
    assert (point["estimated_monthly_gross_eur"] is not None) == (status == "estimated")


@pytest.mark.parametrize(
    "threshold,employees,status", [(5, 4, "small_group"), (5, 5, "estimated"), (1, 1, "estimated")]
)
def test_minimum_headcount_is_a_config_switch_with_default_three(
    monkeypatch, threshold, employees, status
):
    monkeypatch.delenv("ATLAS_WAGE_MIN_EMPLOYEES", raising=False)
    assert history(quarter_rows=[quarter(employees=2)])["latest"]["minimum_employees"] == 3
    monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", str(threshold))
    point = history(quarter_rows=[quarter(employees=employees)])["latest"]
    assert (point["status"], point["minimum_employees"]) == (status, threshold)


@pytest.mark.parametrize(
    "raw,minimum",
    [
        ("5", 5),
        ("5.0", 5),
        (" 7 ", 7),
        ("4.5", 5),
        ("0", 1),
        ("-3", 1),
        ("abc", 3),
        ("nan", 3),
        ("inf", 3),
        ("", 3),
    ],
)
def test_minimum_headcount_never_silently_weakens(monkeypatch, raw, minimum):
    from atlas.core.publication import wage_min_employees

    monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", raw)
    assert wage_min_employees() == minimum


@pytest.mark.parametrize(
    "contributions,status",
    [
        (None, "missing_contributions"),
        ("", "missing_contributions"),
        ("NaN", "missing_contributions"),
        ("Infinity", "missing_contributions"),
        ("-0.01", "negative_contributions"),
        ("0", "zero_contributions"),
        ("0.00", "zero_contributions"),
    ],
)
def test_contributions_unknown_negative_and_published_zero(contributions, status):
    point = history(quarter_rows=[quarter(contributions=contributions)])["latest"]
    assert point["status"] == status
    # Zero paid contributions with staff is not a 0 EUR wage: no estimate, but the published zero stays.
    assert point["estimated_monthly_gross_eur"] is None
    assert point["estimated_monthly_net_eur"] is None
    if status == "zero_contributions":
        assert point["social_insurance_paid_eur"] == 0
    WageHistory.model_validate(history(quarter_rows=[quarter(contributions=contributions)]))


@pytest.mark.parametrize(
    "contributions,status",
    [
        ("0.01", "imprecise_contributions"),
        ("0.49", "imprecise_contributions"),
        ("0.5", "estimated"),
        ("0.50", "estimated"),
    ],
)
def test_sums_within_vid_rounding_noise_get_no_estimate(contributions, status):
    # VID publishes thousands with two decimals: 0.01 is EUR 5-15, so 10 staff would show EUR 0.98 +-50%.
    point = history(quarter_rows=[quarter(contributions=contributions)])["latest"]
    assert point["status"] == status
    assert (point["estimated_monthly_gross_eur"] is None) == (status != "estimated")
    WageHistory.model_validate(history(quarter_rows=[quarter(contributions=contributions)]))


def test_small_group_point_does_not_carry_the_inputs_of_the_hidden_estimate():
    data = history(
        [annual(employees=1, contributions="4.2")],
        [quarter(employees=2, contributions="1.43"), quarter(q=1)],
    )
    for point in data["history"]:
        if point["status"] == "small_group":
            assert point["estimated_monthly_gross_eur"] is None
            # contributions / rate / employees / months would rebuild the hidden wage
            assert point["social_insurance_paid_eur"] is None
    assert {p["period"] for p in data["history"] if p["status"] == "small_group"} == {
        "2024",
        "2026-Q2",
    }
    estimated = next(p for p in data["history"] if p["period"] == "2026-Q1")
    assert estimated["social_insurance_paid_eur"] == 10227


def test_unsupported_year_never_uses_todays_rate():
    for year in [2022, 2027]:
        point = history([annual(year=year)])["latest"]
        assert point["status"] == "unsupported_year"
        assert point["estimated_monthly_gross_eur"] is None
        assert point["standard_contribution_rate"] is None
    assert history([annual(year=2023)])["latest"]["standard_contribution_rate"] == 0.3409


def test_latest_published_unavailable_point_never_falls_back_to_old_estimate():
    data = history(quarter_rows=[quarter(q=1), quarter(q=2, employees=2)])
    assert data["latest"]["period"] == "2026-Q2"
    assert data["latest"]["status"] == "small_group"
    assert data["latest"]["estimated_monthly_gross_eur"] is None
    assert data["latest"]["change_from"] == "2026-Q1"
    assert data["latest"]["change_amount_eur"] is None
    assert data["history"][1]["estimated_monthly_gross_eur"] == 1000


def test_only_adjacent_same_kind_periods_get_deltas():
    data = history(
        [annual(2023), annual(2024, contributions="49.0896")],
        [
            quarter(2025, 4),
            quarter(2026, 1, contributions="12.2724"),
            quarter(2026, 2, contributions="13.49964"),
        ],
    )
    points = {p["period"]: p for p in data["history"]}
    assert points["2024"]["change_from"] == "2023"
    assert points["2024"]["change_amount_eur"] == 200
    assert points["2024"]["change_percent"] == 20
    assert points["2026-Q1"]["change_from"] == "2025-Q4"
    assert points["2026-Q1"]["change_amount_eur"] == 200
    assert points["2026-Q1"]["change_percent"] == 20
    assert points["2026-Q2"]["change_amount_eur"] == 120
    assert points["2026-Q2"]["change_percent"] == 10
    # A missing quarter is not bridged by the preceding annual period or Q4.
    gap = history([annual(2025)], [quarter(2025, 4), quarter(2026, 2)])["latest"]
    assert gap["change_from"] is None
    assert gap["change_amount_eur"] is None
    assert gap["change_percent"] is None


def test_zero_contribution_baseline_has_no_estimate_so_no_change():
    point = history(quarter_rows=[quarter(q=1, contributions="0"), quarter(q=2)])["latest"]
    assert point["change_from"] == "2026-Q1"
    assert point["change_amount_eur"] is None
    assert point["change_percent"] is None


def test_no_cross_kind_delta_and_quarter_wins_matching_period_end():
    data = history([annual(2025)], [quarter(2025, 4)])
    assert data["latest"]["period"] == "2025-Q4"
    assert all(p["change_from"] is None for p in data["history"])
    assert history([annual(2025)], [quarter(2025, 3)])["latest"]["period"] == "2025"


def test_duplicate_identical_inputs_do_not_duplicate_history_or_deltas():
    data = history(
        quarter_rows=[
            quarter(q=1),
            quarter(q=2),
            quarter(q=2, employees="10", contributions="10,227"),
        ]
    )
    assert len(data["history"]) == 2
    assert data["latest"]["status"] == "estimated"
    assert data["latest"]["change_amount_eur"] == 0


def test_conflicting_occurrences_are_unavailable_not_guessed_revisions():
    data = history(quarter_rows=[quarter(q=1), quarter(q=2), quarter(q=2, employees=11)])
    assert data["latest"]["period"] == "2026-Q2"
    assert data["latest"]["status"] == "conflicting_records"
    assert data["latest"]["estimated_monthly_gross_eur"] is None
    assert data["latest"]["employees"] is None
    assert data["latest"]["social_insurance_paid_eur"] is None
    assert data["latest"]["change_percent"] is None


def test_invalid_periods_are_counted_without_inventing_dates():
    data = history([annual(year="bad")], [quarter(q=5)])
    assert data["latest"] is None
    assert data["history"] == []
    assert data["invalid_period_records"] == 2
    assert wages.parse_period("2026-Q2", "quarter") == (2026, 2)
    assert wages.parse_period("2026. gada 0. ceturksnis", "quarter") is None
    assert wages.parse_period("2026-01-01", "annual") is None


def test_empty_input_and_empty_batch_need_no_database():
    assert history() == {"latest": None, "history": [], "invalid_period_records": 0}
    assert wages.latest_for_companies(None, [], SNAPSHOT) == {}


@pytest.mark.parametrize(
    "year,gross,net",
    [
        # 2023-2024: 10.5 % VSAOI, EUR 500 minimum, 20 % up to EUR 1 667 a month then 23 %.
        (2023, 1000, 816.00),  # 1000 - 105 - 79 (20 % of 1000-105-500)
        (2024, 2000, 1532.00),  # base 1290 stays in the 20 % band
        (2024, 3000, 2232.46),  # base 2185: 1667*20 % + 518*23 %
        # 2025: single 25.5 % rate, fixed EUR 510. 1441 is VID's own 2025 example (1154.62 net with one
        # dependant, i.e. relief 250); without dependants the tax is 25.5 % of 779.69.
        (2025, 1441, 1090.87),
        (2025, 3000, 2130.38),
        (2025, 10000, 6893.63),  # VSAOI capped at 105 300 a year, still under the 33 % limit
        (2025, 15000, 10259.10),  # base above 105 300: the part above is taxed at 33 %
        # 2026: fixed EUR 550 minimum.
        (2026, 1441, 1101.07),
        (2026, 2000, 1473.80),
        (2026, 500, 447.50),  # the minimum exceeds the taxable base: no income tax
        (2026, 0, 0.0),
    ],
)
def test_net_estimate_uses_each_years_own_rules(year, gross, net):
    assert wages.net_from_gross(gross, year) == net


def test_net_estimate_is_unavailable_for_unreviewed_years_and_missing_gross():
    assert wages.net_from_gross(1000, 2022) is None
    assert wages.net_from_gross(1000, 2027) is None
    assert wages.net_from_gross(None, 2025) is None
    assert set(wages.NET_RULES) == set(wages.STANDARD_RATES)
    # Same pay, different year: a past period never uses today's rules.
    assert wages.net_from_gross(2000, 2024) != wages.net_from_gross(2000, 2026)


def test_points_carry_net_beside_gross_with_its_rules_and_respect_suppression():
    data = history(
        [annual(2024), annual(2025, contributions="40.908")], [quarter(), quarter(q=1, employees=2)]
    )
    points = {p["period"]: p for p in data["history"]}
    assert points["2024"]["estimated_monthly_gross_eur"] == 1000
    assert points["2024"]["estimated_monthly_net_eur"] == 816.00
    assert points["2025"]["estimated_monthly_net_eur"] == wages.net_from_gross(1000, 2025)
    assert points["2026-Q2"]["estimated_monthly_net_eur"] == wages.net_from_gross(1000, 2026)
    rules = points["2024"]["net_rules"]
    assert (rules["employee_insurance_rate"], rules["non_taxable_minimum_eur"]) == (0.105, 500)
    assert rules["differentiated_minimum_applied"] is True
    assert points["2025"]["net_rules"]["differentiated_minimum_applied"] is False
    assert [b["rate"] for b in points["2025"]["net_rules"]["income_tax_brackets"]] == [0.255, 0.33]
    # "<3 employees" hides the net exactly like the gross estimate.
    suppressed = points["2026-Q1"]
    assert suppressed["status"] == "small_group"
    assert suppressed["estimated_monthly_net_eur"] is None
    WageHistory.model_validate(data)


def test_net_follows_the_minimum_headcount_switch(monkeypatch):
    monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", "5")
    point = history(quarter_rows=[quarter(employees=4)])["latest"]
    assert (point["status"], point["estimated_monthly_net_eur"]) == ("small_group", None)
    point = history(quarter_rows=[quarter(employees=5, contributions="5.1135")])["latest"]
    assert point["estimated_monthly_net_eur"] == wages.net_from_gross(1000, 2026)


def test_unsupported_year_has_no_net_or_rules():
    point = history([annual(year=2027)])["latest"]
    assert (point["estimated_monthly_net_eur"], point["net_rules"]) == (None, None)


@pytest.mark.skipif(os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local snapshot")
def test_real_profile_and_discovery_share_latest_vid_wage_snapshot():
    from atlas import services
    from atlas.companies import discovery
    from atlas.core.db import engine

    # Picked at run time: active companies with at least 50 employees in 2024 whose latest VID estimate is
    # in the discovery wage index and whose profile also has the directly preceding quarter.
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        candidates = conn.execute(
            text("""SELECT w.company_number,w.monthly_gross FROM discovery_wages w
            JOIN discovery_companies c ON c.registration_number=w.company_number AND c.status='active'
            JOIN discovery_financials f ON f.company_number=w.company_number AND f.year=2024 AND f.employees>=50
            WHERE w.monthly_gross>0 ORDER BY w.company_number LIMIT 40""")
        ).all()
    examples = []
    for reg, indexed in candidates:
        profile = services.get_company(reg)
        point = profile["wages"]["latest"]
        if point and point["change_amount_eur"] is not None and point["period_kind"] == "quarter":
            examples.append((reg, float(indexed), profile))
        if len(examples) == 3:
            break
    assert len(examples) == 3
    # One current VID period for every company, the one the discovery wage index was built for.
    assert len({profile["wages"]["latest"]["period"] for _, _, profile in examples}) == 1
    for reg, indexed, profile in examples:
        points = {p["period"]: p for p in profile["wages"]["history"]}
        point = profile["wages"]["latest"]
        current = point["estimated_monthly_gross_eur"]
        assert current == indexed
        year, quarter = map(int, point["period"].split("-Q"))
        expected_previous = f"{year}-Q{quarter - 1}" if quarter > 1 else f"{year - 1}-Q4"
        assert point["change_from"] == expected_previous
        previous = points[expected_previous]["estimated_monthly_gross_eur"]
        assert point["change_amount_eur"] == round(current - previous, 2)
        # Selecting a UR financial year does not relabel newer VID wage data.
        result = discovery.discover(discovery.DiscoveryFilters(q=reg, year=2024), limit=10)
        assert result["year"] == 2024
        assert result["items"][0]["registration_number"] == reg
        assert result["items"][0]["wage_estimate"] == point
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        at = datetime(2026, 9, 20, tzinfo=UTC).isoformat()
        rows = (
            conn.execute(
                text(
                    "SELECT registration_number FROM discovery_companies ORDER BY registration_number LIMIT 50"
                )
            )
            .scalars()
            .all()
        )
        statements = []

        def collect(conn, cursor, statement, params, context, executemany):
            statements.append(statement)

        event.listen(conn, "before_cursor_execute", collect)
        try:
            batch = wages.latest_for_companies(conn, rows, at)
        finally:
            event.remove(conn, "before_cursor_execute", collect)
        assert len(statements) == 1
        assert set(batch) == set(rows)
        assert any(value is None for value in batch.values())


def test_profile_reads_the_annual_tax_row_discovery_reads():
    """Same year twice: the last source occurrence wins in both; an unknown year sorts last."""
    first = {"Taksacijas_gads": 2024, "Pamatdarbibas_NACE_kods": "6201"}
    second = {"Taksacijas_gads": 2024, "Pamatdarbibas_NACE_kods": "6202"}
    older = {"Taksacijas_gads": 2023, "Pamatdarbibas_NACE_kods": "0111"}
    unknown = {"Taksacijas_gads": None, "Pamatdarbibas_NACE_kods": "9999"}
    # Rows arrive in source_id order, as get_company reads them.
    ordered = wages.annual_tax_newest_first([older, unknown, first, second])
    assert ordered == [second, first, older, unknown]


@pytest.mark.skipif(os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local database")
def test_annual_tax_order_matches_discovery_latest_tax_sql():
    import json

    from atlas.companies.discovery import LATEST_TAX
    from atlas.core.db import engine

    rows = [
        ("1", {"Taksacijas_gads": 2023}),
        ("2", {"Taksacijas_gads": None}),
        ("3", {"Taksacijas_gads": 2024, "n": "a"}),
        ("4", {"Taksacijas_gads": 2024, "n": "b"}),
    ]
    values = ",".join(
        f"('X','{wages.ANNUAL_TAX}','{sid}','{json.dumps(d)}'::jsonb)" for sid, d in rows
    )
    sql = LATEST_TAX.replace(
        "FROM source_records",
        f"FROM (VALUES {values}) AS v(company_number,table_name,source_id,data)",
    )
    with engine().connect() as conn:
        picked = conn.execute(text(sql)).mappings().one()["data"]
    assert picked == wages.annual_tax_newest_first([d for _, d in rows])[0] == rows[3][1]


@pytest.mark.parametrize(
    "employees,withheld",
    [("1", True), ("2", True), ("0", True), ("", True), ("3", False), ("26", False)],
)
def test_small_staff_pay_taxes_are_withheld_from_raw_tax_rows(employees, withheld):
    row = {
        "Taksacijas_gads_ceturksnis": "2026. gada 2. ceturksnis",
        "Videjais_nodarbinato_personu_skaits_cilv": employees,
        "Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR": "1.20",
        "Taja_skaita_IIN_summa": "0.18",
        "Taja_skaita_VSAOI_summa": "0.41",
        "Taja_skaita_PVN_iemaksa": "0.30",
    }
    out = wages.withhold_small_group_pay_taxes(row)
    assert ("Taja_skaita_VSAOI_summa" in out and "Taja_skaita_IIN_summa" in out) == (not withheld)
    assert out.get("pay_taxes_withheld", False) == withheld
    # Total tax, VAT and the headcount stay; the source row itself is never changed.
    assert (
        out["Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR"] == "1.20"
        and out["Taja_skaita_PVN_iemaksa"] == "0.30"
    )
    assert row["Taja_skaita_VSAOI_summa"] == "0.41"


def test_withheld_annual_row_still_reports_small_group_not_missing_contributions():
    rows = [
        wages.withhold_small_group_pay_taxes(
            {
                "Taksacijas_gads": "2024",
                "Videjais_nodarbinato_personu_skaits_cilv": "1",
                "Taja_skaita_VSAOI": "4.2",
                "Taja_skaita_IIN": "1.1",
            }
        )
    ]
    point = history(annual_rows=rows)["latest"]
    assert point["status"] == "small_group" and point["social_insurance_paid_eur"] is None
