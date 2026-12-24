"""Coverage optimization must preserve immutable tiles and prepared readiness."""

import json
import sqlite3
from contextlib import contextmanager

from pyproj import Transformer
from shapely.geometry import box

from atlas.maps.vector.snapshot import backfill_geographic_bounds, publish_snapshot
from atlas.maps.vector.store import VectorStore


def test_publish_persists_conservative_bounds_without_changing_default_country_coverage(tmp_path):
    path = tmp_path / "flood.sqlite"
    geometry = box(2700000, 7700000, 2700100, 7700100)
    publish_snapshot(
        path,
        {"floodIce": {}},
        [{"kind": "floodIce", "source_id": "1", "geometry": geometry, "properties": {}}],
    )
    default = VectorStore(path, ["floodIce"], "/tiles")
    tight = VectorStore(path, ["floodIce"], "/tiles", tight_bounds=True)
    assert default.manifest()["bounds"] == [20.8, 55.5, 28.4, 58.2]
    bounds = tight.manifest()["bounds"]
    transform = Transformer.from_crs(3857, 4326, always_xy=True)
    west, south = transform.transform(2700000, 7700000)
    east, north = transform.transform(2700100, 7700100)
    assert bounds[0] < west < east < bounds[2] and bounds[1] < south < north < bounds[3]
    assert tight.manifest()["layers"][0]["bounds"] == bounds
    assert tight.manifest()["generation"] == default.manifest()["generation"]


def test_offline_backfill_preserves_generation_tiles_and_ready_and_request_reads_only_metadata(
    tmp_path, monkeypatch
):
    path = tmp_path / "flood.sqlite"
    publish_snapshot(
        path,
        {"floodIce": {}},
        [
            {
                "kind": "floodIce",
                "source_id": "1",
                "geometry": box(2700000, 7700000, 2700100, 7700100),
                "properties": {},
            }
        ],
    )
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM metadata WHERE key='geographic_bounds'")
    store = VectorStore(path, ["floodIce"], "/tiles", tight_bounds=True)
    before = store.manifest()
    tile = store.tile(before["generation"], 8, 145, 78)
    ready = path.with_suffix(".ready.json")
    ready.write_text(json.dumps({"generation": before["generation"], "complete": True}))
    original_ready = ready.read_bytes()
    assert before["bounds"] == [20.8, 55.5, 28.4, 58.2]
    bounds = backfill_geographic_bounds(path)
    original_connect = store.connect

    @contextmanager
    def metadata_only():
        with original_connect() as db:
            db.set_authorizer(
                lambda action, table, *rest: (
                    sqlite3.SQLITE_DENY
                    if action == sqlite3.SQLITE_READ and table in ("spatial", "features")
                    else sqlite3.SQLITE_OK
                )
            )
            yield db

    monkeypatch.setattr(store, "connect", metadata_only)
    after = store.manifest()
    assert after["bounds"] == bounds and after["generation"] == before["generation"]
    assert store.tile(after["generation"], 8, 145, 78) == tile
    assert ready.read_bytes() == original_ready
