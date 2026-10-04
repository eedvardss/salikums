import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas import map_basemap as base
from atlas import map_photo as photo


def client(*routers):
    app = FastAPI()
    for router in routers:
        app.include_router(router)
    return TestClient(app)


class Reply:
    def __init__(self, status=200, content=b"", payload=None):
        self.status_code, self.content, self._payload = status, content, payload
        self.headers = {}

    def json(self):
        return self._payload


def webp():
    return b"RIFF" + bytes(8) + b"WEBPtile"


def test_photo_tiles_are_bounded_cached_and_never_upstream_twice(monkeypatch, tmp_path):
    monkeypatch.setattr(photo, "CACHE", tmp_path)
    monkeypatch.setattr(photo, "_MEMORY", photo.OrderedDict())
    monkeypatch.setattr(photo, "_MISSING", {})
    calls = []

    class Upstream:
        def get(self, url):
            calls.append(url)
            return Reply(200, webp())

    monkeypatch.setattr(photo, "_client", Upstream())
    api = client(photo.router)
    assert api.get("/api/v1/map/photo/18/1/1.webp").status_code == 404
    assert api.get("/api/v1/map/photo/4/16/0.webp").status_code == 404
    first = api.get("/api/v1/map/photo/17/74315/40190.webp")
    assert first.status_code == 200 and first.content == webp()
    assert "max-age" in first.headers["cache-control"]
    monkeypatch.setattr(photo, "_MEMORY", photo.OrderedDict())  # force the disk path
    assert api.get("/api/v1/map/photo/17/74315/40190.webp").content == webp()
    assert calls == ["https://tiles.versatiles.org/tiles/satellite/17/74315/40190"]


def test_photo_upstream_failure_is_not_cached_and_404_is_remembered(monkeypatch, tmp_path):
    monkeypatch.setattr(photo, "CACHE", tmp_path)
    monkeypatch.setattr(photo, "_MEMORY", photo.OrderedDict())
    monkeypatch.setattr(photo, "_MISSING", {})
    statuses = iter([500, 200])

    class Upstream:
        def get(self, url):
            code = next(statuses)
            return Reply(code, webp() if code == 200 else b"")

    monkeypatch.setattr(photo, "_client", Upstream())
    api = client(photo.router)
    assert api.get("/api/v1/map/photo/12/1/1.webp").status_code == 502
    assert not photo.tile_path(12, 1, 1).exists()
    assert api.get("/api/v1/map/photo/12/1/1.webp").status_code == 200


def test_basemap_style_is_rewritten_to_local_urls(monkeypatch):
    documents = {
        base.STYLE_PATH: {
            "version": 8,
            "sprite": "https://tiles.openfreemap.org/sprites/ofm_f384/ofm",
            "glyphs": "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
            "sources": {
                "openmaptiles": {"type": "vector", "url": "https://tiles.openfreemap.org/planet"},
                "ne2_shaded": {"type": "raster", "tiles": ["https://tiles.openfreemap.org/natural_earth/ne2sr/{z}/{x}/{y}.png"]},
            },
            "layers": [],
        },
        base.PLANET_PATH: {"tiles": ["https://tiles.openfreemap.org/planet/20260927_080001_pt/{z}/{x}/{y}.pbf"], "maxzoom": 14, "attribution": "OpenFreeMap"},
    }
    monkeypatch.setattr(base, "_json", lambda path: documents[path])
    style, version = base.local_style()
    assert version == "20260927_080001_pt"
    assert style["sources"]["openmaptiles"]["tiles"] == ["/api/v1/map/base/tiles/20260927_080001_pt/{z}/{x}/{y}.pbf"]
    assert style["sources"]["ne2_shaded"]["tiles"] == ["/api/v1/map/base/ne/ne2sr/{z}/{x}/{y}.png"]
    assert style["sprite"].startswith("/api/v1/map/base/sprite/") and style["glyphs"].startswith("/api/v1/map/base/fonts/")
    assert "tiles.openfreemap.org" not in json.dumps(style)
    assert documents[base.STYLE_PATH]["sources"]["openmaptiles"]["url"]  # original untouched


def test_basemap_routes_reject_unexpected_paths_and_serve_cached_tiles(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "ROOT", tmp_path)
    monkeypatch.setattr(base, "_MEMORY", base.OrderedDict())
    seen = []

    def fake_upstream(path):
        seen.append(path)
        return b"\x0a\x00" * 8, None

    monkeypatch.setattr(base, "_upstream", fake_upstream)
    api = client(base.router)
    assert api.get("/api/v1/map/base/tiles/../../../etc/5/1/1.pbf").status_code == 404
    assert api.get("/api/v1/map/base/tiles/20260927_080001_pt/15/1/1.pbf").status_code == 404
    assert api.get("/api/v1/map/base/sprite/evil/ofm.json").status_code == 404
    assert api.get("/api/v1/map/base/fonts/..%2F..%2Fx/0-255.pbf").status_code == 404
    first = api.get("/api/v1/map/base/tiles/20260927_080001_pt/5/18/9.pbf")
    assert first.status_code == 200 and first.headers["content-encoding"] == "gzip"
    monkeypatch.setattr(base, "_MEMORY", base.OrderedDict())
    assert api.get("/api/v1/map/base/tiles/20260927_080001_pt/5/18/9.pbf").content == first.content
    assert seen == ["/planet/20260927_080001_pt/5/18/9.pbf"]
