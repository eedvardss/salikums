import gzip
import json
import struct
from array import array
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps.georiga import b3dm, reality_mesh, reality_overview
from atlas.maps.georiga import reality as r


def sample(normals=False, omit_normals=False):
    scene = {"wkid": 3857}
    node = {"mbs": [2683615, 7749608, 10, 20]}
    attrs = {
        "position": {"valueType": "Float32", "valuesPerElement": 3},
        "uv0": {"valueType": "Float32", "valuesPerElement": 2},
    }
    order = ["position", "uv0"]
    payload = struct.pack("<II", 3, 1) + array("f", [0, 0, 0, 10, 0, 0, 0, 10, 0]).tobytes()
    if normals:
        order.insert(1, "normal")
        attrs["normal"] = {"valueType": "Float32", "valuesPerElement": 3}
        if not omit_normals:
            payload += array("f", [0, 0, 1] * 3).tobytes()
    payload += array("f", [0, 0, 1, 0, 0, 1]).tobytes() + bytes(16)
    schema = {"topology": "PerAttributeArray", "ordering": order, "vertexAttributes": attrs}
    image = BytesIO()
    Image.new("RGB", (8, 8), (120, 30, 20)).save(image, "JPEG")
    return scene, node, payload, image.getvalue(), schema


def unpack(data):
    magic, version, length, feature_length, _, _, _ = struct.unpack_from("<4sIIIIII", data)
    assert (magic, version, length) == (b"b3dm", 1, len(data))
    feature = json.loads(data[28 : 28 + feature_length])
    glb = data[28 + feature_length :]
    assert struct.unpack_from("<III", glb) == (0x46546C67, 2, len(glb))
    size, _ = struct.unpack_from("<II", glb, 12)
    doc = json.loads(glb[20 : 20 + size])
    binary = glb[28 + size :]
    return feature, doc, binary


@pytest.mark.parametrize("normals,omit", [(False, False), (True, False), (True, True)])
def test_prepared_tile_preserves_geolocation_and_uv(normals, omit):
    args = sample(normals, omit)
    feature, doc, binary = unpack(reality_mesh.make_glb(*args))
    center = feature["RTC_CENTER"]
    position = []
    for i in range(3):
        q = struct.unpack_from("<3f", binary, i * 12)
        position.extend(
            q[a] * doc["nodes"][0]["scale"][a] + doc["nodes"][0]["translation"][a] for a in range(3)
        )
    assert position[:3] == pytest.approx((0, 0, 0), abs=0.001)
    expected = reality_mesh._ECEF[3857].transform(2683625, 7749608, 10)
    assert [center[i] + position[3 + i] for i in range(3)] == pytest.approx(expected, abs=0.01)
    uv_offset = doc["bufferViews"][1]["byteOffset"]
    assert struct.unpack_from("<6f", binary, uv_offset) == (0, 0, 1, 0, 0, 1)
    assert doc["accessors"][0]["componentType"] == 5126


def test_truncated_geometry_is_rejected():
    scene, node, geometry, texture, schema = sample()
    with pytest.raises(ValueError, match="Truncated"):
        reality_mesh.make_glb(scene, node, geometry[:20], texture, schema)


def test_disk_cache_survives_repeated_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "CACHE", tmp_path)
    calls = []

    def build():
        calls.append(1)
        return b"prepared model"

    assert gzip.decompress(r.cached("one", build)) == b"prepared model"
    assert gzip.decompress(r.cached("one", build)) == b"prepared model"
    assert len(calls) == 1


def test_routes_allow_only_catalogued_assets(monkeypatch, tmp_path):
    app = FastAPI()
    app.include_router(r.router)
    client = TestClient(app)
    assert client.get("/api/v1/map/reality/unknown/rev/nodes/root.json").status_code == 404
    scene = next(iter(r.SCENES.values()))
    base = r.base(scene)
    assert client.get(base + "/nodes/other.b3dm").status_code == 404
    assert (
        client.get(base.replace(r.revision(scene), "wrong") + "/nodes/root.json").status_code == 404
    )
    monkeypatch.setattr(r, "CACHE", tmp_path)
    monkeypatch.setattr(r, "prepare", lambda *_: b"prepared")
    result = client.get(base + "/nodes/123.b3dm")
    assert result.status_code == 200 and result.content == b"prepared"
    assert "immutable" in result.headers["cache-control"]


def test_tile_tree_uses_absolute_local_urls_and_source_bounds():
    scene = next(iter(r.SCENES.values()))
    node = {
        "id": "1",
        "mbs": [24, 57, 10, 40] if scene["wkid"] == 4326 else [2683615, 7749608, 10, 40],
        "geometryData": [{}],
        "children": [],
    }
    tree = r.tile_tree(scene, node)
    assert tree["content"]["uri"].startswith("/api/v1/map/reality/")
    assert tree["geometricError"] == 0
    assert tree["boundingVolume"]["sphere"][-1] == 40


def test_tileset_embeds_several_levels_and_skips_empty_children(monkeypatch):
    scene = next(iter(r.SCENES.values()))
    center = [24, 57, 10, 40] if scene["wkid"] == 4326 else [2683615, 7749608, 10, 40]

    def node(i, kids=(), geometry=True):
        item = {
            "id": i,
            "mbs": center,
            "lodSelection": [],
            "children": [{"id": k, "mbs": center} for k in kids],
        }
        if geometry:
            item["geometryData"] = True
        return item

    nodes = {
        "root": node("root", ["1", "2"]),
        "1": node("1", ["3"]),
        "2": {"ghost": True, "mbs": [0, 0, 0, 0.001], "lodSelection": [], "children": []},
        "3": node("3", ["4"]),
        "4": node("4", ["5"]),
        "5": node("5"),
    }
    monkeypatch.setattr(r, "source_json", lambda scene_id, path: nodes[path.rsplit("/", 1)[-1]])
    tree = json.loads(
        gzip.decompress(r.cached.__wrapped__(scene, "root"))
        if hasattr(r.cached, "__wrapped__")
        else r.tileset(scene, "root", depth=3)
    )["root"]

    def uris(tile):
        found = [tile["content"]["uri"]] if "content" in tile else []
        for child in tile.get("children", []):
            found += uris(child)
        return found

    flat = uris(tree)
    assert any(u.endswith("/nodes/lod-root.b3dm") for u in flat)
    assert any(
        u.endswith("/nodes/3.b3dm") for u in flat
    )  # grandchild is inline, no extra round trip
    assert any(
        u.endswith("/nodes/5.json?v=" + r.TILESET_LAYOUT) for u in flat
    )  # beyond the depth stays lazy
    assert not any("/nodes/2." in u for u in flat)  # ghost child dropped


def test_overview_is_a_small_valid_b3dm_covering_the_scene(monkeypatch):
    scene, node, _geometry, texture, schema = sample()
    # A flat 2-triangle quad plus a tall box edge so heights vary.
    quad = array("f", [0, 0, 0, 40, 0, 0, 0, 40, 0, 40, 0, 0, 40, 40, 5, 0, 40, 0])
    uvs = array("f", [0, 0, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1])
    payload = struct.pack("<II", 6, 1) + quad.tobytes() + uvs.tobytes() + bytes(16)
    monkeypatch.setattr(reality_overview, "photo_texture", lambda *a: None)
    data = reality_overview.make_overview(scene, node, [(node, payload, texture)], schema)
    _feature, doc, _binary = unpack(data)
    assert doc["accessors"][2]["count"] % 3 == 0 and doc["accessors"][2]["count"] > 0
    assert doc["images"][0]["mimeType"] == "image/jpeg"


def test_transient_overview_failure_is_not_cached(monkeypatch, tmp_path):
    scene = next(iter(r.SCENES.values()))
    node = {"id": "root", "mbs": [2683615, 7749608, 10, 40], "geometryData": True, "children": []}
    monkeypatch.setattr(r, "CACHE", tmp_path)
    monkeypatch.setattr(
        r, "source_json", lambda _, path: node if path else {"store": {"defaultGeometrySchema": {}}}
    )
    monkeypatch.setattr(r, "overview_sources", lambda *_: ["root"])

    def failed(*_):
        raise RuntimeError("3D source HTTP 503")

    monkeypatch.setattr(r, "upstream", failed)
    app = FastAPI()
    app.include_router(r.router)
    response = TestClient(app).get(r.base(scene) + "/nodes/lod-root.b3dm")
    assert response.status_code == 502
    assert not list(tmp_path.glob("*.gz"))
    monkeypatch.setattr(r, "upstream", lambda *_: b"recovered source")
    monkeypatch.setattr(r, "make_overview", lambda *_: b"healthy overview")
    response = TestClient(app).get(r.base(scene) + "/nodes/lod-root.b3dm")
    assert response.status_code == 200 and response.content == b"healthy overview"


def test_transport_oserrors_remain_retryable(monkeypatch):
    from urllib.error import URLError

    for error in (URLError("temporary connection failure"), TimeoutError("timeout")):

        def failed(*_, error=error):
            raise error

        monkeypatch.setattr(r, "prepare", failed)
        with pytest.raises(type(error)):
            r.prepare_or_empty({}, "root")


def test_positions_are_four_byte_aligned():
    _, doc, _ = unpack(reality_mesh.make_glb(*sample()))
    accessor = doc["accessors"][0]
    view = doc["bufferViews"][accessor["bufferView"]]
    stride = view.get("byteStride", 3 * {5123: 2, 5126: 4}[accessor["componentType"]])
    assert stride % 4 == 0


def test_geographic_overview_keeps_metric_resolution(monkeypatch):
    scene, node, _, texture, schema = sample()
    scene["wkid"] = 4326
    node["mbs"] = [24, 57, 10, 4000]
    quad = array("f", [0, 0, 0, 0.04, 0, 0, 0, 0.04, 0, 0.04, 0, 0, 0.04, 0.04, 5, 0, 0.04, 0])
    uvs = array("f", [0, 0, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1])
    payload = struct.pack("<II", 6, 1) + quad.tobytes() + uvs.tobytes() + bytes(16)
    monkeypatch.setattr(reality_overview, "photo_texture", lambda *a: None)
    feature, doc, binary = unpack(
        reality_overview.make_overview(scene, node, [(node, payload, texture)], schema)
    )
    assert doc["accessors"][0]["count"] > 1000
    import numpy as np

    positions = np.frombuffer(binary, dtype="<f4", count=doc["accessors"][0]["count"] * 3).reshape(
        -1, 3
    )
    absolute = (
        positions * doc["nodes"][0]["scale"]
        + doc["nodes"][0]["translation"]
        + feature["RTC_CENTER"]
    )
    lon, lat, _ = reality_mesh._ECEF[4326].transform(*absolute.T, direction="INVERSE")
    assert 23.999 <= lon.min() <= lon.max() <= 24.041
    assert 56.999 <= lat.min() <= lat.max() <= 57.041


@pytest.mark.parametrize("stride", [6, 8])
def test_legacy_position_layouts_migrate_without_geometry_changes(stride):
    # Minimal legacy GLB with distinct values at every vertex, including the
    # misaligned second vertex. Its node transform must survive the upgrade.
    positions = [(0, 1, 2), (300, 1000, 5000), (65535, 45000, 20000)]
    binary = b"".join(struct.pack("<3H", *p) + bytes(stride - 6) for p in positions)
    doc = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(binary),
                **({"byteStride": stride} if stride == 8 else {}),
            }
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5123, "normalized": True, "count": 3, "type": "VEC3"}
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "nodes": [{"mesh": 0, "scale": [20, 30, 40], "translation": [1, 2, 3]}],
    }
    js = b3dm.compact(doc)
    js += b" " * (-len(js) % 4)
    binary += bytes(-len(binary) % 4)
    glb = (
        struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(binary))
        + struct.pack("<II", len(js), 0x4E4F534A)
        + js
        + struct.pack("<II", len(binary), 0x004E4942)
        + binary
    )
    feature = b'{"BATCH_LENGTH":0}'
    feature += b" " * (-(28 + len(feature)) % 8)
    raw = (
        struct.pack("<4sIIIIII", b"b3dm", 1, 28 + len(feature) + len(glb), len(feature), 0, 0, 0)
        + feature
        + glb
    )
    upgraded = b3dm.repack_b3dm(raw)
    _, actual, data = unpack(upgraded)
    assert actual["nodes"] == doc["nodes"]
    assert actual["accessors"][0]["componentType"] == 5126
    assert struct.unpack_from("<9f", data) == pytest.approx(
        [v / 65535 for p in positions for v in p], abs=1e-7
    )
    assert b3dm.repack_b3dm(upgraded) is None


def test_legacy_empty_cache_is_refetched(monkeypatch, tmp_path):
    import hashlib

    scene = next(iter(r.SCENES.values()))
    monkeypatch.setattr(r, "CACHE", tmp_path / "v4")
    old_rev = hashlib.sha256(b3dm.compact(["v3", scene["updated"], scene["url"]])).hexdigest()[:12]
    key = f"{scene['id']}/{old_rev}/123.b3dm"
    old = tmp_path / "v3" / (hashlib.sha256(key.encode()).hexdigest() + ".gz")
    old.parent.mkdir()
    old.write_bytes(gzip.compress(b3dm.empty_b3dm()))
    calls = []

    def fresh(*args):
        calls.append(args)
        return b"healthy mesh"

    monkeypatch.setattr(r, "prepare_or_empty", fresh)
    assert r.prepare_cached_mesh(scene, "123") == b"healthy mesh"
    assert len(calls) == 1


def test_legacy_hierarchy_is_reused_with_new_asset_urls(monkeypatch, tmp_path):
    scene = next(iter(r.SCENES.values()))
    monkeypatch.setattr(r, "CACHE", tmp_path / "v4")
    path, revision = r.legacy_asset(scene, "root.json")
    path.parent.mkdir()
    old_url = f"/api/v1/map/reality/{scene['id']}/{revision}/nodes/123.b3dm"
    path.write_bytes(gzip.compress(b3dm.compact({"root": {"content": {"uri": old_url}}})))

    def never_fetch(*_):
        raise AssertionError("healthy cached hierarchy must not be refetched")

    monkeypatch.setattr(r, "tileset", never_fetch)
    document = json.loads(r.prepare_cached_tileset(scene, "root"))
    assert document["root"]["content"]["uri"] == r.base(scene) + "/nodes/123.b3dm"
