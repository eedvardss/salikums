"""A successful response is insufficient evidence of durable prepared coverage."""

import json
from pathlib import Path

import pytest
from shapely.geometry import box

from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import VectorStore, prepared_manifest
from atlas.maps.warm import vectors as warmer


class InlinePool:
    """Run worker code directly so disk failures can be injected deterministically."""

    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def map(self, function, tasks):
        return map(function, tasks)


def test_memory_only_tile_cannot_publish_ready_marker(tmp_path, monkeypatch):
    path = tmp_path / "source.sqlite"
    publish_snapshot(
        path,
        {"layer": {"complete": True}},
        [
            {
                "kind": "layer",
                "source_id": "official.1",
                "geometry": box(2680000, 7760000, 2680200, 7760200),
                "properties": {},
            }
        ],
    )
    marker = path.with_suffix(".ready.json")
    previous = {"complete": True, "generation": "previous"}
    marker.write_text(json.dumps(previous))
    replace = Path.replace

    def disk_failure(self, target):
        if str(target).endswith(".mvt.gz"):
            raise OSError("Simulated full tile cache disk")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", disk_failure)
    monkeypatch.setattr(warmer, "ProcessPoolExecutor", InlinePool)
    store = VectorStore(path, ("layer",), "/tiles")
    with pytest.raises(OSError, match="not persisted"):
        warmer.warm_store(store, maxzoom=4)
    assert json.loads(marker.read_text()) == previous


def test_actual_persisted_tiles_publish_complete_ready_marker(tmp_path, monkeypatch):
    path = tmp_path / "source.sqlite"
    publish_snapshot(
        path,
        {"layer": {"complete": True}},
        [
            {
                "kind": "layer",
                "source_id": "official.1",
                "geometry": box(2680000, 7760000, 2680200, 7760200),
                "properties": {},
            }
        ],
    )
    store = VectorStore(path, ("layer",), "/tiles")
    monkeypatch.setattr(warmer, "ProcessPoolExecutor", InlinePool)
    result = warmer.warm_store(store, maxzoom=4)
    tiles = list((tmp_path / "source-tiles" / result["generation"]).rglob("*.mvt.gz"))
    assert result["complete"] and result["tiles"] == len(tiles) == 4
    assert all(tile.stat().st_size > 0 for tile in tiles)
    assert prepared_manifest(store)["available"] is True
