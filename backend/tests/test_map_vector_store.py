import asyncio
import gzip
import sqlite3

import mapbox_vector_tile
import pytest
from shapely.geometry import Point, Polygon, box

from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import EXTENT, VectorStore


def item(geom, identity="1", kind="area"):
    return {"kind": kind, "source_id": identity, "geometry": geom, "properties": {"name": "source"}}


def test_atomic_publish_and_exact_geometry(tmp_path):
    path = tmp_path / "source.sqlite"
    geom = Polygon(
        [(2700000, 7700000), (2700123.1234, 7700000), (2700123.1234, 7700123), (2700000, 7700123)],
        holes=[[(2700020, 7700020), (2700080, 7700020), (2700080, 7700080), (2700020, 7700080)]],
    )
    publish_snapshot(path, {"area": {"geometryType": "polygon"}}, [item(geom)])
    store = VectorStore(path, ["area"], "/tiles")
    previous = store.manifest()
    with pytest.raises(sqlite3.IntegrityError):
        publish_snapshot(path, {"area": {}}, [item(geom), item(geom)])
    assert store.manifest() == previous
    from shapely import from_wkb

    with store.connect() as db:
        assert from_wkb(db.execute("select geometry from features").fetchone()[0]).equals_exact(
            geom, 0
        )


def test_detail_extent_and_lowzoom_subpixel_omission(tmp_path):
    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700010, 7700010))])
    store = VectorStore(path, ["area"], "/tiles")
    generation = store.manifest()["generation"]

    def decoded(z):
        from atlas.maps.vector.store import WORLD

        x = int((2700005 + WORLD) / (2 * WORLD) * 2**z)
        y = int((WORLD - 7700005) / (2 * WORLD) * 2**z)
        return mapbox_vector_tile.decode(gzip.decompress(store.tile(generation, z, x, y)))["area"]

    assert decoded(5)["features"] == []
    detail = decoded(16)
    assert detail["extent"] == EXTENT
    assert detail["features"][0]["properties"]["source_id"] == "1"


def test_allows_point_and_nonempty_polygon_part_after_clip(tmp_path):
    from shapely.geometry import GeometryCollection

    path = tmp_path / "source.sqlite"
    publish_snapshot(
        path,
        {"area": {}, "tree": {}},
        [
            item(
                GeometryCollection(
                    [box(2700000, 7700000, 2700100, 7700100), Point(2700200, 7700200)]
                )
            ),
            item(Point(2700030, 7700030), kind="tree"),
        ],
    )
    store = VectorStore(path, ["area", "tree"], "/tiles")
    from atlas.maps.vector.store import WORLD

    z = 16
    x = int((2700050 + WORLD) / (2 * WORLD) * 2**z)
    y = int((WORLD - 7700050) / (2 * WORLD) * 2**z)
    result = mapbox_vector_tile.decode(
        gzip.decompress(store.tile(store.manifest()["generation"], z, x, y))
    )
    assert result["area"]["features"] and result["tree"]["features"]


def test_invalid_source_rejected_without_replacing(tmp_path):
    path = tmp_path / "source.sqlite"
    with pytest.raises(ValueError):
        publish_snapshot(path, {"area": {"complete": False}}, [])
    with pytest.raises(ValueError):
        publish_snapshot(path, {"area": {}}, [item(Point(0, 0))])
    assert not path.exists()


def test_native_nature_batch_validation_excludes_truncated_or_wrong_identity():
    from atlas.maps.vector.import_nature import validate_batch

    data = {
        "type": "FeatureCollection",
        "features": [
            {"properties": {"OBJECTID": 1}, "geometry": {"type": "Point", "coordinates": [24, 57]}}
        ],
    }
    assert len(validate_batch(data, [1], "notableTrees")) == 1
    with pytest.raises(ValueError):
        validate_batch(data, [2], "notableTrees")
    with pytest.raises(ValueError):
        validate_batch({**data, "exceededTransferLimit": True}, [1], "notableTrees")
    with pytest.raises(ValueError):
        validate_batch(data, [1], "protectedAreas")


def test_detail_survives_restart_without_encoder(tmp_path):
    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700100, 7700100))])
    from atlas.maps.vector.store import WORLD

    z = 16
    x = int((2700050 + WORLD) / (2 * WORLD) * 2**z)
    y = int((WORLD - 7700050) / (2 * WORLD) * 2**z)
    store = VectorStore(path, ["area"], "/tiles")
    generation = store.manifest()["generation"]
    first = store.tile(generation, z, x, y)
    fresh = VectorStore(path, ["area"], "/tiles")

    def fail(*args):
        raise AssertionError("Visited detail must survive process restart")

    fresh.encode = fail
    assert fresh.tile(generation, z, x, y) == first


def test_failure_shared_future_releases_flight_and_local_overview_independent(tmp_path):
    from threading import Event

    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700100, 7700100))])
    store = VectorStore(path, ["area"], "/tiles")
    generation = store.manifest()["generation"]
    entered = Event()
    release = Event()

    def fail(*args):
        entered.set()
        release.wait(1)
        raise RuntimeError("fixture")

    store._generate = fail
    first = store._future(generation, 4, 9, 4)
    entered.wait(1)
    second = store._future(generation, 4, 9, 4)
    assert first is second
    release.set()
    with pytest.raises(RuntimeError):
        first.result(2)


def test_polygon_area_index_first_plan(tmp_path):
    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700100, 7700100))])
    with sqlite3.connect(path) as db:
        plan = db.execute(
            "EXPLAIN QUERY PLAN SELECT f.id FROM features f INDEXED BY feature_area CROSS JOIN spatial s ON s.id=f.id WHERE f.area>=100 AND s.minx<=3000000"
        ).fetchall()
        assert "SEARCH f USING COVERING INDEX feature_area" in plan[0][3]


def test_native_esri_rings_preserve_holes_and_all_vertices():
    from shapely.geometry import shape

    from atlas.maps.vector.import_nature import native_geojson

    exterior = [[24, 57], [24, 57.02], [24.03, 57.02], [24.03, 57], [24, 57]]
    hole = [[24.01, 57.005], [24.02, 57.005], [24.02, 57.01], [24.01, 57.01], [24.01, 57.005]]
    native = {
        "features": [{"attributes": {"OBJECTID": 1}, "geometry": {"rings": [exterior, hole]}}]
    }
    result = native_geojson(native)["features"][0]
    geom = shape(result["geometry"])
    assert len(geom.geoms) == 1 and len(geom.geoms[0].interiors) == 1
    assert list(geom.geoms[0].exterior.coords) == [tuple(p) for p in exterior]
    assert result["properties"]["OBJECTID"] == 1


def test_occupied_preparation_persists_same_native_detail(tmp_path):
    from atlas.maps.warm.occupied_vectors import _prepare, occupied_tiles

    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700010, 7700010))])
    store = VectorStore(path, ["area"], "/tiles")
    generation = store.manifest()["generation"]
    coords = occupied_tiles(store, 12, 13)
    assert 2 <= len(coords) <= 8
    for z, x, y in coords:
        task = (str(path), store.layer_names, store.tile_prefix, store.maxzoom, generation, z, x, y)
        assert _prepare(task) > 0
        disk = path.parent / (path.stem + "-tiles") / generation / str(z) / str(x) / f"{y}.mvt.gz"
        assert disk.is_file()
        assert disk.read_bytes() == store.tile(generation, z, x, y)


def test_prepared_disk_hit_bypasses_three_busy_encoders(tmp_path):
    from threading import Event

    from atlas.maps.warm.occupied_vectors import _prepare, occupied_tiles

    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700100, 7700100))])
    store = VectorStore(path, ["area"], "/tiles")
    generation = store.manifest()["generation"]
    z, x, y = occupied_tiles(store, 12, 12)[0]
    _prepare((str(path), store.layer_names, store.tile_prefix, 16, generation, z, x, y))
    release = Event()
    entered = [Event() for _ in range(3)]

    def slow(*args):
        entered[args[2] - 37100].set()
        assert release.wait(3)
        return b"fixture"

    store._generate = slow
    pending = [store._future(generation, 16, 37100 + i, 20000) for i in range(3)]
    try:
        for event in entered:
            assert event.wait(2)
        prepared = store._future(generation, z, x, y)
        assert prepared.result(timeout=0.5)
        assert not any(future.done() for future in pending)
    finally:
        release.set()
        for future in pending:
            future.result(3)
        store.pool.shutdown()


def test_prepared_cache_rejects_old_generation_after_atomic_publish(tmp_path):
    from fastapi import HTTPException

    from atlas.maps.warm.occupied_vectors import _prepare, occupied_tiles

    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700100, 7700100))])
    store = VectorStore(path, ["area"], "/tiles")
    generation = store.manifest()["generation"]
    z, x, y = occupied_tiles(store, 12, 12)[0]
    _prepare((str(path), store.layer_names, store.tile_prefix, 16, generation, z, x, y))
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700120, 7700100))])
    with pytest.raises(HTTPException) as error:
        store.tile(generation, z, x, y)
    assert error.value.status_code == 404


@pytest.mark.parametrize("z", [8, 9])
def test_spatial_query_preserves_original_area_index_tile_bytes(tmp_path, z):
    from atlas.maps.vector.store import WORLD

    path = tmp_path / "source.sqlite"
    features = [
        item(box(2700000 + i * 100, 7700000, 2700000 + i * 100 + size, 7700000 + size), str(i))
        for i, size in enumerate([400, 200, 100, 300, 200, 1000])
    ]
    features.extend(item(Point(2700020 + i * 1000, 7700040), str(100 + i)) for i in range(3))
    publish_snapshot(path, {"area": {}}, features)
    store = VectorStore(path, ["area"], "/tiles")
    x = int((2700050 + WORLD) / (2 * WORLD) * 2**z)
    y = int((WORLD - 7700050) / (2 * WORLD) * 2**z)
    with store.connect() as db:

        class OldAreaFirst:
            def execute(self, query, params=()):
                if query.startswith("SELECT * FROM (SELECT f.id"):
                    columns = "SELECT f.id,f.kind,f.source_id,CASE WHEN ? THEN f.overview ELSE f.geometry END,f.properties"
                    base = (
                        columns
                        + " FROM features f INDEXED BY feature_area CROSS JOIN spatial s ON s.id=f.id WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"
                    )
                    query = base + " AND f.area>=? UNION ALL " + base + " AND f.area=0"
                return db.execute(query, params)

        assert store.encode(db, z, x, y) == store.encode(OldAreaFirst(), z, x, y)


def test_server_timing_measures_tile_response(tmp_path):
    path = tmp_path / "source.sqlite"
    publish_snapshot(path, {"area": {}}, [item(box(2700000, 7700000, 2700100, 7700100))])
    store = VectorStore(path, ["area"], "/tiles")
    response = asyncio.run(store.tile_response(store.manifest()["generation"], 6, 36, 19))
    assert response.headers["server-timing"].startswith("vector;dur=")
    assert float(response.headers["server-timing"].split("=")[1]) >= 0


def test_parent_visibility_preserves_subdivided_overview_and_changes_hash(tmp_path):
    path = tmp_path / "source.sqlite"
    geom = box(2700000, 7700000, 2701000, 7701000)
    item = {"kind": "zoning", "source_id": "piece", "geometry": geom, "properties": {}}
    first = publish_snapshot(path, {"zoning": {}}, [item])
    second = publish_snapshot(path, {"zoning": {}}, [{**item, "visibility_area": 1e12}])
    assert first["generation"] != second["generation"]
    with VectorStore(path, ["zoning"], "/native").connect() as db:
        assert db.execute("select area from features").fetchone()[0] == 1e12
    for value in [-1, float("inf"), float("nan"), "100", True]:
        with pytest.raises(ValueError):
            publish_snapshot(path, {"zoning": {}}, [{**item, "visibility_area": value}])


def test_overview_point_cells_never_let_a_buffer_point_hide_a_tile_point(tmp_path):
    from atlas.maps.vector.store import tile_bounds

    z, x, y = 9, 290, 158
    west, south, _, north = tile_bounds(z, x, y)
    cell = (tile_bounds(z, x, y)[2] - west) / 512
    middle = (south + north) / 2
    path = tmp_path / "points.sqlite"
    publish_snapshot(
        path,
        {"pts": {}},
        [
            item(
                Point(west - 0.3 * cell, middle), "outside", "pts"
            ),  # in the west neighbour's area
            item(Point(west + 0.3 * cell, middle), "inside", "pts"),
        ],
    )
    store = VectorStore(path, ["pts"], "/tiles")
    with store.connect() as db:
        features = mapbox_vector_tile.decode(gzip.decompress(store.encode(db, z, x, y)))["pts"][
            "features"
        ]
    assert "inside" in {feature["properties"]["source_id"] for feature in features}


def test_interrupted_publish_removes_its_stage_file(tmp_path):
    path = tmp_path / "source.sqlite"

    def interrupted():
        yield item(box(2700000, 7700000, 2700100, 7700100))
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        publish_snapshot(path, {"area": {}}, interrupted())
    assert list(tmp_path.iterdir()) == []
