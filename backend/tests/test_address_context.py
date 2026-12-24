import json
from urllib.parse import parse_qs, urlparse

import pytest

from atlas.addresses import context as addresses

BUILDING = {
    "KODS": 101000001,
    "TIPS_CD": 108,
    "STATUSS": "EKS",
    "STD": "Testa iela 1, Rīga",
    "DD_N": 56.95,
    "DD_E": 24.1,
    "DAT_MOD": "2025-01-01T00:00:00",
    "DAT_BEIG": "",
}
PREMISES = {
    "KODS": 111000001,
    "TIPS_CD": 109,
    "STATUSS": "EKS",
    "STD": "Testa iela 1 - 2, Rīga",
    "VKUR_CD": 101000001,
    "VKUR_TIPS": 108,
    "DAT_BEIG": None,
}


def source_reader(lookups, licence="CC-BY-4.0"):
    calls = []

    def read(url):
        calls.append(url)
        query = parse_qs(urlparse(url).query)
        if "package_show" in url:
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
        assert query["limit"] == ["2"]
        code = json.loads(query["filters"][0])["KODS"]
        rows = lookups.get((query["resource_id"][0], code), [])
        return {"success": True, "result": {"total": len(rows), "records": rows[:2]}}

    return read, calls


def test_exact_building_code_and_source_attribution():
    read, calls = source_reader({(addresses.BUILDING_RESOURCE, "101000001"): [BUILDING]})
    result = addresses.resolve_address("101000001", read_json=read)
    assert result["status"] == "resolved"
    assert result["address"]["code"] == "101000001"
    assert result["map_point"] == {
        "latitude": 56.95,
        "longitude": 24.1,
        "address_code": "101000001",
        "precision": "address",
    }
    assert result["source"]["licence"] == "CC BY 4.0"
    assert result["source"]["observed_at"]
    assert len(calls) == 2


def test_premises_follow_explicit_parent_without_replacing_premises_identity():
    read, calls = source_reader(
        {
            (addresses.PREMISES_RESOURCE, "111000001"): [PREMISES],
            (addresses.BUILDING_RESOURCE, "101000001"): [BUILDING],
        }
    )
    result = addresses.resolve_address("111000001", read_json=read)
    assert result["status"] == "resolved"
    assert result["address"]["code"] == "111000001"
    assert result["address"]["label"] == PREMISES["STD"]
    assert result["address"]["parent_code"] == "101000001"
    assert result["map_point"]["precision"] == "parent_building_address"
    assert result["map_point"]["address_code"] == "101000001"
    assert len(calls) == 4


@pytest.mark.parametrize(
    "patch,reason",
    [
        ({"STATUSS": "DEL"}, "inactive"),
        ({"DAT_BEIG": "2025-01-01"}, "inactive"),
        ({"KODS": 101000002}, "different_code"),
        ({"TIPS_CD": 109}, "different_type"),
        ({"DD_N": 0}, "missing_or_invalid_coordinates"),
        ({"DD_E": float("nan")}, "missing_or_invalid_coordinates"),
        ({"DD_N": 24.1, "DD_E": 56.95}, "missing_or_invalid_coordinates"),
    ],
)
def test_stale_mismatched_and_invalid_coordinate_records_do_not_create_a_map(patch, reason):
    read, _ = source_reader({(addresses.BUILDING_RESOURCE, "101000001"): [{**BUILDING, **patch}]})
    result = addresses.resolve_address("101000001", read_json=read)
    assert result["status"] == "unresolved"
    assert result["map_point"] is None
    assert result["reason"] == reason


def test_ambiguous_and_missing_address_are_unresolved():
    for rows, expected in [([BUILDING, BUILDING], "ambiguous"), ([], "not_found")]:
        read, _ = source_reader({(addresses.BUILDING_RESOURCE, "101000001"): rows})
        result = addresses.resolve_address("101000001", read_json=read)
        assert result["status"] == "unresolved" and result["map_point"] is None
        assert result["reason"] == expected


@pytest.mark.parametrize("patch", [{"VKUR_TIPS": 107}, {"VKUR_CD": 111000001}, {"VKUR_CD": None}])
def test_invalid_parent_does_not_guess_a_nearby_building(patch):
    read, _ = source_reader({(addresses.PREMISES_RESOURCE, "111000001"): [{**PREMISES, **patch}]})
    result = addresses.resolve_address("111000001", read_json=read)
    assert result["status"] == "unresolved" and result["map_point"] is None
    assert result["reason"] == "invalid_parent"


def test_failures_and_changed_licence_remain_unavailable():
    def offline(url):
        raise TimeoutError()

    assert addresses.resolve_address("101000001", read_json=offline)["status"] == "unavailable"
    read, calls = source_reader({}, licence="restricted")
    result = addresses.resolve_address("101000001", read_json=read)
    assert result["status"] == "unavailable" and len(calls) == 1
    read, _ = source_reader({(addresses.BUILDING_RESOURCE, "101000001"): [{"KODS": 101000001}]})
    assert addresses.resolve_address("101000001", read_json=read)["status"] == "unavailable"


@pytest.mark.parametrize("code", [None, "Testa iela 1", "1", 101000001.0, True])
def test_missing_or_invalid_codes_never_call_upstream(code):
    def forbidden(url):
        raise AssertionError("No upstream request expected")

    assert addresses.resolve_address(code, read_json=forbidden)["status"] == "unresolved"


def test_resolution_cache_is_bounded_and_returned_objects_are_independent(monkeypatch):
    monkeypatch.setattr(addresses, "_cache", addresses.OrderedDict())
    monkeypatch.setattr(addresses, "MAX_CACHE_ENTRIES", 2)
    calls = []

    def resolve(code):
        calls.append(code)
        return {"status": "unresolved", "notes": [], "address": None}

    monkeypatch.setattr(addresses, "resolve_address", resolve)
    first = addresses.cached_address("101000001")
    first["notes"].append("mutated")
    assert addresses.cached_address("101000001")["notes"] == []
    assert calls == ["101000001"]
    addresses.cached_address("101000002")
    addresses.cached_address("101000003")
    assert len(addresses._cache) == 2
    assert "101000001" not in addresses._cache


@pytest.mark.parametrize("status,ttl", [("resolved", 600), ("unavailable", 30)])
def test_cache_refreshes_after_expiry_and_failures_are_not_permanent(monkeypatch, status, ttl):
    monkeypatch.setattr(addresses, "_cache", addresses.OrderedDict())
    clock = [100.0]
    calls = []
    monkeypatch.setattr(addresses.time, "monotonic", lambda: clock[0])

    def resolve(code):
        calls.append(code)
        return {"status": status, "notes": []}

    monkeypatch.setattr(addresses, "resolve_address", resolve)
    addresses.cached_address("101000001")
    clock[0] += ttl - 1
    addresses.cached_address("101000001")
    assert len(calls) == 1
    clock[0] += 2
    addresses.cached_address("101000001")
    assert len(calls) == 2


@pytest.mark.parametrize(
    "reg,limit,offset",
    [
        ("bad", 10, 0),
        ("10000000000", 51, 0),
        ("10000000000", 10, -1),
        ("10000000000", True, 0),
        ("10000000000", 10, 100_001),
    ],
)
def test_invalid_pagination_or_company_id_stops_before_database(monkeypatch, reg, limit, offset):
    def forbidden():
        raise AssertionError("No database access expected")

    monkeypatch.setattr(addresses, "engine", forbidden)
    with pytest.raises(addresses.HTTPException) as error:
        addresses.get_company_address(reg, limit, offset)
    assert error.value.status_code == 422


def test_nine_digit_company_numbers_reach_the_address_lookup_and_other_digits_do_not(monkeypatch):
    """An older 9-digit register number such as 000900046 is a valid lookup (invariant audit REG-8, REG-12)."""
    reached = []

    def engine():
        reached.append(True)
        raise LookupError("stop after validation")

    monkeypatch.setattr(addresses, "engine", engine)
    with pytest.raises(LookupError):
        addresses.get_company_address("000900046", 10, 0)
    with pytest.raises(addresses.HTTPException) as error:
        addresses.get_company_address("\u0664" * 11, 10, 0)
    assert error.value.status_code == 422 and reached == [True]
