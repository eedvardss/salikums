"""Noise isolation must preserve source data and never advertise partial copies."""

import gzip
import json

import mapbox_vector_tile
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from shapely.geometry import box

from atlas.maps.vector import noise_partitions as partitions
from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import VectorStore


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    monkeypatch.setattr(partitions, "ROOT", tmp_path / "parts")
    partitions._STORES.clear()
    path = tmp_path / "bundle.sqlite"
    metadata = {
        kind: {"complete": True, "period": "2022", "sourceUrl": "https://example.test/official"}
        for kind in partitions.KINDS
    }
    publish_snapshot(
        path,
        metadata,
        [
            {
                "kind": kind,
                "source_id": f"official.{index}",
                "geometry": box(2680000 + index, 7760000, 2680200 + index, 7760200),
                "properties": {"color": "#abcdef", "category": "55–60", "period": "2022"},
            }
            for index, kind in enumerate(partitions.KINDS)
        ],
    )
    return VectorStore(path, partitions.KINDS, "/bundle")


def lightweight_warm(store, **kwargs):
    return {"generation": store.manifest()["generation"], "tiles": 1, "bytes": 1}


def test_partition_retains_exact_source_blobs_ids_properties_and_removes_other_layers(bundle):
    selected = partitions.store(bundle.manifest()["generation"], "noiseAirport", preparing=True)
    bounds = partitions.copy_kind(bundle, selected.path, "noiseAirport")
    with bundle.connect() as source, selected.connect() as copied:
        assert (
            source.execute("SELECT * FROM features WHERE kind=?", ("noiseAirport",)).fetchall()
            == copied.execute("SELECT * FROM features").fetchall()
        )
        assert (
            source.execute("SELECT metadata FROM layers WHERE kind=?", ("noiseAirport",)).fetchall()
            == copied.execute("SELECT metadata FROM layers").fetchall()
        )
        assert copied.execute("SELECT count(*) FROM spatial").fetchone()[0] == 1
    assert bounds[2] - bounds[0] < 0.01 and bounds[3] - bounds[1] < 0.01
    z = 16
    x = int((2680100 + 20037508.342789244) / 40075016.68557849 * 2**z)
    y = int((20037508.342789244 - 7760100) / 40075016.68557849 * 2**z)
    decoded = mapbox_vector_tile.decode(
        gzip.decompress(selected.tile(selected.manifest()["generation"], z, x, y))
    )
    assert set(decoded) == {"noiseAirport"}
    assert decoded["noiseAirport"]["features"][0]["properties"]["color"] == "#abcdef"


def test_manifest_uses_tight_per_kind_bounds_only_after_all_copies_ready(bundle, monkeypatch):
    assert partitions.partition_manifest(bundle) is None
    monkeypatch.setattr(partitions, "warm_occupied", lightweight_warm)
    partitions.prepare(bundle)
    manifest = partitions.partition_manifest(bundle)
    assert manifest["available"] and len(manifest["layers"]) == 4
    assert len({layer["tiles"][0] for layer in manifest["layers"]}) == 4
    assert all(layer["bounds"][2] - layer["bounds"][0] < 0.01 for layer in manifest["layers"])
    selected = partitions.store(bundle.manifest()["generation"], "noiseRail")
    selected.path.unlink()
    assert partitions.partition_manifest(bundle) is None


def test_failed_new_preparation_does_not_replace_active_ready_pointer(bundle, monkeypatch):
    partitions.ROOT.mkdir(parents=True)
    pointer = partitions.ROOT / "ready.json"
    previous = {"complete": True, "sourceGeneration": "previous"}
    pointer.write_text(json.dumps(previous))

    def fail(*args, **kwargs):
        raise OSError("No disk space")

    monkeypatch.setattr(partitions, "warm_occupied", fail)
    with pytest.raises(OSError, match="No disk space"):
        partitions.prepare(bundle)
    assert json.loads(pointer.read_text()) == previous


def test_nonexistent_snapshot_requests_do_not_allocate_stores(bundle):
    app = FastAPI()
    app.include_router(partitions.router)
    client = TestClient(app)
    before = len(partitions._STORES)
    for snapshot in [f"{index:016x}" for index in range(16)]:
        response = client.get(
            f"{partitions.PREFIX}/{snapshot}/noiseAirport/1111111111111111/11/1161/628.mvt"
        )
        assert response.status_code == 404
    assert len(partitions._STORES) == before
