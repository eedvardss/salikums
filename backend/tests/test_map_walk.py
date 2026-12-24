"""Pedestrian routing regressions using small, metric, inspectable graphs."""

import json
import math
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.mobility import import_walk as importer
from atlas.maps.mobility import walk


def edge(ident, u, v, a, b, *, speed=80, direction=0):
    length = math.dist(a, b)
    return (ident, u, v, *a, *b, length, length / speed, direction)


def database(path, edges, places=()):
    """Use actual routing schema; fixtures do not mock search/traversal/snapping."""
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE edges(id INTEGER PRIMARY KEY,u INTEGER,v INTEGER,x1 REAL,y1 REAL,x2 REAL,y2 REAL,length REAL,cost REAL,direction INTEGER);
            CREATE VIRTUAL TABLE edge_bounds USING rtree(id,minx,maxx,miny,maxy);
            CREATE TABLE places(id INTEGER PRIMARY KEY,osm_id TEXT,category TEXT,title TEXT,x REAL,y REAL);
            CREATE VIRTUAL TABLE place_bounds USING rtree(id,minx,maxx,miny,maxy);
            CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
        """)
        db.executemany("INSERT INTO edges VALUES(?,?,?,?,?,?,?,?,?,?)", edges)
        db.executemany(
            "INSERT INTO edge_bounds VALUES(?,?,?,?,?)",
            [
                (e[0], min(e[3], e[5]), max(e[3], e[5]), min(e[4], e[6]), max(e[4], e[6]))
                for e in edges
            ],
        )
        for ident, x, y in places:
            db.execute(
                "INSERT INTO places VALUES(?,?,?,?,?,?)",
                (ident, f"node/{ident}", "grocery", f"Shop {ident}", x, y),
            )
            db.execute("INSERT INTO place_bounds VALUES(?,?,?,?,?)", (ident, x, x, y, y))
        db.execute(
            "INSERT INTO metadata VALUES(?,?)",
            ("source", json.dumps({"licence": "ODbL-1.0", "fixture": True})),
        )
    return path


@pytest.fixture
def metric(monkeypatch):
    # Inputs/outputs are metres only in these isolated algorithm fixtures.
    monkeypatch.setattr(walk, "project", lambda x, y: (x, y))
    monkeypatch.setattr(walk, "wgs", lambda point: list(point))
    monkeypatch.setattr(walk, "wgs_many", lambda points: [list(point) for point in points])


def test_disconnected_nearest_edge_does_not_teleport_to_reachable_road(tmp_path, metric):
    edges = [edge(1, 1, 2, (0, 0), (1000, 0)), edge(2, 3, 4, (600, 10), (800, 10))]
    path = database(tmp_path / "walk.sqlite", edges, [(1, 700, 10), (2, 500, 0)])
    result = walk.calculate(path, 10, 0)
    assert [item["id"] for item in result["items"]] == ["node/2"]
    assert all(a[1] == b[1] == 0 for a, b in result["network"]["geometry"]["coordinates"])


def test_origin_also_snaps_to_nearest_disconnected_component(tmp_path, metric):
    edges = [edge(1, 1, 2, (0, 0), (1000, 0)), edge(2, 3, 4, (400, 10), (600, 10))]
    path = database(tmp_path / "walk.sqlite", edges, [(1, 800, 0)])
    result = walk.calculate(path, 500, 9)
    assert result["snapped"] == [500, 10]
    assert result["items"] == []


def test_exact_15_minute_boundary_keeps_boundary_and_excludes_just_beyond(tmp_path, metric):
    path = database(
        tmp_path / "walk.sqlite",
        [edge(1, 1, 2, (0, 0), (2000, 0))],
        [(1, 1210, 0), (2, 1210.01, 0)],
    )
    result = walk.calculate(path, 10, 0)
    assert [item["id"] for item in result["items"]] == ["node/1"]
    assert result["items"][0]["minutes"] == 15
    assert result["network"]["geometry"]["coordinates"] == [[[0, 0], [1210, 0]]]


@pytest.mark.parametrize("origin,destination", [((0, 0), (40, 0)), ((40, 0), (0, 0))])
def test_same_edge_endpoint_tie_returns_route_not_type_error(tmp_path, metric, origin, destination):
    path = database(tmp_path / "walk.sqlite", [edge(1, 1, 2, (0, 0), (80, 0))], [(1, *destination)])
    item = walk.calculate(path, *origin)["items"][0]
    assert item["minutes"] == 0.5
    assert item["route"][0] == list(origin) and item["route"][-1] == list(destination)
    assert (
        sum(math.dist(a, b) for a, b in zip(item["route"], item["route"][1:], strict=False)) == 40
    )


@pytest.mark.parametrize("direction,origin,junction", [(1, (0, 0), 1), (-1, (100, 0), 2)])
def test_oneway_endpoint_origin_can_take_another_incident_road(direction, origin, junction):
    edges = [
        edge(1, 1, 2, (0, 0), (100, 0), direction=direction),
        edge(2, junction, 3, origin, (origin[0], 80)),
    ]
    start = walk.snap(origin, edges)
    distances, _, _ = walk.traverse(edges, start)
    assert distances[junction] == 0
    assert distances[3] == 1


def test_oneway_from_midpoint_only_reaches_permitted_direction(tmp_path, metric):
    path = database(
        tmp_path / "walk.sqlite",
        [edge(1, 1, 2, (0, 0), (800, 0), direction=1)],
        [(1, 200, 0), (2, 600, 0)],
    )
    result = walk.calculate(path, 400, 0)
    assert [item["id"] for item in result["items"]] == ["node/2"]
    assert result["items"][0]["minutes"] == 2.5
    assert result["network"]["geometry"]["coordinates"] == [[[400, 0], [800, 0]]]


def test_stairs_and_connectors_contribute_to_time_and_route(tmp_path, metric):
    edges = [edge(1, 1, 2, (-80, 0), (80, 0)), edge(2, 2, 3, (80, 0), (80, 400), speed=40)]
    path = database(tmp_path / "walk.sqlite", edges, [(1, 120, 400)])
    result = walk.calculate(path, 0, -40)
    item = result["items"][0]
    # 40m origin link + 80m street + 400m stairs + 40m destination link.
    assert item["minutes"] == 12
    assert item["connectorMeters"] == result["connectorMeters"] == 40
    route = [
        point for i, point in enumerate(item["route"]) if i == 0 or point != item["route"][i - 1]
    ]
    assert route == [[0, -40], [0, 0], [80, 0], [80, 400], [120, 400]]


def test_long_edge_does_not_fill_an_unreachable_middle(metric):
    edges = [edge(1, 1, 2, (0, 0), (4000, 0))]
    # Both endpoints can be reached through other paths, but not the middle.
    start = (0, 0, (0, 100), edge(99, 3, 4, (0, 100), (10, 100)))
    segments = walk.reachable_segments(edges, start, {1: 10, 2: 10}, 15)
    assert segments == [[[0, 0], [400, 0]], [[3600, 0], [4000, 0]]]


def test_origin_far_from_any_walkable_way_is_unavailable(tmp_path, metric):
    path = database(tmp_path / "walk.sqlite", [edge(1, 1, 2, (0, 0), (800, 0))])
    with pytest.raises(ValueError, match="tuvumā"):
        walk.calculate(path, 100, 101)


@pytest.mark.parametrize(
    "tags,expected",
    [
        (
            {"highway": "residential", "oneway": "yes"},
            True,
        ),  # vehicle oneway alone is not pedestrian oneway
        ({"highway": "footway", "access": "private"}, False),
        ({"highway": "footway", "access": "private", "foot": "yes"}, True),
        ({"highway": "path", "foot": "no"}, False),
        ({"highway": "cycleway"}, False),
        ({"highway": "cycleway", "foot": "designated"}, True),
        ({"highway": "motorway"}, False),
        ({"highway": "primary", "motorroad": "yes"}, False),
        ({"highway": "footway", "disused": "yes"}, False),
        ({"highway": "path", "abandoned": "yes"}, False),
        ({"highway": "footway", "demolished": "yes"}, False),
        ({"highway": "footway", "foot:conditional": "no @ (22:00-06:00)"}, False),
    ],
)
def test_pedestrian_access_filter(tags, expected):
    assert importer.allowed(tags) is expected


@pytest.mark.parametrize(
    "query",
    [
        "lng=nan&lat=56.95",
        "lng=inf&lat=56.95",
        "lng=24.1&lat=nan",
        "lng=0&lat=56.95",
        "lng=24.1&lat=90",
        "lng=24.1",
    ],
)
def test_api_rejects_invalid_coordinates_before_routing(monkeypatch, query):
    app = FastAPI()
    app.include_router(walk.router)
    monkeypatch.setattr(
        walk, "cached_result", lambda *args: pytest.fail("Invalid coordinates reached routing")
    )
    assert TestClient(app).get("/api/v1/map/walk?" + query).status_code == 422


def test_importer_real_osm_xml_preserves_foot_direction_and_step_cost(tmp_path):
    pytest.importorskip("osmium", reason="Optional offline map-import dependency is not installed")
    source = tmp_path / "walking.osm"
    source.write_text("""<?xml version="1.0"?><osm version="0.6" generator="regression-test">
      <node id="1" lat="56.95" lon="24.10"/>
      <node id="2" lat="56.95" lon="24.101"/>
      <node id="3" lat="56.951" lon="24.101"/>
      <node id="4" lat="56.951" lon="24.102"/>
      <node id="5" lat="56.952" lon="24.102"/>
      <way id="1"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/><tag k="oneway" v="yes"/></way>
      <way id="2"><nd ref="2"/><nd ref="3"/><tag k="highway" v="steps"/><tag k="oneway:foot" v="-1"/></way>
      <way id="3"><nd ref="3"/><nd ref="4"/><tag k="highway" v="footway"/><tag k="access" v="private"/></way>
      <way id="4"><nd ref="4"/><nd ref="5"/><tag k="highway" v="cycleway"/><tag k="foot" v="yes"/></way>
    </osm>""")
    target = tmp_path / "walk.sqlite"
    importer.build(source, target)
    with sqlite3.connect(target) as db:
        rows = db.execute("SELECT u,v,length,cost,direction FROM edges ORDER BY id").fetchall()
    assert [(r[0], r[1], r[4]) for r in rows] == [(1, 2, 0), (2, 3, -1), (4, 5, 0)]
    assert [r[2] / r[3] for r in rows] == pytest.approx([80, 40, 80])


def test_nearby_destination_with_long_detour_has_no_straight_shortcut(tmp_path, metric):
    edges = [
        edge(1, 1, 2, (0, 0), (0, 800)),
        edge(2, 2, 3, (0, 800), (600, 800)),
        edge(3, 3, 4, (600, 800), (600, 0)),
    ]
    path = database(tmp_path / "walk.sqlite", edges, [(1, 600, 10)])
    result = walk.calculate(path, 0, 10)
    assert result["items"] == []  # straight line is 7.5min; graph route is >27min
    assert result["network"]["geometry"]["coordinates"] == [
        [[0, 0], [0, 800]],
        [[0, 800], [410, 800]],
    ]


def test_destination_at_oneway_endpoint_can_arrive_via_other_road(tmp_path, metric):
    edges = [edge(1, 1, 2, (0, 0), (100, 0), direction=1), edge(2, 3, 2, (100, 100), (100, 0))]
    path = database(tmp_path / "walk.sqlite", edges, [(1, 105, 0)])
    result = walk.calculate(path, 100, 80)
    item = result["items"][0]
    assert item["minutes"] == 1.1  # 80m walk + 5m connector; not a one-way detour
    assert item["route"][0] == [100, 80] and item["route"][-1] == [105, 0]
    assert (
        sum(math.dist(a, b) for a, b in zip(item["route"], item["route"][1:], strict=False)) == 85
    )


def test_car_profile_access_speed_and_direction():
    assert not importer.car_allowed({"highway": "footway"})
    assert not importer.car_allowed({"highway": "residential", "motor_vehicle": "no"})
    assert not importer.car_allowed({"highway": "service", "access": "private"})
    assert importer.car_allowed({"highway": "residential", "access": "no", "motorcar": "yes"})
    assert importer.car_direction({"highway": "residential", "oneway": "-1"}) == -1
    assert importer.car_direction({"highway": "residential", "junction": "roundabout"}) == 1
    assert importer.car_direction({"highway": "motorway", "oneway": "no"}) == 0
    assert importer.car_speed({"highway": "primary", "maxspeed": "30"}) == 500


def test_time_budget_changes_reachable_places(tmp_path, metric):
    path = database(tmp_path / "test.sqlite", [edge(1, 1, 2, (0, 0), (1500, 0))], [(1, 700, 0)])
    assert walk.calculate(path, 0, 0, 5)["counts"]["grocery"] == 0
    assert walk.calculate(path, 0, 0, 15)["counts"]["grocery"] == 1


def test_mode_and_duration_validation():
    app = FastAPI()
    app.include_router(walk.router)
    client = TestClient(app)
    for suffix in ("minutes=0", "minutes=31", "mode=plane"):
        assert client.get("/api/v1/map/walk?lng=24.1&lat=56.95&" + suffix).status_code == 422
