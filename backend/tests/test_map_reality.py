import gzip
import json
import struct
from array import array
from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from atlas import map_reality as r


def sample(normals=False, omit_normals=False):
    scene = {"wkid": 3857}
    node = {"mbs": [2683615, 7749608, 10, 20]}
    attrs = {"position": {"valueType": "Float32", "valuesPerElement": 3}, "uv0": {"valueType": "Float32", "valuesPerElement": 2}}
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
    feature = json.loads(data[28:28 + feature_length])
    glb = data[28 + feature_length:]
    assert struct.unpack_from("<III", glb) == (0x46546C67, 2, len(glb))
    size, _ = struct.unpack_from("<II", glb, 12)
    doc = json.loads(glb[20:20 + size])
    binary = glb[28 + size:]
    return feature, doc, binary


@pytest.mark.parametrize("normals,omit", [(False, False), (True, False), (True, True)])
def test_prepared_tile_preserves_geolocation_and_uv(normals, omit):
    args = sample(normals, omit)
    feature, doc, binary = unpack(r.make_glb(*args))
    center = feature["RTC_CENTER"]
    position = []
    for i in range(3):
        q = struct.unpack_from("<3H", binary, i * 8)
        position.extend(q[a] / 65535 * doc["nodes"][0]["scale"][a] + doc["nodes"][0]["translation"][a] for a in range(3))
    assert position[:3] == pytest.approx((0, 0, 0), abs=0.001)
    expected = r._ECEF[3857].transform(2683625, 7749608, 10)
    assert [center[i] + position[3+i] for i in range(3)] == pytest.approx(expected, abs=0.01)
    uv_offset = doc["bufferViews"][1]["byteOffset"]
    assert struct.unpack_from("<6f", binary, uv_offset) == (0, 0, 1, 0, 0, 1)
    assert "KHR_mesh_quantization" in doc["extensionsUsed"]


def test_truncated_geometry_is_rejected():
    scene, node, geometry, texture, schema = sample()
    with pytest.raises(ValueError, match="Truncated"):
        r.make_glb(scene, node, geometry[:20], texture, schema)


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
    assert client.get(base.replace(r.revision(scene), "wrong") + "/nodes/root.json").status_code == 404
    monkeypatch.setattr(r, "CACHE", tmp_path)
    monkeypatch.setattr(r, "prepare", lambda *_: b"prepared")
    result = client.get(base + "/nodes/123.b3dm")
    assert result.status_code == 200 and result.content == b"prepared"
    assert "immutable" in result.headers["cache-control"]


def test_tile_tree_uses_absolute_local_urls_and_source_bounds():
    scene = next(iter(r.SCENES.values()))
    node = {"id": "1", "mbs": [24, 57, 10, 40] if scene["wkid"] == 4326 else [2683615, 7749608, 10, 40], "geometryData": [{}], "children": []}
    tree = r.tile_tree(scene, node)
    assert tree["content"]["uri"].startswith("/api/v1/map/reality/")
    assert tree["geometricError"] == 0
    assert tree["boundingVolume"]["sphere"][-1] == 40
