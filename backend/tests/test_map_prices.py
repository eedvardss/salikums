import json
from datetime import date

import pytest

from atlas.maps.realestate import prices

TODAY = date(2026, 10, 4)


def row(**kw):
    return dict(
        DeaId=1,
        DeaDate="2025-06-01",
        DeaAmount=100000,
        FlatCount=1,
        PregCount=0,
        PregShareParts="1",
        PregNrOfShares=1,
        FlatTotalArea=50,
        PregCadNr="01000450058002052",
        ObjType="Dz",
        **kw,
    )


def test_excludes_partial_ownership_bundles_missing_area_and_future_sales():
    original = row()
    assert prices.eligible(original, "apartment", TODAY)["price"] == 2000
    for changes in [
        {"PregShareParts": "1", "PregNrOfShares": 2},
        {"FlatCount": 2},
        {"FlatTotalArea": 0},
        {"DeaAmount": float("inf")},
        {"DeaDate": "2027-01-01"},
        {"DeaDate": "2020-01-01"},
        {"ObjType": "Cits"},
    ]:
        assert prices.eligible(original | changes, "apartment", TODAY) is None


def test_whole_house_includes_land_but_divides_by_building_area():
    sale = {
        "DeaId": 1,
        "DeaDate": "2025-01-01",
        "DeaAmount": 150000,
        "ParCount": 1,
        "BuiCount": 1,
        "BuiUtCode": 1110,
        "BuiShareParts": 1,
        "BuiNrOfShares": 1,
        "ParShareParts": 1,
        "ParNrOfShares": 1,
        "BuiTotalArea": 100,
        "BuiCadNr": "1000450058001",
    }
    assert prices.eligible(sale, "house", TODAY)["price"] == 1500
    assert prices.eligible(sale | {"BuiCount": 2}, "house", TODAY) is None
    assert prices.eligible(sale | {"ParCount": 2}, "house", TODAY) is None


def test_deduplicates_sales_and_rejects_conflicts_or_ambiguous_coordinates():
    loc = {("1", row()["PregCadNr"]): {(24.1, 56.95)}}
    assert len(prices.select_sales([row(), row()], loc, "apartment", TODAY)) == 1
    assert prices.select_sales([row(), row() | {"DeaAmount": 1}], loc, "apartment", TODAY) == []
    assert prices.select_sales([row()], {}, "apartment", TODAY) == []
    loc[("1", row()["PregCadNr"])].add((25, 57))
    assert prices.select_sales([row()], loc, "apartment", TODAY) == []


def test_grid_median_sample_floor_and_real_geography():
    sales = [
        {"price": p, "date": "2025-01-01", "coordinates": [24.12, 56.95]}
        for p in [1, 2, 3, 4, 10000]
    ]
    assert prices.collection(sales[:4], 1000, {})["features"] == []
    data = prices.collection(sales, 1000, {})
    feature = data["features"][0]
    assert feature["properties"]["median"] == 3
    assert feature["properties"]["count"] == 5
    ring = feature["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert all(abs(x - 24.12) < 0.03 and abs(y - 56.95) < 0.02 for x, y in ring)


def test_incomplete_source_aborts(monkeypatch):
    monkeypatch.setattr(prices, "fetch_page", lambda q, n: [{"n": 2}] if "count(*)" in q else [])
    with pytest.raises(ValueError, match="incomplete"):
        list(prices.source_rows("apartment", TODAY))


def test_failed_import_preserves_previous_snapshot(tmp_path, monkeypatch):
    import sqlite3

    monkeypatch.setattr(prices, "ROOT", tmp_path)
    monkeypatch.setattr(prices, "POINT_ROOT", tmp_path)
    with sqlite3.connect(tmp_path / "apartmentTransactions.sqlite") as db:
        db.execute("CREATE TABLE features(payload,date,lng,lat)")
    target = tmp_path / "apartment.json"
    target.write_text("previous")
    monkeypatch.setattr(prices, "market_source", lambda kind: {})

    def broken(*args):
        raise ValueError("incomplete")

    monkeypatch.setattr(prices, "source_rows", broken)
    with pytest.raises(ValueError):
        prices.build("apartment", TODAY)
    assert target.read_text() == "previous"


def test_route_only_serves_supported_local_snapshots(tmp_path, monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(prices, "ROOT", tmp_path)
    with pytest.raises(HTTPException) as err:
        prices.prices("apartment", 1000)
    assert err.value.status_code == 503
    with pytest.raises(HTTPException) as err:
        prices.prices("../secret", 1000)
    assert err.value.status_code == 404


def test_bundle_endpoint_contains_all_resolutions_without_new_download(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    monkeypatch.setattr(prices, "ROOT", tmp_path)
    bundle = {
        str(size): {"type": "FeatureCollection", "features": [], "metadata": {"cellSizeM": size}}
        for size in prices.SIZES
    }
    (tmp_path / "apartment.json").write_text(json.dumps(bundle))
    app = FastAPI()
    app.include_router(prices.router)
    client = TestClient(app)
    response = client.get("/api/v1/map/prices/apartment.json")
    assert response.status_code == 200
    assert response.json() == bundle
    assert client.get("/api/v1/map/prices/unknown.json").status_code == 404


def test_flat_sold_with_another_premises_group_is_a_bundle():
    # Real VZD deal 1285263: flat 01000380027002004 (99 m²) plus non-residential group
    # 01000380027001005 (40.7 m²) for €22,000; FlatCount=1, PregCount=1 on both rows.
    assert prices.eligible(row() | {"PregCount": 1}, "apartment", TODAY) is None


def test_blank_or_short_building_code_is_never_zero_filled():
    sale = {
        "DeaId": 1,
        "DeaDate": "2025-01-01",
        "DeaAmount": 150000,
        "ParCount": 1,
        "BuiCount": 1,
        "BuiUtCode": 1110,
        "BuiShareParts": 1,
        "BuiNrOfShares": 1,
        "ParShareParts": 1,
        "ParNrOfShares": 1,
        "BuiTotalArea": 100,
    }
    assert (
        prices.eligible(sale | {"BuiCadNr": 1000450058001}, "house", TODAY)["reference"]
        == "01000450058001"
    )
    for code in ["", None, "5", "12345"]:
        assert prices.eligible(sale | {"BuiCadNr": code}, "house", TODAY) is None
