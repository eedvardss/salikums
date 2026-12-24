"""Map points must never be replaced by invented group centres."""

import gzip
import math

import mapbox_vector_tile
import pytest
from fastapi import HTTPException

from atlas.maps.realestate import index, tiles
from atlas.maps.vector.store import EXTENT, WORLD, tile_bounds


def feature(fid, lng, lat):
    return {
        "type": "Feature",
        "id": str(fid),
        "geometry": {"type": "Point", "coordinates": [lng, lat]},
        "properties": {"id": str(fid), "title": "Source record", "transactionDate": "2026-01-01"},
    }


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "ROOT", tmp_path / "index")
    monkeypatch.setattr(tiles, "ROOT", tmp_path / "tiles")
    monkeypatch.setattr(tiles, "_STORES", {})
    yield
    for store in tiles._STORES.values():
        store.pool.shutdown()


def decode(store, z, x, y):
    with store.connect() as db:
        data = store.encode(db, z, x, y)
    return mapbox_vector_tile.decode(gzip.decompress(data))[store.kind]["features"]


def test_country_tile_keeps_real_source_coordinates_and_record_identity(source):
    # Both near-coincident records and widely separated points: no centroid is a record.
    points = [feature(i, 24.1 + i * 0.000003, 56.95 + i * 0.000002) for i in range(200)]
    points += [feature("west", 23.1, 56.6), feature("east", 27.6, 56.6)]
    index.publish("landTransactions", [points], {"attribution": "VZD"})
    tiles.prepare("landTransactions")
    store = tiles.store("landTransactions")
    manifest = store.manifest()
    assert manifest["available"] and manifest["representation"] == "source-points"
    assert manifest["layers"][0]["featureCount"] == len(points)
    originals = {p["id"]: p for p in points}
    bounds = tile_bounds(4, 9, 4)
    unit = (bounds[2] - bounds[0]) / EXTENT
    found = decode(store, 4, 9, 4)
    assert 2 < len(found) < len(points)  # Only subpixel overlap is thinned.
    for point in found:
        properties = point["properties"]
        lng, lat = originals[properties["source_id"]]["geometry"]["coordinates"]
        expected = tiles.project(lng, lat)
        x, y = point["geometry"]["coordinates"]
        assert bounds[0] + x * unit == pytest.approx(expected[0], abs=unit / 2 + 0.001)
        assert bounds[1] + y * unit == pytest.approx(expected[1], abs=unit / 2 + 0.001)
        assert properties["id"] == properties["source_id"]
        assert not properties.get("aggregate") and not properties.get("cluster")


def test_detail_preserves_coincident_source_records_and_cache_generation(source):
    points = [feature("a", 24.11879, 56.95430), feature("b", 24.11879, 56.95430)]
    index.publish("newBuildings", [points], {"attribution": "BIS"})
    tiles.prepare("newBuildings")
    store = tiles.store("newBuildings")
    first = store.manifest()["generation"]
    px, py = tiles.project(24.11879, 56.95430)
    span = WORLD * 2 / 2**16
    x, y = math.floor((px + WORLD) / span), math.floor((WORLD - py) / span)
    result = decode(store, 16, x, y)
    assert {f["properties"]["source_id"] for f in result} == {"a", "b"}
    assert len({tuple(f["geometry"]["coordinates"]) for f in result}) == 1
    index.publish(
        "newBuildings", [[*points, feature("c", 24.1188, 56.9543)]], {"attribution": "BIS"}
    )
    tiles.prepare("newBuildings")
    assert store.manifest()["generation"] != first
    with pytest.raises(HTTPException) as error:
        store.tile(first, 16, x, y)
    assert error.value.status_code == 404


def test_missing_source_is_unavailable_and_failed_rebuild_keeps_previous_tiles(source, monkeypatch):
    assert not tiles.store("demolition").manifest()["available"]
    index.publish("demolition", [[feature("old", 24.1, 56.9)]], {})
    tiles.prepare("demolition")
    generation = tiles.store("demolition").manifest()["generation"]
    monkeypatch.setattr(
        tiles,
        "publish_snapshot",
        lambda *a, **kw: (_ for _ in ()).throw(ValueError("failed import")),
    )
    index.publish("demolition", [[feature("new", 24.2, 56.9)]], {})
    with pytest.raises(ValueError):
        tiles.prepare("demolition")
    assert tiles.store("demolition").manifest()["generation"] == generation
    with pytest.raises(HTTPException):
        tiles.store("../outside")


def test_preparation_fallback_never_returns_grid_centres(source, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    points = [feature(i, 24.1 + i * 0.00001, 56.9) for i in range(600)]
    index.publish("landTransactions", [points], {})
    monkeypatch.setattr(tiles, "refresh", lambda *args: None)
    monkeypatch.setattr(index, "refresh", lambda *args: None)
    app = FastAPI()
    app.include_router(tiles.router)
    response = TestClient(app).get(
        "/api/v1/map/property-points/landTransactions", params={"bbox": "24,56,25,57", "limit": 500}
    )
    assert response.status_code == 200
    result = response.json()
    assert result["limited"] and not result["complete"] and not result["aggregates"]
    assert result["mode"] == "source-points"
    originals = {p["id"]: p for p in points}
    assert len(result["features"]) == 500
    for item in result["features"]:
        assert item == originals[item["id"]]


def test_manifest_retains_old_generation_but_signals_pending_refresh(source, monkeypatch):
    from fastapi import Response

    index.publish("newBuildings", [[feature("old", 24.1, 56.9)]], {})
    tiles.prepare("newBuildings")
    generation = tiles.store("newBuildings").manifest()["generation"]
    index.publish("newBuildings", [[feature("new", 24.2, 56.9)]], {})
    monkeypatch.setattr(tiles, "refresh_source", lambda *a: None)
    tiles._LOCKS["newBuildings"].acquire()
    try:
        result = tiles.manifest(Response())
        assert result["refreshing"]
        assert result["layers"][0]["generation"] == generation
    finally:
        tiles._LOCKS["newBuildings"].release()
    tiles.prepare("newBuildings")
    result = tiles.manifest(Response())
    assert not result["refreshing"]
    assert result["layers"][0]["generation"] != generation


def test_completed_index_refresh_triggers_point_preparation(source, monkeypatch):
    from atlas.maps.realestate import property_source

    calls = []
    monkeypatch.setattr(index, "refresh", lambda kind, builder: builder(kind))
    monkeypatch.setattr(
        property_source, "build_property_snapshot", lambda kind: calls.append(("index", kind))
    )
    monkeypatch.setattr(tiles, "refresh", lambda kind: calls.append(("points", kind)))
    tiles.refresh_source("landTransactions")
    assert calls == [("index", "landTransactions"), ("points", "landTransactions")]
