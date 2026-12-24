"""Normalize official civic and transport publications into local map snapshots.

The importer is separate from request handlers. No source is fetched on pan/zoom.
Only publisher geometry is used: GTFS without shapes remains a stop-only layer.
"""

import csv
import hashlib
import io
import math
import re
import sqlite3
import struct
import tempfile
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import LineString, mapping
from shapely.ops import transform

from ...core.paths import RUNTIME
from ..cache import encode_snapshot, write_atomic
from .transit import collection, coordinates, feature, now, text

ROOT = RUNTIME / "map-community"
KINDS = {"cycling", "shelters", "regionalBuses", "trains"}
MAX_BYTES = 120 * 1024 * 1024
MAX_EXPANDED = 512 * 1024 * 1024
CYCLING_TYPES = {
    "Atdalīti gājēju un velosipēdu ceļi",
    "Dalīti gājēju un velosipēdu ceļi",
    "Kopīgi gājēju un velosipēdu ceļi",
    "Kopīgs sab.transp. un velosatiksmes savienojums",
    "Rekomendējošās velojoslas",
    "Velo maršruts",
    "Veloinfrastruktūru savienojošs maršruts",
    "Velojosla",
    "Velojoslas",
    "Velosipēdu ceļi",
}
# GTFS route_type values per layer: the basic code plus its extended range.
GTFS_MODES = {"regionalBuses": (3, range(700, 800)), "trains": (2, range(100, 200))}
SHAPE_TOLERANCE = 0.000025
MAX_ROUTE_LABELS = 1500


def source_metadata(raw, catalog, resource, fetched_at=None, last_modified=None):
    result = {
        "publisher": catalog["organization"]["title"],
        "url": "https://data.gov.lv/dati/lv/dataset/" + catalog["name"],
        "licence": catalog["license_id"],
        "resourceUrl": resource["url"],
        "resourceName": text(resource.get("name")),
        "fetchedAt": fetched_at or now(),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    # Catalog resource creation can predate a changing feed by years; it is not
    # a publication date for the downloaded bytes.
    if resource.get("last_modified"):
        result["publishedAt"] = resource["last_modified"]
    if last_modified:
        result["updatedAt"] = last_modified
    return result


def _bounds(features):
    points = []

    def visit(value):
        if value and isinstance(value[0], (int, float)):
            points.append(value)
        else:
            for child in value:
                visit(child)

    for item in features:
        visit(item["geometry"]["coordinates"])
    return [
        min(p[0] for p in points),
        min(p[1] for p in points),
        max(p[0] for p in points),
        max(p[1] for p in points),
    ]


def _geometry(geom, srid):
    if srid not in {3059, 4326}:
        raise ValueError("Unsupported source CRS")
    if geom.is_empty or geom.geom_type not in {
        "Point",
        "LineString",
        "MultiLineString",
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError("Empty or unsupported source geometry")
    if srid != 4326:
        geom = transform(Transformer.from_crs(srid, 4326, always_xy=True).transform, geom)
    raw = mapping(geom)

    def rounded(value):
        if value and isinstance(value[0], (int, float)):
            return coordinates(*value[:2])
        return [rounded(child) for child in value]

    return {"type": raw["type"], "coordinates": rounded(raw["coordinates"])}


def _gpkg_geometry(blob, srid):
    if not isinstance(blob, bytes) or len(blob) < 9 or blob[:3] != b"GP\x00":
        raise ValueError("Invalid GeoPackage geometry")
    flags = blob[3]
    if flags & 0xF0:
        raise ValueError("Unsupported empty or extended GeoPackage geometry")
    envelope = (flags >> 1) & 7
    sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    if envelope not in sizes:
        raise ValueError("Invalid GeoPackage envelope")
    endian = "<" if flags & 1 else ">"
    if struct.unpack(endian + "i", blob[4:8])[0] != srid:
        raise ValueError("Conflicting GeoPackage CRS")
    return from_wkb(blob[8 + sizes[envelope] :])


def gpkg_rows(raw):
    """Read one official feature table in a bounded read-only SQLite container."""
    if len(raw) > MAX_BYTES or not raw.startswith(b"SQLite format 3\x00"):
        raise ValueError("Invalid or oversized GeoPackage")
    with tempfile.TemporaryDirectory(prefix="salikums-gpkg-") as directory:
        path = Path(directory) / "source.gpkg"
        path.write_bytes(raw)
        connection = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA query_only=ON")
            connection.row_factory = sqlite3.Row
            tables = connection.execute("SELECT * FROM gpkg_geometry_columns").fetchall()
            if len(tables) != 1:
                raise ValueError("Expected one GeoPackage feature table")
            table = tables[0]
            name, geom_column, srid = table["table_name"], table["column_name"], table["srs_id"]
            if not all(re.fullmatch(r"[A-Za-z0-9_]+", value) for value in (name, geom_column)):
                raise ValueError("Invalid GeoPackage identifier")
            rows = connection.execute(f'SELECT * FROM "{name}"')
            for index, row in enumerate(rows):
                if index > 100000:
                    raise ValueError("Too many GeoPackage features")
                attributes = dict(row)
                geom = _gpkg_geometry(attributes.pop(geom_column), srid)
                yield attributes, _geometry(geom, srid)
        finally:
            connection.close()


def cycling_collection(raw, source):
    features, statuses = [], Counter()
    seen = set()
    for row, geometry in gpkg_rows(raw):
        if geometry["type"] not in {"LineString", "MultiLineString"}:
            raise ValueError("Cycling source is not a path")
        ident = str(row["fid"])
        if ident in seen:
            raise ValueError("Duplicate cycling identifier")
        seen.add(ident)
        infrastructure = text(row.get("veloinfra"))
        status = (
            "planned"
            if infrastructure == "Plānotā veloinfrastruktūra"
            else "existing"
            if infrastructure in CYCLING_TYPES
            else "unknown"
        )
        statuses[status] += 1
        route_name = text(row.get("nosaukums"))
        features.append(
            feature(
                "cycling:" + ident,
                "cycling",
                geometry,
                title=route_name or infrastructure or "Veloinfrastruktūra",
                featureType="path",
                status=status,
                infrastructureType=infrastructure,
                routeName=route_name,
                implementation=text(row.get("real_txt")),
            )
        )
    if not features:
        raise ValueError("Empty cycling snapshot")
    return collection(features, source, bounds=_bounds(features), coverage="Rīga", **dict(statuses))


def _capacity(value):
    if value is None:
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0 or not number.is_integer():
        raise ValueError("Invalid published shelter capacity")
    return int(number)


def shelters_collection(entrances_raw, buildings_raw, source):
    features, seen = [], set()
    for row, geometry in gpkg_rows(entrances_raw):
        if geometry["type"] != "Point":
            raise ValueError("Shelter entrance is not a point")
        ident = "entrance:" + str(row["fid"])
        if ident in seen:
            raise ValueError("Duplicate shelter entrance")
        seen.add(ident)
        address = text(row.get("adrese"))
        features.append(
            feature(
                ident,
                "shelters",
                geometry,
                title=text(row.get("nosaukums")) or address or "Ieeja patvertnē",
                featureType="entrance",
                address=address,
                neighbourhood=text(row.get("apkaime")),
                cadastralId=text(row.get("kad_apz")),
                ownership=text(row.get("piederiba")),
                capacity=_capacity(row.get("ietilpiba")),
                notes=text(row.get("piezimes")),
                category="III kategorijas patvēruma vieta",
            )
        )
    entrances = len(features)
    for row, geometry in gpkg_rows(buildings_raw):
        if geometry["type"] not in {"Polygon", "MultiPolygon"}:
            raise ValueError("Shelter building has no footprint")
        ident = "building:" + str(row["fid"])
        if ident in seen:
            raise ValueError("Duplicate shelter building")
        seen.add(ident)
        # The building feed has only geometry and fid. Its fid is not an
        # entrance key; never attach another entrance's capacity by row order.
        features.append(
            feature(
                ident, "shelters", geometry, title="Ēka ar ieeju patvertnē", featureType="building"
            )
        )
    if not entrances or len(features) == entrances:
        raise ValueError("Incomplete shelter snapshot")
    return collection(
        features,
        source,
        bounds=_bounds(features),
        coverage="Rīga",
        entrances=entrances,
        buildings=len(features) - entrances,
        capacityMeaning="Avotā norādītā plānotā ietilpība",
    )


def _open_gtfs(raw, kind):
    if kind not in {"regionalBuses", "trains"} or len(raw) > MAX_BYTES:
        raise ValueError("Invalid GTFS import")
    archive = zipfile.ZipFile(io.BytesIO(raw))
    names = archive.namelist()
    if len(names) != len(set(names)) or sum(f.file_size for f in archive.infolist()) > MAX_EXPANDED:
        raise ValueError("Ambiguous or oversized GTFS archive")
    required = {"routes.txt", "trips.txt", "stops.txt", "stop_times.txt"}
    if not required.issubset(names):
        raise ValueError("Incomplete GTFS archive")
    return archive, names


def _gtfs_rows(archive, name, fields, limit=100000):
    with archive.open(name) as stream:
        reader = csv.DictReader(
            io.TextIOWrapper(stream, encoding="utf-8-sig"), skipinitialspace=True
        )
        headers = [value.strip() for value in (reader.fieldnames or [])]
        if len(headers) != len(set(headers)) or not fields.issubset(headers):
            raise ValueError(f"Missing or ambiguous GTFS fields: {name}")
        reader.fieldnames = headers
        for index, row in enumerate(reader):
            if index >= limit:
                raise ValueError(f"Too many GTFS rows: {name}")
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed GTFS row: {name}")
            yield {key: value.strip() for key, value in row.items()}


def _gtfs_indexed(archive, name, key, fields, limit=100000):
    result = {}
    for row in _gtfs_rows(archive, name, fields | {key}, limit):
        if not row[key] or row[key] in result:
            raise ValueError(f"Duplicate/empty GTFS identifier: {name}")
        result[row[key]] = row
    return result


def _serves_layer(route, kind):
    # Strict like every other malformed GTFS record here: the whole feed is refused.
    try:
        mode = int(route["route_type"])
    except ValueError:
        raise ValueError(
            f"Invalid GTFS route_type {route['route_type']!r} for route {route['route_id']}"
        ) from None
    basic, extended = GTFS_MODES[kind]
    return mode == basic or mode in extended


def _layer_trips(archive, all_routes, routes):
    """Index every trip, checking route references, and keep the layer's trips."""
    all_trips = _gtfs_indexed(archive, "trips.txt", "trip_id", {"route_id"})
    if any(trip["route_id"] not in all_routes for trip in all_trips.values()):
        raise ValueError("Missing GTFS route reference")
    trips = {key: trip for key, trip in all_trips.items() if trip["route_id"] in routes}
    return all_trips, trips


def _route_shapes(trips):
    route_shapes = defaultdict(set)
    for trip in trips.values():
        if trip.get("shape_id"):
            route_shapes[trip["route_id"]].add(trip["shape_id"])
    return route_shapes


def _stop_routes(archive, all_trips, trips, stops):
    stop_routes = defaultdict(set)
    for row in _gtfs_rows(archive, "stop_times.txt", {"trip_id", "stop_id"}, 3000000):
        if row["trip_id"] not in all_trips or row["stop_id"] not in stops:
            raise ValueError("Missing GTFS trip or stop reference")
        if row["trip_id"] in trips:
            stop_routes[row["stop_id"]].add(trips[row["trip_id"]]["route_id"])
    return stop_routes


def _shape_points(archive, names, wanted_shapes):
    shape_points = defaultdict(dict)
    if "shapes.txt" not in names:
        return shape_points
    fields = {"shape_id", "shape_pt_sequence", "shape_pt_lon", "shape_pt_lat"}
    for row in _gtfs_rows(archive, "shapes.txt", fields, 5000000):
        if row["shape_id"] not in wanted_shapes:
            continue
        sequence = int(row["shape_pt_sequence"])
        point = coordinates(row["shape_pt_lon"], row["shape_pt_lat"])
        shape = shape_points[row["shape_id"]]
        if sequence in shape and shape[sequence] != point:
            raise ValueError("Conflicting GTFS shape sequence")
        shape[sequence] = point
    if wanted_shapes - set(shape_points):
        raise ValueError("Missing referenced GTFS shape")
    return shape_points


def _simplified_paths(shape_points):
    paths = {}
    for sid, points in shape_points.items():
        path = [point for _, point in sorted(points.items())]
        if len({tuple(p) for p in path}) < 2:
            raise ValueError("GTFS shape has no path")
        # Keep the supplied alignment, while removing redundant vertices within
        # roughly 2–3 m. No path is reconstructed from stops or other sources.
        simplified = LineString(path).simplify(SHAPE_TOLERANCE, preserve_topology=False)
        paths[sid] = [list(point) for point in simplified.coords]
    return paths


def _route_paths(shape_ids, paths):
    route_paths, seen_paths = [], set()
    for sid in sorted(shape_ids):
        if sid not in paths:
            continue
        key = tuple(tuple(point) for point in paths[sid])
        if key not in seen_paths:
            seen_paths.add(key)
            route_paths.append(paths[sid])
    return route_paths


def _default_agency(agencies):
    return next(iter(agencies.values()), {}).get("agency_name", "") if len(agencies) == 1 else ""


def _route_feature(rid, route, kind, route_paths, agency):
    number, name = text(route.get("route_short_name")), text(route["route_long_name"])
    return feature(
        "route:" + rid,
        kind,
        {"type": "MultiLineString", "coordinates": route_paths},
        title=" · ".join(filter(None, [number, name])),
        featureType="route",
        routeName=name,
        routeNumber=number,
        routeType=route["route_type"],
        operator=text(agency),
    )


def _route_features(routes, route_shapes, paths, agencies, kind):
    features = []
    default_agency = _default_agency(agencies)
    for rid in sorted(routes):
        route = routes[rid]
        route_paths = _route_paths(route_shapes[rid], paths)
        if route_paths:
            agency = agencies.get(route.get("agency_id"), {}).get("agency_name", default_agency)
            features.append(_route_feature(rid, route, kind, route_paths, agency))
    return features


def _shown_route_labels(labels):
    # Preserve total count when a hub serves too many routes for a compact
    # map property. Details show this is a shortened list.
    shown = []
    for label in labels:
        if len(" · ".join([*shown, label])) > MAX_ROUTE_LABELS:
            break
        shown.append(label)
    return shown


def _stop_feature(sid, stop, rids, routes, kind):
    served = [
        text(routes[rid].get("route_short_name")) or text(routes[rid]["route_long_name"])
        for rid in sorted(rids)
    ]
    labels = sorted(set(served), key=lambda value: (len(value), value))
    shown = _shown_route_labels(labels)
    return feature(
        "stop:" + sid,
        kind,
        {"type": "Point", "coordinates": coordinates(stop["stop_lon"], stop["stop_lat"])},
        title=text(stop["stop_name"]),
        featureType="stop",
        routes=" · ".join(shown),
        routeCount=len(rids),
        routesTruncated=len(shown) < len(labels),
        stopCode=text(stop.get("stop_code")),
        platform=text(stop.get("platform_code")),
    )


def _gtfs_date(value):
    return datetime.strptime(value, "%Y%m%d").date().isoformat()


def _service_dates(archive, names):
    service_dates = []
    if "calendar.txt" in names:
        for row in _gtfs_rows(archive, "calendar.txt", {"start_date", "end_date"}):
            service_dates.extend(_gtfs_date(row[key]) for key in ("start_date", "end_date"))
    if "calendar_dates.txt" in names:
        for row in _gtfs_rows(archive, "calendar_dates.txt", {"date", "exception_type"}, 300000):
            if row["exception_type"] == "1":
                service_dates.append(_gtfs_date(row["date"]))
    return service_dates


def _service_period(service_dates):
    if not service_dates:
        return {}
    return {"serviceFrom": min(service_dates), "serviceUntil": max(service_dates)}


def gtfs_collection(raw, kind, source):
    """Keep route paths and stop locations supplied by the selected GTFS feed."""
    archive, names = _open_gtfs(raw, kind)
    agencies = (
        _gtfs_indexed(archive, "agency.txt", "agency_id", {"agency_name"})
        if "agency.txt" in names
        else {}
    )
    all_routes = _gtfs_indexed(
        archive, "routes.txt", "route_id", {"route_type", "route_long_name"}, 10000
    )
    routes = {key: route for key, route in all_routes.items() if _serves_layer(route, kind)}
    all_trips, trips = _layer_trips(archive, all_routes, routes)
    stops = _gtfs_indexed(
        archive, "stops.txt", "stop_id", {"stop_name", "stop_lat", "stop_lon"}, 50000
    )
    route_shapes = _route_shapes(trips)
    stop_routes = _stop_routes(archive, all_trips, trips, stops)
    wanted_shapes = set().union(*route_shapes.values()) if route_shapes else set()
    paths = _simplified_paths(_shape_points(archive, names, wanted_shapes))
    features = _route_features(routes, route_shapes, paths, agencies, kind)
    route_count = len(features)
    features += [
        _stop_feature(sid, stops[sid], rids, routes, kind)
        for sid, rids in sorted(stop_routes.items())
    ]
    if not stop_routes:
        raise ValueError("GTFS has no served stops")
    service_dates = _service_dates(archive, names)
    return collection(
        features,
        source,
        bounds=_bounds(features),
        routes=len(routes),
        routeGeometries=route_count,
        stops=len(stop_routes),
        coverage="Latvija",
        routeGeometry="GTFS shapes"
        if route_count
        else "Avotā nav maršrutu ģeometrijas; attēlotas pieturas",
        simplifiedToleranceDegrees=SHAPE_TOLERANCE,
        **_service_period(service_dates),
    )


def publish(snapshots, root=ROOT):
    """Validate every requested result before replacing any local snapshot."""
    payloads = {}
    for kind, data in snapshots.items():
        if kind not in KINDS or data.get("type") != "FeatureCollection" or not data.get("features"):
            raise ValueError("Invalid community snapshot")
        if data.get("metadata", {}).get("count") != len(data["features"]):
            raise ValueError("Inconsistent snapshot count")
        payloads[kind] = encode_snapshot(data, MAX_BYTES, "Community snapshot too large")
    for kind, payload in payloads.items():
        write_atomic(root / f"{kind}.geojson", payload, durable=True)
