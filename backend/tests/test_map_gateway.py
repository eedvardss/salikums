from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.maps.context import gateway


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
    assert gateway.feature_info_url("zoning", 24.1, 56.9).startswith(
        "https://geo-dpps.viss.gov.lv/"
    )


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
    assert (
        client.get("/api/v1/map/gateway/zoning/info?lng=24.10002&lat=56.95002").status_code == 502
    )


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


ESRI_XML = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n<FeatureInfoResponse xmlns:esri_wms="http://www.esri.com/wms" '
    b'xmlns="http://www.esri.com/wms">\n<FIELDS OBJECTID="8047820" PRODUCT_DESCRIPTION="Kvie&#353;i, ziemas" '
    b'AREA_DECLARED="6,45"></FIELDS>\n</FeatureInfoResponse>'
)


def test_rural_layers_use_their_own_formats_and_reach():
    fields = query(gateway.feature_info_url("declaredFields", 23.72, 56.55))
    assert fields["INFO_FORMAT"] == "text/xml" and fields["LAYERS"] == "0"
    left, _, right, _ = map(float, fields["BBOX"].split(","))
    assert right - left == pytest.approx(24)
    melioration = query(gateway.feature_info_url("melioration", 23.72, 56.55))
    assert melioration["INFO_FORMAT"] == "application/json"
    assert (
        "zmni_ditches" in melioration["QUERY_LAYERS"]
        and "zmni_catchment" not in melioration["QUERY_LAYERS"]
    )


def test_arcgis_xml_becomes_json_features_and_doctypes_are_refused(monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(gateway, "_get", lambda url, accept: (ESRI_XML, "text/xml"))
    response = client.get("/api/v1/map/gateway/declaredFields/info?lng=23.72001&lat=56.55001")
    assert response.status_code == 200
    assert response.json()["features"][0]["properties"]["PRODUCT_DESCRIPTION"] == "Kvieši, ziemas"
    monkeypatch.setattr(
        gateway, "_get", lambda url, accept: (b'<!DOCTYPE x [<!ENTITY a "b">]><x/>', "text/xml")
    )
    assert (
        client.get("/api/v1/map/gateway/fieldBlocks/info?lng=23.72002&lat=56.55002").status_code
        == 502
    )


def test_info_cache_key_and_upstream_query_use_the_same_point(monkeypatch):
    urls = []

    def fetch(url, accept):
        urls.append(url)
        return b'{"type":"FeatureCollection","features":[]}', "application/json"

    monkeypatch.setattr(gateway, "_get", fetch)
    gateway._INFO.items.clear()
    gateway.feature_info("floodSea", 24.1000004, 56.9500004)
    gateway.feature_info("floodSea", 24.0999996, 56.9499996)  # same rounded key: a cache hit
    assert urls == [gateway.feature_info_url("floodSea", 24.1, 56.95)]
