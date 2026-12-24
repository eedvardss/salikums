"""Fixed, licensed environmental snapshots: bounded lazy downloads and raster tiles.

Riga building polygons are municipal classifications, not national BVKB coverage.
Pollution is the explicitly historical October 2024 official coordinate export.
"""

import contextlib
import csv
import json
import logging
import math
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from io import BytesIO, StringIO
from urllib.request import Request

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image, ImageDraw

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import ByteLRU, no_redirect_opener, write_atomic
from ..tiles import WORLD, checked_tile_bounds
from ..tiles import intersects as _intersects

_LOG = logging.getLogger(__name__)

router = APIRouter()
SOURCES = {
    "pollutionHistorical": (
        "https://data.gov.lv/dati/lv/dataset/66a30fa4-9401-4885-9de0-e2c76dd5f4d4/resource/"
        "c726cad3-ab66-4b57-96b9-a6cc715fe693/download/pppv_zemes-portalam_10.2024.csv"
    ),
    "degradedBuildings": (
        "https://data.gov.lv/dati/dataset/9789c471-5751-4b20-87ac-7aba43c42f8b/resource/"
        "77a509d5-cf1a-40e7-b3a4-82e703285b5c/download/vidi_degradejosas_buves.kml"
    ),
}
MAX_BYTES = 4_000_000
TTL = 3600
POLLUTION_CATEGORIES = frozenset({"Piesārņota vieta", "Potenciāli piesārņota vieta"})
KML = {"k": "http://www.opengis.net/kml/2.2"}
_LOCKS = {key: threading.Lock() for key in SOURCES}
_DATA = {}
_FAILURES = {}
_TILES = ByteLRU(256, 16_000_000, size=lambda item: len(item[1]))
_WORK = threading.BoundedSemaphore(6)
_SNAPSHOT_DIR = RUNTIME / "map-environment"
_FETCHED = {}
_REFRESHING = set()
_REFRESH_LOCK = threading.Lock()

_HTTP = no_redirect_opener()


@dataclass(frozen=True)
class Record:
    id: str
    title: str
    category: str
    coordinates: tuple
    facts: tuple
    bbox: tuple
    holes: tuple = ()


def mercator(lng, lat):
    if (
        not math.isfinite(lng)
        or not math.isfinite(lat)
        or not (20 <= lng <= 29 and 55 <= lat <= 59)
    ):
        raise ValueError("Coordinate outside source coverage")
    return lng * WORLD / 180, math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) * 6378137


def _extent(points):
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def _record(id, title, category, coordinates, facts, holes=()):
    xy = tuple(mercator(*point) for point in coordinates)
    return Record(
        str(id)[:100],
        title[:320],
        category,
        xy,
        tuple((a, str(b)[:500]) for a, b in facts if b),
        _extent(xy),
        tuple(tuple(mercator(*point) for point in ring) for ring in holes),
    )


def _pollution_record(row):
    """One published contaminated-site point, or None for other categories."""
    if row["Kategorija"] not in POLLUTION_CATEGORIES:
        return None
    point = (float(row["Koordinātas Ag"]), float(row["Koordinātas Zpl"]))
    facts = [
        ("Kategorija", row["Kategorija"]),
        ("Adrese", row["Pilna adrese"]),
        ("Vietas tips", row["Piesārņotās vietas tips"]),
        ("Datu periods", "2024. gada oktobris"),
    ]
    return _record(
        row["Vietas reģistrācijas numurs"],
        row["Vietas nosaukums"],
        row["Kategorija"],
        [point],
        facts,
    )


def _pollution_records(raw):
    records = []
    for i, row in enumerate(csv.DictReader(StringIO(raw.decode("utf-8-sig")), delimiter=";")):
        if i >= 10000:
            raise ValueError("Too many source records")
        # Each published coordinate stays a point; CSV ordering is not a polygon contract.
        # A malformed row (bad number, missing column, or a truncated row whose missing
        # cells csv fills with None) is skipped; an all-bad file fails in parse_records.
        try:
            record = _pollution_record(row)
        except (ValueError, KeyError, TypeError):
            continue
        if record is not None:
            records.append(record)
    return records


def _ring_parts(element):
    return (element.text or "").split()


def _ring_points(parts):
    return [tuple(map(float, part.split(",")[:2])) for part in parts]


def _polygon_holes(polygon):
    holes = []
    for inner in polygon.findall("k:innerBoundaryIs/k:LinearRing/k:coordinates", KML):
        inner_parts = _ring_parts(inner)
        if not 4 <= len(inner_parts) <= 5000:
            raise ValueError("Invalid inner ring")
        holes.append(_ring_points(inner_parts))
    return holes


def _polygon_record(polygon, fields, index):
    """One classified building polygon, or None when its rings are unusable."""
    ring = polygon.find("k:outerBoundaryIs/k:LinearRing/k:coordinates", KML)
    if ring is None:
        return None
    parts = _ring_parts(ring)
    if not 4 <= len(parts) <= 5000:
        return None
    try:
        points = _ring_points(parts)
        holes = _polygon_holes(polygon)
        facts = [
            ("Klasifikācija", fields.get("klasifikacija")),
            ("Statuss", fields.get("statuss")),
            ("Kadastra apzīmējums", fields.get("cadastrename")),
            ("Datu tvērums", "Rīga; pašvaldības klasificētās būves"),
        ]
        return _record(
            fields.get("id", str(index)),
            fields.get("adrese", "Būve"),
            fields.get("klasifikacija", ""),
            points,
            facts,
            holes,
        )
    except ValueError:
        return None


def _degraded_records(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("XML declarations are not allowed")
    root = ET.fromstring(raw)
    records = []
    for i, item in enumerate(root.findall(".//k:Placemark", KML)):
        if i >= 5000:
            raise ValueError("Too many source records")
        fields = {x.get("name"): x.text or "" for x in item.findall(".//k:SimpleData", KML)}
        # Under review is not a confirmed degraded-building classification.
        if fields.get("statuss") != "Vidi degradējošs objekts":
            continue
        polygons = (
            _polygon_record(polygon, fields, i) for polygon in item.findall(".//k:Polygon", KML)
        )
        records.extend(record for record in polygons if record is not None)
    return records


_PARSERS = {"pollutionHistorical": _pollution_records, "degradedBuildings": _degraded_records}


def parse_records(kind, raw):
    parser = _PARSERS.get(kind)
    if parser is None:
        raise ValueError("Unknown layer")
    records = parser(raw)
    if not records:
        raise ValueError("Source contained no usable records")
    return tuple(records)


def _finite_number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _valid_ring(ring):
    return 1 <= len(ring) <= 5000 and all(
        len(point) == 2
        and all(_finite_number(v) for v in point)
        and 2200000 <= point[0] <= 3300000
        and 7300000 <= point[1] <= 8300000
        for point in ring
    )


def _snapshot_record(row):
    """A validated Record from persisted JSON, or None when anything is off."""
    coordinates = tuple(tuple(point) for point in row["coordinates"])
    holes = tuple(tuple(tuple(point) for point in ring) for ring in row.get("holes", []))
    if len(holes) > 1000 or not all(_valid_ring(ring) for ring in (coordinates, *holes)):
        return None
    if any(
        not isinstance(row.get(key), str) or len(row[key]) > 500
        for key in ("id", "title", "category")
    ):
        return None
    facts = tuple(tuple(fact) for fact in row["facts"])
    if len(facts) > 12 or any(
        len(fact) != 2 or any(not isinstance(v, str) or len(v) > 500 for v in fact)
        for fact in facts
    ):
        return None
    return Record(
        row["id"], row["title"], row["category"], coordinates, facts, _extent(coordinates), holes
    )


def read_snapshot(kind):
    try:
        path = _SNAPSHOT_DIR / f"{kind}-v1.json"
        if path.stat().st_size > 16_000_000:
            return None
        payload = json.loads(path.read_bytes())
        fetched = payload["fetched_at"]
        if (
            payload.get("source") != SOURCES[kind]
            or not _finite_number(fetched)
            or fetched > time.time()
        ):
            return None
        rows = payload["records"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10000:
            return None
        records = [_snapshot_record(row) for row in rows]
        if None in records:
            return None
        _FETCHED[kind] = fetched
        return time.monotonic() + TTL - (time.time() - fetched), tuple(records)
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def _write_snapshot(kind, records, fetched):
    snapshot = {
        "source": SOURCES[kind],
        "fetched_at": fetched,
        "records": [asdict(record) for record in records],
    }
    with contextlib.suppress(OSError):
        write_atomic(
            _SNAPSHOT_DIR / f"{kind}-v1.json",
            json.dumps(snapshot, separators=(",", ":"), allow_nan=False),
        )


def _refresh_records(kind, *, only_if_missing=False):
    if not _LOCKS[kind].acquire(timeout=10):
        raise HTTPException(503, "Avots vēl tiek ielādēts")
    try:
        if only_if_missing and kind in _DATA:
            return _DATA[kind][1]
        now = time.monotonic()
        if _FAILURES.get(kind, 0) > now:
            raise HTTPException(502, "Avots pašlaik nav pieejams")
        try:
            request = Request(SOURCES[kind], headers={"User-Agent": USER_AGENT})
            with _HTTP.open(request, timeout=8) as response:
                raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("Source exceeds size limit")
            data = parse_records(kind, raw)
        except Exception as exc:
            _FAILURES[kind] = time.monotonic() + 60
            raise HTTPException(502, "Vides datu avotu neizdevās ielādēt") from exc
        fetched = time.time()
        _write_snapshot(kind, data, fetched)
        _DATA[kind] = (time.monotonic() + TTL, data)
        _FETCHED[kind] = fetched
        _FAILURES.pop(kind, None)
        return data
    finally:
        _LOCKS[kind].release()


def _schedule_refresh(kind):
    with _REFRESH_LOCK:
        if kind in _REFRESHING or _FAILURES.get(kind, 0) > time.monotonic():
            return
        _REFRESHING.add(kind)

    def refresh():
        try:
            _refresh_records(kind)
        except Exception:  # noqa: BLE001 - a failed refresh keeps the previous snapshot
            _LOG.warning(
                "Environment layer %s refresh failed; keeping the previous snapshot",
                kind,
                exc_info=True,
            )
        finally:
            with _REFRESH_LOCK:
                _REFRESHING.discard(kind)

    threading.Thread(target=refresh, name=f"environment-refresh-{kind}", daemon=True).start()


def records_for(kind):
    if kind not in SOURCES:
        raise HTTPException(404, "Nezināms slānis")
    cached = _DATA.get(kind)
    if cached is None:
        with _LOCKS[kind]:
            cached = _DATA.get(kind)
            if cached is None:
                cached = read_snapshot(kind)
                if cached:
                    _DATA[kind] = cached
    if cached:
        if cached[0] <= time.monotonic():
            _schedule_refresh(kind)
        return cached[1]
    return _refresh_records(kind, only_if_missing=True)


def snapshot_status(kind):
    fetched = _FETCHED.get(kind)
    return {
        "available": kind in _DATA,
        "fetchedAt": fetched,
        "stale": fetched is not None and time.time() - fetched >= TTL,
        "refreshing": kind in _REFRESHING,
        "sourcePeriod": "2024-10" if kind == "pollutionHistorical" else None,
        "coverage": "Latvia" if kind == "pollutionHistorical" else "Riga",
    }


def snapshot_fetched_at(kind):
    """Source fetch time (epoch seconds) of the snapshot last read or refreshed for a kind."""
    return _FETCHED[kind]


def warm_records(kind, force=False):
    """Adopt a fresh disk snapshot of one source unless forced, else refresh it from the source."""
    disk = read_snapshot(kind)
    if disk and not force and disk[0] > time.monotonic():
        _DATA[kind] = disk
        return disk[1]
    return _refresh_records(kind)


def _headers(kind):
    status = snapshot_status(kind)
    result = {
        "Cache-Control": "public, max-age=60" if status["stale"] else "public, max-age=3600",
        "X-Data-Stale": str(status["stale"]).lower(),
    }
    if status["fetchedAt"] is not None:
        result["X-Data-Fetched-At"] = str(status["fetchedAt"])
    return result


def render_tile(kind, z, x, y):
    width = WORLD * 2 / (1 << z)
    left, top = -WORLD + x * width, WORLD - y * width
    margin = width / 256 * 6
    box = (left - margin, top - width - margin, left + width + margin, top + margin)
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    for record in records_for(kind):
        if not _intersects(record.bbox, box):
            continue
        points = [
            ((px - left) / width * 256, (top - py) / width * 256) for px, py in record.coordinates
        ]
        if kind == "pollutionHistorical":
            px, py = points[0]
            color = "#b42318" if record.category == "Piesārņota vieta" else "#bc7416"
            draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=color, outline="white", width=1)
        else:
            # At national scale a building footprint is smaller than one pixel.
            # Show its location rather than letting raster rounding erase it.
            pixel_width = (record.bbox[2] - record.bbox[0]) / width * 256
            pixel_height = (record.bbox[3] - record.bbox[1]) / width * 256
            if max(pixel_width, pixel_height) < 4:
                px, py = points[0]
                draw.ellipse(
                    (px - 3, py - 3, px + 3, py + 3),
                    fill=(172, 35, 35, 220),
                    outline="white",
                    width=1,
                )
                continue
            if not record.holes:
                draw.polygon(points, fill=(172, 35, 35, 135), outline=(140, 20, 20, 255), width=2)
            else:
                polygon_image = Image.new("RGBA", (256, 256))
                polygon_draw = ImageDraw.Draw(polygon_image)
                polygon_draw.polygon(
                    points, fill=(172, 35, 35, 135), outline=(140, 20, 20, 255), width=2
                )
                for hole in record.holes:
                    pixels = [
                        ((px - left) / width * 256, (top - py) / width * 256) for px, py in hole
                    ]
                    polygon_draw.polygon(
                        pixels, fill=(0, 0, 0, 0), outline=(140, 20, 20, 255), width=1
                    )
                image.alpha_composite(polygon_image)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _inside(point, ring):
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1], strict=False):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return inside


@router.get("/api/v1/map/environment/{kind}/{z}/{x}/{y}.png")
def environment_tile(kind: str, z: int, x: int, y: int):
    if kind not in SOURCES:
        raise HTTPException(404, "Nezināms slānis")
    checked_tile_bounds(z, x, y, 4, 19, "Nederīga kartes koordināta")
    records_for(kind)
    key = (kind, _FETCHED.get(kind), z, x, y)
    found = _TILES.get(key)
    if found and found[0] > time.monotonic():
        return Response(found[1], media_type="image/png", headers=_headers(kind))
    if not _WORK.acquire(timeout=2):
        raise HTTPException(503, "Karte ir noslogota")
    try:
        png = render_tile(kind, z, x, y)
    finally:
        _WORK.release()
    _TILES.put(key, (time.monotonic() + TTL, png))
    return Response(png, media_type="image/png", headers=_headers(kind))


@router.get("/api/v1/map/environment/{kind}/inspect")
def environment_inspect(kind: str, lng: float, lat: float):
    if not _WORK.acquire(timeout=2):
        raise HTTPException(503, "Karte ir noslogota")
    try:
        return _inspect(kind, lng, lat)
    finally:
        _WORK.release()


def _inspect(kind: str, lng: float, lat: float):
    try:
        point = mercator(lng, lat)
    except ValueError as exc:
        raise HTTPException(400, "Nederīgas koordinātas") from exc
    # A 50m ground-radius only for coordinate markers, never a parcel-risk conclusion.
    radius = 50 / math.cos(math.radians(lat))
    matches = {}
    for record in records_for(kind):
        if kind == "pollutionHistorical":
            px, py = record.coordinates[0]
            hit = math.hypot(px - point[0], py - point[1]) <= radius
        else:
            hit = (
                _intersects(record.bbox, (*point, *point))
                and _inside(point, record.coordinates)
                and not any(_inside(point, hole) for hole in record.holes)
            )
        if hit:
            matches.setdefault(
                record.id,
                {
                    "id": record.id,
                    "title": record.title,
                    "facts": [{"label": a, "value": b} for a, b in record.facts],
                },
            )
    return {"items": list(matches.values())[:6], "limited": len(matches) > 6}


@router.get("/api/v1/map/environment/{kind}/status")
def environment_snapshot_status(kind: str):
    if kind not in SOURCES:
        raise HTTPException(404, "Nezināms slānis")
    if kind not in _DATA:
        disk = read_snapshot(kind)
        if disk:
            _DATA[kind] = disk
    return snapshot_status(kind)
