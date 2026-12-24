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

from fastapi import APIRouter, HTTPException, Response

from ...core.paths import DATA, ROOT
from ..cache import no_redirect_opener, write_atomic
from .b3dm import InvalidMesh, compact, empty_b3dm, repack_b3dm
from .reality_mesh import make_glb, to_ecef
from .reality_overview import make_overview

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


HTTP = no_redirect_opener()
_LOG = logging.getLogger(__name__)
_SOURCE_BUDGET = 64 * 1024**2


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
    # Source radius retained conservatively to avoid clipping tall/edge content.
    return [*to_ecef(scene).transform(x, y, z), radius]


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
