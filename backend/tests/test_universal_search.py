import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.companies import industry_catalogue
from atlas.companies import universal_search as search
from atlas.core.publication import PublicationUnavailable


@pytest.fixture(autouse=True)
def local_mode(monkeypatch):
    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)


def stub_sources(monkeypatch):
    calls = []

    def empty(q, limit=20, offset=0, **kwargs):
        calls.append((q, limit, offset))
        return {"items": [], "total": 0}

    for module, name in (
        (search.services, "search_companies"),
        (search.services, "search_person_directory"),
        (search.published_projects, "search"),
        (search.procurement_documents, "search"),
        (search, "addresses"),
        (search, "industries"),
    ):
        monkeypatch.setattr(module, name, empty)
    return calls


def test_short_query_does_not_query_sources(monkeypatch):
    calls = stub_sources(monkeypatch)
    assert search.search(" a ")["items"] == []
    assert not calls


def test_mixed_pagination_uses_each_category_offset_without_duplicate_identity(monkeypatch):
    calls = stub_sources(monkeypatch)
    monkeypatch.setattr(
        search.services,
        "search_companies",
        lambda q, limit, offset: {
            "items": [
                {"registration_number": str(i), "name": f"Company {i}"}
                for i in range(offset, min(9, offset + limit))
            ],
            "total": 9,
        },
    )
    first = search.search("company")
    second = search.search("company", offset=first["next_offset"])
    assert [r["id"] for r in first["items"]] == ["0", "1", "2", "3"]
    assert [r["id"] for r in second["items"]] == ["4", "5", "6", "7"]
    assert second["total"] == 9 and second["next_offset"] == 8
    assert ("company", 4, 4) in calls
    last = search.search("company", offset=8)
    assert last["next_offset"] is None
    assert last["items"][0]["id"] == "8"


def test_disabled_category_is_reported_not_counted_as_empty(monkeypatch):
    stub_sources(monkeypatch)

    def disabled(*args):
        raise PublicationUnavailable("person_publication")

    monkeypatch.setattr(search.services, "search_person_directory", disabled)
    response = search.search("person")
    assert response["unavailable"] == ["people"]
    assert response["counts"]["people"] is None
    with pytest.raises(PublicationUnavailable):
        search.search("person", "people")


def test_partial_mixed_search_stops_paging_until_sources_can_restart(monkeypatch):
    stub_sources(monkeypatch)
    monkeypatch.setattr(
        search.services,
        "search_companies",
        lambda *args: {
            "items": [{"registration_number": "12345678901", "name": "Company"}],
            "total": 40,
        },
    )

    def unavailable(*args):
        raise PublicationUnavailable("person_publication")

    monkeypatch.setattr(search.services, "search_person_directory", unavailable)
    response = search.search("company")
    assert response["total"] == 40
    assert response["items"]
    assert response["next_offset"] is None


def test_global_publication_gate_precedes_source_access(monkeypatch):
    calls = stub_sources(monkeypatch)
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    with pytest.raises(PublicationUnavailable):
        search.search("company")
    assert not calls


def test_routes_validate_kind_offset_and_length():
    client = TestClient(app)
    for suffix in ("kind=sql", "offset=-1", "offset=10001", "q=" + "x" * 201):
        assert client.get("/api/v1/search?" + suffix).status_code == 422


def test_projection_excludes_source_data_and_keeps_person_names_separate():
    row = {
        "reference": "people:one",
        "name": "Example",
        "company_count": 2,
        "data": {"personal_code": "do not publish"},
    }
    hit = search.result("people", row)
    assert "data" not in hit and "personal_code" not in str(hit)
    assert hit["href"] == "/person/people%3Aone"
    professional = search.result("people", {**row, "kind": "auditor"})
    assert professional["href"] == "/professional/people%3Aone"
    assert professional["id"] != hit["id"]


def test_industry_search_accepts_dotless_codes_and_latvian_diacritics(monkeypatch):
    monkeypatch.setattr(
        industry_catalogue,
        "catalogue",
        lambda: {"6920": {"name": "Grāmatvedība"}, "6110": {"name": "Telekomunikācijas"}},
    )
    industry_catalogue.search_entries.cache_clear()
    try:
        assert search.industries("gramatvediba", 20, 0)["items"][0]["code"] == "6920"
        assert search.industries("69.20", 20, 0)["total"] == 1
    finally:
        industry_catalogue.search_entries.cache_clear()


def test_address_links_to_registered_company_context_not_property_ownership():
    hit = search.result(
        "addresses",
        {
            "code": "123456789",
            "company": "12345678901",
            "address": "Example address",
            "company_count": 3,
        },
    )
    assert hit["href"] == "/company/12345678901?section=address#details"
    assert "reģistrēti uzņēmumi" in hit["description"]


def test_empty_address_tokens_do_not_query_database(monkeypatch):
    monkeypatch.setattr(
        search, "engine", lambda: pytest.fail("No database query for separator-only input")
    )
    assert search.addresses(", ,", 20, 0) == {"items": [], "total": 0}


def test_historical_address_without_current_company_uses_discovery():
    hit = search.result(
        "addresses",
        {"code": "123456789", "company": None, "address": "Example", "company_count": 1},
    )
    assert hit["href"] == "/companies?location=Example&status=all"
