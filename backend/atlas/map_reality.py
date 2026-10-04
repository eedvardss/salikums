"""On-demand, locally cached GEO RIGA mesh -> compact 3D Tiles.

Only catalogued public services are reachable. No generic URL proxy. Geometry is
reprojected once; each browser tile contains its texture, avoiding I3S fan-out.
"""
from array import array
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import gzip
import hashlib
import json
import math
import os
import re
import struct
import threading
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler

from fastapi import APIRouter, HTTPException, Response
from PIL import Image
from pyproj import Transformer

router = APIRouter()
ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((Path(__file__).parent / "data/riga-reality.json").read_text())
SCENES = {s["id"]: s for s in CATALOG}
VERSION = "v3"
CACHE = ROOT / ".runtime/reality-tiles" / VERSION
LOCKS = [threading.Lock() for _ in range(64)]
NETWORK = threading.BoundedSemaphore(6)
_last_trim = 0.0
_trim_lock = threading.Lock()
_ECEF = {wkid: Transformer.from_crs(wkid, 4978, always_xy=True) for wkid in (3857, 4326)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(NoRedirect())


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def trim_cache():
    global _last_trim
    if time.monotonic() - _last_trim < 60 or not _trim_lock.acquire(False):
        return
    try:
        _last_trim = time.monotonic()
        files = [(p, p.stat()) for p in CACHE.rglob("*.gz")]
        size = sum(s.st_size for _, s in files)
        for p, s in sorted(files, key=lambda pair: pair[1].st_mtime):
            if size <= 2 * 1024**3:
                break
            p.unlink(missing_ok=True)
            size -= s.st_size
    finally:
        _trim_lock.release()


def cached(key, make):
    path = CACHE / (hashlib.sha256(key.encode()).hexdigest() + ".gz")
    if path.exists():
        return path.read_bytes()
    lock = LOCKS[int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % len(LOCKS)]
    # Source metadata uses a separate in-memory cache: builders never recurse
    # into this prepared-asset lock.
    with lock:
        if path.exists():
            return path.read_bytes()
        data = gzip.compress(make(), compresslevel=5, mtime=0)
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    trim_cache()
    return data


@lru_cache(maxsize=8192)
def source_json(scene_id, path):
    # Small immutable-per-process metadata cache; prepared output also persists.
    return json.loads(upstream(scene_id, path))


def upstream(scene_id, path):
    scene = SCENES[scene_id]
    url = scene["url"] + ("/" + path if path else "?f=json")
    with NETWORK, HTTP.open(Request(url, headers={"Accept-Encoding": "gzip"}), timeout=20) as res:
        raw = res.read(64 * 1024**2 + 1)
    if len(raw) > 64 * 1024**2:
        raise ValueError("Tile exceeds source budget")
    if raw[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            raw = stream.read(64 * 1024**2 + 1)
    if len(raw) > 64 * 1024**2:
        raise ValueError("Decoded tile exceeds budget")
    return raw


def sphere(scene, node):
    x, y, z, radius = node["mbs"]
    wkid = 3857 if scene["wkid"] in (3857, 102100) else 4326
    # Source radius retained conservatively to avoid clipping tall/edge content.
    return [*_ECEF[wkid].transform(x, y, z), radius]


def error(node):
    if not node.get("children"):
        return 0
    threshold = next((s["maxError"] for s in node.get("lodSelection", []) if s["metricType"] == "maxScreenThreshold"), 320)
    return 32 * node["mbs"][3] / max(1, threshold)


def revision(scene):
    return hashlib.sha256(compact([VERSION, scene["updated"], scene["url"]])).hexdigest()[:12]


def base(scene):
    return f"/api/v1/map/reality/{scene['id']}/{revision(scene)}"


def tile_tree(scene, node):
    item = {"boundingVolume": {"sphere": sphere(scene, node)}, "geometricError": error(node), "refine": "REPLACE"}
    if node.get("geometryData"):
        item["content"] = {"uri": f"{base(scene)}/nodes/{node['id']}.b3dm"}
    item["children"] = [{"boundingVolume": {"sphere": sphere(scene, child)}, "geometricError": max(error(node), 1), "content": {"uri": f"{base(scene)}/nodes/{child['id']}.json"}} for child in node.get("children", [])]
    return item


def tileset(scene, node_id):
    node = source_json(scene["id"], f"nodes/{node_id}")
    tree = tile_tree(scene, node)
    if node_id == "root":
        # One small root request includes first geometry level, avoiding a
        # serial metadata round trip before the first pixels can arrive.
        with ThreadPoolExecutor(max_workers=4) as pool:
            children = list(pool.map(lambda c: source_json(scene["id"], f"nodes/{c['id']}"), node.get("children", [])))
        tree["children"] = [tile_tree(scene, c) for c in children]
    return compact({"asset": {"version": "1.0", "gltfUpAxis": "Z", "copyright": "GEO RĪGA · Rīgas valstspilsētas pašvaldība · CC BY 4.0"}, "geometricError": tree["geometricError"], "root": tree})


def make_glb(scene, node, geometry, texture, schema):
    if schema.get("topology") != "PerAttributeArray":
        raise ValueError("Unsupported geometry layout")
    count, features = struct.unpack_from("<II", geometry)
    if count > 1_000_000 or count == 0 or count % 3:
        raise ValueError("Invalid triangle count")
    offset, attrs = 8, {}
    types = {"Float32": ("f", 4), "UInt8": ("B", 1), "UInt16": ("H", 2)}
    ordering = list(schema["ordering"])
    expected = sum(types[schema["vertexAttributes"][name]["valueType"]][1] * schema["vertexAttributes"][name]["valuesPerElement"] * count for name in ordering) + 8 + features * 16
    # Some published tiles omit normals despite the layer default. Accept only
    # the exact alternate layout, never guess offsets in a truncated payload.
    if "normal" in ordering and len(geometry) == expected - count * 12:
        ordering.remove("normal")
    for name in ordering:
        spec = schema["vertexAttributes"][name]
        code, size = types[spec["valueType"]]
        length = count * spec["valuesPerElement"] * size
        if offset + length > len(geometry):
            raise ValueError("Truncated geometry")
        a = array(code)
        a.frombytes(geometry[offset:offset + length])
        attrs[name] = a
        offset += length
    positions = attrs["position"]
    wkid = 3857 if scene["wkid"] in (3857, 102100) else 4326
    cx, cy, cz, _ = node["mbs"]
    origin = _ECEF[wkid].transform(cx, cy, cz)
    xyz = _ECEF[wkid].transform([cx + v for v in positions[0::3]], [cy + v for v in positions[1::3]], [cz + v for v in positions[2::3]])
    result = array("f", [0]) * (count * 3)
    for axis in range(3):
        result[axis::3] = array("f", (v - origin[axis] for v in xyz[axis]))
    image = Image.open(BytesIO(texture)).convert("RGB")
    image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    jpg = BytesIO()
    image.save(jpg, "JPEG", quality=82, optimize=True)
    binary = bytearray()
    views, accessors = [], []

    def add(data, target=None):
        binary.extend(b"\x00" * (-len(binary) % 4))
        views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), **({"target": target} if target else {})})
        binary.extend(data)
        return len(views) - 1

    # Quantize within this tile, preserving millimetre-scale detail in close-up
    # tiles. Index shared vertices so neither network nor GPU repeats triangles.
    minimum = [min(result[a::3]) for a in range(3)]
    span = [max(result[a::3]) - minimum[a] or 1 for a in range(3)]
    uv = attrs["uv0"]
    unique, packed, texcoords, indices = {}, array("H"), array("f"), []
    for i in range(count):
        q = tuple(round((result[i*3+a] - minimum[a]) / span[a] * 65535) for a in range(3))
        key = (*q, uv[i*2], uv[i*2+1])
        index = unique.get(key)
        if index is None:
            index = len(unique)
            unique[key] = index
            packed.extend((*q, 0))  # 8-byte stride meets glTF vertex alignment.
            texcoords.extend(key[3:])
        indices.append(index)
    vertices = len(unique)
    position_view = add(packed.tobytes(), 34962)
    views[position_view]["byteStride"] = 8
    accessors.append({"bufferView": position_view, "componentType": 5123, "normalized": True, "count": vertices, "type": "VEC3", "min": [min(packed[a::4]) for a in range(3)], "max": [max(packed[a::4]) for a in range(3)]})
    accessors.append({"bufferView": add(texcoords.tobytes(), 34962), "componentType": 5126, "count": vertices, "type": "VEC2"})
    short_indices = vertices <= 65535
    accessors.append({"bufferView": add(array("H" if short_indices else "I", indices).tobytes(), 34963), "componentType": 5123 if short_indices else 5125, "count": count, "type": "SCALAR"})
    image_view = add(jpg.getvalue())
    doc = {"asset": {"version": "2.0"}, "extensionsUsed": ["KHR_materials_unlit", "KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"], "buffers": [{"byteLength": len(binary)}], "bufferViews": views, "accessors": accessors, "images": [{"bufferView": image_view, "mimeType": "image/jpeg"}], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}], "textures": [{"source": 0, "sampler": 0}], "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 1}, "extensions": {"KHR_materials_unlit": {}}, "doubleSided": True}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}], "nodes": [{"mesh": 0, "scale": span, "translation": minimum}], "scenes": [{"nodes": [0]}], "scene": 0}
    js = compact(doc)
    js += b" " * (-len(js) % 4)
    binary.extend(b"\x00" * (-len(binary) % 4))
    glb = struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(binary)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binary), 0x004E4942) + binary
    feature = compact({"BATCH_LENGTH": 0, "RTC_CENTER": origin})
    feature += b" " * (-(28 + len(feature)) % 8)
    return struct.pack("<4sIIIIII", b"b3dm", 1, 28 + len(feature) + len(glb), len(feature), 0, 0, 0) + feature + glb


def prepare(scene, node_id):
    node = source_json(scene["id"], f"nodes/{node_id}")
    layer = source_json(scene["id"], "")
    # Legacy geometry 0 and JPEG texture 0 are published alongside GPU-specific
    # variants. Convert once here; browsers need no I3S/Draco/WASM runtime.
    with ThreadPoolExecutor(max_workers=2) as pool:
        geometry = pool.submit(upstream, scene["id"], f"nodes/{node_id}/geometries/0")
        texture = pool.submit(upstream, scene["id"], f"nodes/{node_id}/textures/0")
        return make_glb(scene, node, geometry.result(), texture.result(), layer["store"]["defaultGeometrySchema"])


@router.get("/api/v1/map/reality/catalog")
def catalog():
    return Response(compact([{**s, "tileset": f"{base(s)}/nodes/root.json"} for s in CATALOG]), media_type="application/json", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/v1/map/reality/{scene_id}/{rev}/nodes/{node_file}")
def asset(scene_id: str, rev: str, node_file: str):
    scene = SCENES.get(scene_id)
    match = re.fullmatch(r"(root|[0-9]+)\.(json|b3dm)", node_file)
    if not scene or not match or rev != revision(scene):
        raise HTTPException(404)
    node_id, kind = match.groups()
    try:
        body = cached(f"{scene_id}/{rev}/{node_file}", lambda: tileset(scene, node_id) if kind == "json" else prepare(scene, node_id))
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception("3D tile preparation failed: %s/%s", scene_id, node_file)
        raise HTTPException(502, "3D datu fragments pagaidām nav pieejams") from exc
    return Response(body, media_type="application/json" if kind == "json" else "application/octet-stream", headers={"Content-Encoding": "gzip", "Cache-Control": "public, max-age=31536000, immutable", "Vary": "Accept-Encoding", "X-Content-Type-Options": "nosniff"})
