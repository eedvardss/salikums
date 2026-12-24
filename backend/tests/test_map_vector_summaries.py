import gzip
import hashlib
import json
import math

import mapbox_vector_tile
import pytest
from shapely.geometry import MultiPoint, Point, Polygon, box

from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import EXTENT, WORLD, VectorStore, tile_bounds
from atlas.maps.vector.summaries import SummaryStore


class InlinePool:
    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def map(self, fn, tasks):
        return map(fn, tasks)


def decoded_tile(store, z=6, x=None, y=None):
    span = 2 * WORLD / 2**z
    x = int((2700000 + WORLD) / span) if x is None else x
    y = int((WORLD - 7700000) / span) if y is None else y
    with store.connect() as db:
        data = store.encode(db, z, x, y)
    return mapbox_vector_tile.decode(gzip.decompress(data))[store.kind + "_summary"][
        "features"
    ], tile_bounds(z, x, y)


def quantized(point, bounds):
    span = bounds[2] - bounds[0]
    return [
        round((point.x - bounds[0]) / span * EXTENT),
        round((point.y - bounds[1]) / span * EXTENT),
    ]


def test_overview_markers_retain_actual_geometry_and_source_identity(tmp_path):
    path = tmp_path / "source.sqlite"
    # Both objects used to get averaged into one position between them. They
    # occupy distinct screen pixels and should already be visible separately.
    points = {"west": Point(2700000, 7700000), "east": Point(2709000, 7709000)}
    publish_snapshot(
        path,
        {"trees": {}},
        [
            {"kind": "trees", "source_id": key, "geometry": point, "properties": {"name": key}}
            for key, point in points.items()
        ],
    )
    result, bounds = decoded_tile(SummaryStore(path, "trees", "points"))
    assert len(result) == 2
    for feature in result:
        props = feature["properties"]
        assert props["source_id"] in points
        assert props["name"] == props["source_id"]
        assert not props.get("aggregate")
        assert props["point_count"] == 1
        assert props["source_lng"] * WORLD / 180 == pytest.approx(points[props["source_id"]].x)
        original_y = (
            math.log(math.tan(math.pi / 4 + math.radians(props["source_lat"]) / 2))
            * WORLD
            / math.pi
        )
        assert original_y == pytest.approx(points[props["source_id"]].y)
        assert feature["geometry"]["coordinates"] == quantized(points[props["source_id"]], bounds)


def test_dense_overview_dedup_keeps_one_real_object_not_an_average(tmp_path):
    path = tmp_path / "source.sqlite"
    points = {str(i): Point(2700000 + i, 7700000 + i) for i in range(100)}
    publish_snapshot(
        path,
        {"trees": {}},
        [
            {"kind": "trees", "source_id": key, "geometry": point, "properties": {}}
            for key, point in points.items()
        ],
    )
    result, bounds = decoded_tile(SummaryStore(path, "trees", "points"))
    assert 1 <= len(result) < 100
    assert len(result) <= 512**2
    for feature in result:
        assert feature["geometry"]["coordinates"] == quantized(
            points[feature["properties"]["source_id"]], bounds
        )
        assert feature["properties"]["point_count"] == 1


def test_small_polygon_anchor_is_inside_real_polygon_not_bbox_center(tmp_path):
    path = tmp_path / "source.sqlite"
    # A U shape whose bounds center is in empty space.
    polygon = Polygon(
        [
            (2700000, 7700000),
            (2700800, 7700000),
            (2700800, 7700800),
            (2700600, 7700800),
            (2700600, 7700200),
            (2700200, 7700200),
            (2700200, 7700800),
            (2700000, 7700800),
        ]
    )
    assert not polygon.covers(polygon.envelope.centroid)
    publish_snapshot(
        path,
        {"area": {}},
        [
            {
                "kind": "area",
                "source_id": "u-shape",
                "geometry": polygon,
                "properties": {"title": "Actual object"},
            },
            {
                "kind": "area",
                "source_id": "large",
                "geometry": box(2700000, 7700000, 2720000, 7720000),
                "properties": {},
            },
        ],
    )
    result, bounds = decoded_tile(SummaryStore(path, "area", "small-polygons"))
    assert len(result) == 1
    assert result[0]["properties"]["source_id"] == "u-shape"
    assert result[0]["properties"]["title"] == "Actual object"
    assert result[0]["geometry"]["coordinates"] == quantized(polygon.representative_point(), bounds)
    assert result[0]["properties"]["anchor"] == "source_geometry"


def test_multipoint_never_moves_into_space_between_source_points(tmp_path):
    path = tmp_path / "source.sqlite"
    points = [Point(2600000, 7700000), Point(2800000, 7700000)]
    publish_snapshot(
        path,
        {"points": {}},
        [{"kind": "points", "source_id": "one", "geometry": MultiPoint(points), "properties": {}}],
    )
    summary = SummaryStore(path, "points", "points")
    total = 0
    for z, x, y in summary.occupied():
        if z != 10:
            continue
        features, bounds = decoded_tile(summary, z, x, y)
        total += len(features)
        assert all(
            feature["geometry"]["coordinates"] in [quantized(point, bounds) for point in points]
            for feature in features
        )
    assert total == 1


def test_real_point_layers_use_native_tiles_instead_of_summaries():
    from atlas.maps.vector.summaries import CONFIG

    assert "notableTrees" not in CONFIG
    assert "pollutionHistorical" not in CONFIG


def test_cadastral_buildings_all_below_twelve_small_only_at_twelve(tmp_path):
    path = tmp_path / "source.sqlite"
    publish_snapshot(
        path,
        {"buildings": {}},
        [
            {
                "kind": "buildings",
                "source_id": "tiny",
                "geometry": box(2700000, 7700000, 2700001, 7700001),
                "properties": {},
            },
            {
                "kind": "buildings",
                "source_id": "large",
                "geometry": box(2701000, 7701000, 2702000, 7702000),
                "properties": {},
            },
        ],
    )
    summary = SummaryStore(path, "buildings", "cadastre-buildings")
    totals = {11: 0, 12: 0}
    for z, x, y in summary.occupied():
        if z in totals:
            features, _ = decoded_tile(summary, z, x, y)
            totals[z] += len(features)
    assert totals == {11: 2, 12: 1}


def test_preparation_invalidates_old_centroids_and_preserves_native_bytes(tmp_path, monkeypatch):
    from atlas.maps.vector import summaries

    monkeypatch.setattr(summaries, "ProcessPoolExecutor", InlinePool)
    path = tmp_path / "source.sqlite"
    published = publish_snapshot(
        path,
        {"area": {}},
        [
            {
                "kind": "area",
                "source_id": "one",
                "geometry": box(2700000, 7700000, 2700001, 7700001),
                "properties": {},
            }
        ],
    )
    native = VectorStore(path, ["area"], "/native")
    generation = native.manifest()["generation"]
    original = native.tile(generation, 6, 36, 19)
    summary = SummaryStore(path, "area", "small-polygons")
    old_generation = hashlib.sha256(
        f"{published['generation']}:counted-centres-2:area:small-polygons".encode()
    ).hexdigest()[:16]
    summary.ready_path.parent.mkdir()
    summary.ready_path.write_text(
        json.dumps({"generation": old_generation, "complete": True, "minzoom": 4, "maxzoom": 12})
    )
    assert not summary.manifest()["available"]
    assert summary.manifest()["generation"] != old_generation
    result = summaries.prepare(summary, 1)
    manifest = summary.manifest()
    assert result["tiles"] == 9 and manifest["available"]
    assert manifest["replaceNativePointsBelow"] is None
    assert manifest["representation"] == "source-object-locations"
    assert manifest["anchors"] == "source_geometry"
    assert native.manifest()["generation"] == generation
    assert native.tile(generation, 6, 36, 19) == original
    for z, x, y in summary.occupied():
        assert (
            tmp_path / "source-tiles" / result["generation"] / str(z) / str(x) / f"{y}.mvt.gz"
        ).is_file()


def test_failed_prepare_preserves_previous_readiness(tmp_path, monkeypatch):
    from pathlib import Path

    from atlas.maps.vector import summaries

    path = tmp_path / "source.sqlite"
    publish_snapshot(
        path,
        {"trees": {}},
        [
            {
                "kind": "trees",
                "source_id": "one",
                "geometry": Point(2700000, 7700000),
                "properties": {},
            }
        ],
    )
    summary = SummaryStore(path, "trees", "points")
    summary.ready_path.parent.mkdir()
    summary.ready_path.write_text('{"generation":"previous","complete":true}')
    replace = Path.replace

    def fail(self, target):
        if str(target).endswith(".mvt.gz"):
            raise OSError("Injected full cache disk")
        return replace(self, target)

    monkeypatch.setattr(summaries, "ProcessPoolExecutor", InlinePool)
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError):
        summaries.prepare(summary, 1)
    assert json.loads(summary.ready_path.read_text())["generation"] == "previous"
    assert not summary.manifest()["available"]


def test_polygon_summary_partition_has_no_zoom_transition_gap(tmp_path):
    path = tmp_path / "source.sqlite"
    areas = [1, 50, 1000, 1000000]
    publish_snapshot(
        path,
        {"area": {}},
        [
            {
                "kind": "area",
                "source_id": str(i),
                "geometry": box(
                    2700000 + i * 20, 7700000, 2700000 + i * 20 + a**0.5, 7700000 + a**0.5
                ),
                "properties": {},
            }
            for i, a in enumerate(areas)
        ],
    )
    summary = SummaryStore(path, "area", "small-polygons")
    with summary.connect() as db:
        for z in range(4, 13):
            predicate, params = summary.predicate(z)
            omitted = db.execute(
                "SELECT count(*) FROM features f WHERE " + predicate, params
            ).fetchone()[0]
            cutoff = (2 * WORLD / 2**z / 256) ** 2 * 0.15
            native = db.execute(
                "SELECT count(*) FROM features WHERE area>=?", (cutoff,)
            ).fetchone()[0]
            assert omitted + native == len(areas)
    assert summary.manifest()["displayMaxzoom"] == 13


def test_summary_routes_validate_kind_generation_and_zoom(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from atlas.maps.vector import summaries

    path = tmp_path / "source.sqlite"
    publish_snapshot(
        path,
        {"trees": {}},
        [
            {
                "kind": "trees",
                "source_id": "one",
                "geometry": Point(2700000, 7700000),
                "properties": {},
            }
        ],
    )
    summary = SummaryStore(path, "trees", "points")
    generation = summary.manifest()["generation"]
    monkeypatch.setattr(summaries, "CONFIG", {"trees": (path, "points")})
    monkeypatch.setattr(summaries, "_STORES", {"trees": summary})
    app = FastAPI()
    app.include_router(summaries.router)
    client = TestClient(app)
    reply = client.get("/api/v1/map/vector-summaries/manifest")
    assert reply.status_code == 200 and reply.headers["cache-control"] == "no-cache"
    assert reply.json()["layers"]["trees"]["available"] is False
    base = "/api/v1/map/vector-summaries/"
    assert client.get(base + "bad/" + generation + "/6/36/19.mvt").status_code == 404
    assert client.get(base + "trees/invalid/6/36/19.mvt").status_code == 404
    assert client.get(base + "trees/" + generation + "/11/36/19.mvt").status_code == 400
    assert client.get(base + "trees/" + generation + "/6/36/19.mvt").status_code == 200


def test_tile_boundary_real_anchors_count_once_without_disappearing(tmp_path):
    path = tmp_path / "source.sqlite"
    bounds = tile_bounds(10, 580, 314)
    publish_snapshot(
        path,
        {"points": {}},
        [
            {
                "kind": "points",
                "source_id": "boundary",
                "geometry": Point(bounds[0], bounds[3]),
                "properties": {},
            }
        ],
    )
    summary = SummaryStore(path, "points", "points")
    features = []
    for z, x, y in summary.occupied():
        if z == 10:
            items, _ = decoded_tile(summary, z, x, y)
            features.extend(items)
    assert len(features) == 1
    assert features[0]["properties"]["source_id"] == "boundary"


def test_points_on_float_tile_edges_have_exactly_one_owner_shared_with_preparation(tmp_path):
    # tile_bounds edges are rounded floats that do not partition the plane: at z8 the east
    # edge of x=144 lies one ulp west of x=145's west edge, and x=142's east edge one ulp
    # east of x=143's west edge. A point there must still be drawn by exactly one tile,
    # and that tile must be the one preparation (occupied) writes.
    z, row = 8, 77
    gap_x = tile_bounds(z, 144, row)[2]
    overlap_x = tile_bounds(z, 143, row)[0]
    assert gap_x < tile_bounds(z, 145, row)[0] and tile_bounds(z, 142, row)[2] > overlap_x
    middle = sum(tile_bounds(z, 0, row)[1::2]) / 2
    path = tmp_path / "edges.sqlite"
    publish_snapshot(
        path,
        {"natureMonuments": {"complete": True}},
        [
            {
                "kind": "natureMonuments",
                "source_id": "gap",
                "geometry": Point(gap_x, middle),
                "properties": {},
            },
            {
                "kind": "natureMonuments",
                "source_id": "overlap",
                "geometry": Point(overlap_x, middle),
                "properties": {},
            },
        ],
    )
    store = SummaryStore(path, "natureMonuments", "points")
    owners = {}
    for x in range(142, 146):
        features, _ = decoded_tile(store, z, x, row)
        for feature in features:
            owners.setdefault(feature["properties"]["source_id"], []).append((z, x, row))
    assert {key: len(value) for key, value in owners.items()} == {"gap": 1, "overlap": 1}
    prepared = {tile for tile in store.occupied() if tile[0] == z}
    assert prepared == {owners["gap"][0], owners["overlap"][0]}
