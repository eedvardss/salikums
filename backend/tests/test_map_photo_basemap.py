import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from atlas.maps import basemap as base
from atlas.maps import photo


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
    photo._MEMORY.clear()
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
    photo._MEMORY.clear()  # force the disk path
    assert api.get("/api/v1/map/photo/17/74315/40190.webp").content == webp()
    assert calls == ["https://tiles.versatiles.org/tiles/satellite/17/74315/40190"]


def test_photo_upstream_failure_is_not_cached_and_404_is_remembered(monkeypatch, tmp_path):
    monkeypatch.setattr(photo, "CACHE", tmp_path)
    photo._MEMORY.clear()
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
                "ne2_shaded": {
                    "type": "raster",
                    "tiles": ["https://tiles.openfreemap.org/natural_earth/ne2sr/{z}/{x}/{y}.png"],
                },
            },
            "layers": [],
        },
        base.PLANET_PATH: {
            "tiles": ["https://tiles.openfreemap.org/planet/20260927_080001_pt/{z}/{x}/{y}.pbf"],
            "maxzoom": 14,
            "attribution": "OpenFreeMap",
        },
    }
    monkeypatch.setattr(base, "_json", lambda path: documents[path])
    style, version = base.local_style()
    assert version == "20260927_080001_pt"
    assert style["sources"]["openmaptiles"]["tiles"] == [
        "/api/v1/map/base/tiles/20260927_080001_pt/{z}/{x}/{y}.pbf"
    ]
    assert style["sources"]["ne2_shaded"]["tiles"] == ["/api/v1/map/base/ne/ne2sr/{z}/{x}/{y}.png"]
    assert style["sprite"].startswith("/api/v1/map/base/sprite/") and style["glyphs"].startswith(
        "/api/v1/map/base/fonts/"
    )
    assert "tiles.openfreemap.org" not in json.dumps(style)
    assert documents[base.STYLE_PATH]["sources"]["openmaptiles"]["url"]  # original untouched


def test_basemap_routes_reject_unexpected_paths_and_serve_cached_tiles(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "ROOT", tmp_path)
    base._MEMORY.clear()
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
    base._MEMORY.clear()
    assert api.get("/api/v1/map/base/tiles/20260927_080001_pt/5/18/9.pbf").content == first.content
    assert seen == ["/planet/20260927_080001_pt/5/18/9.pbf"]


def test_glyph_fontstacks_cannot_carry_percent_encoded_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "ROOT", tmp_path)
    base._MEMORY.clear()
    seen = []
    monkeypatch.setattr(base, "_upstream", lambda path: (seen.append(path), (b"glyphs", None))[1])
    # Route parameters arrive percent-decoded once; these values would reach the upstream
    # host as /fonts/%2e%2e/... and /fonts/%2e%2e%2fplanet/..., outside the glyph tree.
    for fontstack in ("%2e%2e", "%2e%2e%2fplanet", "a%b"):
        with pytest.raises(HTTPException) as refused:
            base.glyphs(fontstack, "0-255")
        assert refused.value.status_code == 404
    api = client(base.router)
    assert api.get("/api/v1/map/base/fonts/Noto%20Sans%20Regular/0-255.pbf").content == b"glyphs"
    assert seen == ["/fonts/Noto%20Sans%20Regular/0-255.pbf"]


def test_failed_metadata_refresh_keeps_the_stored_fallback_intact(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "ROOT", tmp_path)
    monkeypatch.setattr(base, "_META", {})
    stored = tmp_path / "meta_planet.json"
    stored.write_text(json.dumps({"tiles": ["old"]}))

    class Client:
        def get(self, url):
            return Reply(payload={"tiles": ["new"]})

    class BrokenJSON:
        loads = staticmethod(json.loads)

        @staticmethod
        def dumps(value):
            return '{"tiles": ["\ud800"]}'  # cannot be written as UTF-8: the write fails midway

    monkeypatch.setattr(base, "_client", Client())
    monkeypatch.setattr(base, "json", BrokenJSON)
    assert base._json("/planet") == {"tiles": ["old"]}
    assert json.loads(stored.read_text()) == {"tiles": ["old"]}
