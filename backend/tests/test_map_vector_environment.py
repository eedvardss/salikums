import gzip

import mapbox_vector_tile
from shapely.geometry import box

from atlas.maps.context import environment as source
from atlas.maps.vector.environment import import_snapshots
from atlas.maps.vector.store import VectorStore, prepared_manifest, tile_bounds


def test_environment_vectors_preserve_holes_category_and_source_period(tmp_path, monkeypatch):
    bounds = tile_bounds(16, 37168, 20018)
    outer = box(bounds[0] + 10, bounds[1] + 10, bounds[0] + 200, bounds[1] + 200)
    hole = box(bounds[0] + 50, bounds[1] + 50, bounds[0] + 100, bounds[1] + 100)
    snapshots = {
        "pollutionHistorical": (
            source.Record(
                "p", "Site", "Piesārņota vieta", ((bounds[0] + 30, bounds[1] + 30),), (), bounds
            ),
        ),
        "degradedBuildings": (
            source.Record(
                "b",
                "Building",
                "A",
                tuple(outer.exterior.coords),
                (),
                bounds,
                (tuple(hole.exterior.coords),),
            ),
        ),
    }
    monkeypatch.setattr(source, "read_snapshot", lambda kind: (0, snapshots[kind]))
    monkeypatch.setattr(source, "_FETCHED", {kind: 1700000000 for kind in snapshots})
    path = tmp_path / "environment.sqlite"
    imported = import_snapshots(path)
    assert imported["counts"] == {kind: 1 for kind in snapshots}
    store = VectorStore(path, tuple(snapshots), "/api/v1/map/environment/vector")
    manifest = store.manifest()
    assert {layer["id"]: layer["coverage"] for layer in manifest["layers"]} == {
        "pollutionHistorical": "Latvia",
        "degradedBuildings": "Riga",
    }
    pollution = next(layer for layer in manifest["layers"] if layer["id"] == "pollutionHistorical")
    assert pollution["sourcePeriod"] == "2024-10"
    decoded = mapbox_vector_tile.decode(
        gzip.decompress(store.tile(manifest["generation"], 16, 37168, 20018))
    )
    assert len(decoded["degradedBuildings"]["features"][0]["geometry"]["coordinates"]) == 2
    assert decoded["pollutionHistorical"]["features"][0]["properties"]["color"] == "#b42318"
    assert prepared_manifest(store)["available"] is False
    store.pool.shutdown(wait=True)


def test_missing_source_does_not_publish_half_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "read_snapshot", lambda kind: None)
    import pytest

    with pytest.raises(ValueError, match="Missing validated"):
        import_snapshots(tmp_path / "environment.sqlite")
    assert not list(tmp_path.iterdir())
