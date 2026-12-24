import gzip
import json

import mapbox_vector_tile
import pytest
from shapely import union_all
from shapely.geometry import Polygon, box, shape

from atlas.maps.vector.forest_overview import (
    ForestOverview,
    country_tiles,
    dissolve_tile,
)
from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import VectorStore


def tile(features):
    return gzip.compress(
        mapbox_vector_tile.encode(
            [{"name": "forestStands", "features": features}], default_options={"extents": 8192}
        )
    )


def decode(data):
    return mapbox_vector_tile.decode(gzip.decompress(data))["forestStands"]["features"]


def test_dissolve_preserves_all_coverage_holes_and_category_but_not_inventory_facts():
    geom = Polygon(
        [(0, 0), (100, 0), (100, 100), (0, 100)], holes=[[(20, 20), (80, 20), (80, 80), (20, 80)]]
    )
    original = [
        {
            "geometry": g,
            "properties": {
                "category": category,
                "category_code": code,
                "inventory_year": 2001,
                "source_id": str(i),
                "kind": "forestStands",
            },
        }
        for i, (g, category, code) in enumerate(
            [
                (geom, "Mežaudze", "10"),
                (box(100, 0, 200, 100), "Mežaudze", "10"),
                (box(30, 30, 40, 40), "Mežaudze", "10"),
                (box(250, 0, 251, 1), "Izcirtums", "14"),
            ]
        )
    ]
    output = decode(dissolve_tile(tile(original)))
    assert len(output) == 2
    for category in ("Mežaudze", "Izcirtums"):
        before = union_all(
            [f["geometry"] for f in original if f["properties"]["category"] == category]
        )
        after = union_all(
            [shape(f["geometry"]) for f in output if f["properties"]["category"] == category]
        )
        assert before.equals(after)
    assert all(f["properties"]["overview"] is True for f in output)
    assert all("inventory_year" not in f["properties"] for f in output)
    assert all(f["properties"]["source_id"].startswith("overview:") for f in output)


def test_different_color_painter_order_remains_intact():
    original = [
        {"geometry": box(i, 0, i + 10, 10), "properties": {"category": "same", "color": color}}
        for i, color in enumerate(("#a00", "#0a0", "#a00"))
    ]
    assert [f["properties"]["color"] for f in decode(dissolve_tile(tile(original)))] == [
        "#a00",
        "#0a0",
        "#a00",
    ]


def stores(tmp_path):
    path = tmp_path / "forest.sqlite"
    publish_snapshot(
        path,
        {"forestStands": {}},
        [
            {
                "kind": "forestStands",
                "source_id": "1",
                "geometry": box(2700000, 7700000, 2701000, 7701000),
                "properties": {"category": "Mežaudze"},
            }
        ],
    )
    native = VectorStore(path, ("forestStands",), "/native")
    return native, ForestOverview(native)


def test_high_zoom_delegates_byte_identically_and_rejects_old_generation(tmp_path):
    native, overview = stores(tmp_path)
    generation = overview.manifest()["generation"]
    native_generation = native.manifest()["generation"]
    native_tile = native.tile(native_generation, 10, 581, 315)
    assert decode(native_tile)
    assert overview.tile(generation, 10, 581, 315) == native_tile
    assert overview.tile(generation, 16, 37200, 20000) == native.tile(
        native_generation, 16, 37200, 20000
    )
    with pytest.raises(Exception, match="Datu versija"):
        overview.tile("0" * 16, 10, 581, 315)


def test_ready_requires_all_country_files_exact_version_and_sizes(tmp_path):
    native, overview = stores(tmp_path)
    manifest = overview.manifest()
    assert not manifest["available"]
    generation = manifest["generation"]
    files = []
    for z, x, y in country_tiles(manifest["bounds"]):
        path = native.path.parent / "forest-tiles" / generation / str(z) / str(x) / f"{y}.mvt.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"abc")
        files.append({"z": z, "x": x, "y": y, "bytes": 3})
    marker = native.path.with_suffix(".forest-overview.ready.json")
    ready = {"complete": True, "generation": generation, "minzoom": 4, "maxzoom": 9, "files": files}
    marker.write_text(json.dumps(ready))
    assert overview.manifest()["available"]
    path.write_bytes(b"x")
    assert not overview.manifest()["available"]
    path.write_bytes(b"abc")
    path.unlink()
    assert not overview.manifest()["available"]
    ready["generation"] = "old"
    marker.write_text(json.dumps(ready))
    assert not overview.manifest()["available"]


def test_prepare_failure_preserves_previous_readiness(tmp_path, monkeypatch):
    from atlas.maps.warm import forest_overview as warm

    native, _overview = stores(tmp_path)
    marker = native.path.with_suffix(".forest-overview.ready.json")
    marker.write_text("old marker")

    class InlinePool:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, func, tasks):
            return map(func, tasks)

    monkeypatch.setattr(warm, "ProcessPoolExecutor", InlinePool)

    def fail(task):
        raise OSError("full disk")

    monkeypatch.setattr(warm, "_prepare", fail)
    with pytest.raises(OSError, match="full disk"):
        warm.prepare(native)
    assert marker.read_text() == "old marker"
