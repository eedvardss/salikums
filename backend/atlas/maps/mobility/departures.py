"""Next departures per stop from the official GTFS timetables already on the map.

``atlas.maps.mobility.import_departures`` condenses each feed (Rīgas satiksme, ATD regional
buses, Vivi trains) into one compact SQLite index. A stop's departure times are
grouped by (route, headsign, service) and stored as packed seconds, so a popup
needs a single indexed lookup plus calendar arithmetic; the GTFS ZIP is never
read on a request. Times are scheduled times, not realtime predictions.
"""

import csv
import io
import json
import re
import sqlite3
import struct
import threading
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException

from ...core.paths import RUNTIME
from ..cache import READ_ONLY, staging_file

ROOT = RUNTIME / "map-departures"
KINDS = ("publicTransport", "regionalBuses", "trains")
ZONE = ZoneInfo("Europe/Riga")
HORIZON = timedelta(hours=6)
LOOKAHEAD = timedelta(hours=48)
MAX_LISTED = 8
MAX_UPCOMING = 3
MAX_ROWS = 6_000_000
MODES = {"0": "Tramvajs", "3": "Autobuss", "11": "Trolejbuss"}
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
router = APIRouter(prefix="/api/v1/map/departures", tags=["map"])
SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE routes(route_id TEXT PRIMARY KEY, label TEXT NOT NULL, mode TEXT);
CREATE TABLE services(service_id TEXT PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL, days TEXT NOT NULL);
CREATE TABLE exceptions(service_id TEXT NOT NULL, day TEXT NOT NULL, type INTEGER NOT NULL,
 PRIMARY KEY(service_id, day));
CREATE TABLE patterns(stop_id TEXT NOT NULL, route_id TEXT NOT NULL, headsign TEXT NOT NULL,
 service_id TEXT NOT NULL, times BLOB NOT NULL);
CREATE INDEX pattern_stop ON patterns(stop_id);
"""


def seconds(value):
    """GTFS HH:MM:SS (hours may pass 24) to seconds after the service day start."""
    match = re.fullmatch(r"\s*(\d{1,3}):([0-5]\d):([0-5]\d)\s*", value or "")
    return int(match[1]) * 3600 + int(match[2]) * 60 + int(match[3]) if match else None


def _open_feed(raw):
    archive = zipfile.ZipFile(io.BytesIO(raw))
    names = archive.namelist()
    if len(names) != len(set(names)) or not {
        "routes.txt",
        "trips.txt",
        "stop_times.txt",
        "stops.txt",
    } <= set(names):
        raise ValueError("Incomplete or ambiguous GTFS archive")
    return archive


def _feed_rows(archive, name, required=()):
    """Yield stripped rows of one optional GTFS file; nothing when it is absent."""
    if name not in archive.namelist():
        return
    with archive.open(name) as stream:
        reader = csv.DictReader(
            io.TextIOWrapper(stream, encoding="utf-8-sig"), skipinitialspace=True
        )
        headers = [value.strip() for value in reader.fieldnames or []]
        if not set(required) <= set(headers):
            raise ValueError(f"Missing GTFS fields in {name}")
        reader.fieldnames = headers
        for index, row in enumerate(reader):
            if index >= MAX_ROWS:
                raise ValueError(f"GTFS row limit: {name}")
            yield {key: (value or "").strip() for key, value in row.items() if key}


def _read_routes(archive, modes):
    routes = {}
    for row in _feed_rows(archive, "routes.txt", ("route_id", "route_type")):
        # Both names are optional columns; like a missing headsign, a nameless route
        # falls back to a published identifier rather than failing the feed.
        label = row.get("route_short_name") or row.get("route_long_name") or row["route_id"]
        routes[row["route_id"]] = (label[:60], MODES.get(row["route_type"]) if modes else None)
    return routes


def _read_stops(archive):
    return {
        row["stop_id"]: row.get("stop_name", "")
        for row in _feed_rows(archive, "stops.txt", ("stop_id",))
    }


def _read_trips(archive, routes):
    trips = {
        row["trip_id"]: (row["route_id"], row.get("trip_headsign", ""), row["service_id"])
        for row in _feed_rows(archive, "trips.txt", ("trip_id", "route_id", "service_id"))
    }
    if any(trip[0] not in routes for trip in trips.values()):
        raise ValueError("Missing GTFS route reference")
    return trips


def _call_time(row):
    if row.get("departure_time"):
        return seconds(row.get("departure_time"))
    return seconds(row.get("arrival_time"))


def _read_calls(archive, trips, stops):
    """Stop calls per trip as (sequence, stop, departure seconds, no pickup)."""
    calls = {}
    for row in _feed_rows(archive, "stop_times.txt", ("trip_id", "stop_id")):
        if row["trip_id"] not in trips or row["stop_id"] not in stops:
            raise ValueError("Missing GTFS trip or stop reference")
        sequence = int(row.get("stop_sequence") or len(calls.get(row["trip_id"], ())))
        calls.setdefault(row["trip_id"], []).append(
            (sequence, row["stop_id"], _call_time(row), row.get("pickup_type") == "1")
        )
    return calls


def _departure_patterns(calls, trips, stops):
    patterns = {}
    for trip_id, stop_calls in calls.items():
        route_id, headsign, service_id = trips[trip_id]
        ordered = sorted(stop_calls)
        # Without a published headsign the final stop names the direction.
        headsign = headsign or stops[ordered[-1][1]]
        # The last call only drops passengers off; it is not a departure.
        for _, stop_id, departure, no_pickup in ordered[:-1]:
            if departure is None or no_pickup:
                continue
            patterns.setdefault((stop_id, route_id, headsign[:80], service_id), set()).add(
                departure
            )
    return patterns


def _read_services(archive):
    services = []
    for row in _feed_rows(archive, "calendar.txt", ("service_id", "start_date", "end_date")):
        days = "".join("1" if row.get(day) == "1" else "0" for day in WEEKDAYS)
        services.append((row["service_id"], row["start_date"], row["end_date"], days))
    return services


def _read_exceptions(archive):
    return [
        (row["service_id"], row["date"], int(row["exception_type"]))
        for row in _feed_rows(
            archive, "calendar_dates.txt", ("service_id", "date", "exception_type")
        )
        if row["exception_type"] in {"1", "2"}
    ]


def read_feed(raw, modes=False):
    """Parse the ZIP once into the structures stored by ``build_index``."""
    archive = _open_feed(raw)
    routes = _read_routes(archive, modes)
    stops = _read_stops(archive)
    trips = _read_trips(archive, routes)
    patterns = _departure_patterns(_read_calls(archive, trips, stops), trips, stops)
    services = _read_services(archive)
    exceptions = _read_exceptions(archive)
    if not patterns:
        raise ValueError("Empty departure index")
    return routes, patterns, services, exceptions


def build_index(raw, kind, source, path=None):
    """Write the per-stop index for one feed atomically; returns its metadata."""
    if kind not in KINDS:
        raise ValueError("Unknown departure feed")
    routes, patterns, services, exceptions = read_feed(raw, modes=kind == "publicTransport")
    destination = Path(path or ROOT / f"{kind}.sqlite")
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = staging_file(destination.parent, kind + "-stage-")
    db = sqlite3.connect(stage)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO routes VALUES(?,?,?)", [(rid, *value) for rid, value in routes.items()]
        )
        db.executemany("INSERT INTO services VALUES(?,?,?,?)", services)
        db.executemany("INSERT OR REPLACE INTO exceptions VALUES(?,?,?)", exceptions)
        db.executemany(
            "INSERT INTO patterns VALUES(?,?,?,?,?)",
            (
                (*key, struct.pack(f"<{len(times)}I", *sorted(times)))
                for key, times in sorted(patterns.items())
            ),
        )
        dates = [value for _, start, end, _ in services for value in (start, end)] + [
            day for _, day, kind_ in exceptions if kind_ == 1
        ]
        metadata = {
            "kind": kind,
            "stops": len({key[0] for key in patterns}),
            "departures": sum(len(times) for times in patterns.values()),
            "serviceFrom": min(dates) if dates else None,
            "serviceUntil": max(dates) if dates else None,
            "builtAt": datetime.now(UTC).isoformat(),
            "source": source,
        }
        db.execute(
            "INSERT INTO meta VALUES('metadata', ?)", (json.dumps(metadata, ensure_ascii=False),)
        )
        db.commit()
        db.close()
        stage.replace(destination)
        return metadata
    except Exception:
        db.close()
        stage.unlink(missing_ok=True)
        raise


class Calendar:
    """Service-day rules of one feed (calendar.txt plus calendar_dates.txt)."""

    def __init__(self, services, exceptions):
        self.services = {sid: (start, end, days) for sid, start, end, days in services}
        self.exceptions = {(sid, day): kind for sid, day, kind in exceptions}

    def active(self, service_id, day):
        stamp = day.strftime("%Y%m%d")
        exception = self.exceptions.get((service_id, stamp))
        if exception:
            return exception == 1
        rule = self.services.get(service_id)
        return bool(rule and rule[0] <= stamp <= rule[1] and rule[2][day.weekday()] == "1")


_CALENDARS = {}
_LOCK = threading.Lock()


def _calendar(db, path):
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _LOCK:
        if key not in _CALENDARS:
            _CALENDARS.clear()
            _CALENDARS[key] = Calendar(
                db.execute("SELECT service_id,start,end,days FROM services").fetchall(),
                db.execute("SELECT service_id,day,type FROM exceptions").fetchall(),
            )
        return _CALENDARS[key]


def _midnight(day):
    # GTFS counts times from "noon minus twelve hours" of the service day, which is
    # not local midnight on DST days. Returned in UTC: aware arithmetic within one
    # zone is wall-clock arithmetic in Python and would skip or repeat the DST hour.
    return datetime(day.year, day.month, day.day, 12, tzinfo=ZONE).astimezone(UTC) - timedelta(
        hours=12
    )


def day_label(moment, now):
    delta = (moment.date() - now.date()).days
    return "" if delta == 0 else "rīt" if delta == 1 else moment.strftime("%d.%m.")


def next_departures(db, calendar, stop_id, now):
    """Departures at ``stop_id`` after ``now`` (aware, Europe/Riga), soonest first."""
    now = now.astimezone(UTC)
    labels = {
        rid: (label, mode)
        for rid, label, mode in db.execute("SELECT route_id,label,mode FROM routes")
    }
    patterns = db.execute(
        "SELECT route_id,headsign,service_id,times FROM patterns WHERE stop_id=?", (stop_id,)
    ).fetchall()
    found = []
    for offset in (-1, 0, 1, 2):
        day = now.astimezone(ZONE).date() + timedelta(days=offset)
        base = _midnight(day)
        for route_id, headsign, service_id, blob in patterns:
            if not calendar.active(service_id, day):
                continue
            for value in struct.unpack(f"<{len(blob) // 4}I", blob):
                moment = base + timedelta(seconds=value)  # UTC: real elapsed time
                if now <= moment <= now + LOOKAHEAD:
                    label, mode = labels[route_id]
                    found.append((moment, label, mode, headsign))
    found.sort(key=lambda item: item[0])
    # The same trip can reach a stop by two service rules; keep one.
    unique = list(dict.fromkeys(found))

    def present(item):
        moment, label, mode, headsign = item
        local = moment.astimezone(ZONE)
        return {
            "route": label,
            **({"mode": mode} if mode else {}),
            "headsign": headsign,
            "time": local.strftime("%H:%M"),
            "day": day_label(local, now.astimezone(ZONE)),
            "minutes": int((moment - now).total_seconds() // 60),
        }

    soon = [item for item in unique if item[0] <= now + HORIZON]
    return {
        "departures": [present(item) for item in soon[:MAX_LISTED]],
        "moreSoon": max(0, len(soon) - MAX_LISTED),
        "upcoming": [] if soon else [present(item) for item in unique[:MAX_UPCOMING]],
    }


@router.get("/{kind}/{stop_id}")
def stop_departures(kind: str, stop_id: str, at: str | None = None):
    if kind not in KINDS:
        raise HTTPException(404, "Nezināms kartes slānis.")
    path = ROOT / f"{kind}.sqlite"
    if not path.is_file():
        raise HTTPException(503, "Atiešanas laiki vēl nav sagatavoti.")
    now = datetime.now(ZONE)
    if at:
        # Deterministic checks only (``?at=2026-10-09T08:00``); the page never sends it.
        try:
            now = datetime.fromisoformat(at).replace(tzinfo=ZONE)
        except ValueError:
            raise HTTPException(400, "Nederīgs laiks.") from None
    with READ_ONLY.connect(path, timeout=2) as db:
        metadata = json.loads(
            db.execute("SELECT value FROM meta WHERE key='metadata'").fetchone()[0]
        )
        result = next_departures(db, _calendar(db, path), stop_id, now)
    until = metadata.get("serviceUntil")
    return {
        "kind": kind,
        "stopId": stop_id,
        "generatedAt": now.isoformat(timespec="minutes"),
        "serviceUntil": until,
        "expired": bool(until and now.strftime("%Y%m%d") > until),
        "source": {
            key: metadata["source"][key]
            for key in ("publisher", "url", "licence", "publishedAt", "updatedAt")
            if metadata["source"].get(key)
        },
        **result,
    }
