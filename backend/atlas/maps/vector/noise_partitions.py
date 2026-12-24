"""Exact per-kind noise delivery; activate only after all four copies are prepared.

Prepare after the official noise import:
PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.vector.noise_partitions
The original complete bundle remains the fallback throughout preparation.
"""

import hashlib
import json
import re
import sqlite3
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pyproj import Transformer

from ...core.paths import RUNTIME
from ..cache import write_json_atomic
from ..warm.occupied_vectors import warm_occupied
from .store import VectorStore

KINDS = ("noiseRiga", "noiseRigaNight", "noiseRail", "noiseAirport")
ROOT = RUNTIME / "context-vectors/noise-partitions"
PREFIX = "/api/v1/map/context-vector/noise"
_STORES = {}
_TO_WGS84 = Transformer.from_crs(3857, 4326, always_xy=True)
router = APIRouter()


def store(snapshot, kind, *, preparing=False):
    if not re.fullmatch(r"[a-f0-9]{16}", snapshot) or kind not in KINDS:
        raise HTTPException(404, "Nezināms trokšņa slānis.")
    path = ROOT / snapshot / f"{kind}.sqlite"
    if not preparing and not path.is_file():
        raise HTTPException(404, "Trokšņa datu versija nav atrasta.")
    key = (str(path), snapshot, kind)
    if key not in _STORES:
        _STORES[key] = VectorStore(path, (kind,), f"{PREFIX}/{snapshot}/{kind}")
    return _STORES[key]


def partition_manifest(bundle):
    """Return None until an entire matching partition set has been prepared."""
    source = bundle.manifest()
    try:
        active = json.loads((ROOT / "ready.json").read_text())
        if not active.get("complete") or active.get("sourceGeneration") != source.get("generation"):
            return None
        layers = []
        for kind in KINDS:
            selected = store(active["sourceGeneration"], kind)
            current = selected.manifest()
            expected = active["layers"][kind]
            if not current.get("complete") or current["generation"] != expected["generation"]:
                return None
            layer = current["layers"][0]
            layers.append(
                {
                    **layer,
                    "bounds": expected["bounds"],
                    "overviewPrepared": True,
                    "preparedMaxZoom": 13,
                }
            )
        return {"available": True, "complete": True, "layers": layers}
    except (OSError, ValueError, KeyError, IndexError, sqlite3.DatabaseError, HTTPException):
        return None


def copy_kind(source, destination, kind):
    """SQLite backup and filtering retain exact geometry blobs and feature IDs."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=destination.parent, suffix=".sqlite", delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        with source.connect() as original:
            original.execute("BEGIN")
            source_meta = dict(original.execute("SELECT key,value FROM metadata"))
            if source_meta.get("complete") != "true":
                raise ValueError("Noise source snapshot is incomplete")
            with sqlite3.connect(temporary) as copied:
                original.backup(copied)
                copied.execute(
                    "DELETE FROM spatial WHERE id IN (SELECT id FROM features WHERE kind<>?)",
                    (kind,),
                )
                copied.execute("DELETE FROM features WHERE kind<>?", (kind,))
                copied.execute("DELETE FROM layers WHERE kind<>?", (kind,))
                count = copied.execute("SELECT count(*) FROM features").fetchone()[0]
                layer = copied.execute(
                    "SELECT metadata FROM layers WHERE kind=?", (kind,)
                ).fetchone()
                if not layer or not count or json.loads(layer[0])["featureCount"] != count:
                    raise ValueError("Noise partition does not match complete source count")
                snapshot = hashlib.sha256(
                    (source_meta["generation"] + ":" + kind).encode()
                ).hexdigest()[:24]
                copied.execute("UPDATE metadata SET value=? WHERE key='generation'", (snapshot,))
                extent = copied.execute(
                    "SELECT min(minx),min(miny),max(maxx),max(maxy) FROM spatial"
                ).fetchone()
                copied.commit()
                copied.execute("VACUUM")
        temporary.replace(destination)
        west, south = _TO_WGS84.transform(extent[0], extent[1])
        east, north = _TO_WGS84.transform(extent[2], extent[3])
        return [west, south, east, north]
    finally:
        temporary.unlink(missing_ok=True)


def prepare(bundle):
    source = bundle.manifest()
    if not source.get("complete"):
        raise ValueError("Complete official noise import is required")
    generation = source["generation"]
    layers = {}
    for kind in KINDS:
        selected = store(generation, kind, preparing=True)
        bounds = copy_kind(bundle, selected.path, kind)
        prepared = warm_occupied(selected, minzoom=4, maxzoom=13, workers=2)
        layers[kind] = {
            "generation": prepared["generation"],
            "bounds": bounds,
            "tiles": prepared["tiles"],
            "bytes": prepared["bytes"],
        }
    if bundle.manifest()["generation"] != generation:
        raise ValueError("Noise source changed while preparing partitions")
    result = {"complete": True, "sourceGeneration": generation, "layers": layers}
    write_json_atomic(ROOT / "ready.json", result)
    return result


@router.get(PREFIX + "/{snapshot}/{kind}/{generation}/{z}/{x}/{y}.mvt")
async def tile(snapshot: str, kind: str, generation: str, z: int, x: int, y: int):
    return await store(snapshot, kind).tile_response(generation, z, x, y)


if __name__ == "__main__":
    from .context import STORE

    print(json.dumps(prepare(STORE)), flush=True)
