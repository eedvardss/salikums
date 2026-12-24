from collections import OrderedDict
from contextlib import contextmanager
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from atlas.addresses import context as addresses
from atlas.addresses import service as maps
from atlas.api import app

BUILDING = {
    "KODS": 101000001,
    "TIPS_CD": 108,
    "STATUSS": "EKS",
    "STD": "Testa iela 105, Rīga, LV-1050",
    "DD_N": 56.95,
    "DD_E": 24.1,
    "DAT_MOD": "2025-01-01T00:00:00",
    "DAT_BEIG": "",
}


@pytest.fixture(autouse=True)
def local_mode(monkeypatch, tmp_path):
    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
    # These tests exercise the official-source adapter, not the local index.
    monkeypatch.setattr(maps.search_index, "INDEX", tmp_path / "missing-index.sqlite")


def source_reader(rows, licence="CC-BY-4.0"):
    calls = []

    def read(url):
        parsed = urlparse(url)
        assert parsed.scheme == "https" and parsed.netloc == "data.gov.lv"
        calls.append(url)
        if parsed.path.endswith("package_show"):
            return {
                "success": True,
                "result": {
                    "license_id": licence,
                    "resources": [
                        {"id": addresses.BUILDING_RESOURCE},
                        {"id": addresses.PREMISES_RESOURCE},
                    ],
                },
            }
        assert parsed.path.endswith("datastore_search_sql")
        return {"success": True, "result": {"records": rows}}

    return read, calls


def test_search_uses_exact_official_fields_and_public_coordinates():
    read, calls = source_reader([{**BUILDING, "personal_code": "PRIVATE", "owner": "PRIVATE"}])
    result = maps.search_addresses("Testa 105 Riga", read_json=read)
    assert result["status"] == "available" and len(result["items"]) == 1
    assert result["items"][0] == {
        "code": "101000001",
        "label": BUILDING["STD"],
        "type": "building_or_land_address",
        "status": "EKS",
        "updated_at": "2025-01-01",
        "map_point": {
            "latitude": 56.95,
            "longitude": 24.1,
            "address_code": "101000001",
            "precision": "address",
        },
    }
    assert "PRIVATE" not in str(result) and result["total"] is None and not result["has_more"]
    assert result["source"]["licence"] == "CC BY 4.0" and result["source"]["observed_at"]
    sql = parse_qs(urlparse(calls[-1]).query)["sql"][0]
    assert f'FROM "{addresses.BUILDING_RESOURCE}"' in sql
    assert "LIKE '%riga%'" in sql and "[^[:digit:]]" in sql
    assert "LIMIT 21" in sql and "SELECT *" not in sql
    assert len(calls) == 2


def test_normalization_prefix_search_and_numeric_boundaries():
    assert maps._tokens("  TESTA RĪGA  ") == maps._tokens("testa ri\u0304ga") == ("testa", "riga")
    assert maps._matches("Dzirnparauga iela 105B, Rīga, LV-1011", ("dzir", "105", "riga"))
    assert not maps._matches("Dzirnparauga iela 100, Rīga, LV-1050", ("dzir", "105", "riga"))
    read, _ = source_reader([{**BUILDING, "STD": "Testa iela 100, Rīga, LV-1050"}])
    result = maps.search_addresses("Testa105 Riga", read_json=read)
    assert result["items"] == []


def test_source_query_cannot_contain_user_sql_operators_or_wildcards():
    tokens = maps._tokens("Riga'; DROP TABLE register;--%_ | & /")
    sql = maps._search_sql(tokens, 3)
    assert "DROP TABLE" not in sql and ";" not in sql and "--" not in sql
    assert "LIKE '%riga%'" in sql and "LIMIT 4" in sql
    assert not any(character in "".join(tokens) for character in "'\"%;_&|\\")


def test_search_overfetch_reports_more_without_claiming_a_total():
    rows = [{**BUILDING, "KODS": 101000001 + i} for i in range(4)]
    read, calls = source_reader(rows)
    result = maps.search_addresses("testa", limit=3, read_json=read)
    assert len(result["items"]) == 3 and result["has_more"] and result["total"] is None
    assert "LIMIT 4" in parse_qs(urlparse(calls[-1]).query)["sql"][0]


@pytest.mark.parametrize(
    "patch",
    [
        {"STATUSS": "DEL"},
        {"DAT_BEIG": "2025-01-01"},
        {"TIPS_CD": 109},
        {"KODS": True},
        {"KODS": "invalid"},
        {"STD": None},
        {"STD": "Different street"},
    ],
)
def test_search_does_not_expose_unconfirmed_address_records(patch):
    read, _ = source_reader([{**BUILDING, **patch}])
    result = maps.search_addresses("testa", read_json=read)
    assert result["status"] == "available" and result["items"] == []
    assert result["notes"]


def test_duplicate_codes_are_not_treated_as_verified_points():
    read, _ = source_reader([BUILDING, {**BUILDING, "DD_N": 56.96}])
    result = maps.search_addresses("testa", read_json=read)
    assert result["status"] == "available" and result["items"] == []


@pytest.mark.parametrize(
    "patch", [{"DD_N": None}, {"DD_E": float("nan")}, {"DD_N": 24.1, "DD_E": 56.95}]
)
def test_valid_address_remains_searchable_without_inventing_a_point(patch):
    read, _ = source_reader([{**BUILDING, **patch}])
    result = maps.search_addresses("testa", read_json=read)
    assert result["items"][0]["code"] == "101000001" and result["items"][0]["map_point"] is None


def test_licence_network_and_schema_failures_are_unavailable_not_empty_results():
    read, calls = source_reader([], licence="restricted")
    assert maps.search_addresses("testa", read_json=read)["status"] == "unavailable"
    assert len(calls) == 1

    def offline(url):
        raise TimeoutError()

    assert maps.search_addresses("testa", read_json=offline)["status"] == "unavailable"
    for rows in (None, [{}], [BUILDING] * 22):
        read, _ = source_reader(rows)
        assert maps.search_addresses("testa", read_json=read)["status"] == "unavailable"


def test_text_search_reader_has_bounded_time_size_and_origin(monkeypatch):
    reads = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            reads.append(limit)
            return b'{"success":true}'

    def open_url(request, timeout):
        assert request.full_url.startswith(addresses.API_URL + "datastore_search_sql")
        assert timeout == 8
        return Response()

    monkeypatch.setattr(maps, "urlopen", open_url)
    assert maps._read_search_json(addresses.API_URL + "datastore_search_sql?sql=SELECT") == {
        "success": True
    }
    assert reads == [512_001]
    for url in (
        "http://data.gov.lv/dati/api/3/action/datastore_search_sql",
        "https://example.test/",
        "https://user@data.gov.lv/",
    ):
        with pytest.raises(addresses.AddressSourceUnavailable):
            maps._read_search_json(url)
    monkeypatch.setattr(addresses, "read_source_json", lambda url: {"licence_reader": True})
    assert maps._read_search_json(addresses.API_URL + "package_show?id=test") == {
        "licence_reader": True
    }
    monkeypatch.setattr(Response, "read", lambda self, limit: b"x" * 512_001)
    with pytest.raises(addresses.AddressSourceUnavailable):
        maps._read_search_json(addresses.API_URL + "datastore_search_sql?sql=SELECT")


@pytest.mark.parametrize("query", ["", "  ", "ab", "%%%___", "\u0301\u0300\u0302"])
def test_short_or_punctuation_queries_do_not_contact_the_source(query):
    def forbidden(url):
        pytest.fail("Short queries must not call the official source")

    result = maps.search_addresses(query, read_json=forbidden)
    assert result["status"] == "available" and result["items"] == []


def test_search_cache_is_bounded_independent_and_retries_failures(monkeypatch):
    monkeypatch.setattr(maps, "_search_cache", OrderedDict())
    monkeypatch.setattr(maps, "MAX_CACHE_ENTRIES", 2)
    clock = [100.0]
    monkeypatch.setattr(maps.time, "monotonic", lambda: clock[0])
    calls = []

    def search(tokens, limit, reader, **kwargs):
        calls.append(tokens)
        return {"status": "unavailable" if tokens == ("first",) else "available", "notes": []}

    monkeypatch.setattr(maps, "_search_uncached", search)
    maps.search_addresses("FIRST")["notes"].append("mutation")
    assert maps.search_addresses("first")["notes"] == [] and len(calls) == 1
    clock[0] += 29
    maps.search_addresses("first")
    assert len(calls) == 1
    clock[0] += 2
    maps.search_addresses("first")
    assert len(calls) == 2
    maps.search_addresses("second")
    maps.search_addresses("third")
    assert len(maps._search_cache) == 2 and (("first",), 20) not in maps._search_cache


class Result:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value

    def scalar_one_or_none(self):
        return self.value

    def mappings(self):
        return self.value


def fake_database(monkeypatch, *, total=3, rows=None):
    calls = []
    companies = (
        rows
        if rows is not None
        else [
            {
                "registration_number": "10000000001",
                "name": "Test company",
                "status": "active",
                "address": "Testa iela 105, Rīga",
            }
        ]
    )

    class Connection:
        def execute(self, statement, params=None):
            sql = str(statement)
            calls.append((sql, params))
            if sql.startswith("SET "):
                return Result(None)
            if sql.startswith("SELECT count"):
                return Result(total)
            if sql.startswith("SELECT observed_at"):
                return Result(datetime(2026, 9, 30, tzinfo=UTC))
            return Result(companies)

    class Database:
        @contextmanager
        def connect(self):
            yield Connection()

    monkeypatch.setattr(maps, "engine", lambda: Database())
    monkeypatch.setattr(
        addresses,
        "cached_address",
        lambda code: {
            "status": "unavailable",
            "address": None,
            "map_point": None,
            "source": addresses.source_reference(),
            "reason": "source_unavailable",
            "notes": [],
        },
    )
    return calls


def test_exact_registered_companies_survive_coordinate_failure_with_provenance(monkeypatch):
    calls = fake_database(monkeypatch)
    result = maps.get_address("111000001", limit=1, offset=1)
    assert result["status"] == "unavailable" and result["map_point"] is None
    registered = result["registered_companies"]
    assert registered["total"] == 3 and len(registered["items"]) == 1
    assert registered["has_more"] and registered["next_offset"] == 2 and not registered["limited"]
    assert result["registration_source"]["snapshot_at"] == "2026-09-30T00:00:00+00:00"
    assert result["registration_source"]["url"] == maps.REGISTER_URL
    assert calls[0][0] == "SET TRANSACTION READ ONLY" and "4s" in calls[1][0]
    queries = [sql for sql, params in calls if "FROM companies" in sql]
    assert len(queries) == 2 and all("data->>'addressid'=:code" in sql for sql in queries)
    assert all(
        " OR " not in sql and "LIKE" not in sql and "registration_number<>" not in sql
        for sql in queries
    )
    for sql, params in calls:
        if "FROM companies" in sql:
            assert params == {"code": "111000001", "limit": 1, "offset": 1}
    assert "nevis īpašumtiesības" in " ".join(result["notes"])


def test_company_pagination_boundary_keeps_truthful_total_and_stops(monkeypatch):
    fake_database(monkeypatch, total=100_500)
    result = maps.get_address("101000001", limit=1, offset=10_000)
    page = result["registered_companies"]
    assert page["total"] == 100_500 and page["limited"] and not page["has_more"]
    assert page["next_offset"] is None and page["offset"] == 10_000
    fake_database(monkeypatch, total=0, rows=[])
    empty = maps.get_address("101000001")["registered_companies"]
    assert empty["items"] == [] and not empty["has_more"] and not empty["limited"]


@pytest.mark.parametrize(
    "code,limit,offset",
    [
        ("bad", 20, 0),
        (True, 20, 0),
        (101000001.0, 20, 0),
        ("101000001", True, 0),
        ("101000001", 51, 0),
        ("101000001", 20, -1),
        ("101000001", 20, 10001),
    ],
)
def test_invalid_detail_input_stops_before_database(monkeypatch, code, limit, offset):
    monkeypatch.setattr(
        maps, "engine", lambda: pytest.fail("Invalid input must not access the database")
    )
    with pytest.raises(maps.HTTPException) as error:
        maps.get_address(code, limit, offset)
    assert error.value.status_code == 422


@pytest.mark.parametrize(
    "query,limit",
    [
        (None, 20),
        ("x" * 121, 20),
        ("testa", True),
        ("testa", 0),
        ("testa", 21),
        ("one two three four five six seven eight nine", 20),
    ],
)
def test_invalid_search_input_stops_before_source(query, limit):
    with pytest.raises(maps.HTTPException) as error:
        maps.search_addresses(
            query, limit, read_json=lambda url: pytest.fail("Unexpected source request")
        )
    assert error.value.status_code == 422


def test_map_routes_validate_and_honor_publication_gate_before_data_access(monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(maps, "engine", lambda: pytest.fail("No DB access expected"))
    monkeypatch.setattr(
        addresses, "read_source_json", lambda url: pytest.fail("No source access expected")
    )
    for url in ("/api/v1/map/search?q=ab", "/api/v1/map/search?q=%%%"):
        assert client.get(url).json()["items"] == []
    for url in (
        "/api/v1/map/search?limit=21",
        "/api/v1/map/search?q=" + "x" * 121,
        "/api/v1/map/address/bad",
        "/api/v1/map/address/101000001?offset=10001",
    ):
        assert client.get(url).status_code == 422
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    for url in ("/api/v1/map/search?q=testa", "/api/v1/map/address/101000001"):
        response = client.get(url)
        assert response.status_code == 503 and response.headers["Cache-Control"] == "no-store"
