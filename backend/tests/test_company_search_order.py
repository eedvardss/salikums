"""Exercise PostgreSQL ranking and pagination without changing public records."""

import os
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from atlas import services
from atlas.core.db import engine


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_active_companies_precede_inactive_exact_matches_across_pages(monkeypatch):
    with engine().begin() as conn:
        conn.execute(
            text("""CREATE TEMP TABLE companies (
            registration_number text, name text, status text, address text,
            registered_on date, search_name text, data jsonb
        ) ON COMMIT DROP""")
        )
        conn.execute(
            text("""INSERT INTO companies
            (registration_number, name, status, search_name, data) VALUES
            ('10000000001', 'Alpha Growth', 'active', 'alpha growth', '{"name_in_quotes":"Alpha Growth"}'),
            ('10000000002', 'Alpha', 'inactive', 'alpha', '{"name_in_quotes":"Alpha"}'),
            ('10000000003', 'Alpha', 'active', 'alpha', '{"name_in_quotes":"Alpha"}'),
            ('10000000004', 'Alpha Legacy', 'inactive', 'alpha legacy', '{"name_in_quotes":"Alpha Legacy"}'),
            ('10000000005', 'Alpha Branch', 'active', 'alpha branch', '{"name_in_quotes":"Alpha Branch"}')
        """)
        )
        monkeypatch.setattr(
            services, "engine", lambda: SimpleNamespace(connect=lambda: nullcontext(conn))
        )
        result = services.search_companies("Alpha")
        assert result["total"] == 5
        assert [row["status"] for row in result["items"]] == ["active"] * 3 + ["inactive"] * 2
        assert result["items"][0]["registration_number"] == "10000000003"
        assert result["items"][3]["registration_number"] == "10000000002"
        pages = [services.search_companies("Alpha", limit=2, offset=offset) for offset in (0, 2, 4)]
        assert [row for page in pages for row in page["items"]] == result["items"]
        exact = services.search_companies("10000000002")
        assert [row["registration_number"] for row in exact["items"]] == ["10000000002"]


def test_formatted_and_vat_numbers_search_the_exact_registration_number(monkeypatch):
    """'LV40003900008' or '4000 390 0008' is the number screening also accepts (invariant audit REG-7)."""
    seen = []

    class Conn:
        def execute(self, statement, params):
            seen.append(params)
            return SimpleNamespace(scalar_one=lambda: 0, mappings=list)

    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
    monkeypatch.setattr(
        services, "engine", lambda: SimpleNamespace(connect=lambda: nullcontext(Conn()))
    )
    for query in ("LV40003900008", "lv 4000 390 0008", "4000-390-0008", "４０００３９００００８"):
        seen.clear()
        services.search_companies(query)
        assert seen[0]["exact"] == "40003900008"
    # Non-ASCII digits never become a registration-number prefix (and are never fuzzed as a name).
    assert "reg_prefix" not in services._exact_condition("٤" * 11)
    assert not services._may_be_a_typo("٤" * 11)


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_a_typo_falls_back_to_the_most_similar_names_and_says_so(monkeypatch):
    with engine().begin() as conn:
        # Repeated statements would be server-prepared against the temp table and break the next
        # test that reuses this pooled connection on the real one.
        monkeypatch.setattr(conn.connection.dbapi_connection, "prepare_threshold", None)
        conn.execute(
            text("""CREATE TEMP TABLE companies (
            registration_number text, name text, status text, address text,
            registered_on date, search_name text, data jsonb
        ) ON COMMIT DROP""")
        )
        conn.execute(
            text("""INSERT INTO companies
            (registration_number, name, status, search_name, data) VALUES
            ('10000000011', 'Akciju sabiedrība "Paraugenergo"', 'active', 'akciju sabiedriba "paraugenergo"', '{}'),
            ('10000000012', 'Paraugenergo sporta klubs', 'inactive', 'paraugenergo sporta klubs', '{}'),
            ('10000000013', 'Zvejnieku kooperatīvs', 'active', 'zvejnieku kooperativs', '{}')
        """)
        )
        monkeypatch.setattr(
            services, "engine", lambda: SimpleNamespace(connect=lambda: nullcontext(conn))
        )
        exact = services.search_companies("paraugenergo")
        assert exact["match"] == "exact" and exact["total"] == 2
        typo = services.search_companies("paraugenergp")
        assert typo["match"] == "similar"
        assert [row["registration_number"] for row in typo["items"]] == [
            "10000000011",
            "10000000012",
        ]
        assert services.search_companies("zzzzqqqq") == {
            **services.search_companies("zzzzqqqq"),
            "total": 0,
            "items": [],
        }
        # Numbers and very short queries are never fuzzed.
        assert services.search_companies("10000000019")["match"] == "exact"
        assert services.search_companies("par")["match"] == "exact"


def test_only_a_digits_query_adds_the_number_prefix_branch():
    assert "reg_prefix" in services._exact_condition("4000390")
    assert "reg_prefix" not in services._exact_condition("paraugenergo")
    assert not services._may_be_a_typo("LV40003900008") and not services._may_be_a_typo("400 030")
    assert services._may_be_a_typo("paraugbnk") and not services._may_be_a_typo("abc")
