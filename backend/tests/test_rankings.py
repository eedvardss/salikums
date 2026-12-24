"""TOP rankings: rank/tie/coverage logic, municipality catalogue and parameter validation."""

import os
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from atlas import api
from atlas.companies import rankings

AT = datetime(2026, 9, 20, 19, 40, tzinfo=UTC)


def row(reg, value, **extra):
    return {"registration_number": reg, "value": None if value is None else Decimal(value), **extra}


def test_standard_competition_ranks():
    assert rankings.standard_ranks([10, 9, 9, 7]) == [1, 2, 2, 4]
    assert rankings.standard_ranks([5, 5, 5]) == [1, 1, 1]
    assert rankings.standard_ranks([3, 2, 1]) == [1, 2, 3]
    assert rankings.standard_ranks([0, -1, -1, -5]) == [1, 2, 2, 4]
    assert rankings.standard_ranks([]) == []


def test_ranked_items_marks_ties_and_a_tie_continuing_past_the_list():
    rows = [row("a", 10), row("b", 9), row("c", 9), row("d", 7), row("e", 7)]
    items, continues = rankings.ranked_items(rows, 4)
    assert [(i['registration_number'], i['rank'], i['tied']) for i in items] == [
        ('a', 1, False), ('b', 2, True), ('c', 2, True), ('d', 4, True)]  # fmt: skip
    assert continues is True
    items, continues = rankings.ranked_items(rows[:4], 4)
    assert items[-1]["tied"] is False and continues is False
    items, continues = rankings.ranked_items([row("a", 3), row("b", 2)], 1)
    assert items == [{**row("a", 3), "rank": 1, "tied": False}] and continues is False
    assert rankings.ranked_items([], 10) == ([], False)


def test_zero_is_a_value_and_ties_with_zero():
    items, _ = rankings.ranked_items([row("a", 1), row("b", 0), row("c", 0)], 10)
    assert [(i["rank"], i["tied"]) for i in items] == [(1, False), (2, True), (2, True)]


def test_shares_only_for_additive_metrics_with_a_positive_total():
    items = [row("a", 30), row("b", 10), row("c", -5)]
    shared = rankings.with_shares(items, Decimal(40), True)
    assert [i["share"] for i in shared] == [0.75, 0.25, None]
    assert all(i["share"] is None for i in rankings.with_shares(items, Decimal(40), False))
    assert all(i["share"] is None for i in rankings.with_shares(items, Decimal(0), True))
    assert all(i["share"] is None for i in rankings.with_shares(items, None, True))


def test_municipality_labels_come_from_register_addresses_only_when_they_agree():
    assert rankings.municipality_label("Ogres nov.") == "Ogres novads"
    assert rankings.municipality_label(" Rīga ") == "Rīga"
    assert rankings.municipality_label("") is None and rankings.municipality_label(None) is None
    rows = [
        {"municipality": "040", "segment": "Ogres nov.", "companies": 95, "active": 90},
        {"municipality": "040", "segment": "Rīga", "companies": 5, "active": 5},
        {"municipality": "010", "segment": "Rīga", "companies": 70, "active": 60},
        {"municipality": "010", "segment": "Mārupes nov.", "companies": 30, "active": 30},
        {"municipality": "04", "segment": "Broken", "companies": 3, "active": 3},
        {"municipality": "023", "segment": "Ādažu nov.", "companies": 10, "active": 9},
    ]
    catalogue = rankings.municipality_catalogue(rows)
    assert catalogue[0] == {'code': '023', 'name': 'Ādažu novads', 'companies': 10, 'active_companies': 9,
                            'label_agreement': 1.0}  # fmt: skip
    assert catalogue[1:] == [
        {
            "code": "040",
            "name": "Ogres novads",
            "companies": 100,
            "active_companies": 95,
            "label_agreement": 0.95,
        },
        # 70 % agreement is below the threshold: the code stays unnamed rather than guessed.
        {
            "code": "010",
            "name": None,
            "companies": 100,
            "active_companies": 90,
            "label_agreement": 0.7,
        },
    ]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("sales", None, "", "", "active", 10), "rādītājs"),
        (("turnover", 1800, "", "", "active", 10), "gads"),
        (("turnover", None, "12345", "", "active", 10), "NACE"),
        (("turnover", None, "6a", "", "active", 10), "NACE"),
        (("turnover", None, "", "39", "active", 10), "pašvaldības"),
        (("turnover", None, "", "", "inactive", 10), "statuss"),
        (("turnover", None, "", "", "active", 101), "100"),
        (("turnover", None, "", "", "active", 0), "100"),
    ],
)
def test_validation_rejects_bad_parameters(args, message):
    with pytest.raises(rankings.RankingError, match=message):
        rankings.validate(*args)


def test_validation_normalizes_dotted_nace_codes():
    assert rankings.validate("turnover", 2024, "62.01", "039", "all", 100) == ("6201", "039")


def test_cohort_predicates_use_nace_prefix_and_the_atvk_code():
    industry, municipality, status, value, params = rankings.cohort_sql(
        "profit_after_tax", "62", "039", "all", "a.code"
    )
    assert "LIKE :industry" in industry and params["industry"] == "62%"
    assert municipality.startswith("a.code LIKE :municipality") and params["municipality"] == "039%"
    assert status == "TRUE" and value == "f.profit_after_tax"
    industry, municipality, status, _, params = rankings.cohort_sql("turnover")
    assert (industry, municipality, status, params) == ("TRUE", "TRUE", "c.status='active'", {})


class Result:
    def __init__(self, rows=(), scalar=None):
        self.rows, self.value = list(rows), scalar

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None

    def scalar(self):
        return self.value

    def scalar_one(self):
        return self.value


CATALOGUE_ROWS = [
    {"municipality": "039", "segment": "Mārupes nov.", "companies": 98, "active": 90},
    {"municipality": "039", "segment": "Rīga", "companies": 2, "active": 2},
]


class Connection:
    def __init__(self, indexed=True, top=()):
        self.statements, self.indexed, self.top = [], indexed, list(top)

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split())
        self.statements.append((sql, params))
        if "pg_attribute" in sql and "discovery_financials" in sql:
            return Result(scalar=3 if self.indexed else 0)
        if "pg_attribute" in sql:
            return Result([(1,)] if self.indexed else [])
        if "SELECT imported_at FROM discovery_state" in sql:
            return Result(scalar=AT)
        if "split_part" in sql:
            return Result(CATALOGUE_ROWS)
        if "min(industry_year)" in sql:
            return Result([{"first": "2023", "last": "2024"}])
        if "AS with_report" in sql:
            return Result([{"cohort": 10, "with_report": 7, "ranked": 6, "total": Decimal(60)}])
        if "no_industry" in sql:
            return Result([{'no_industry': 4, 'no_industry_reported': 1, 'no_municipality': 3,
                            'no_municipality_reported': 1}])  # fmt: skip
        if "LIMIT :fetch" in sql:
            return Result(self.top[: params["fetch"]])
        if ":boundary" in sql:
            return Result(scalar=3)
        return self.year_results(sql)

    @staticmethod
    def year_results(sql):
        if "SELECT y.year" in sql:
            return Result(
                [(2024,), (2016,)]
                if "f.profit_after_tax IS NOT NULL" in sql
                else [(2024,), (2016,), (2015,)]
            )
        if "GROUP BY year" in sql:
            return Result(
                [
                    dict.fromkeys(rankings.METRICS, 1)
                    | {"year": year, "profit_after_tax": int(year >= 2016)}
                    for year in (2024, 2016, 2015)
                ]
            )
        return Result()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


def top_rows():
    base = {'name': 'Example', 'status': 'active', 'industry': '62.01', 'industry_year': '2024',
            'territory': 'Mārupe', 'report_id': '17'}  # fmt: skip
    return [row(reg, value, **base) for reg, value in [("1", 30), ("2", 20), ("3", 5), ("4", 5)]]


@pytest.fixture
def fake(monkeypatch):
    def install(**kwargs):
        conn = Connection(**kwargs)
        monkeypatch.setattr(
            rankings, "engine", lambda: type("Engine", (), {"connect": lambda self: conn})()
        )
        monkeypatch.setattr(rankings, "ready", lambda _conn: AT)
        monkeypatch.setattr(rankings, "default_year", lambda _conn: 2024)
        rankings._catalogue_cache.clear()
        return conn

    return install


def test_rank_reports_ranks_coverage_and_a_continuing_tie(fake):
    conn = fake(top=top_rows())
    result = rankings.rank("turnover", None, "62", "039", "active", 3)
    assert result["year"] == 2024 and result["municipality"] == {
        "code": "039",
        "name": "Mārupes novads",
    }
    assert result["industry"]["code"] == "62" and result["industry"]["name"]
    assert [(i['registration_number'], i['rank'], i['tied']) for i in result['items']] == [
        ('1', 1, False), ('2', 2, False), ('3', 3, True)]  # fmt: skip
    assert result["tie_continues"] is True and result["boundary_ties"] == 3
    assert [i["share"] for i in result["items"]] == [0.5, 1 / 3, 5 / 60]
    assert result['coverage'] == {
        'cohort': 10, 'with_report': 7, 'ranked': 6, 'without_report': 3, 'without_value': 1,
        'without_industry': {'companies': 4, 'with_report': 1},
        'without_municipality': {'companies': 3, 'with_report': 1},
    }  # fmt: skip
    assert result["ranking_method"] == "standard_competition"
    assert result["basis"]["municipality_code_source"] == "discovery_index"
    assert result["basis"]["classification_years"] == [2023, 2024]
    top_sql, top_params = next(s for s in conn.statements if "LIMIT :fetch" in s[0])
    assert top_params == {"industry": "62%", "municipality": "039%", "year": 2024, "fetch": 4}
    assert "c.municipality_code LIKE :municipality" in top_sql and "source_records" not in top_sql
    assert "ORDER BY f.turnover DESC NULLS LAST, c.registration_number" in top_sql
    assert not any("source_records" in sql for sql, _ in conn.statements)


def test_rank_without_the_derived_column_reads_the_same_tax_row(fake):
    conn = fake(indexed=False, top=top_rows()[:2])
    result = rankings.rank("profit_after_tax", 2023, "", "039", "all", 10)
    assert result["basis"]["municipality_code_source"] == "source_records"
    assert result["tie_continues"] is False and result["boundary_ties"] is None
    # Profit can be negative: no shares, no cohort total.
    assert result["cohort_total"] is None and all(i["share"] is None for i in result["items"])
    top_sql, _ = next(s for s in conn.statements if "LIMIT :fetch" in s[0])
    assert (
        "Juridiska_adrese_ATVK_kods" in top_sql
        and "a.municipality_code LIKE :municipality" in top_sql
    )
    assert "JOIN financial_reports r" in top_sql and "c.status='active'" not in top_sql
    assert not any(":boundary" in sql for sql, _ in conn.statements)


def test_unfiltered_fallback_ranking_skips_the_code_join_for_cohort_rows(fake):
    conn = fake(indexed=False)
    result = rankings.rank("employees", 2024, "", "", "active", 100)
    assert result["items"] == [] and result["municipality"] is None and result["industry"] is None
    stats_sql = next(sql for sql, _ in conn.statements if "AS with_report" in sql)
    gaps_sql = next(sql for sql, _ in conn.statements if "no_industry" in sql)
    assert "source_records" not in stats_sql and "source_records" in gaps_sql


def test_shares_divide_by_the_non_negative_cohort_sum(fake):
    """A negative turnover/assets value must not shrink the total and push shares above 100%."""
    conn = fake(top=top_rows())
    rankings.rank("turnover", 2024, "", "", "active", 3)
    stats_sql = next(sql for sql, _ in conn.statements if "AS with_report" in sql)
    assert "sum(f.turnover) FILTER (WHERE f.turnover >= 0) AS total" in stats_sql


@pytest.mark.parametrize("indexed", [True, False])
def test_each_metric_offers_only_years_it_can_rank(fake, monkeypatch, indexed):
    fake(indexed=indexed)
    monkeypatch.setattr(
        rankings,
        "options_for",
        lambda _conn: {
            "years": [2024, 2016, 2015],
            "default_year": 2024,
            "industries": [],
            "industry_classification": "NACE 2.1",
            "industry_source_url": "https://example.test",
        },
    )
    options = rankings.options()
    years = {m["key"]: m["years"] for m in options["metrics"]}
    assert years["profit_after_tax"] == [2024, 2016]
    assert years["turnover"] == years["assets"] == [2024, 2016, 2015]
    assert options["years"] == [2024, 2016, 2015] and "metric_years" not in options


@pytest.mark.skipif(os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local snapshot")
def test_real_shares_never_exceed_the_cohort_and_profit_years_have_values():
    # NACE 6499 has a company that reported a negative 2020 turnover; shares must still stay within 1.
    result = rankings.rank("turnover", 2020, "6499", "", "active", 100)
    assert sum(i["share"] or 0 for i in result["items"]) <= 1
    profit_years = next(
        m["years"] for m in rankings.options()["metrics"] if m["key"] == "profit_after_tax"
    )
    assert 2015 not in profit_years and 2016 in profit_years
    for year in profit_years:
        assert rankings.rank("profit_after_tax", year, limit=1)["coverage"]["ranked"] > 0


def test_unknown_municipality_is_rejected(fake):
    fake()
    with pytest.raises(rankings.RankingError, match="Nezināma"):
        rankings.rank("turnover", 2024, "", "999", "active", 10)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    return TestClient(api.app)


@pytest.mark.parametrize(
    'query',
    ['metric=sales', 'limit=101', 'limit=0', 'municipality=39', 'municipality=0390', 'industry=12345',
     'industry=6a', 'status=inactive', 'year=1800'],
)  # fmt: skip
def test_endpoint_validates_parameters_before_ranking(monkeypatch, client, query):
    monkeypatch.setattr(rankings, "rank", lambda *args: pytest.fail("rank called"))
    assert client.get("/api/v1/rankings?" + query).status_code == 422


def test_endpoint_forwards_parameters_and_maps_ranking_errors(monkeypatch, client):
    seen = []
    monkeypatch.setattr(rankings, "rank", lambda *args: seen.append(args) or {"items": []})
    query = "metric=profit_after_tax&year=2024&industry=62.01&municipality=039&status=all&limit=25"
    assert client.get("/api/v1/rankings?" + query).json() == {"items": []}
    assert client.get("/api/v1/rankings").status_code == 200
    assert seen == [
        ("profit_after_tax", 2024, "62.01", "039", "all", 25),
        ("turnover", None, "", "", "active", 100),
    ]

    def unknown(*_args):
        raise rankings.RankingError("Nezināma pašvaldība.")

    monkeypatch.setattr(rankings, "rank", unknown)
    response = client.get("/api/v1/rankings?municipality=999")
    assert response.status_code == 422 and response.json()["detail"] == "Nezināma pašvaldība."
