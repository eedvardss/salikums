"""LVĢMC hourly station observations (CC0, data.gov.lv) as a map layer.

``refresh`` downloads the open operational file (last 48 hours, hourly), the
station list and the parameter limits, and writes two local files: a GeoJSON
snapshot with the latest values and a per-station 24-hour series for the popup.
There is no scheduler. ``python -m atlas.import_map_meteo`` refreshes by hand,
and a request for a snapshot older than ``ATLAS_METEO_REFRESH_MINUTES`` (60;
0 turns this off) starts one background refresh, serving the last good files
meanwhile. The hourly air-quality stations come from the monthly LVĢMC
publication and are labelled with the date of their newest hour.
"""

import csv
from datetime import UTC, datetime, timedelta
import io
import json
import math
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pyproj import Transformer

from .crawler import USER_AGENT
from .map_cache import encode_snapshot, no_redirect_opener, write_atomic
from .map_mobility import collection, coordinates, feature, text

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "map-meteo"
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"
METEO_PACKAGE = "hidrometeorologiskie-noverojumi"
AIR_PACKAGE = "ikmenesa-gaisa-kvalitate"
PACKAGE_URL = "https://data.gov.lv/dati/lv/dataset/"
MAX_BYTES = 12 * 1024 * 1024
SERIES_HOURS = 24
STALE_AFTER = timedelta(hours=6)
router = APIRouter(prefix="/api/v1/map/meteo", tags=["map"])
_HTTP = no_redirect_opener("Unexpected meteo source redirect")

# key -> (preferred hourly parameter, fallback at the observation time, label, unit)
PARAMETERS = {
    "temperature": ("HTDRY", "TDRY", "Gaisa temperatūra", "°C"),
    "precipitation": ("HPRAB", None, "Nokrišņi stundā", "mm"),
    "wind": ("HWNDS", "WNS10", "Vēja ātrums", "m/s"),
    "windGust": ("HWSMX", "WPGST", "Brāzmas", "m/s"),
    "windDirection": ("HWDAV", "WNDD10", "Vēja virziens", "°"),
    "humidity": ("HRLH", "RLH", "Gaisa mitrums", "%"),
    "pressure": ("HPRSL", "PRSL", "Spiediens jūras līmenī", "hPa"),
}
AIR = {
    "pm25": ("PM2.5_60min", "PM2,5", "µg/m³"),
    "pm10": ("PM10_60min", "PM10", "µg/m³"),
    "no2": ("NO2", "NO₂", "µg/m³"),
    "o3": ("O3", "O₃", "µg/m³"),
}
_REFRESH = threading.Lock()
_ATTEMPT = {"at": 0.0}
_SERIES = {}


def fetch(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != "data.gov.lv":
        raise ValueError("Unexpected meteo source")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with _HTTP.open(request, timeout=60) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Meteo source too large")
    return raw


def package(name):
    """Catalogue entry, refused unless the publisher still declares CC0."""
    payload = json.loads(fetch(CATALOG + urlencode({"id": name})))
    result = payload.get("result", {})
    if payload.get("success") is not True or result.get("license_id") != "CC0-1.0":
        raise ValueError("Meteo catalogue or licence changed; review before import")
    return result


def resource(result, title):
    found = [item for item in result["resources"] if item.get("name") == title]
    if len(found) != 1:
        raise ValueError(f"Official resource not found: {title}")
    return found[0]


def number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def read_csv(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def parse_time(value):
    """UTC timestamps like ``2026.10.09 21:00:00``."""
    return datetime.strptime(value, "%Y.%m.%d %H:%M:%S").replace(tzinfo=UTC)


def iso(moment):
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def meteo_stations(stations_raw, observations_raw, parameters_raw, now):
    """(features, series) for every active station that has recent observations."""
    limits = {
        row["ABBREVIATION"]: (number(row["LOWER_LIMIT"]), number(row["UPPER_LIMIT"]))
        for row in read_csv(parameters_raw)
    }
    readings = {}
    for row in read_csv(observations_raw):
        value, (low, high) = number(row["VALUE"]), limits.get(row["ABBREVIATION"], (None, None))
        if value is None or (low is not None and value < low) or (high is not None and value > high):
            continue
        readings.setdefault((row["STATION_ID"], row["ABBREVIATION"]), {})[parse_time(row["DATETIME"])] = value
    features, series = [], {}
    for row in read_csv(stations_raw):
        sid = row["STATION_ID"]
        try:
            ended = datetime.strptime(row["END_DATE"], "%Y.%m.%d %H:%M:%S").replace(tzinfo=UTC) < now
            point = coordinates(row["GEOGR1"], row["GEOGR2"])
        except (ValueError, KeyError):
            continue
        if ended:
            continue
        latest, history, observed = {}, {}, []
        for key, (hourly, fallback, _, _) in PARAMETERS.items():
            code = hourly if (sid, hourly) in readings else fallback
            points = readings.get((sid, code))
            if not points:
                continue
            ordered = sorted(points.items())
            latest[key] = ordered[-1][1]
            observed.append(ordered[-1][0])
            history[key] = [[iso(moment), value] for moment, value in ordered[-SERIES_HOURS:]]
        if not latest:
            continue
        newest = max(observed)
        if now - newest > timedelta(hours=48):
            continue
        name = text(row["NAME"])
        features.append(
            feature(
                f"meteo:{sid}",
                "meteo",
                {"type": "Point", "coordinates": point},
                title=name,
                stationType="meteo",
                stationId=sid,
                observedAt=iso(newest),
                elevation=number(row.get("ELEVATION")),
                **{key: round(value, 1) for key, value in latest.items()},
            )
        )
        series[f"meteo:{sid}"] = {"title": name, "stationType": "meteo", "observedAt": iso(newest), "series": history}
    return features, series


def air_stations(raw):
    """Stations of the newest monthly air-quality publication, last 24 hourly values each."""
    to_wgs = Transformer.from_crs(3059, 4326, always_xy=True).transform
    features, series = [], {}
    for index, station in enumerate(json.loads(raw)):
        geometry = station["geom"]
        if geometry["type"] != "Point" or geometry["crs"]["properties"]["name"] != "EPSG:3059":
            raise ValueError("Unexpected air-quality station geometry")
        point = coordinates(*to_wgs(*geometry["coordinates"][:2]))
        history, latest, newest = {}, {}, None
        by_code = {item["kods"]: item["merijumi"] for item in station["noverojumi"]}
        for key, (code, _, _) in AIR.items():
            values = [
                (item["datums"], number(item["vertiba"]))
                for item in by_code.get(code, [])
                if number(item["vertiba"]) is not None and number(item["vertiba"]) >= 0
            ]
            if not values:
                continue
            ordered = sorted(values)[-SERIES_HOURS:]
            history[key] = [[datetime.fromisoformat(day).strftime("%Y-%m-%dT%H:%M:%S"), round(v, 1)] for day, v in ordered]
            latest[key] = round(ordered[-1][1], 1)
            newest = max(newest or ordered[-1][0], ordered[-1][0])
        if not latest:
            continue
        stamp = datetime.fromisoformat(newest).strftime("%Y-%m-%dT%H:%M:%S")
        ident = f"air:{index}"
        title = text(station["nosaukums"])
        features.append(
            feature(
                ident,
                "meteo",
                {"type": "Point", "coordinates": point},
                title=title,
                stationType="air",
                observedAt=stamp,
                **latest,
            )
        )
        series[ident] = {"title": title, "stationType": "air", "observedAt": stamp, "series": history}
    return features, series


def build(sources, now=None):
    """Snapshot and series from the downloaded source files (a dict of bytes)."""
    now = now or datetime.now(UTC)
    meteo, meteo_series = meteo_stations(sources["stations"], sources["observations"], sources["parameters"], now)
    air, air_series = air_stations(sources["air"])
    if not meteo:
        raise ValueError("Empty meteo snapshot")
    metadata = {
        "source": {
            "publisher": "LVĢMC",
            "url": PACKAGE_URL + METEO_PACKAGE,
            "airUrl": PACKAGE_URL + AIR_PACKAGE,
            "licence": "CC0-1.0",
            "fetchedAt": now.isoformat(),
            "observedAt": max(item["properties"]["observedAt"] for item in meteo),
            "airObservedAt": max((item["properties"]["observedAt"] for item in air), default=None),
        },
        "meteoStations": len(meteo),
        "airStations": len(air),
    }
    return collection([*meteo, *air], metadata["source"], **{k: v for k, v in metadata.items() if k != "source"}), {
        **meteo_series,
        **air_series,
    }


def download():
    meteo, air = package(METEO_PACKAGE), package(AIR_PACKAGE)
    months = [
        item
        for item in air["resources"]
        if str(item.get("name", "")).startswith("Ikmēneša gaisa dati") and str(item.get("url", "")).endswith(".json")
    ]
    if not months:
        raise ValueError("No air-quality publication")
    return {
        "observations": fetch(resource(meteo, "Meteoroloģiskie operatīvie dati")["url"]),
        "stations": fetch(resource(meteo, "Meteoroloģiskās stacijas")["url"]),
        "parameters": fetch(resource(meteo, "Meteoroloģiskie parametri")["url"]),
        "air": fetch(max(months, key=lambda item: item["name"])["url"]),
    }


def publish(snapshot, series, root=None):
    root = Path(root or ROOT)
    # Series first: a snapshot never advertises a station without its popup data.
    write_atomic(root / "series.json", encode_snapshot(series, MAX_BYTES, "Meteo series too large"), durable=True)
    write_atomic(root / "stations.geojson", encode_snapshot(snapshot, MAX_BYTES, "Meteo snapshot too large"), durable=True)


def refresh(root=None, sources=None):
    snapshot, series = build(sources or download())
    publish(snapshot, series, root)
    return snapshot["metadata"]


def _minutes():
    try:
        return float(os.environ.get("ATLAS_METEO_REFRESH_MINUTES", "60"))
    except ValueError:
        return 60.0


def _background():
    try:
        refresh()
    except Exception:
        pass  # The last good snapshot keeps serving; the next request may retry.
    finally:
        _REFRESH.release()


def refresh_if_stale(path=None):
    """Start one background refresh when the snapshot is missing or old."""
    minutes = _minutes()
    path = Path(path or ROOT / "stations.geojson")
    if minutes <= 0:
        return False
    age = time.time() - path.stat().st_mtime if path.exists() else math.inf
    if age < minutes * 60 or time.time() - _ATTEMPT["at"] < 600 or not _REFRESH.acquire(blocking=False):
        return False
    _ATTEMPT["at"] = time.time()
    threading.Thread(target=_background, daemon=True, name="meteo-refresh").start()
    return True


@router.get("/stations.geojson")
def snapshot():
    refresh_if_stale()
    path = ROOT / "stations.geojson"
    if not path.is_file():
        raise HTTPException(503, "Meteoroloģijas dati tiek sagatavoti. Mēģiniet pēc brīža.", headers={"Retry-After": "20"})
    return FileResponse(
        path,
        media_type="application/geo+json",
        headers={"Cache-Control": "public, max-age=600", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/stations/{station}")
def station_series(station: str):
    path = ROOT / "series.json"
    if not path.is_file():
        raise HTTPException(503, "Meteoroloģijas dati vēl nav sagatavoti.")
    stat = path.stat()
    key = (stat.st_mtime_ns, stat.st_size)
    if _SERIES.get("key") != key:
        _SERIES.update(key=key, data=json.loads(path.read_bytes()))
    if station not in _SERIES["data"]:
        raise HTTPException(404, "Nezināma stacija.")
    return {
        **_SERIES["data"][station],
        "parameters": {k: {"label": v[2], "unit": v[3]} for k, v in PARAMETERS.items()},
        "air": {k: {"label": v[1], "unit": v[2]} for k, v in AIR.items()},
    }
