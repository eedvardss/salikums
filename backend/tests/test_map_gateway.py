from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from atlas import map_gateway as gateway
from atlas.api import app


def query(url):
    return {key: value[0] for key, value in parse_qs(urlsplit(url).query).items()}


def test_feature_info_url_uses_fixed_layers_and_filters():
    planning = query(gateway.feature_info_url("localPlans", 24.108, 56.956))
    assert planning["LAYERS"] == planning["QUERY_LAYERS"] == "speka_esosu_planojumu_teritorijas"
    assert planning["CQL_FILTER"] == "kods='40603'"
    assert planning["SRS"] == "EPSG:900913" and planning["INFO_FORMAT"] == "application/json"
    flood = query(gateway.feature_info_url("floodSea", 24.108, 56.956))
    assert "CQL_FILTER" not in flood and flood["INFO_FORMAT"] == "application/geojson"
    left, bottom, right, top = map(float, flood["BBOX"].split(","))
    assert right - left == pytest.approx(64) and top - bottom == pytest.approx(64)
    forest = query(gateway.feature_info_url("forestStands", 24.108, 56.956))
    left, _, right, _ = map(float, forest["BBOX"].split(","))
    assert right - left == pytest.approx(30)
    assert gateway.feature_info_url("zoning", 24.1, 56.9).startswith("https://geo-dpps.viss.gov.lv/")


def test_unknown_layers_and_points_outside_latvia_are_rejected():
    with pytest.raises(HTTPException):
        gateway.source("https://example.org")
    client = TestClient(app)
    assert client.get("/api/v1/map/gateway/nope/info?lng=24.1&lat=56.9").status_code == 404
    assert client.get("/api/v1/map/gateway/zoning/info?lng=10&lat=56.9").status_code == 422


def test_info_passes_valid_json_through_and_rejects_invalid(monkeypatch):
    body = b'{"type":"FeatureCollection","features":[]}'
    monkeypatch.setattr(gateway, "_get", lambda url, accept: (body, "application/json"))
    client = TestClient(app)
    response = client.get("/api/v1/map/gateway/zoning/info?lng=24.10001&lat=56.95001")
    assert response.status_code == 200 and response.content == body
    monkeypatch.setattr(gateway, "_get", lambda url, accept: (b"<html>", "text/html"))
    assert client.get("/api/v1/map/gateway/zoning/info?lng=24.10002&lat=56.95002").status_code == 502


def test_legend_is_stored_and_survives_an_outage(monkeypatch, tmp_path):
    monkeypatch.setattr(gateway, "LEGENDS", tmp_path)
    png = b"\x89PNG\r\n\x1a\nlegend"
    monkeypatch.setattr(gateway, "_get", lambda url, accept: (png, "image/png"))
    client = TestClient(app)
    assert client.get("/api/v1/map/gateway/noiseRiga/legend.png").content == png
    assert (tmp_path / "noiseRiga.png").read_bytes() == png

    def down(url, accept):
        raise OSError("down")

    monkeypatch.setattr(gateway, "_get", down)
    monkeypatch.setattr(gateway, "LEGEND_TTL", -1)
    assert client.get("/api/v1/map/gateway/noiseRiga/legend.png").content == png
    assert client.get("/api/v1/map/gateway/zoning/legend.png").status_code == 502


def test_noise_layers_keep_their_verified_source_layer_ids():
    expected = {
        "noiseRiga": "9", "noiseRigaNight": "8",
        "noiseRigaRoad": "3", "noiseRigaRoadNight": "2",
        "noiseRigaRail": "5", "noiseRigaRailNight": "4",
        "noiseRigaAirport": "1", "noiseRigaAirportNight": "0",
        "noiseRigaIndustry": "7", "noiseRigaIndustryNight": "6",
        "noiseRailNight": "1", "noiseAirportNight": "0",
    }  # fmt: skip
    for kind, layer in expected.items():
        assert query(gateway.feature_info_url(kind, 24.1, 56.96))["QUERY_LAYERS"] == layer
    assert query(gateway.legend_url("noiseRiga"))["LAYER"] == "9"
