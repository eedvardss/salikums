import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from shapely.geometry import Polygon, box, mapping

from atlas.maps.context import tariff_areas as areas
from atlas.maps.context import utilities


@pytest.fixture
def boundaries():
    geometries = {"one": box(0, 0, 1, 1), "two": box(1, 0, 2, 1), "empty": box(2, 0, 3, 1)}
    data = {
        "areas": [
            {"code": code, "name": code, "address": code, "geometry": mapping(poly)}
            for code, poly in geometries.items()
        ],
        "localities": [
            {"name": "Testa", "area": "one"},
            {"name": "Cita", "area": "one"},
            {"name": "Dublis", "area": "one"},
            {"name": "Dublis", "area": "two"},
        ],
        "source": {"updatedAt": "2026-09-30"},
    }
    return data, geometries


def record(name="Testas ciems", xy=(0.5, 0.5), price=90, identity="a"):
    return {
        "id": identity,
        "territory": name,
        "provider": "Publiskais sniedzējs",
        "tariff": price,
        "vat": "excluded",
        "geometry": {"type": "Point", "coordinates": xy},
    }


def test_matching_requires_name_and_correct_parent_not_nearest(boundaries):
    b, g = boundaries
    assert areas.match_area(record(), b, g) == "one"
    assert areas.match_area(record("Dublis", (1.5, 0.5)), b, g) == "two"
    assert areas.match_area(record("Dublis", (5, 5)), b, g) is None
    assert areas.match_area(record("Nezināms ciems"), b, g) is None
    assert areas.match_area({**record(), "geometry": None}, b, g) is None


def test_unique_full_name_can_resolve_imprecise_provider_pin(boundaries):
    b, g = boundaries
    assert areas.match_area(record("Testa", (4, 4)), b, g) == "one"
    assert areas.match_area(record("Testaments", (4, 4)), b, g) is None


def test_parish_holes_and_ambiguous_names_do_not_get_colored(boundaries):
    b, g = boundaries
    g["one"] = Polygon(
        [(0, 0), (1, 0), (1, 1), (0, 1)], holes=[[(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]]
    )
    assert areas.match_area(record("Dublis"), b, g) is None


def test_range_keeps_each_provider_and_unknown_is_not_zero(boundaries):
    b, g = boundaries
    tariffs = {
        "records": [
            record(price=75),
            record("Citas ciems", price=120, identity="b"),
            record("Nezināms"),
        ],
        "source": {"updatedAt": "2026-10-01", "stale": True},
    }
    data = areas.area_collection(tariffs, b, g)
    assert data["matchedRecords"] == 2 and data["unmatchedRecords"] == 1
    p = data["features"][0]["properties"]
    assert p["tariffMin"] == 75 and p["tariffMax"] == 120
    assert p["label"] == "75,00–120,00 €" and len(json.loads(p["records"])) == 2
    unknown = data["features"][1]["properties"]
    assert unknown["hasTariff"] is False and unknown["tariffMin"] is None
    assert data["source"]["stale"] is True
    assert len(areas.area_collection(tariffs, b, g, (2.1, 0.1, 2.9, 0.9))["features"]) == 1


def test_endpoint_validates_bbox_and_does_not_cache_failures(monkeypatch, boundaries):
    app = FastAPI()
    app.include_router(utilities.router)
    client = TestClient(app)
    assert client.get("/api/v1/map/utilities/tariff-areas?bbox=nan,0,3,1").status_code == 400
    monkeypatch.setattr(areas, "load_boundaries", lambda: boundaries)
    monkeypatch.setattr(
        utilities,
        "_tariffs",
        lambda: {"records": [record()], "source": {"updatedAt": "2026-10-01", "stale": True}},
    )
    response = client.get("/api/v1/map/utilities/tariff-areas")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"

    def unavailable():
        raise FileNotFoundError()

    monkeypatch.setattr(areas, "load_boundaries", unavailable)
    response = client.get("/api/v1/map/utilities/tariff-areas")
    assert response.status_code == 503 and response.headers["cache-control"] == "no-store"
