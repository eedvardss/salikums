"""Local mobility snapshots: official RS GTFS and separate ODbL station data.

HTTP requests only serve prepared files. Run atlas.import_map_mobility manually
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
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .map_cache import encode_snapshot, write_atomic

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "map-mobility"
GTFS_DATASET = (
    "https://data.gov.lv/dati/lv/dataset/marsrutu-saraksti-rigas-satiksme-sabiedriskajam-transportam"
)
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


def gtfs_collection(raw, resource, fetched_at=None):
    """Use supplied shapes only; never infer routes by joining stop points."""
    if len(raw) > MAX_BYTES:
        raise ValueError("GTFS archive too large")
    archive = zipfile.ZipFile(io.BytesIO(raw))
    if sum(f.file_size for f in archive.infolist()) > 150 * 1024 * 1024:
        raise ValueError("GTFS expanded archive too large")
    names = archive.namelist()
    required = {"routes.txt", "trips.txt", "shapes.txt", "stops.txt", "stop_times.txt"}
    if not required.issubset(names) or len(names) != len(set(names)):
        raise ValueError("Incomplete or ambiguous GTFS archive")

    def rows(name, fields, maximum):
        with archive.open(name) as stream:
            reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
            if not fields.issubset(reader.fieldnames or []):
                raise ValueError(f"Missing GTFS fields in {name}")
            for index, row in enumerate(reader):
                if index >= maximum:
                    raise ValueError(f"GTFS row limit: {name}")
                yield row

    def indexed(name, key, fields, maximum):
        result = {}
        for row in rows(name, fields | {key}, maximum):
            if not row[key] or row[key] in result:
                raise ValueError(f"Duplicate/empty GTFS identifier: {name}")
            result[row[key]] = row
        return result

    routes = indexed("routes.txt", "route_id", {"route_type", "route_short_name", "route_long_name"}, 5000)
    trips = indexed("trips.txt", "trip_id", {"route_id", "shape_id"}, 100000)
    stops = indexed("stops.txt", "stop_id", {"stop_name", "stop_lat", "stop_lon"}, 20000)
    shapes = defaultdict(dict)
    for row in rows("shapes.txt", {"shape_id", "shape_pt_sequence", "shape_pt_lon", "shape_pt_lat"}, 1000000):
        sequence = int(row["shape_pt_sequence"])
        shape = shapes[row["shape_id"]]
        point = coordinates(row["shape_pt_lon"], row["shape_pt_lat"])
        if sequence in shape and shape[sequence] != point:
            raise ValueError("Conflicting GTFS shape points")
        shape[sequence] = point
    route_shapes, stop_routes = defaultdict(set), defaultdict(set)
    for trip in trips.values():
        if trip["route_id"] not in routes or trip["shape_id"] not in shapes:
            raise ValueError("Missing GTFS route or shape reference")
        route_shapes[trip["route_id"]].add(trip["shape_id"])
    for row in rows("stop_times.txt", {"trip_id", "stop_id"}, 3000000):
        if row["trip_id"] not in trips or row["stop_id"] not in stops:
            raise ValueError("Missing GTFS trip or stop reference")
        stop_routes[row["stop_id"]].add(trips[row["trip_id"]]["route_id"])

    features = []
    for rid, shape_ids in sorted(route_shapes.items()):
        route = routes[rid]
        paths, seen = [], set()
        for sid in sorted(shape_ids):
            path = [p for _, p in sorted(shapes[sid].items())]
            key = tuple(tuple(p) for p in path)
            if len(set(key)) < 2:
                raise ValueError("GTFS shape has fewer than two distinct points")
            if key not in seen:
                seen.add(key)
                paths.append(path)
        mode = MODES.get(route["route_type"], "Sabiedriskais transports")
        number = text(route["route_short_name"])
        # Preserve the publisher's case-sensitive timetable fragment.
        url = text(route.get("route_url"))
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "saraksti.lv" or not parts.fragment.startswith("riga/"):
            url = None
        features.append(
            feature(
                f"route:{rid}",
                "publicTransport",
                {"type": "MultiLineString", "coordinates": paths},
                title=f"{mode} {number}",
                routeName=text(route["route_long_name"]),
                routeNumber=number,
                routeType=route["route_type"],
                featureType="route",
                url=url,
            )
        )
    for sid, rids in sorted(stop_routes.items()):
        stop = stops[sid]
        modes = defaultdict(list)
        for rid in sorted(rids):
            route = routes[rid]
            modes[MODES.get(route["route_type"], "Maršruts")].append(text(route["route_short_name"]))
        served = " · ".join(
            f"{mode}: {', '.join(sorted(set(numbers), key=lambda s: (len(s), s)))}"
            for mode, numbers in sorted(modes.items())
        )
        url = f"https://saraksti.lv/#stop/{sid}" if re.fullmatch(r"[A-Za-z0-9_-]+", sid) else None
        features.append(
            feature(
                f"stop:{sid}",
                "publicTransport",
                {"type": "Point", "coordinates": coordinates(stop["stop_lon"], stop["stop_lat"])},
                title=text(stop["stop_name"]),
                featureType="stop",
                routes=served,
                platform=text(stop.get("platform_code")),
                url=url,
            )
        )
    if not route_shapes or not stop_routes:
        raise ValueError("Empty GTFS route/stop snapshot")
    points = [f["geometry"]["coordinates"] for f in features if f["geometry"]["type"] == "Point"]
    return collection(
        features,
        {
            "publisher": "Rīgas satiksme",
            "url": GTFS_DATASET,
            "licence": "CC0-1.0",
            "publishedAt": resource.get("last_modified") or resource.get("created"),
            "resourceName": text(resource.get("name")),
            "resourceUrl": resource.get("url"),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "fetchedAt": fetched_at or now(),
        },
        routes=len(route_shapes),
        stops=len(stop_routes),
        bounds=[
            min(x for x, y in points),
            min(y for x, y in points),
            max(x for x, y in points),
            max(y for x, y in points),
        ],
    )


def osm_collections(raw, fetched_at=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("OSM response too large")
    data = json.loads(raw)
    if data.get("remark") or not isinstance(data.get("elements"), list) or len(data["elements"]) > 30000:
        raise ValueError("Incomplete OSM response")
    updated = data.get("osm3s", {}).get("timestamp_osm_base")
    if not updated:
        raise ValueError("Missing OSM snapshot date")
    datetime.fromisoformat(updated.replace("Z", "+00:00"))
    groups = {"fuelStations": [], "evCharging": []}
    excluded = defaultdict(int)
    seen = set()
    for element in data["elements"]:
        tags = element.get("tags", {})
        kind = {"fuel": "fuelStations", "charging_station": "evCharging"}.get(tags.get("amenity"))
        if not kind:
            continue
        if (
            tags.get("access") in {"private", "no", "permit"}
            or tags.get("motorcar") == "no"
            or any(
                tags.get(flag) == "yes"
                for flag in ("disused", "abandoned", "demolished", "construction", "proposed")
            )
        ):
            excluded[kind] += 1
            continue
        element_type, ident = element.get("type"), element.get("id")
        if element_type not in {"node", "way", "relation"} or not isinstance(ident, int) or ident < 1:
            raise ValueError("Invalid OSM identifier")
        fid = f"{element_type}/{ident}"
        if fid in seen:
            continue
        seen.add(fid)
        position = element if element_type == "node" else element.get("center", {})
        try:
            point = coordinates(position["lon"], position["lat"])
        except (KeyError, ValueError, TypeError):
            excluded[kind] += 1
            continue
        address = ", ".join(
            filter(
                None,
                [
                    " ".join(
                        filter(None, [text(tags.get("addr:street")), text(tags.get("addr:housenumber"))])
                    )
                    or text(tags.get("addr:housename")),
                    text(tags.get("addr:city")) or text(tags.get("addr:subdistrict")),
                ],
            )
        )
        sockets = []
        for socket, label in SOCKETS.items():
            count = tags.get(f"socket:{socket}", "")
            if count == "yes" or (count.isdigit() and int(count) > 0):
                parts = [label]
                if count.isdigit():
                    parts.append(f"×{count}")
                output = text(tags.get(f"socket:{socket}:output"))
                if output:
                    parts.append(output)
                sockets.append(" ".join(parts))
        fuels = [label for key, label in FUELS.items() if tags.get(f"fuel:{key}") == "yes"]
        title = next(
            (text(tags[key]) for key in ("name", "brand", "operator") if text(tags.get(key))),
            "Elektroauto uzlāde" if kind == "evCharging" else "Degvielas uzpildes stacija",
        )
        groups[kind].append(
            feature(
                fid,
                kind,
                {"type": "Point", "coordinates": point},
                title=title,
                address=address,
                operator=text(tags.get("operator")),
                brand=text(tags.get("brand")),
                openingHours=text(tags.get("opening_hours")),
                access={
                    "customers": "Klientiem",
                    "yes": "Publiska",
                    "permissive": "Ar īpašnieka atļauju",
                }.get(tags.get("access")),
                connectors=" · ".join(sockets) if kind == "evCharging" else None,
                fuels=" · ".join(fuels) if kind == "fuelStations" else None,
                capacity=text(tags.get("capacity:motorcar") or tags.get("capacity"))
                if kind == "evCharging"
                else None,
                fee={"yes": "Maksas", "no": "Bezmaksas"}.get(tags.get("fee"))
                if kind == "evCharging"
                else None,
                url=f"https://www.openstreetmap.org/{fid}",
            )
        )
    if any(not features for features in groups.values()):
        raise ValueError("Empty OSM station snapshot")
    source = {
        "publisher": "OpenStreetMap contributors",
        "url": OSM_SOURCE,
        "licence": "ODbL-1.0",
        "licenceUrl": "https://opendatacommons.org/licenses/odbl/1-0/",
        "updatedAt": updated,
        "fetchedAt": fetched_at or now(),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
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
