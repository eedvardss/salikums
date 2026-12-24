"""Company-discovery CSV export: formatting rules, shared selection SQL and the API contract."""

import csv
import io
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from atlas import api
from atlas.companies import discovery, discovery_export
from atlas.companies.discovery_export import (
    COLUMNS,
    csv_date,
    csv_number,
    csv_text,
    export_row,
    selection_path,
)

AT = datetime(2026, 9, 20, 19, 40, tzinfo=UTC)
NO_FILTERS = dict.fromkeys(discovery_export.FILTERS)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        (Decimal(0), "0"),
        (Decimal("-0.0"), "0"),
        (Decimal("1221500.0"), "1221500"),
        (Decimal("12.50"), "12.5"),
        (Decimal(-3400), "-3400"),
        (1e15, "1000000000000000"),
        (27, "27"),
        (Decimal("NaN"), ""),
    ],
)
def test_numbers_are_plain_dot_decimals_and_unknown_stays_empty(value, expected):
    assert csv_number(value) == expected


def test_text_keeps_source_value_but_defuses_formula_cells():
    assert csv_text(None) == ""
    assert csv_text("Rīgas Ūdens") == "Rīgas Ūdens"
    for name in ("= gatavs", "+200", "- Paraugrlat", "@TST2020"):
        assert csv_text(name) == "'" + name


def test_dates_keep_iso_day_and_leave_unexpected_values_untouched():
    assert csv_date("2020-10-30 23:33:27.773") == "2020-10-30"
    assert csv_date(AT) == "2026-09-20"
    assert csv_date("nezināms") == "nezināms"
    assert csv_date(None) == ""


def test_selection_link_reproduces_filters_with_explicit_year():
    filters = {
        **NO_FILTERS,
        "location": "Rīga",
        "industry": "62",
        "q": "A & B",
        "turnover_min": 1e6,
    }
    signals = {"profitable_3y": True, "turnover_growing": False}
    assert (
        selection_path(filters, 2025, "all", "wage", signals)
        == "/companies?q=A%20%26%20B&location=Rīga&industry=62&turnover_min=1000000"
        "&year=2025&status=all&sort=wage&profitable_3y=true"
    )
    assert selection_path(NO_FILTERS, None, "active", "turnover", {}) == "/companies"


def source_row(**values):
    row = dict.fromkeys(
        ('name', 'status', 'address', 'municipality', 'registered_on', 'industry', 'industry_year',
         'report_id', 'report_created_at', 'turnover', 'employees'),
    )  # fmt: skip
    return {"registration_number": "40003000001", **row, **values}


CONTEXT = {
    "year": 2025,
    "snapshot_date": "2026-09-20",
    "financial_source_date": "2026-09-20",
    "selection": "/companies?year=2025",
}


def record(row, wage=None):
    return dict(zip(COLUMNS, export_row(row, wage, CONTEXT), strict=True))


def test_rows_preserve_unknown_and_zero_values():
    unknown = record(source_row(name="Bez pārskata", status="active"))
    assert unknown["turnover_eur"] == unknown["employees"] == unknown["report_id"] == ""
    assert unknown["wage_estimate_monthly_gross_eur"] == unknown["wage_status"] == ""
    assert (
        unknown["reporting_year"] == "2025"
        and "2025-01-01..2025-12-31" in unknown["financial_basis"]
    )
    assert unknown["profile_path"] == "/company/40003000001"
    zero = record(source_row(turnover=Decimal(0), employees=Decimal("0.0"), report_id="17"))
    assert (zero["turnover_eur"], zero["employees"], zero["report_id"]) == ("0", "0", "17")


def test_suppressed_wage_keeps_status_without_value():
    wage = {'status': 'small_group', 'estimated_monthly_gross_eur': None, 'period': '2026-Q2',
            'source_observed_at': '2026-09-20T19:39:13+00:00'}  # fmt: skip
    suppressed = record(source_row(), wage)
    assert suppressed["wage_estimate_monthly_gross_eur"] == ""
    assert (suppressed["wage_status"], suppressed["wage_period"]) == ("small_group", "2026-Q2")
    estimated = record(
        source_row(), {**wage, "status": "estimated", "estimated_monthly_gross_eur": 1151.24}
    )
    assert estimated["wage_estimate_monthly_gross_eur"] == "1151.24"
    assert estimated["wage_source_file_date"] == "2026-09-20"


class Result:
    def __init__(self, sql, rows, count):
        self.sql, self.rows, self.count = sql, rows, count

    def scalar_one(self):
        return self.count

    def scalar(self):
        return "2026-09-20T19:31:29+00:00"

    def mappings(self):
        return self

    def partitions(self, size):
        for start in range(0, len(self.rows), size):
            yield self.rows[start : start + size]

    def __iter__(self):
        return iter(self.rows)


class Connection:
    def __init__(self, rows, count):
        self.rows, self.count, self.statements, self.closed = rows, count, [], False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params, statement.get_execution_options()))
        return Result(sql, self.rows, self.count)

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def fake_database(monkeypatch, rows, count):
    conn = Connection(rows, count)
    engine = type("Engine", (), {"connect": lambda self: conn})()
    for module in (discovery, discovery_export):
        monkeypatch.setattr(module, "engine", lambda: engine)
    monkeypatch.setattr(discovery_export, "ready", lambda _conn: AT)
    monkeypatch.setattr(discovery, "ready", lambda _conn: AT)
    monkeypatch.setattr(
        discovery_export, "latest_for_companies", lambda _c, numbers, _at: dict.fromkeys(numbers)
    )
    monkeypatch.setattr(
        discovery, "latest_for_companies", lambda _c, numbers, _at: dict.fromkeys(numbers)
    )
    monkeypatch.setattr(discovery, "web_lookup", lambda _number: None)
    return conn


FILTERS = {'q': 'sia', 'location': 'Rīga', 'industry': '62.1', 'year': 2025, 'turnover_min': 10.0,
           'employees_max': 50.0, 'status': 'all', 'profitable_3y': True}  # fmt: skip


def test_export_counts_and_streams_with_the_list_selection(monkeypatch):
    rows = [
        source_row(registration_number=f"4000300000{i}", name=f"Uzņēmums {i}") for i in range(3)
    ]
    conn = fake_database(monkeypatch, rows, len(rows))
    discovery.discover(discovery.DiscoveryFilters(**FILTERS, sort="employees"), limit=25)
    list_count, list_rows = conn.statements[-2:]
    conn.statements.clear()
    conn.closed = False

    total, filename, chunks, close = discovery_export.export(
        discovery.DiscoveryFilters(**FILTERS, sort="employees")
    )
    timeout, _projection, count, _source_date = conn.statements
    assert "statement_timeout" in timeout[0]
    assert count[:2] == list_count[:2]
    assert total == 3 and filename == "uznemumu-atlase-2025-dati-2026-09-20.csv"
    assert not conn.closed

    body = "".join(chunks)
    stream_sql, stream_params, options = conn.statements[-1]
    assert (
        options["stream_results"] and stream_params["export_limit"] == discovery_export.EXPORT_LIMIT
    )
    list_where = list_rows[0].split("WHERE", 1)[1].split("ORDER BY")[0].strip()
    assert (
        list_where in stream_sql
        and "ORDER BY f.employees DESC NULLS LAST,c.registration_number" in stream_sql
    )
    assert body.startswith("﻿registration_number,name,")
    parsed = list(csv.DictReader(io.StringIO(body.removeprefix("﻿"))))
    assert [row["name"] for row in parsed] == ["Uzņēmums 0", "Uzņēmums 1", "Uzņēmums 2"]
    assert parsed[0]["selection"].startswith("/companies?q=sia&location=Rīga&industry=62.1")
    assert parsed[0]["financial_source_file_date"] == "2026-09-20"
    assert conn.closed
    close()


def test_export_refuses_a_selection_above_the_cap_without_truncating(monkeypatch):
    conn = fake_database(monkeypatch, [], discovery_export.EXPORT_LIMIT + 1)
    with pytest.raises(HTTPException) as refused:
        discovery_export.export(discovery.DiscoveryFilters(year=2025))
    assert refused.value.status_code == 422 and "50 000" in refused.value.detail
    assert conn.closed


def test_reversed_range_is_rejected_before_database_access(monkeypatch):
    monkeypatch.setattr(discovery_export, "engine", lambda: pytest.fail("database opened"))
    with pytest.raises(HTTPException) as rejected:
        discovery_export.export(
            discovery.DiscoveryFilters(year=2025, turnover_min=10, turnover_max=1)
        )
    assert rejected.value.status_code == 422


def test_csv_endpoint_forwards_the_list_parameters_and_streams(monkeypatch):
    seen, closed = [], []
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")

    def export(filters):
        seen.append(filters)
        return (
            2,
            "uznemumu-atlase-2025-dati-2026-09-20.csv",
            iter(["﻿a\r\n", "1\r\n"]),
            lambda: closed.append(1),
        )

    monkeypatch.setattr(discovery_export, "export", export)
    client = TestClient(api.app)
    response = client.get(
        "/api/v1/discovery.csv?year=2025&industry=62&status=all&sort=wage&profitable_3y=1"
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        response.headers["x-total-count"] == "2" and response.headers["cache-control"] == "no-store"
    )
    assert (
        'filename="uznemumu-atlase-2025-dati-2026-09-20.csv"'
        in response.headers["content-disposition"]
    )
    assert response.content.startswith(b"\xef\xbb\xbfa\r\n1")
    assert seen == [
        discovery.DiscoveryFilters(
            industry="62", year=2025, status="all", sort="wage", profitable_3y=True
        )
    ]
    assert closed == [1]


@pytest.mark.parametrize(
    "query",
    [
        "sort=random",
        "status=closed",
        "industry=abc",
        "turnover_min=-1",
        "year=1800",
        "profitable_3y=maybe",
    ],
)
def test_csv_endpoint_validates_like_the_list(monkeypatch, query):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    monkeypatch.setattr(discovery_export, "export", lambda filters: pytest.fail("export called"))
    assert TestClient(api.app).get("/api/v1/discovery.csv?" + query).status_code == 422


def test_csv_endpoint_is_unavailable_while_publication_is_disabled(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    response = TestClient(api.app).get("/api/v1/discovery.csv?q=private-query")
    assert response.status_code == 503 and "private-query" not in response.text
