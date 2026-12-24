import os

import pytest
from sqlalchemy import text

from atlas.companies.discovery import DiscoveryFilters, build_selection
from atlas.core.db import engine


class Pages:
    def __init__(self, known, full):
        self.known = known
        self.full = full
        self.calls = []

    def execute(self, query, params):
        self.calls.append((str(query), params))
        return self

    def mappings(self):
        return self.known if "IS NOT NULL" in self.calls[-1][0] else self.full


@pytest.mark.parametrize("sort", ["turnover", "employees"])
def test_full_index_page_needs_no_second_query(sort):
    pages = Pages(["a", "b"], [])
    selection = build_selection(pages, DiscoveryFilters(year=2025, sort=sort))
    assert selection.page(pages, 2, 4) == ["a", "b"]
    [(query, params)] = pages.calls
    assert f"f.{sort} IS NOT NULL" in query
    assert params["offset"] == 4 and params["limit"] == 2


def test_short_index_page_retries_at_the_original_offset():
    pages = Pages(["b"], ["b", "c"])
    selection = build_selection(pages, DiscoveryFilters(year=2025))
    assert selection.page(pages, 2, 1) == ["b", "c"]
    assert len(pages.calls) == 2
    assert pages.calls[0][1] == pages.calls[1][1]


@pytest.mark.parametrize(
    "filters",
    [{"industry": "62"}, {"sort": "name"}, {"turnover_min": 0}, {"employees_growing": True}],
)
def test_filtered_or_non_financial_pages_skip_the_probe(filters):
    pages = Pages([], ["a"])
    selection = build_selection(pages, DiscoveryFilters(year=2025, **filters))
    assert selection.page(pages, 2, 0) == ["a"]
    assert len(pages.calls) == 1


@pytest.mark.skipif(os.getenv("ATLAS_INTEGRATION") != "1", reason="requires PostgreSQL")
@pytest.mark.parametrize("sort", ["turnover", "employees"])
def test_index_page_matches_complete_outer_join_across_null_boundary(sort):
    fixture = """WITH discovery_companies(registration_number,status) AS (VALUES
        ('a','active'), ('b','active'), ('c','active'), ('d','active'), ('e','active'), ('f','inactive')),
        discovery_financials(company_number,year,source_id,turnover,employees) AS (VALUES
        ('a',2025,'1',0,2), ('c',2025,'2',0,NULL), ('d',2025,'3',NULL,0),
        ('e',2025,'4',-1,2), ('f',2025,'5',1,3), ('b',2024,'6',10,10)) """

    class FixtureConnection:
        def execute(self, query, params):
            return conn.execute(text(fixture + str(query)), params)

    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        pages = FixtureConnection()
        selection = build_selection(pages, DiscoveryFilters(year=2025, sort=sort))
        assert selection.count(pages) == 5
        rows = [row for offset in (0, 2, 4, 6) for row in selection.page(pages, 2, offset)]
        expected = ["a", "c", "e", "b", "d"] if sort == "turnover" else ["a", "e", "d", "b", "c"]
        assert [row["registration_number"] for row in rows] == expected
