import json
import sqlite3

from shapely.geometry import Polygon, box

from atlas.addresses.context import BUILDING_RESOURCE, PREMISES_RESOURCE
from atlas.addresses.register import build_spatial_index
from atlas.maps.realestate.companies import address_codes, employee_summary


def test_exact_geometry_and_explicit_parent_exclude_neighbours_and_inactive_premises():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE addresses(resource TEXT,code TEXT,data TEXT)")
    rows = [
        (
            BUILDING_RESOURCE,
            "100000001",
            {"TIPS_CD": "108", "STATUSS": "EKS", "DD_E": "24.01", "DD_N": "56.91"},
        ),
        (
            BUILDING_RESOURCE,
            "100000002",
            {"TIPS_CD": "108", "STATUSS": "EKS", "DD_E": "24.05", "DD_N": "56.95"},
        ),
        (
            BUILDING_RESOURCE,
            "100000003",
            {"TIPS_CD": "108", "STATUSS": "EKS", "DD_E": "24.2", "DD_N": "56.91"},
        ),
        (
            BUILDING_RESOURCE,
            "100000004",
            {"TIPS_CD": "108", "STATUSS": "DEL", "DD_E": "24.01", "DD_N": "56.91"},
        ),
        (
            PREMISES_RESOURCE,
            "200000001",
            {"TIPS_CD": "109", "VKUR_TIPS": "108", "STATUSS": "EKS", "VKUR_CD": "100000001"},
        ),
        (
            PREMISES_RESOURCE,
            "200000002",
            {"TIPS_CD": "109", "VKUR_TIPS": "108", "STATUSS": "DEL", "VKUR_CD": "100000001"},
        ),
        (
            PREMISES_RESOURCE,
            "200000003",
            {"TIPS_CD": "109", "VKUR_TIPS": "108", "STATUSS": "EKS", "VKUR_CD": "100000003"},
        ),
        (
            PREMISES_RESOURCE,
            "200000004",
            {"TIPS_CD": "109", "VKUR_TIPS": "107", "STATUSS": "EKS", "VKUR_CD": "100000001"},
        ),
    ]
    db.executemany(
        "INSERT INTO addresses VALUES(?,?,?)",
        [(resource, code, json.dumps(data)) for resource, code, data in rows],
    )
    build_spatial_index(db)
    geometry = Polygon(
        box(24, 56.9, 24.1, 57).exterior.coords, [box(24.04, 56.94, 24.06, 56.96).exterior.coords]
    )
    assert address_codes(db, geometry) == (["100000001", "200000001"], 1)
    assert address_codes(db, box(25, 57, 25.1, 57.1)) == ([], 0)


def test_employee_totals_use_one_year_active_only_and_keep_missing_distinct_from_zero():
    rows = [
        {"status": "active", "year": 2025, "employees": 10},
        {"status": "active", "year": 2025, "employees": 0},
        {"status": "active", "year": 2024, "employees": 50},
        {"status": "active", "year": None, "employees": None},
        {"status": "closed", "year": 2025, "employees": 200},
    ]
    assert employee_summary(rows) == {"year": 2025, "total": 10, "covered": 2, "eligible": 4}
    assert (
        employee_summary([{"status": "active", "year": None, "employees": None}])["total"] is None
    )


def test_invalid_property_identity_is_rejected_before_database_access():
    import pytest
    from fastapi import HTTPException

    from atlas.maps.realestate.companies import property_companies

    with pytest.raises(HTTPException) as error:
        property_companies("buildings", "123")
    assert error.value.status_code == 422


def test_publication_gate_applies_before_address_lookup(monkeypatch):
    import pytest

    from atlas.core.publication import PublicationUnavailable
    from atlas.maps.realestate.companies import property_companies

    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    with pytest.raises(PublicationUnavailable):
        property_companies("parcels", "00000000001")
