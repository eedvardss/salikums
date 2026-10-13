"""Exercise PostgreSQL ranking and pagination without changing public records."""
import os
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from atlas import services
from atlas.db import engine


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_active_companies_precede_inactive_exact_matches_across_pages(monkeypatch):
    with engine().begin() as conn:
        conn.execute(text("""CREATE TEMP TABLE companies (
            registration_number text, name text, status text, address text,
            registered_on date, search_name text, data jsonb
        ) ON COMMIT DROP"""))
        conn.execute(text("""INSERT INTO companies
            (registration_number, name, status, search_name, data) VALUES
            ('10000000001', 'Alpha Growth', 'active', 'alpha growth', '{"name_in_quotes":"Alpha Growth"}'),
            ('10000000002', 'Alpha', 'inactive', 'alpha', '{"name_in_quotes":"Alpha"}'),
            ('10000000003', 'Alpha', 'active', 'alpha', '{"name_in_quotes":"Alpha"}'),
            ('10000000004', 'Alpha Legacy', 'inactive', 'alpha legacy', '{"name_in_quotes":"Alpha Legacy"}'),
            ('10000000005', 'Alpha Branch', 'active', 'alpha branch', '{"name_in_quotes":"Alpha Branch"}')
        """))
        monkeypatch.setattr(services, "engine", lambda: SimpleNamespace(connect=lambda: nullcontext(conn)))
        result = services.search_companies("Alpha")
        assert result["total"] == 5
        assert [row["status"] for row in result["items"]] == ["active"] * 3 + ["inactive"] * 2
        assert result["items"][0]["registration_number"] == "10000000003"
        assert result["items"][3]["registration_number"] == "10000000002"
        pages = [services.search_companies("Alpha", limit=2, offset=offset) for offset in (0, 2, 4)]
        assert [row for page in pages for row in page["items"]] == result["items"]
        exact = services.search_companies("10000000002")
        assert [row["registration_number"] for row in exact["items"]] == ["10000000002"]
