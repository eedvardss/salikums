"""Fixed-source tile/inspection adapter budget and cache regressions; offline."""

import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import parse_qs, urlparse
from urllib.request import HTTPRedirectHandler

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps.realestate import cadastre as cad
from atlas.maps.tiles import tile_bounds


@pytest.fixture(autouse=True)
def caches(tmp_path, monkeypatch):
    monkeypatch.setattr(cad.TILES, "root", tmp_path)
    cad.TILES.clear()
    cad._CACHE.clear()
    cad._FLIGHTS.clear()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(cad.router)
    return TestClient(app)


def png(size=(256, 256)):
    out = BytesIO()
    Image.new("RGBA", size, (10, 20, 30, 255)).save(out, "PNG")
    return out.getvalue()


def riga(z=17):
    return (
        z,
        int((24.12 + 180) / 360 * 2**z),
        int((1 - math.asinh(math.tan(math.radians(56.95))) / math.pi) / 2 * 2**z),
    )


def test_invalid_requests_never_download(client, monkeypatch):
    monkeypatch.setattr(cad, "_download", lambda _: pytest.fail("download"))
    for path in [
        "unknown/17/1/1.png",
        "parcels/3/1/1.png",
        "parcels/21/1/1.png",
        "buildings/17/-1/1.png",
        "parcels/17/131072/1.png",
    ]:
        assert client.get("/api/v1/map/cadastre/" + path).status_code in (400, 404)
    assert client.get("/api/v1/map/cadastre/parcels/inspect?lng=nan&lat=57").status_code == 422
    assert client.get("/api/v1/map/cadastre/parcels/inspect?lng=24&lat=90").status_code == 422


def test_tile_fixed_source_256_mercator_and_cache(client, monkeypatch):
    urls = []
    data = png()
    monkeypatch.setattr(cad, "_download", lambda url: urls.append(url) or data)
    path = "/api/v1/map/cadastre/parcels/" + "/".join(map(str, riga())) + ".png"
    first = client.get(path)
    second = client.get(path)
    assert first.status_code == second.status_code == 200
    assert first.content == second.content == data and len(urls) == 1
    assert first.headers["cache-control"] == "public, max-age=3600"
    parsed = urlparse(urls[0])
    p = parse_qs(parsed.query)
    assert parsed.scheme == "https" and parsed.netloc == "geo-dpps.viss.gov.lv"
    assert p["WIDTH"] == p["HEIGHT"] == ["256"]
    assert p["SRS"] == ["EPSG:3857"] and p["LAYERS"] == ["CP.CadastralParcel"]
    assert tuple(map(float, p["BBOX"][0].split(","))) == tile_bounds(*riga())


def test_outside_latvia_no_upstream(monkeypatch):
    monkeypatch.setattr(cad, "_download", lambda _: pytest.fail("download"))
    im = Image.open(BytesIO(cad._tile("parcels", 6, 0, 0)))
    assert im.size == (256, 256) and im.getchannel("A").getbbox() is None


@pytest.mark.parametrize(
    "data", [b"<ServiceException>Oops</ServiceException>", png((512, 512)), png()[:-20]]
)
def test_invalid_or_wrong_sized_image_not_cached(client, monkeypatch, data):
    monkeypatch.setattr(cad, "_download", lambda _: data)
    path = "/api/v1/map/cadastre/buildings/" + "/".join(map(str, riga())) + ".png"
    assert client.get(path).status_code == 502
    assert not cad._CACHE and not cad._FLIGHTS


def test_inspection_allowlists_props_preserves_raw_projected_geometry(client, monkeypatch):
    ring = [[2680000, 7760000], [2680010, 7760000], [2680010, 7760010], [2680000, 7760000]]
    raw = {
        "features": [
            {
                "properties": {
                    "inspireid": "01001230001001",
                    "currentuse": "office",
                    "numberofdwellings": 2,
                    "owner": "private",
                    "heightaboveground": 12,
                    "heightaboveground_uom": "m",
                },
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        ]
    }
    urls = []
    monkeypatch.setattr(cad, "_download", lambda url: urls.append(url) or json.dumps(raw).encode())
    response = client.get("/api/v1/map/cadastre/buildings/inspect?lng=24.12&lat=56.95")
    assert response.status_code == 200
    f = response.json()["features"][0]
    assert "owner" not in f["properties"]
    assert f["properties"]["heightaboveground_uom"] == "m"
    assert f["geometry"]["coordinates"] == [ring]
    p = parse_qs(urlparse(urls[0]).query)
    assert p["REQUEST"] == ["GetFeatureInfo"] and p["FEATURE_COUNT"] == ["1"]
    assert p["WIDTH"] == p["HEIGHT"] == ["256"]
    bounds = list(map(float, p["BBOX"][0].split(",")))
    assert bounds[2] - bounds[0] == bounds[3] - bounds[1] == 64
    assert response.headers["cache-control"] == "public, max-age=300"


def test_geometry_type_shape_limits():
    assert cad._geometry({"type": "Point", "coordinates": [1, 2]}) is None
    assert (
        cad._geometry({"type": "Polygon", "coordinates": [[[1, 2], [2, 3], [3, 4], [4, 5]]]})
        is None
    )
    assert (
        cad._geometry(
            {"type": "Polygon", "coordinates": [[[1, 2], [2, float("nan")], [3, 4], [1, 2]]]}
        )
        is None
    )
    ring = [[1, 2], [2, 3], [3, 4], [1, 2]]
    assert cad._geometry({"type": "MultiPolygon", "coordinates": [[ring]]}) == {
        "type": "MultiPolygon",
        "coordinates": [[ring]],
    }
    assert cad._geometry({"type": "Polygon", "coordinates": [[[1, 2]] * 20001]}) is None


def test_empty_inspection_valid_but_error_not_cached(client, monkeypatch):
    monkeypatch.setattr(cad, "_download", lambda _: b'{"features":[]}')
    path = "/api/v1/map/cadastre/parcels/inspect?lng=24.12&lat=56.95"
    assert client.get(path).json()["features"] == []
    cad._CACHE.clear()
    monkeypatch.setattr(cad, "_download", lambda _: b'{"error":"unavailable"}')
    assert client.get(path).status_code == 502 and not cad._CACHE


def test_exact_coordinate_cache_keys(client, monkeypatch):
    calls = []
    monkeypatch.setattr(cad, "_download", lambda url: calls.append(url) or b'{"features":[]}')
    for lng in ["24.12000001", "24.12000002", "24.12000001"]:
        assert (
            client.get("/api/v1/map/cadastre/parcels/inspect?lng=" + lng + "&lat=56.95").status_code
            == 200
        )
    assert len(calls) == 2


def test_duplicate_singleflight_and_retryable_failure():
    calls = []

    def load():
        calls.append(1)
        time.sleep(0.05)
        return b"data"

    with ThreadPoolExecutor(max_workers=16) as p:
        assert list(p.map(lambda _: cad._cached("tile", 86400, load), range(16))) == [b"data"] * 16
    assert len(calls) == 1
    with pytest.raises(ValueError):
        cad._cached("bad", 300, lambda: (_ for _ in ()).throw(ValueError("failed")))
    assert cad._cached("bad", 300, lambda: b"ok") == b"ok"


def test_cache_bytes_and_expiry(monkeypatch):
    monkeypatch.setattr(cad._CACHE, "max_bytes", 6)
    cad._cached("a", 300, lambda: b"aaaa")
    cad._cached("b", 300, lambda: b"bbbb")
    assert list(cad._CACHE) == ["b"]
    cad._CACHE["b"] = (time.monotonic() - 1, b"old")
    assert cad._cached("b", 300, lambda: b"new") == b"new"


def test_redirect_denied_and_urllib_response_bound(monkeypatch):
    handler = next(h for h in cad._HTTP.handlers if isinstance(h, HTTPRedirectHandler))
    with pytest.raises(ValueError):
        handler.redirect_request(None, None, 302, "", {}, "https://other.example")

    class Fake:
        def open(self, *a, **kw):
            return BytesIO(b"x" * (cad._MAX_RESPONSE + 1))

    monkeypatch.setattr(cad, "_CLIENT", None)
    monkeypatch.setattr(cad, "_HTTP", Fake())
    with pytest.raises(ValueError):
        cad._download("https://geo-dpps.viss.gov.lv/fixed")


def test_upstream_concurrency_never_exceeds_eight():
    import threading

    lock = threading.Lock()
    active = 0
    maximum = 0

    def load():
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(maximum, active)
        time.sleep(0.03)
        with lock:
            active -= 1
        return b"ok"

    with ThreadPoolExecutor(max_workers=16) as p:
        results = list(p.map(lambda i: cad._cached(f"unique-{i}", 300, load), range(16)))
    assert results == [b"ok"] * 16 and maximum <= 8 and active == 0


def test_pooled_transport_byte_budget(monkeypatch):
    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def raise_for_status(self):
            pass

        def iter_bytes(self):
            yield b"x" * (cad._MAX_RESPONSE + 1)

    class Fake:
        def stream(self, *a):
            return Reply()

    monkeypatch.setattr(cad, "_CLIENT", Fake())
    with pytest.raises(ValueError):
        cad._download("https://geo-dpps.viss.gov.lv/fixed")


def test_urllib_total_body_budget(monkeypatch):
    class Fake:
        def open(self, *a, **kw):
            return BytesIO(b"chunk")

    clock = iter([0, 11])
    monkeypatch.setattr(cad, "_CLIENT", None)
    monkeypatch.setattr(cad, "_HTTP", Fake())
    monkeypatch.setattr(cad.time, "monotonic", lambda: next(clock))
    with pytest.raises(ValueError, match="budget"):
        cad._download("https://geo-dpps.viss.gov.lv/fixed")


@pytest.mark.parametrize("kind", ["parcels", "buildings"])
def test_national_tiles_apply_fixed_overview_style_with_official_geometry(
    client, monkeypatch, kind
):
    requests = []
    monkeypatch.setattr(
        cad, "_download", lambda url, **options: requests.append((url, options)) or png()
    )
    response = client.get(f"/api/v1/map/cadastre/{kind}/4/9/4.png")
    assert response.status_code == 200
    params = parse_qs(urlparse(requests[0][0]).query)
    assert params["LAYERS"] == [cad.SOURCES[kind][1]]
    sld = params["SLD_BODY"][0]
    assert "<ogc:PropertyName>geom</ogc:PropertyName>" in sld
    assert "ScaleDenominator" not in sld
    assert "TextSymbolizer" not in sld
    assert requests[0][1] == {"overview": True}
