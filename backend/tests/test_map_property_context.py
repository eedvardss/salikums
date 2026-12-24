import json
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from shapely import to_wkb
from shapely.geometry import Polygon, box

from atlas.maps.realestate import context
from atlas.maps.vector import cadastre as store
from atlas.maps.vector.import_cadastre import SCHEMA


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "cadastre.sqlite"
    monkeypatch.setattr(store, "DB_PATH", path)
    with sqlite3.connect(path) as connection:
        connection.executescript(SCHEMA)
        connection.executemany(
            "INSERT INTO metadata VALUES(?,?)", [("complete", "true"), ("generation", "test")]
        )
    return path


def insert(path, kind, reference, geometry, **properties):
    with sqlite3.connect(path) as connection:
        cursor = connection.execute(
            "INSERT INTO features(region,kind,reference,geometry,overview,area,properties) VALUES(?,?,?,?,?,?,?)",
            (
                "0034000",
                kind,
                reference,
                to_wkb(geometry),
                to_wkb(geometry),
                geometry.area,
                json.dumps(properties),
            ),
        )
        b = geometry.bounds
        connection.execute(
            "INSERT INTO spatial VALUES(?,?,?,?,?)", (cursor.lastrowid, b[0], b[2], b[1], b[3])
        )


X, Y = context._PROJECT(24, 56.9)


def at(dx, dy):
    return store.TO_WGS84(X + dx, Y + dy)


def objects(db):
    insert(db, "parcels", "00000000001", box(X, Y, X + 100, Y + 100), area_m2=3000)
    insert(
        db,
        "buildings",
        "00000000001001",
        box(X + 20, Y + 20, X + 40, Y + 40),
        parcel_reference="00000000001",
        area_m2=120,
    )


def test_footprint_wins_over_land(db):
    objects(db)
    data = context.property_context(*at(30, 30))
    assert data["hit"] == {"kind": "buildings", "reference": "00000000001001"}
    assert data["parcel"]["properties"]["reference"] == "00000000001"
    assert data["buildings"][0]["properties"]["relation"] == "source"
    assert data["buildings"][0]["properties"]["areaM2"] == 120


def test_outside_house_selects_land_and_keeps_switchable_house(db):
    objects(db)
    data = context.property_context(*at(70, 70))
    assert data["hit"]["kind"] == "parcels"
    assert len(data["buildings"]) == 1


def test_bbox_is_not_a_building_hit(db):
    insert(db, "parcels", "00000000001", box(X, Y, X + 100, Y + 100))
    shell = [(X + 10, Y + 10), (X + 90, Y + 10), (X + 90, Y + 90), (X + 10, Y + 90)]
    hole = [(X + 20, Y + 20), (X + 80, Y + 20), (X + 80, Y + 80), (X + 20, Y + 80)]
    insert(
        db, "buildings", "00000000001001", Polygon(shell, [hole]), parcel_reference="00000000001"
    )
    assert context.property_context(*at(50, 50))["hit"]["kind"] == "parcels"


def test_source_crosswalk_prevents_neighbour_inclusion(db):
    objects(db)
    insert(
        db,
        "buildings",
        "00000000002001",
        box(X + 60, Y + 60, X + 80, Y + 80),
        parcel_reference="00000000002",
    )
    data = context.property_context(*at(10, 10))
    assert [f["properties"]["reference"] for f in data["buildings"]] == ["00000000001001"]


def test_geometry_fallback_is_explicit(db):
    objects(db)
    insert(db, "buildings", "00000000003001", box(X + 60, Y + 60, X + 80, Y + 80))
    data = context.property_context(*at(10, 10))
    assert data["buildings"][1]["properties"]["relation"] == "spatial"


def test_empty_point_does_not_select_nearest_property(db):
    objects(db)
    data = context.property_context(*at(150, 150))
    assert data["hit"] is None and data["parcel"] is None and data["buildings"] == []


def test_route_rejects_non_finite_and_out_of_country(db):
    app = FastAPI()
    app.include_router(context.router)
    client = TestClient(app)
    for lng in ["nan", "inf", "0", "100"]:
        assert client.get(
            "/api/v1/map/property-context", params={"lng": lng, "lat": 56.9}
        ).status_code in (400, 422)


def test_incomplete_store_does_not_report_empty(db):
    with sqlite3.connect(db) as connection:
        connection.execute("UPDATE metadata SET value='false' WHERE key='complete'")
    with pytest.raises(Exception) as exc:
        context.property_context(24, 56.9)
    assert exc.value.status_code == 503


def test_split_parcel_loads_all_parts_and_their_buildings(db):
    objects(db)
    insert(db, "parcels", "00000000001", box(X + 200, Y, X + 300, Y + 100), area_m2=3000)
    insert(
        db,
        "buildings",
        "00000000001002",
        box(X + 220, Y + 20, X + 240, Y + 40),
        parcel_reference="00000000001",
    )
    data = context.property_context(*at(70, 70))
    assert data["parcel"]["geometry"]["type"] == "MultiPolygon"
    assert len(data["parcel"]["geometry"]["coordinates"]) == 2
    assert {f["properties"]["reference"] for f in data["buildings"]} == {
        "00000000001001",
        "00000000001002",
    }
    assert data["limited"] is False


def test_split_building_highlight_includes_complete_identity(db):
    objects(db)
    insert(
        db,
        "buildings",
        "00000000001001",
        box(X + 140, Y + 20, X + 160, Y + 40),
        parcel_reference="00000000001",
    )
    data = context.property_context(*at(30, 30))
    assert data["hit"]["kind"] == "buildings"
    assert data["buildings"][0]["geometry"]["type"] == "MultiPolygon"
    assert len(data["buildings"][0]["geometry"]["coordinates"]) == 2
