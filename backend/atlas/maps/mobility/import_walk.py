"""Build a local Latvia pedestrian network and amenities from Geofabrik OSM PBF.

python -m atlas.maps.mobility.import_walk /path/to/latvia.osm.pbf
Install the optional map-import dependency (osmium) for this offline importer.
"""

import argparse
import itertools
import json
import math
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from shapely.geometry import Polygon

from .walk import DB, ROOT, project

WALKABLE = {
    "residential",
    "living_street",
    "pedestrian",
    "footway",
    "path",
    "steps",
    "track",
    "service",
    "unclassified",
    "tertiary",
    "tertiary_link",
    "secondary",
    "secondary_link",
    "primary",
    "primary_link",
    "cycleway",
}
DENIED = {"no", "private", "customers", "permit", "delivery", "agricultural", "forestry"}


def allowed(tags):
    highway = tags.get("highway")
    if (
        highway not in WALKABLE
        or tags.get("area") == "yes"
        or tags.get("status") in {"disused", "abandoned"}
        or any(
            tags.get(flag) == "yes"
            for flag in ("disused", "abandoned", "demolished", "construction", "proposed")
        )
    ):
        return False
    foot = tags.get("foot")
    if foot in DENIED or tags.get("foot:conditional") or tags.get("access:conditional"):
        return False
    if foot in {"yes", "designated", "permissive"}:
        return True
    if tags.get("access") in DENIED or tags.get("motorroad") == "yes":
        return False
    return highway != "cycleway"  # only explicitly permitted shared cycleways


CAR_SPEEDS = {
    "motorway": 100,
    "motorway_link": 40,
    "trunk": 80,
    "trunk_link": 40,
    "primary": 60,
    "primary_link": 30,
    "secondary": 50,
    "secondary_link": 30,
    "tertiary": 40,
    "tertiary_link": 25,
    "unclassified": 35,
    "residential": 30,
    "living_street": 15,
    "service": 15,
}


def car_allowed(tags):
    if tags.get("highway") not in CAR_SPEEDS or tags.get("area") == "yes":
        return False
    if any(
        tags.get(k) == "yes"
        for k in ("disused", "abandoned", "demolished", "construction", "proposed")
    ):
        return False
    if any(
        tags.get(k + ":conditional")
        for k in ("access", "vehicle", "motor_vehicle", "motorcar", "oneway")
    ):
        return False
    access = next(
        (tags[k] for k in ("motorcar", "motor_vehicle", "vehicle", "access") if k in tags), None
    )
    return access not in DENIED and access != "destination"


def car_speed(tags):
    import re

    speed = CAR_SPEEDS.get(tags.get("highway"), 30)
    limit = tags.get("maxspeed", "")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mph)?", limit)
    if match:
        speed = min(speed, float(match[1]) * (1.609344 if match[2] else 1))
    if tags.get("surface") in {"gravel", "unpaved", "ground", "dirt", "sand"}:
        speed = min(speed, 25)
    return max(5, speed) * 1000 / 60


def car_direction(tags):
    value = tags.get("oneway:motorcar", tags.get("oneway"))
    if value in {"no", "0", "false"}:
        return 0
    if value in {"-1", "reverse"}:
        return -1
    if (
        value in {"yes", "1", "true"}
        or tags.get("junction") == "roundabout"
        or tags.get("highway") == "motorway"
    ):
        return 1
    return 0


def category(tags):
    if tags.get("access") in DENIED or any(
        tags.get(flag) == "yes" for flag in ("disused", "abandoned", "demolished")
    ):
        return None
    if tags.get("shop") in {"supermarket", "convenience", "grocery", "greengrocer", "bakery"}:
        return "grocery"
    return (
        {
            "pharmacy": "pharmacy",
            "school": "education",
            "kindergarten": "education",
            "college": "education",
            "cafe": "cafe",
        }.get(tags.get("amenity"))
        or ("park" if tags.get("leisure") in {"park", "playground"} else None)
        or (
            "transport"
            if tags.get("highway") == "bus_stop" or tags.get("railway") in {"station", "halt"}
            else None
        )
    )


PLACE_LABELS = {
    "grocery": "Pārtikas veikals",
    "pharmacy": "Aptieka",
    "education": "Izglītības iestāde",
    "park": "Parks / rotaļu laukums",
    "cafe": "Kafejnīca",
    "transport": "Pietura",
}
FOOT_DIRECTIONS = {"yes": 1, "1": 1, "-1": -1, "reverse": -1}
SCHEMA = """
        PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE edges(id INTEGER PRIMARY KEY,u INTEGER,v INTEGER,x1 REAL,y1 REAL,x2 REAL,y2 REAL,length REAL,cost REAL,direction INTEGER);
        CREATE VIRTUAL TABLE edge_bounds USING rtree(id,minx,maxx,miny,maxy);
        CREATE TABLE places(id INTEGER PRIMARY KEY,osm_id TEXT,category TEXT,title TEXT,x REAL,y REAL);
        CREATE VIRTUAL TABLE place_bounds USING rtree(id,minx,maxx,miny,maxy);
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
    """


def _blocks_cars(tags):
    access = next(
        (tags[k] for k in ("motorcar", "motor_vehicle", "vehicle", "access") if k in tags), None
    )
    return tags.get("barrier") not in {None, "no", "entrance", "cattle_grid"} or access in DENIED


def _blocks_walkers(tags):
    return (
        tags.get("foot") in DENIED
        or (
            tags.get("access") in DENIED
            and tags.get("foot") not in {"yes", "designated", "permissive"}
        )
        or tags.get("barrier") in {"wall", "fence", "block"}
    )


NODE_BLOCKERS = {"car": _blocks_cars, "foot": _blocks_walkers}


def node_blocked(tags, mode):
    """Whether a barrier/access node cuts every road through it for this mode."""
    blocker = NODE_BLOCKERS.get(mode)
    return blocker is not None and blocker(tags)


def edge_profile(tags, mode):
    """(speed in metres/minute, direction) for a road usable in this mode."""
    if mode == "car":
        return car_speed(tags), car_direction(tags)
    speed = 40 if tags.get("highway") == "steps" else 80
    return speed, FOOT_DIRECTIONS.get(tags.get("oneway:foot"), 0)


def _segments(nodes, blocked):
    """Consecutive projected node pairs, skipping blocked nodes and degenerate pieces."""
    for a, b in itertools.pairwise(nodes):
        if a[0] in blocked or b[0] in blocked:
            continue
        length = math.hypot(b[1] - a[1], b[2] - a[2])
        if length >= 0.01:
            yield a, b, length


def _area_point(way):
    """A point inside a closed, valid way outline, or None."""
    geom = Polygon([(n.lon, n.lat) for n in way.nodes])
    if not geom.is_valid:
        return None
    return geom.representative_point()


class NetworkWriter:
    """Buffers OSM-derived edges and places into the importer's SQLite tables."""

    def __init__(self, db, mode):
        self.db = db
        self.mode = mode
        self.road_allowed = car_allowed if mode == "car" else allowed
        self.blocked = set()
        self.edges = []
        self.places = []
        self.eid = self.pid = 0

    def place(self, osm_id, tags, lng, lat):
        cat = category(tags)
        if not cat:
            return
        title = tags.get("name") or tags.get("brand") or PLACE_LABELS[cat]
        x, y = project(lng, lat)
        self.pid += 1
        self.places.append((self.pid, osm_id, cat, title[:200], x, y))
        if len(self.places) >= 2000:
            self.flush_places()

    def node(self, n):
        tags = dict(n.tags)
        if node_blocked(tags, self.mode):
            self.blocked.add(n.id)
        if n.location.valid():
            self.place(f"node/{n.id}", tags, n.location.lon, n.location.lat)

    def way(self, w):
        tags = dict(w.tags)
        road = self.road_allowed(tags)
        if not road and not category(tags):
            return
        if any(not n.location.valid() for n in w.nodes):
            return
        nodes = [(n.ref, *project(n.lon, n.lat)) for n in w.nodes]
        if road:
            self.add_road(nodes, tags)
        if category(tags) and len(nodes) > 2 and nodes[0][0] == nodes[-1][0]:
            at = _area_point(w)
            if at is not None:
                self.place(f"way/{w.id}", tags, at.x, at.y)

    def add_road(self, nodes, tags):
        speed, direction = edge_profile(tags, self.mode)
        for a, b, length in _segments(nodes, self.blocked):
            self.eid += 1
            self.edges.append(
                (self.eid, a[0], b[0], a[1], a[2], b[1], b[2], length, length / speed, direction)
            )
        if len(self.edges) > 10000:
            self.flush_edges()

    def flush_edges(self):
        self.db.executemany("INSERT INTO edges VALUES(?,?,?,?,?,?,?,?,?,?)", self.edges)
        self.db.executemany(
            "INSERT INTO edge_bounds VALUES(?,?,?,?,?)",
            [
                (e[0], min(e[3], e[5]), max(e[3], e[5]), min(e[4], e[6]), max(e[4], e[6]))
                for e in self.edges
            ],
        )
        self.edges.clear()

    def flush_places(self):
        self.db.executemany("INSERT INTO places VALUES(?,?,?,?,?,?)", self.places)
        self.db.executemany(
            "INSERT INTO place_bounds VALUES(?,?,?,?,?)",
            [(p[0], p[4], p[4], p[5], p[5]) for p in self.places],
        )
        self.places.clear()


def _replication_timestamp(osmium, source):
    reader = osmium.io.Reader(str(source))
    timestamp = reader.header().get("osmosis_replication_timestamp")
    reader.close()
    return timestamp


def _read_osm(osmium, source, writer):
    """Stream the PBF through ``writer`` with node locations attached to ways."""

    class Handler(osmium.SimpleHandler):
        def node(self, n):
            writer.node(n)

        def way(self, w):
            writer.way(w)

    Handler().apply_file(str(source), locations=True, idx="flex_mem")
    writer.flush_edges()
    writer.flush_places()


def _source_metadata(timestamp, writer, mode):
    return {
        "publisher": "OpenStreetMap contributors · Geofabrik",
        "url": "https://download.geofabrik.de/europe/latvia.html",
        "licence": "ODbL-1.0",
        "updatedAt": timestamp,
        "fetchedAt": datetime.now(UTC).isoformat(),
        "edges": writer.eid,
        "places": writer.pid,
        "mode": mode,
    }


def build(source, target=DB, mode="foot"):
    import osmium

    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp.sqlite")
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    db.executescript(SCHEMA)
    timestamp = _replication_timestamp(osmium, source)
    writer = NetworkWriter(db, mode)
    _read_osm(osmium, source, writer)
    metadata = _source_metadata(timestamp, writer, mode)
    db.execute("INSERT INTO metadata VALUES('source',?)", (json.dumps(metadata),))
    db.commit()
    db.close()
    os.replace(temp, target)
    print(json.dumps(metadata))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--mode", choices=["foot", "car"], default="foot")
    args = parser.parse_args()
    build(args.source, ROOT / "latvia-car.sqlite" if args.mode == "car" else DB, args.mode)
