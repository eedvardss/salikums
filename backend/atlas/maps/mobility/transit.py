"""Local mobility snapshots: official RS GTFS and separate ODbL station data.

HTTP requests only serve prepared files. Run atlas.maps.mobility.import_transit manually
to refresh; camera movement never causes a source download.
"""

import csv
import hashlib
import io
import json
import math
import re
import zipfile
from collections import defaultdict
from datetime import UTC, datetime
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ...core.paths import RUNTIME
from ..cache import encode_snapshot, write_atomic

ROOT = RUNTIME / "map-mobility"
GTFS_DATASET = "https://data.gov.lv/dati/lv/dataset/marsrutu-saraksti-rigas-satiksme-sabiedriskajam-transportam"
OSM_SOURCE = "https://www.openstreetmap.org/copyright"
KINDS = ("publicTransport", "evCharging", "fuelStations")
MAX_BYTES = 50 * 1024 * 1024
router = APIRouter(prefix="/api/v1/map/mobility", tags=["map"])
MODES = {"0": "Tramvajs", "3": "Autobuss", "11": "Trolejbuss"}
SOCKETS = {
    "type2_combo": "CCS2",
    "type2": "Type 2",
    "chademo": "CHAdeMO",
    "type1_combo": "CCS1",
    "type1": "Type 1",
    "schuko": "Schuko",
    "tesla_supercharger": "Tesla",
}
FUELS = {
    "octane_95": "95",
    "octane_98": "98",
    "diesel": "Dīzelis",
    "lpg": "LPG",
    "cng": "CNG",
    "lng": "LNG",
    "hydrogen": "Ūdeņradis",
    "adblue": "AdBlue",
}
OSM_KINDS = {"fuel": "fuelStations", "charging_station": "evCharging"}
OSM_ACCESS = {"customers": "Klientiem", "yes": "Publiska", "permissive": "Ar īpašnieka atļauju"}
OSM_FEES = {"yes": "Maksas", "no": "Bezmaksas"}
INACTIVE_FLAGS = ("disused", "abandoned", "demolished", "construction", "proposed")


def now():
    return datetime.now(UTC).isoformat()


def text(value):
    return " ".join(str(value or "").split())[:500]


def coordinates(lon, lat):
    x, y = float(lon), float(lat)
    if not (math.isfinite(x) and math.isfinite(y) and 20.8 <= x <= 28.3 and 55.6 <= y <= 58.2):
        raise ValueError("Invalid Latvia coordinate")
    return [round(x, 7), round(y, 7)]


def feature(ident, kind, geometry, **properties):
    return {
        "type": "Feature",
        "id": ident,
        "geometry": geometry,
        "properties": {
            "id": ident,
            "kind": kind,
            **{k: v for k, v in properties.items() if v not in (None, "")},
        },
    }


def collection(features, source, **metadata):
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {"source": source, "count": len(features), **metadata},
    }


def _open_gtfs(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("GTFS archive too large")
    archive = zipfile.ZipFile(io.BytesIO(raw))
    if sum(f.file_size for f in archive.infolist()) > 150 * 1024 * 1024:
        raise ValueError("GTFS expanded archive too large")
    names = archive.namelist()
    required = {"routes.txt", "trips.txt", "shapes.txt", "stops.txt", "stop_times.txt"}
    if not required.issubset(names) or len(names) != len(set(names)):
        raise ValueError("Incomplete or ambiguous GTFS archive")
    return archive


def _gtfs_rows(archive, name, fields, maximum):
    with archive.open(name) as stream:
        reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError(f"Missing GTFS fields in {name}")
        for index, row in enumerate(reader):
            if index >= maximum:
                raise ValueError(f"GTFS row limit: {name}")
            yield row


def _gtfs_indexed(archive, name, key, fields, maximum):
    result = {}
    for row in _gtfs_rows(archive, name, fields | {key}, maximum):
        if not row[key] or row[key] in result:
            raise ValueError(f"Duplicate/empty GTFS identifier: {name}")
        result[row[key]] = row
    return result


def _gtfs_shapes(archive):
    shapes = defaultdict(dict)
    fields = {"shape_id", "shape_pt_sequence", "shape_pt_lon", "shape_pt_lat"}
    for row in _gtfs_rows(archive, "shapes.txt", fields, 1000000):
        sequence = int(row["shape_pt_sequence"])
        shape = shapes[row["shape_id"]]
        point = coordinates(row["shape_pt_lon"], row["shape_pt_lat"])
        if sequence in shape and shape[sequence] != point:
            raise ValueError("Conflicting GTFS shape points")
        shape[sequence] = point
    return shapes


def _route_shapes(trips, routes, shapes):
    route_shapes = defaultdict(set)
    for trip in trips.values():
        if trip["route_id"] not in routes or trip["shape_id"] not in shapes:
            raise ValueError("Missing GTFS route or shape reference")
        route_shapes[trip["route_id"]].add(trip["shape_id"])
    return route_shapes


def _stop_routes(archive, trips, stops):
    stop_routes = defaultdict(set)
    for row in _gtfs_rows(archive, "stop_times.txt", {"trip_id", "stop_id"}, 3000000):
        if row["trip_id"] not in trips or row["stop_id"] not in stops:
            raise ValueError("Missing GTFS trip or stop reference")
        stop_routes[row["stop_id"]].add(trips[row["trip_id"]]["route_id"])
    return stop_routes


def _distinct_paths(shape_ids, shapes):
    paths, seen = [], set()
    for sid in sorted(shape_ids):
        path = [p for _, p in sorted(shapes[sid].items())]
        key = tuple(tuple(p) for p in path)
        if len(set(key)) < 2:
            raise ValueError("GTFS shape has fewer than two distinct points")
        if key not in seen:
            seen.add(key)
            paths.append(path)
    return paths


def _timetable_url(route):
    # Preserve the publisher's case-sensitive timetable fragment.
    url = text(route.get("route_url"))
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc != "saraksti.lv"
        or not parts.fragment.startswith("riga/")
    ):
        return None
    return url


def _route_feature(rid, route, paths):
    mode = MODES.get(route["route_type"], "Sabiedriskais transports")
    number = text(route["route_short_name"])
    return feature(
        f"route:{rid}",
        "publicTransport",
        {"type": "MultiLineString", "coordinates": paths},
        title=f"{mode} {number}",
        routeName=text(route["route_long_name"]),
        routeNumber=number,
        routeType=route["route_type"],
        featureType="route",
        url=_timetable_url(route),
    )


def _served_by_mode(rids, routes):
    modes = defaultdict(list)
    for rid in sorted(rids):
        route = routes[rid]
        modes[MODES.get(route["route_type"], "Maršruts")].append(text(route["route_short_name"]))
    return " · ".join(
        f"{mode}: {', '.join(sorted(set(numbers), key=lambda s: (len(s), s)))}"
        for mode, numbers in sorted(modes.items())
    )


def _stop_feature(sid, stop, served):
    url = f"https://saraksti.lv/#stop/{sid}" if re.fullmatch(r"[A-Za-z0-9_-]+", sid) else None
    return feature(
        f"stop:{sid}",
        "publicTransport",
        {"type": "Point", "coordinates": coordinates(stop["stop_lon"], stop["stop_lat"])},
        title=text(stop["stop_name"]),
        featureType="stop",
        routes=served,
        platform=text(stop.get("platform_code")),
        url=url,
    )


def _gtfs_source(raw, resource, fetched_at):
    return {
        "publisher": "Rīgas satiksme",
        "url": GTFS_DATASET,
        "licence": "CC0-1.0",
        "publishedAt": resource.get("last_modified") or resource.get("created"),
        "resourceName": text(resource.get("name")),
        "resourceUrl": resource.get("url"),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "fetchedAt": fetched_at or now(),
    }


def _point_bounds(features):
    points = [f["geometry"]["coordinates"] for f in features if f["geometry"]["type"] == "Point"]
    return [
        min(x for x, y in points),
        min(y for x, y in points),
        max(x for x, y in points),
        max(y for x, y in points),
    ]


def gtfs_collection(raw, resource, fetched_at=None):
    """Use supplied shapes only; never infer routes by joining stop points."""
    archive = _open_gtfs(raw)
    routes = _gtfs_indexed(
        archive,
        "routes.txt",
        "route_id",
        {"route_type", "route_short_name", "route_long_name"},
        5000,
    )
    trips = _gtfs_indexed(archive, "trips.txt", "trip_id", {"route_id", "shape_id"}, 100000)
    stops = _gtfs_indexed(
        archive, "stops.txt", "stop_id", {"stop_name", "stop_lat", "stop_lon"}, 20000
    )
    shapes = _gtfs_shapes(archive)
    route_shapes = _route_shapes(trips, routes, shapes)
    stop_routes = _stop_routes(archive, trips, stops)
    features = [
        _route_feature(rid, routes[rid], _distinct_paths(shape_ids, shapes))
        for rid, shape_ids in sorted(route_shapes.items())
    ]
    features += [
        _stop_feature(sid, stops[sid], _served_by_mode(rids, routes))
        for sid, rids in sorted(stop_routes.items())
    ]
    if not route_shapes or not stop_routes:
        raise ValueError("Empty GTFS route/stop snapshot")
    return collection(
        features,
        _gtfs_source(raw, resource, fetched_at),
        routes=len(route_shapes),
        stops=len(stop_routes),
        bounds=_point_bounds(features),
    )


def _osm_snapshot_date(data):
    if (
        data.get("remark")
        or not isinstance(data.get("elements"), list)
        or len(data["elements"]) > 30000
    ):
        raise ValueError("Incomplete OSM response")
    updated = data.get("osm3s", {}).get("timestamp_osm_base")
    if not updated:
        raise ValueError("Missing OSM snapshot date")
    datetime.fromisoformat(updated)
    return updated


def _not_public(tags):
    return (
        tags.get("access") in {"private", "no", "permit"}
        or tags.get("motorcar") == "no"
        or any(tags.get(flag) == "yes" for flag in INACTIVE_FLAGS)
    )


def _osm_id(element):
    element_type, ident = element.get("type"), element.get("id")
    if element_type not in {"node", "way", "relation"} or not isinstance(ident, int) or ident < 1:
        raise ValueError("Invalid OSM identifier")
    return element_type, f"{element_type}/{ident}"


def _osm_point(element, element_type):
    """Return the station coordinate, or None when it is missing or outside Latvia."""
    position = element if element_type == "node" else element.get("center", {})
    try:
        return coordinates(position["lon"], position["lat"])
    except (KeyError, ValueError, TypeError):
        return None


def _osm_address(tags):
    street = " ".join(
        filter(None, [text(tags.get("addr:street")), text(tags.get("addr:housenumber"))])
    )
    place = text(tags.get("addr:city")) or text(tags.get("addr:subdistrict"))
    return ", ".join(filter(None, [street or text(tags.get("addr:housename")), place]))


def _socket_label(tags, socket, label):
    count = tags.get(f"socket:{socket}", "")
    if not (count == "yes" or (count.isdigit() and int(count) > 0)):
        return None
    parts = [label]
    if count.isdigit():
        parts.append(f"×{count}")
    output = text(tags.get(f"socket:{socket}:output"))
    if output:
        parts.append(output)
    return " ".join(parts)


def _osm_connectors(tags):
    return " · ".join(
        filter(None, (_socket_label(tags, socket, label) for socket, label in SOCKETS.items()))
    )


def _osm_fuels(tags):
    return " · ".join(label for key, label in FUELS.items() if tags.get(f"fuel:{key}") == "yes")


def _osm_title(tags, kind):
    return next(
        (text(tags[key]) for key in ("name", "brand", "operator") if text(tags.get(key))),
        "Elektroauto uzlāde" if kind == "evCharging" else "Degvielas uzpildes stacija",
    )


def _kind_details(tags, kind):
    if kind == "evCharging":
        return {
            "connectors": _osm_connectors(tags),
            "capacity": text(tags.get("capacity:motorcar") or tags.get("capacity")),
            "fee": OSM_FEES.get(tags.get("fee")),
        }
    return {"fuels": _osm_fuels(tags)}


def _station_feature(fid, kind, point, tags):
    return feature(
        fid,
        kind,
        {"type": "Point", "coordinates": point},
        title=_osm_title(tags, kind),
        address=_osm_address(tags),
        operator=text(tags.get("operator")),
        brand=text(tags.get("brand")),
        openingHours=text(tags.get("opening_hours")),
        access=OSM_ACCESS.get(tags.get("access")),
        **_kind_details(tags, kind),
        url=f"https://www.openstreetmap.org/{fid}",
    )


def _osm_source(raw, updated, fetched_at):
    return {
        "publisher": "OpenStreetMap contributors",
        "url": OSM_SOURCE,
        "licence": "ODbL-1.0",
        "licenceUrl": "https://opendatacommons.org/licenses/odbl/1-0/",
        "updatedAt": updated,
        "fetchedAt": fetched_at or now(),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def osm_collections(raw, fetched_at=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("OSM response too large")
    data = json.loads(raw)
    updated = _osm_snapshot_date(data)
    groups = {"fuelStations": [], "evCharging": []}
    excluded = defaultdict(int)
    seen = set()
    for element in data["elements"]:
        tags = element.get("tags", {})
        kind = OSM_KINDS.get(tags.get("amenity"))
        if not kind:
            continue
        if _not_public(tags):
            excluded[kind] += 1
            continue
        element_type, fid = _osm_id(element)
        if fid in seen:
            continue
        seen.add(fid)
        point = _osm_point(element, element_type)
        if point is None:
            excluded[kind] += 1
            continue
        groups[kind].append(_station_feature(fid, kind, point, tags))
    if any(not features for features in groups.values()):
        raise ValueError("Empty OSM station snapshot")
    source = _osm_source(raw, updated, fetched_at)
    return {
        kind: collection(sorted(features, key=lambda f: f["id"]), source, excluded=excluded[kind])
        for kind, features in groups.items()
    }


def publish(snapshots):
    """Validate all payloads before replacing any last-good local file."""
    payloads = {}
    for kind, data in snapshots.items():
        if kind not in KINDS or data.get("type") != "FeatureCollection" or not data.get("features"):
            raise ValueError("Invalid mobility snapshot")
        payloads[kind] = encode_snapshot(data, MAX_BYTES, "Mobility snapshot too large")
    for kind, payload in payloads.items():
        write_atomic(ROOT / f"{kind}.geojson", payload, durable=True)


@router.get("/{kind}.geojson")
def snapshot(kind: str):
    if kind not in KINDS:
        raise HTTPException(404, "Unknown mobility layer")
    path = ROOT / f"{kind}.geojson"
    if not path.is_file():
        raise HTTPException(503, "Mobility snapshot not imported")
    return FileResponse(
        path,
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )
