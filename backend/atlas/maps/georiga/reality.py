"""On-demand, locally cached GEO RIGA mesh -> compact 3D Tiles.

Only catalogued public services are reachable. No generic URL proxy. Geometry is
reprojected once; each browser tile contains its texture, avoiding I3S fan-out.
"""

import gzip
import hashlib
import json
import logging
import os
import re
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
from urllib.request import Request

import numpy as np
from fastapi import APIRouter, HTTPException, Response
from PIL import Image
from pyproj import Transformer

from ...core.paths import DATA, ROOT
from ..cache import no_redirect_opener, write_atomic

router = APIRouter()
CATALOG = json.loads((DATA / "riga-reality.json").read_text())
SCENES = {s["id"]: s for s in CATALOG}
VERSION = "v4"
CACHE = ROOT / ".runtime/reality-tiles" / VERSION
LOCKS = [threading.Lock() for _ in range(64)]
NETWORK = threading.BoundedSemaphore(14)
METADATA = threading.BoundedSemaphore(24)
_META_POOL = ThreadPoolExecutor(max_workers=24, thread_name_prefix="reality-meta")
# Rīga's mesh is static: keep generously (override with ATLAS_REALITY_CACHE_GB).
CACHE_LIMIT = int(float(os.environ.get("ATLAS_REALITY_CACHE_GB", "128")) * 1024**3)
ROOT_DEPTH = 3
SUBTREE_DEPTH = 3
# Tileset JSON layout generation: bumping it re-keys disk and browser caches
# for JSON only; prepared b3dm tiles are unchanged and stay valid.
TILESET_LAYOUT = "t4"
_last_trim = time.monotonic()
_trim_lock = threading.Lock()
_ECEF = {wkid: Transformer.from_crs(wkid, 4978, always_xy=True) for wkid in (3857, 4326)}
_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True)


class InvalidMesh(ValueError):
    """Confirmed malformed mesh bytes, never a transport failure."""


HTTP = no_redirect_opener()
_LOG = logging.getLogger(__name__)
_SOURCE_BUDGET = 64 * 1024**2


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def trim_cache():
    # Scanning a large cache must never run on a request's critical path.
    if time.monotonic() - _last_trim < 600 or _trim_lock.locked():
        return
    threading.Thread(target=_trim_now, daemon=True).start()


def _trim_now():
    global _last_trim
    if not _trim_lock.acquire(False):
        return
    try:
        _last_trim = time.monotonic()
        files = [(p, p.stat()) for p in CACHE.rglob("*.gz")]
        size = sum(s.st_size for _, s in files)
        for p, s in sorted(files, key=lambda pair: pair[1].st_atime):
            if size <= CACHE_LIMIT:
                break
            p.unlink(missing_ok=True)
            size -= s.st_size
    finally:
        _trim_lock.release()


def cached(key, make):
    digest = hashlib.sha256(key.encode()).hexdigest()
    path = CACHE / (digest + ".gz")
    if path.exists():
        return path.read_bytes()
    # Source metadata uses a separate in-memory cache: builders never recurse
    # into this prepared-asset lock.
    with LOCKS[int(digest[:8], 16) % len(LOCKS)]:
        if path.exists():
            return path.read_bytes()
        data = gzip.compress(make(), compresslevel=5, mtime=0)
        write_atomic(path, data)
    trim_cache()
    return data


def compact_node(node):
    """Only what tile trees and conversion read; keeps 100k+ cached nodes small."""
    if "mbs" not in node:
        # The service lists a few children whose node document is empty.
        return {"ghost": True, "mbs": [0, 0, 0, 0.001], "lodSelection": [], "children": []}
    result = {
        "id": node.get("id"),
        "mbs": node["mbs"],
        "lodSelection": node.get("lodSelection", []),
    }
    if node.get("geometryData"):
        result["geometryData"] = True
    result["children"] = [{"id": c["id"], "mbs": c["mbs"]} for c in node.get("children", [])]
    return result


@lru_cache(maxsize=131072)
def source_json(scene_id, path):
    # Immutable-per-process metadata cache; prepared output also persists.
    value = json.loads(upstream(scene_id, path))
    return compact_node(value) if path.startswith("nodes/") else value


try:
    import httpx
except ImportError:  # the base installation keeps the bounded urllib path
    httpx = None
# Pooled keep-alive connections: a TLS handshake per node document tripled the
# cost of crawling a tile tree.
_POOL = (
    httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(20, connect=5, pool=30),
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=32),
        headers={"Accept-Encoding": "gzip"},
    )
    if httpx
    else None
)


def upstream(scene_id, path):
    scene = SCENES[scene_id]
    url = scene["url"] + ("/" + path if path else "?f=json")
    if _POOL is not None:
        with NETWORK, _POOL.stream("GET", url) as res:
            if res.status_code != 200:
                raise RuntimeError(f"3D source HTTP {res.status_code}")
            buffer = bytearray()
            for chunk in res.iter_raw():
                buffer += chunk
                if len(buffer) > _SOURCE_BUDGET:
                    break
            raw = bytes(buffer)
    else:
        with (
            NETWORK,
            HTTP.open(Request(url, headers={"Accept-Encoding": "gzip"}), timeout=20) as res,
        ):
            raw = res.read(_SOURCE_BUDGET + 1)
    if len(raw) > _SOURCE_BUDGET:
        raise ValueError("Tile exceeds source budget")
    if raw[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            raw = stream.read(_SOURCE_BUDGET + 1)
    if len(raw) > _SOURCE_BUDGET:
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
    threshold = next(
        (
            s["maxError"]
            for s in node.get("lodSelection", [])
            if s["metricType"] == "maxScreenThreshold"
        ),
        320,
    )
    return 32 * node["mbs"][3] / max(1, threshold)


@lru_cache(maxsize=256)
def _revision(updated, url):
    return hashlib.sha256(compact([VERSION, updated, url])).hexdigest()[:12]


def revision(scene):
    return _revision(scene["updated"], scene["url"])


def base(scene):
    return f"/api/v1/map/reality/{scene['id']}/{revision(scene)}"


def tile_tree(scene, node, depth=0, nodes=None):
    """Tile for `node`. `depth` levels of descendants are embedded so the client
    needs one request per few levels instead of one per level."""
    item = {
        "boundingVolume": {"sphere": sphere(scene, node)},
        "geometricError": error(node),
        "refine": "REPLACE",
    }
    if node.get("geometryData"):
        item["content"] = {"uri": f"{base(scene)}/nodes/{node['id']}.b3dm"}
    children = node.get("children", [])
    if depth > 0 and children:
        loaded = nodes(children) if nodes else children
        item["children"] = [
            tile_tree(scene, child, depth - 1, nodes) for child in loaded if not child.get("ghost")
        ]
    else:
        prefix = base(scene)
        item["children"] = [
            {
                "boundingVolume": {"sphere": sphere(scene, child)},
                "geometricError": max(error(node), 1),
                "content": {"uri": f"{prefix}/nodes/{child['id']}.json?v={TILESET_LAYOUT}"},
            }
            for child in children
        ]
    return item


def load_nodes(scene_id):
    def load(children):
        def one(child):
            with METADATA:
                return source_json(scene_id, f"nodes/{child['id']}")

        return (
            list(_META_POOL.map(one, children)) if len(children) > 1 else [one(c) for c in children]
        )

    return load


def tileset(scene, node_id, depth=None):
    node = source_json(scene["id"], f"nodes/{node_id}")
    if node.get("ghost"):
        return compact(
            {
                "asset": {"version": "1.0"},
                "geometricError": 0,
                "root": {
                    "boundingVolume": {"sphere": [0, 0, 0, 0.001]},
                    "geometricError": 0,
                    "refine": "REPLACE",
                    "children": [],
                },
            }
        )
    if depth is None:
        depth = ROOT_DEPTH if node_id == "root" else SUBTREE_DEPTH
    tree = tile_tree(scene, node, depth, load_nodes(scene["id"]))
    if node_id == "root" and overview_sources(scene["id"]):
        # A few-thousand-triangle stand-in so a zoomed-out city costs kilobytes,
        # not the full-detail root of every scene.
        tree = {
            "boundingVolume": tree["boundingVolume"],
            "geometricError": max(tree["geometricError"], 1) * 3,
            "refine": "REPLACE",
            "content": {"uri": f"{base(scene)}/nodes/lod-root.b3dm"},
            "children": [tree],
        }
    asset = {
        "version": "1.0",
        "gltfUpAxis": "Z",
        "copyright": "GEO RĪGA · Rīgas valstspilsētas pašvaldība · CC BY 4.0",
    }
    return compact({"asset": asset, "geometricError": tree["geometricError"], "root": tree})


def read_soup(geometry, schema):
    if schema.get("topology") != "PerAttributeArray":
        raise ValueError("Unsupported geometry layout")
    count, features = struct.unpack_from("<II", geometry)
    if count > 1_000_000 or count == 0 or count % 3:
        raise ValueError("Invalid triangle count")
    offset, attrs = 8, {}
    types = {"Float32": ("f", 4), "UInt8": ("B", 1), "UInt16": ("H", 2)}
    NUMPY_TYPES = {"f": "<f4", "B": "u1", "H": "<u2"}
    ordering = list(schema["ordering"])
    expected = (
        sum(
            types[schema["vertexAttributes"][name]["valueType"]][1]
            * schema["vertexAttributes"][name]["valuesPerElement"]
            * count
            for name in ordering
        )
        + 8
        + features * 16
    )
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
        attrs[name] = np.frombuffer(
            geometry, dtype=NUMPY_TYPES[code], count=length // size, offset=offset
        )
        offset += length
    return count, attrs


def make_glb(scene, node, geometry, texture, schema):
    count, attrs = read_soup(geometry, schema)
    wkid = 3857 if scene["wkid"] in (3857, 102100) else 4326
    cx, cy, cz, _ = node["mbs"]
    origin = _ECEF[wkid].transform(cx, cy, cz)
    positions = attrs["position"].astype(np.float64).reshape(count, 3)
    x, y, z = _ECEF[wkid].transform(
        cx + positions[:, 0], cy + positions[:, 1], cz + positions[:, 2]
    )
    result = np.empty((count, 3), dtype=np.float32)
    for axis, values in enumerate((x, y, z)):
        result[:, axis] = np.asarray(values, dtype=np.float64) - origin[axis]
    image = Image.open(BytesIO(texture)).convert("RGB")
    image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    jpg = BytesIO()
    image.save(jpg, "JPEG", quality=82, optimize=True)
    # Quantize within this tile, preserving millimetre-scale detail in close-up
    # tiles. Index shared vertices so neither network nor GPU repeats triangles.
    minimum = [float(result[:, a].min()) for a in range(3)]
    span = [float(result[:, a].max()) - minimum[a] or 1 for a in range(3)]
    uv = attrs["uv0"].astype(np.float32).reshape(count, 2)
    q = np.rint((result.astype(np.float64) - np.array(minimum)) / np.array(span) * 65535).astype(
        np.uint16
    )
    keys = np.empty(count, dtype=[("q", "<u2", 3), ("uv", "<f4", 2)])
    keys["q"], keys["uv"] = q, uv
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    # np.unique sorts; restore first-occurrence order so output is stable.
    order = np.argsort(first, kind="stable")
    rank = np.empty(len(order), dtype=np.int64)
    rank[order] = np.arange(len(order))
    indices = rank[inverse.reshape(-1)]
    picks = first[order]
    return pack_b3dm(origin, result[picks], uv[picks], indices, jpg.getvalue())


def repack_b3dm(data):
    """Upgrade legacy ushort positions to aligned, tightly packed float VEC3.

    Both the old padded layout and the nonconforming six-byte layout are
    accepted. An empty legacy tile is never reusable: it may encode an outage.
    """
    _magic, _, _, feature_json, feature_bin, batch_json, batch_bin = struct.unpack_from(
        "<4sIIIIII", data
    )
    start = 28 + feature_json + feature_bin + batch_json + batch_bin
    glb = data[start:]
    json_length = struct.unpack_from("<I", glb, 12)[0]
    document = json.loads(glb[20 : 20 + json_length])
    views = document.get("bufferViews", [])
    if not document.get("meshes"):
        raise InvalidMesh("Legacy empty tile must be retried")
    positions = {
        p["attributes"]["POSITION"] for mesh in document["meshes"] for p in mesh["primitives"]
    }
    converted = {}
    for index in positions:
        accessor = document["accessors"][index]
        if accessor["componentType"] != 5123:
            continue
        view = views[accessor["bufferView"]]
        binary = glb[28 + json_length :]
        start_offset = view["byteOffset"] + accessor.get("byteOffset", 0)
        values = np.ndarray(
            (accessor["count"], 3),
            dtype="<u2",
            buffer=binary,
            offset=start_offset,
            strides=(view.get("byteStride", 6), 2),
        ).astype("<f4")
        if accessor.pop("normalized", False):
            values /= 65535
        accessor.update(
            componentType=5126,
            byteOffset=0,
            min=values.min(axis=0).tolist(),
            max=values.max(axis=0).tolist(),
        )
        converted[accessor["bufferView"]] = values.tobytes()
    if not converted:
        return None
    binary = glb[28 + json_length :]
    rebuilt = bytearray()
    for index, view in enumerate(views):
        chunk = binary[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]
        if index in converted:
            view.pop("byteStride", None)
            chunk = converted[index]
        rebuilt.extend(b"\x00" * (-len(rebuilt) % 4))
        view["byteOffset"], view["byteLength"] = len(rebuilt), len(chunk)
        rebuilt.extend(chunk)
    rebuilt.extend(b"\x00" * (-len(rebuilt) % 4))
    document["buffers"][0]["byteLength"] = len(rebuilt)
    glb = _glb(document, rebuilt)
    head = data[28:start]
    return (
        struct.pack(
            "<4sIIIIII",
            b"b3dm",
            1,
            28 + len(head) + len(glb),
            feature_json,
            feature_bin,
            batch_json,
            batch_bin,
        )
        + head
        + glb
    )


def _glb(document, binary=None):
    """Binary glTF with a space-padded JSON chunk and an optional zero-padded BIN chunk."""
    js = compact(document)
    js += b" " * (-len(js) % 4)
    chunks = struct.pack("<II", len(js), 0x4E4F534A) + js
    if binary is not None:
        binary = bytes(binary) + b"\x00" * (-len(binary) % 4)
        chunks += struct.pack("<II", len(binary), 0x004E4942) + binary
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


def _b3dm(rtc_center, glb):
    """Batched 3D model wrapper whose feature table only carries the RTC centre."""
    feature = compact({"BATCH_LENGTH": 0, "RTC_CENTER": rtc_center})
    feature += b" " * (-(28 + len(feature)) % 8)
    return (
        struct.pack("<4sIIIIII", b"b3dm", 1, 28 + len(feature) + len(glb), len(feature), 0, 0, 0)
        + feature
        + glb
    )


def pack_b3dm(origin, vertices, uv, indices, jpg):
    """Quantized, indexed, unlit-textured GLB inside a b3dm with an RTC center."""
    binary = bytearray()
    views, accessors = [], []

    def add(data, target=None):
        binary.extend(b"\x00" * (-len(binary) % 4))
        view = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)}
        views.append({**view, "target": target} if target else view)
        binary.extend(data)
        return len(views) - 1

    minimum = [float(vertices[:, a].min()) for a in range(3)]
    span = [float(vertices[:, a].max()) - minimum[a] or 1 for a in range(3)]
    q = np.rint((vertices.astype(np.float64) - np.array(minimum)) / np.array(span) * 65535).astype(
        np.uint16
    )
    count = len(indices)
    count_vertices = len(vertices)
    # Tightly packed (no byteStride): the strided/interleaved layout forces
    # loaders.gl onto a per-element JavaScript path that cost ~40% of 3D load time.
    # Float VEC3 is tightly packed AND four-byte aligned. Retain the quantized
    # values so legacy tiles convert without changing their visible geometry.
    packed = np.ascontiguousarray(q.astype(np.float32) / 65535, dtype="<f4")
    texcoords = np.ascontiguousarray(uv, dtype="<f4")
    accessors.append(
        {
            "bufferView": add(packed.tobytes(), 34962),
            "componentType": 5126,
            "count": count_vertices,
            "type": "VEC3",
            "min": packed.min(axis=0).tolist(),
            "max": packed.max(axis=0).tolist(),
        }
    )
    accessors.append(
        {
            "bufferView": add(texcoords.tobytes(), 34962),
            "componentType": 5126,
            "count": count_vertices,
            "type": "VEC2",
        }
    )
    short_indices = count_vertices <= 65535
    index_bytes = np.asarray(indices).astype("<u2" if short_indices else "<u4").tobytes()
    accessors.append(
        {
            "bufferView": add(index_bytes, 34963),
            "componentType": 5123 if short_indices else 5125,
            "count": count,
            "type": "SCALAR",
        }
    )
    image_view = add(jpg)
    doc = {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["KHR_materials_unlit", "KHR_mesh_quantization"],
        "extensionsRequired": ["KHR_mesh_quantization"],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": accessors,
        "images": [{"bufferView": image_view, "mimeType": "image/jpeg"}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "textures": [{"source": 0, "sampler": 0}],
        "materials": [
            {
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicFactor": 0,
                    "roughnessFactor": 1,
                },
                "extensions": {"KHR_materials_unlit": {}},
                "doubleSided": True,
            }
        ],
        "meshes": [
            {
                "primitives": [
                    {"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}
                ]
            }
        ],
        "nodes": [{"mesh": 0, "scale": span, "translation": minimum}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    return _b3dm(origin, _glb(doc, binary))


OVERVIEW_CELL_PX = 12
OVERVIEW_TEXTURE_PX = 1024


def photo_texture(scene, node, min_x, max_y, pixel, width, height):
    """Orthographic crop of the cached Foto karte imagery for the overview, so the
    far view is seamless with the photo map. None if tiles are unavailable."""
    from .. import photo as maps_photo

    cx, cy, _, _ = node["mbs"]
    xs = cx + min_x + (np.arange(width) + 0.5) * pixel
    ys = cy + max_y - (np.arange(height) + 0.5) * pixel
    if scene["wkid"] not in (3857, 102100):
        xs, ys = (
            xs * 20037508.342789244 / 180,
            np.log(np.tan((90 + ys) * np.pi / 360)) * 20037508.342789244 / np.pi,
        )
    half = 20037508.342789244
    metres = (xs[-1] - xs[0]) / max(width - 1, 1)
    z = int(np.clip(np.ceil(np.log2(78271.516964 / max(metres, 0.01))), 8, maps_photo.MAX_ZOOM))
    size = 2 * half / 2**z
    tile_x, tile_y = (
        np.floor((xs + half) / size).astype(int),
        np.floor((half - ys) / size).astype(int),
    )
    px = np.clip((((xs + half) / size - tile_x) * 512).astype(int), 0, 511)
    py = np.clip((((half - ys) / size - tile_y) * 512).astype(int), 0, 511)
    wanted = [(tx, ty) for tx in np.unique(tile_x) for ty in np.unique(tile_y)]
    if len(wanted) > 80:
        return None

    def load(tile):
        # A transient upstream failure must not bake a worse overview into the
        # persistent cache: retry, then fail the request (never cached).
        for attempt in range(3):
            try:
                body = maps_photo.fetch_tile(z, int(tile[0]), int(tile[1]))
                return tile, (
                    np.asarray(Image.open(BytesIO(body)).convert("RGB")) if body else None
                )
            except Exception:  # noqa: BLE001 - transient failure, retried
                time.sleep(0.4 * (attempt + 1))
        raise RuntimeError("photo tile unavailable for overview")

    with ThreadPoolExecutor(max_workers=8) as pool:
        tiles = dict(pool.map(load, wanted))
    out = np.zeros((height, width, 3), dtype=np.uint8)
    have = np.zeros((height, width), dtype=bool)
    for (tx, ty), image in tiles.items():
        if image is None:
            continue
        rows, cols = np.flatnonzero(tile_y == ty), np.flatnonzero(tile_x == tx)
        out[np.ix_(rows, cols)] = image[py[rows][:, None], px[cols][None, :]]
        have[np.ix_(rows, cols)] = True
    return (out, have) if have.any() else None


def make_overview(scene, node, sources, schema):
    """Top-down textured height grid of a scene's coarsest meshes.

    `sources` is a list of (node, geometry, texture): the root, or its children
    when the root itself carries no usable mesh. Walls are not modelled, which is
    invisible at the distances where this tile is selected, and it costs tens of
    kilobytes instead of megabytes. Meshes are rasterized (highest surface wins)
    into a height grid; colours come from the cached Foto karte imagery, falling
    back to each mesh's own texture atlas.
    """
    shifts_origin = np.array(node["mbs"][:3], dtype=np.float64)
    geographic = scene["wkid"] not in (3857, 102100)
    metric_origin = _MERCATOR.transform(*shifts_origin[:2]) if geographic else None
    parts = _overview_parts(sources, schema, shifts_origin, metric_origin)
    if not parts:
        raise ValueError("No usable mesh for overview")
    if geographic:
        node = {**node, "mbs": [*metric_origin, *node["mbs"][2:]]}
        scene = {**scene, "wkid": 3857}
    every = np.concatenate([corners.reshape(-1, 3) for corners, _, _ in parts])
    min_x, max_x = float(every[:, 0].min()), float(every[:, 0].max())
    min_y, max_y = float(every[:, 1].min()), float(every[:, 1].max())
    pixel = max(max_x - min_x, max_y - min_y, 1.0) / OVERVIEW_TEXTURE_PX
    cell = OVERVIEW_CELL_PX
    width = -(-int((max_x - min_x) / pixel + 1) // cell) * cell
    height = -(-int((max_y - min_y) / pixel + 1) // cell) * cell
    point, sampled = _surface_samples(parts, pixel)
    top, color = _rasterize_highest(point, sampled, min_x, max_y, pixel, width, height)
    photo = photo_texture(scene, node, min_x, max_y, pixel, width, height)
    _fill_pixel_gaps(top, color)
    origin, vertices, coords_out, indices = _height_grid_mesh(top, scene, node, min_x, max_y, pixel)
    if photo:
        color = np.where(photo[1][:, :, None], photo[0], color)
    image = Image.fromarray(color)
    jpg = BytesIO()
    image.save(jpg, "JPEG", quality=80, optimize=True)
    return pack_b3dm(origin, vertices, coords_out, indices, jpg.getvalue())


def _overview_parts(sources, schema, shifts_origin, metric_origin):
    """(triangle corners, triangle uvs, texture rgb) per readable source mesh.

    Corners are relative to the overview node; geographic scenes are converted to
    metres around ``metric_origin``. Unreadable geometry is skipped.
    """
    parts = []
    for source_node, geometry, texture in sources:
        try:
            _, attrs = read_soup(geometry, schema)
        except (ValueError, struct.error):
            continue
        shift = np.array(source_node["mbs"][:3], dtype=np.float64) - shifts_origin
        pos = attrs["position"].astype(np.float64).reshape(-1, 3) + shift
        if metric_origin is not None:
            px, py = _MERCATOR.transform(shifts_origin[0] + pos[:, 0], shifts_origin[1] + pos[:, 1])
            pos[:, 0] = np.asarray(px) - metric_origin[0]
            pos[:, 1] = np.asarray(py) - metric_origin[1]
        uv = attrs["uv0"].astype(np.float64).reshape(-1, 2)
        triangles = len(pos) // 3
        rgb = np.asarray(Image.open(BytesIO(texture)).convert("RGB"))
        parts.append((pos.reshape(triangles, 3, 3), uv.reshape(triangles, 3, 2), rgb))
    return parts


def _surface_samples(parts, pixel):
    """Points densely sampled over every triangle with their texture colours, lowest first."""
    points, colors = [], []
    for corners, coords, texture_rgb in parts:
        th, tw = texture_rgb.shape[:2]
        reach = (
            np.hypot(
                *(corners[:, :, :2] - np.roll(corners[:, :, :2], 1, axis=1)).transpose(2, 0, 1)
            ).max(axis=1)
            / pixel
        )
        steps = np.clip(np.ceil(reach * 1.5), 1, 64).astype(int)
        for k in np.unique(steps):
            chosen = np.flatnonzero(steps == k)
            lattice = np.array([(i / k, j / k) for i in range(k + 1) for j in range(k + 1 - i)])
            weights = np.column_stack([1 - lattice.sum(axis=1), lattice])  # (L, 3)
            for part in np.array_split(chosen, max(1, len(chosen) * len(weights) // 2_000_000)):
                point = np.einsum("lc,tcd->tld", weights, corners[part]).reshape(-1, 3)
                point_uv = np.einsum("lc,tcd->tld", weights, coords[part]).reshape(-1, 2)
                sample_u = np.clip((point_uv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)
                sample_v = np.clip((point_uv[:, 1] * (th - 1)).astype(int), 0, th - 1)
                points.append(point)
                colors.append(texture_rgb[sample_v, sample_u])
    point = np.concatenate(points)
    sampled = np.concatenate(colors)
    order = np.argsort(point[:, 2], kind="stable")
    return point[order], sampled[order]


def _rasterize_highest(point, sampled, min_x, max_y, pixel, width, height):
    """Height and colour grids; samples come lowest first, so the highest surface wins."""
    top = np.full((height, width), -np.inf)
    color = np.zeros((height, width, 3), dtype=np.uint8)
    col = np.clip(((point[:, 0] - min_x) / pixel).astype(int), 0, width - 1)
    row = np.clip(((max_y - point[:, 1]) / pixel).astype(int), 0, height - 1)
    top[row, col] = point[:, 2]
    color[row, col] = sampled
    return top, color


def _fill_pixel_gaps(top, color):
    """Fill pixel gaps from neighbours (in place) so seams between samples do not show."""
    covered = np.isfinite(top)
    for _ in range(3):
        for shift, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            donor = np.roll(covered, shift, axis=axis)
            take = ~covered & donor
            color[take] = np.roll(color, shift, axis=axis)[take]
            top[take] = np.roll(top, shift, axis=axis)[take]
            covered = covered | take


def _height_grid_mesh(top, scene, node, min_x, max_y, pixel):
    """Grid mesh over the per-cell maximum heights: ECEF origin, vertices, uvs, indices."""
    height, width = top.shape
    cell = OVERVIEW_CELL_PX
    grid_y, grid_x = height // cell, width // cell
    blocks = top.reshape(grid_y, cell, grid_x, cell).max(axis=(1, 3))
    corner_z = _corner_heights(blocks)
    live = np.isfinite(corner_z)
    ids = np.full(corner_z.shape, -1, dtype=np.int64)
    ids[live] = np.arange(live.sum())
    rr, cc = np.nonzero(live)
    cell_m = cell * pixel
    cx, cy, cz, _ = node["mbs"]
    wkid = 3857 if scene["wkid"] in (3857, 102100) else 4326
    origin = _ECEF[wkid].transform(cx, cy, cz)
    x, y, z = _ECEF[wkid].transform(
        cx + min_x + cc * cell_m, cy + max_y - rr * cell_m, cz + corner_z[rr, cc]
    )
    vertices = np.column_stack(
        [np.asarray(v, dtype=np.float64) - o for v, o in zip((x, y, z), origin, strict=False)]
    ).astype(np.float32)
    coords_out = np.column_stack([cc * cell / width, rr * cell / height]).astype(np.float32)
    return origin, vertices, coords_out, _cell_indices(ids, np.isfinite(blocks))


def _corner_heights(blocks):
    """Height of each grid corner: the highest of the (up to four) cells around it."""
    grid_y, grid_x = blocks.shape
    padded = np.full((grid_y + 2, grid_x + 2), -np.inf)
    padded[1:-1, 1:-1] = blocks
    return np.max(
        [padded[dy : dy + grid_y + 1, dx : dx + grid_x + 1] for dy in (0, 1) for dx in (0, 1)],
        axis=0,
    )


def _cell_indices(ids, used):
    """Two triangles per used cell, from the vertex ids of its four corners."""
    cr, cc = np.nonzero(used)
    tl, tr = ids[cr, cc], ids[cr, cc + 1]
    bl, br = ids[cr + 1, cc], ids[cr + 1, cc + 1]
    return np.column_stack([tl, bl, tr, tr, bl, br]).reshape(-1)


def overview_sources(scene_id, limit=16):
    """Node ids of the coarsest level that carries a mesh (metadata only).

    Usually the root; a few scenes publish contentless upper levels, so descend
    until nodes with geometry appear."""
    frontier = ["root"]
    for _ in range(5):
        nodes = [source_json(scene_id, f"nodes/{i}") for i in frontier]
        found = [
            i
            for i, n in zip(frontier, nodes, strict=False)
            if n.get("geometryData") and not n.get("ghost")
        ]
        if found:
            return found[:limit]
        frontier = [c["id"] for n in nodes for c in n.get("children", [])][: limit * 4]
        if not frontier:
            break
    return []


def prepare_overview(scene, node_id):
    node = source_json(scene["id"], f"nodes/{node_id}")
    layer = source_json(scene["id"], "")
    schema = layer["store"]["defaultGeometrySchema"]

    def fetch(source_id):
        source = source_json(scene["id"], f"nodes/{source_id}")
        with ThreadPoolExecutor(max_workers=2) as pool:
            geometry = pool.submit(upstream, scene["id"], f"nodes/{source_id}/geometries/0")
            texture = pool.submit(upstream, scene["id"], f"nodes/{source_id}/textures/0")
            return source, geometry.result(), texture.result()

    with ThreadPoolExecutor(max_workers=4) as pool:
        sources = [item for item in pool.map(fetch, overview_sources(scene["id"])) if item]
    try:
        return make_overview(scene, node, sources, schema)
    except (ValueError, OSError, struct.error) as exc:
        raise InvalidMesh(str(exc)) from exc


def empty_b3dm():
    """A valid tile with nothing to draw, for source nodes with unusable data."""
    return _b3dm(
        [0, 0, 0], _glb({"asset": {"version": "2.0"}, "scenes": [{"nodes": []}], "scene": 0})
    )


def prepare_or_empty(scene, node_id, overview=False):
    """Permanent source defects (malformed geometry, corrupt texture) become an
    empty cached tile; only transient upstream failures stay errors."""
    try:
        return prepare_overview(scene, node_id) if overview else prepare(scene, node_id)
    except InvalidMesh as exc:
        _LOG.warning("3D node unusable, serving empty tile: %s/%s: %s", scene["id"], node_id, exc)
        return empty_b3dm()


def cache_key(scene_id, rev, node_file):
    return (
        f"{scene_id}/{rev}/{TILESET_LAYOUT + '/' if node_file.endswith('.json') else ''}{node_file}"
    )


def prepare(scene, node_id):
    node = source_json(scene["id"], f"nodes/{node_id}")
    layer = source_json(scene["id"], "")
    # Legacy geometry 0 and JPEG texture 0 are published alongside GPU-specific
    # variants. Convert once here; browsers need no I3S/Draco/WASM runtime.
    with ThreadPoolExecutor(max_workers=2) as pool:
        geometry = pool.submit(upstream, scene["id"], f"nodes/{node_id}/geometries/0")
        texture = pool.submit(upstream, scene["id"], f"nodes/{node_id}/textures/0")
        geometry_bytes, texture_bytes = geometry.result(), texture.result()
    try:
        return make_glb(
            scene, node, geometry_bytes, texture_bytes, layer["store"]["defaultGeometrySchema"]
        )
    except (ValueError, OSError, struct.error) as exc:
        raise InvalidMesh(str(exc)) from exc


def legacy_asset(scene, node_file):
    old_revision = hashlib.sha256(compact(["v3", scene["updated"], scene["url"]])).hexdigest()[:12]
    key = cache_key(scene["id"], old_revision, node_file)
    path = CACHE.parent / "v3" / (hashlib.sha256(key.encode()).hexdigest() + ".gz")
    return path, old_revision


def prepare_cached_tileset(scene, node_id):
    # Hierarchy/bounds did not change. Reuse the last layout generation without
    # repeating its metadata crawl; every content URL gets the new revision.
    path, old_revision = legacy_asset(scene, f"{node_id}.json")
    try:
        raw = gzip.decompress(path.read_bytes())
        json.loads(raw)
        old_base = f"/api/v1/map/reality/{scene['id']}/{old_revision}"
        return raw.replace(old_base.encode(), base(scene).encode())
    except (OSError, ValueError):
        return tileset(scene, node_id)


def prepare_cached_mesh(scene, node_id, overview=False):
    # Reuse healthy, expensive v3 mesh conversions, but never its empty tiles or
    # overviews (which may be incomplete or use the wrong geographic spacing).
    if not overview:
        path, _ = legacy_asset(scene, f"{node_id}.b3dm")
        if path.exists():
            try:
                raw = gzip.decompress(path.read_bytes())
                return repack_b3dm(raw) or raw
            except (ValueError, OSError, struct.error, KeyError):
                pass
    return prepare_or_empty(scene, node_id, overview)


@lru_cache(maxsize=1)
def _catalog_body():
    return compact(
        [{**s, "tileset": f"{base(s)}/nodes/root.json?v={TILESET_LAYOUT}"} for s in CATALOG]
    )


@router.get("/api/v1/map/reality/catalog")
def catalog():
    return Response(
        _catalog_body(), media_type="application/json", headers={"Cache-Control": "no-cache"}
    )


@router.get("/api/v1/map/reality/{scene_id}/{rev}/nodes/{node_file}")
def asset(scene_id: str, rev: str, node_file: str):
    scene = SCENES.get(scene_id)
    match = re.fullmatch(r"(lod-root|root|[0-9]+)\.(json|b3dm)", node_file)
    if not scene or not match or rev != revision(scene):
        raise HTTPException(404)
    node_id, kind = match.groups()
    overview = node_id.startswith("lod-")
    if overview and kind != "b3dm":
        raise HTTPException(404)
    node_id = node_id.removeprefix("lod-")

    def make():
        if kind == "json":
            return prepare_cached_tileset(scene, node_id)
        return prepare_cached_mesh(scene, node_id, overview)

    try:
        body = cached(cache_key(scene_id, rev, node_file), make)
    except Exception as exc:
        _LOG.exception("3D tile preparation failed: %s/%s", scene_id, node_file)
        raise HTTPException(502, "3D datu fragments pagaidām nav pieejams") from exc
    return Response(
        body,
        media_type="application/json" if kind == "json" else "application/octet-stream",
        headers={
            "Content-Encoding": "gzip",
            "Cache-Control": "public, max-age=31536000, immutable",
            "Vary": "Accept-Encoding",
            "X-Content-Type-Options": "nosniff",
        },
    )
