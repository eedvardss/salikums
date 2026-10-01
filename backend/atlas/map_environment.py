"""Fixed, licensed environmental snapshots: bounded lazy downloads and raster tiles.

Riga building polygons are municipal classifications, not national BVKB coverage.
Pollution is the explicitly historical October 2024 official coordinate export.
"""
from collections import OrderedDict
from dataclasses import dataclass, asdict
from io import BytesIO, StringIO
import csv
import math
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image, ImageDraw

router = APIRouter()
SOURCES = {
    "pollutionHistorical": "https://data.gov.lv/dati/lv/dataset/66a30fa4-9401-4885-9de0-e2c76dd5f4d4/resource/c726cad3-ab66-4b57-96b9-a6cc715fe693/download/pppv_zemes-portalam_10.2024.csv",
    "degradedBuildings": "https://data.gov.lv/dati/dataset/9789c471-5751-4b20-87ac-7aba43c42f8b/resource/77a509d5-cf1a-40e7-b3a4-82e703285b5c/download/vidi_degradejosas_buves.kml",
}
WORLD = 20037508.342789244
MAX_BYTES = 4_000_000
TTL = 3600
_LOCKS = {key: threading.Lock() for key in SOURCES}
_DATA = {}
_FAILURES = {}
_TILES = OrderedDict()
_TILE_LOCK = threading.Lock()
_WORK = threading.BoundedSemaphore(6)
_SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / ".runtime/map-environment"
_FETCHED = {}
_REFRESHING = set()
_REFRESH_LOCK = threading.Lock()

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_HTTP = build_opener(_NoRedirect())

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
    if not math.isfinite(lng) or not math.isfinite(lat) or not (20 <= lng <= 29 and 55 <= lat <= 59):
        raise ValueError("Coordinate outside source coverage")
    return lng * WORLD / 180, math.log(math.tan(math.pi / 4 + lat * math.pi / 360)) * 6378137


def _record(id, title, category, coordinates, facts, holes=()):
    xy = tuple(mercator(*point) for point in coordinates)
    return Record(str(id)[:100], title[:320], category, xy, tuple((a, str(b)[:500]) for a, b in facts if b),
                  (min(x for x, y in xy), min(y for x, y in xy), max(x for x, y in xy), max(y for x, y in xy)), tuple(tuple(mercator(*point) for point in ring) for ring in holes))


def parse_records(kind, raw):
    records = []
    if kind == "pollutionHistorical":
        for i, row in enumerate(csv.DictReader(StringIO(raw.decode("utf-8-sig")), delimiter=";")):
            if i >= 10000:
                raise ValueError("Too many source records")
            # Each published coordinate stays a point; CSV ordering is not a polygon contract.
            try:
                if row['Kategorija'] not in {'Piesārņota vieta', 'Potenciāli piesārņota vieta'}:
                    continue
                point = (float(row['Koordinātas Ag']), float(row['Koordinātas Zpl']))
                records.append(_record(row['Vietas reģistrācijas numurs'], row['Vietas nosaukums'], row['Kategorija'], [point],
                    [('Kategorija', row['Kategorija']), ('Adrese', row['Pilna adrese']), ('Vietas tips', row['Piesārņotās vietas tips']), ('Datu periods', '2024. gada oktobris')]))
            except (ValueError, KeyError):
                continue
    elif kind == "degradedBuildings":
        if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
            raise ValueError("XML declarations are not allowed")
        root = ET.fromstring(raw)
        ns = {'k': 'http://www.opengis.net/kml/2.2'}
        for i, item in enumerate(root.findall('.//k:Placemark', ns)):
            if i >= 5000:
                raise ValueError("Too many source records")
            fields = {x.get('name'): x.text or '' for x in item.findall('.//k:SimpleData', ns)}
            # Under review is not a confirmed degraded-building classification.
            if fields.get('statuss') != 'Vidi degradējošs objekts':
                continue
            for polygon in item.findall('.//k:Polygon', ns):
                ring = polygon.find('k:outerBoundaryIs/k:LinearRing/k:coordinates', ns)
                if ring is None:
                    continue
                parts = (ring.text or '').split()
                if not 4 <= len(parts) <= 5000:
                    continue
                try:
                    points = [tuple(map(float, part.split(',')[:2])) for part in parts]
                    holes = []
                    for inner in polygon.findall('k:innerBoundaryIs/k:LinearRing/k:coordinates', ns):
                        inner_parts = (inner.text or '').split()
                        if not 4 <= len(inner_parts) <= 5000:
                            raise ValueError('Invalid inner ring')
                        holes.append([tuple(map(float, part.split(',')[:2])) for part in inner_parts])
                    records.append(_record(fields.get('id', str(i)), fields.get('adrese', 'Būve'), fields.get('klasifikacija', ''), points,
                        [('Klasifikācija', fields.get('klasifikacija')), ('Statuss', fields.get('statuss')), ('Kadastra apzīmējums', fields.get('cadastrename')), ('Datu tvērums', 'Rīga; pašvaldības klasificētās būves')], holes))
                except ValueError:
                    continue
    else:
        raise ValueError("Unknown layer")
    if not records:
        raise ValueError("Source contained no usable records")
    return tuple(records)


def _read_snapshot(kind):
    try:
        path = _SNAPSHOT_DIR / f"{kind}-v1.json"
        if path.stat().st_size > 16_000_000:
            return None
        payload = json.loads(path.read_bytes())
        fetched = payload["fetched_at"]
        if payload.get("source") != SOURCES[kind] or isinstance(fetched,bool) or not isinstance(fetched,(int,float)) or not math.isfinite(fetched) or fetched > time.time():
            return None
        rows = payload["records"]
        if not isinstance(rows,list) or not 1 <= len(rows) <= 10000:
            return None
        records = []
        for row in rows:
            coordinates = tuple(tuple(point) for point in row["coordinates"])
            holes = tuple(tuple(tuple(point) for point in ring) for ring in row.get("holes",[]))
            if not 1 <= len(coordinates) <= 5000 or len(holes) > 1000:
                return None
            for ring in (coordinates,*holes):
                if not 1 <= len(ring) <= 5000:
                    return None
                for point in ring:
                    if len(point)!=2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in point) or not (2200000<=point[0]<=3300000 and 7300000<=point[1]<=8300000):
                        return None
            if any(not isinstance(row.get(key),str) or len(row[key])>500 for key in ("id","title","category")):
                return None
            facts = tuple(tuple(fact) for fact in row["facts"])
            if len(facts)>12 or any(len(fact)!=2 or any(not isinstance(v,str) or len(v)>500 for v in fact) for fact in facts):
                return None
            bbox = (min(x for x,y in coordinates),min(y for x,y in coordinates),max(x for x,y in coordinates),max(y for x,y in coordinates))
            records.append(Record(row["id"],row["title"],row["category"],coordinates,facts,bbox,holes))
        _FETCHED[kind] = fetched
        return time.monotonic()+TTL-(time.time()-fetched),tuple(records)
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        return None


def _write_snapshot(kind,records,fetched):
    temp = None
    try:
        _SNAPSHOT_DIR.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=_SNAPSHOT_DIR,mode="w",delete=False) as file:
            temp = file.name
            json.dump({"source":SOURCES[kind],"fetched_at":fetched,"records":[asdict(record) for record in records]},file,separators=(",",":"),allow_nan=False)
        os.replace(temp,_SNAPSHOT_DIR/f"{kind}-v1.json")
    except OSError:
        pass
    finally:
        if temp:
            try: os.unlink(temp)
            except OSError: pass


def _refresh_records(kind, *, only_if_missing=False):
    if not _LOCKS[kind].acquire(timeout=10):
        raise HTTPException(503,'Avots vēl tiek ielādēts')
    try:
        if only_if_missing and kind in _DATA:
            return _DATA[kind][1]
        now=time.monotonic()
        if _FAILURES.get(kind,0)>now:
            raise HTTPException(502,'Avots pašlaik nav pieejams')
        try:
            with _HTTP.open(Request(SOURCES[kind],headers={'User-Agent':'Salikums/1.0 official-open-data-map'}),timeout=8) as response:
                raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise ValueError('Source exceeds size limit')
            data=parse_records(kind,raw)
        except Exception as exc:
            _FAILURES[kind]=time.monotonic()+60
            raise HTTPException(502,'Vides datu avotu neizdevās ielādēt') from exc
        fetched=time.time()
        _write_snapshot(kind,data,fetched)
        _DATA[kind]=(time.monotonic()+TTL,data)
        _FETCHED[kind]=fetched
        _FAILURES.pop(kind,None)
        return data
    finally:
        _LOCKS[kind].release()


def _schedule_refresh(kind):
    with _REFRESH_LOCK:
        if kind in _REFRESHING or _FAILURES.get(kind,0)>time.monotonic():
            return
        _REFRESHING.add(kind)
    def refresh():
        try: _refresh_records(kind)
        except Exception: pass  # Retain the complete old snapshot on any failure.
        finally:
            with _REFRESH_LOCK:
                _REFRESHING.discard(kind)
    threading.Thread(target=refresh,name=f"environment-refresh-{kind}",daemon=True).start()


def records_for(kind):
    if kind not in SOURCES:
        raise HTTPException(404,'Nezināms slānis')
    cached=_DATA.get(kind)
    if cached is None:
        with _LOCKS[kind]:
            cached=_DATA.get(kind)
            if cached is None:
                cached=_read_snapshot(kind)
                if cached:
                    _DATA[kind]=cached
    if cached:
        if cached[0]<=time.monotonic():
            _schedule_refresh(kind)
        return cached[1]
    return _refresh_records(kind,only_if_missing=True)


def snapshot_status(kind):
    fetched=_FETCHED.get(kind)
    return {"available":kind in _DATA,"fetchedAt":fetched,
            "stale":fetched is not None and time.time()-fetched>=TTL,
            "refreshing":kind in _REFRESHING,
            "sourcePeriod":"2024-10" if kind=="pollutionHistorical" else None,
            "coverage":"Latvia" if kind=="pollutionHistorical" else "Riga"}


def _headers(kind):
    status=snapshot_status(kind)
    result={"Cache-Control":"public, max-age=60" if status['stale'] else "public, max-age=3600","X-Data-Stale":str(status['stale']).lower()}
    if status['fetchedAt'] is not None:
        result['X-Data-Fetched-At']=str(status['fetchedAt'])
    return result


def _intersects(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def render_tile(kind, z, x, y):
    width = WORLD * 2 / (1 << z)
    left, top = -WORLD + x * width, WORLD - y * width
    margin = width / 256 * 6
    box = (left - margin, top - width - margin, left + width + margin, top + margin)
    image = Image.new('RGBA', (256, 256))
    draw = ImageDraw.Draw(image)
    for record in records_for(kind):
        if not _intersects(record.bbox, box):
            continue
        points = [((px - left) / width * 256, (top - py) / width * 256) for px, py in record.coordinates]
        if kind == 'pollutionHistorical':
            px, py = points[0]
            color = '#b42318' if record.category == 'Piesārņota vieta' else '#bc7416'
            draw.ellipse((px-4, py-4, px+4, py+4), fill=color, outline='white', width=1)
        else:
            # At national scale a building footprint is smaller than one pixel.
            # Show its location rather than letting raster rounding erase it.
            pixel_width = (record.bbox[2] - record.bbox[0]) / width * 256
            pixel_height = (record.bbox[3] - record.bbox[1]) / width * 256
            if max(pixel_width, pixel_height) < 4:
                px, py = points[0]
                draw.ellipse((px-3, py-3, px+3, py+3), fill=(172, 35, 35, 220), outline='white', width=1)
                continue
            if not record.holes:
                draw.polygon(points, fill=(172, 35, 35, 135), outline=(140, 20, 20, 255), width=2)
            else:
                polygon_image = Image.new('RGBA', (256, 256))
                polygon_draw = ImageDraw.Draw(polygon_image)
                polygon_draw.polygon(points, fill=(172, 35, 35, 135), outline=(140, 20, 20, 255), width=2)
                for hole in record.holes:
                    pixels = [((px-left)/width*256, (top-py)/width*256) for px, py in hole]
                    polygon_draw.polygon(pixels, fill=(0, 0, 0, 0), outline=(140, 20, 20, 255), width=1)
                image.alpha_composite(polygon_image)
    output = BytesIO()
    image.save(output, format='PNG')
    return output.getvalue()


def _inside(point, ring):
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        if (ay > y) != (by > y) and x < (bx-ax) * (y-ay) / (by-ay) + ax:
            inside = not inside
    return inside


@router.get('/api/v1/map/environment/{kind}/{z}/{x}/{y}.png')
def environment_tile(kind: str, z: int, x: int, y: int):
    if kind not in SOURCES:
        raise HTTPException(404, 'Nezināms slānis')
    if not 4 <= z <= 19 or not 0 <= x < (1 << z) or not 0 <= y < (1 << z):
        raise HTTPException(400, 'Nederīga kartes koordināta')
    records_for(kind)
    key = (kind, _FETCHED.get(kind), z, x, y)
    with _TILE_LOCK:
        found = _TILES.get(key)
        if found and found[0] > time.monotonic():
            _TILES.move_to_end(key)
            return Response(found[1], media_type='image/png', headers=_headers(kind))
    if not _WORK.acquire(timeout=2):
        raise HTTPException(503, 'Karte ir noslogota')
    try:
        png = render_tile(kind, z, x, y)
    finally:
        _WORK.release()
    with _TILE_LOCK:
        _TILES[key] = (time.monotonic() + TTL, png)
        _TILES.move_to_end(key)
        while len(_TILES) > 256 or sum(len(item[1]) for item in _TILES.values()) > 16_000_000:
            _TILES.popitem(last=False)
    return Response(png, media_type='image/png', headers=_headers(kind))


@router.get('/api/v1/map/environment/{kind}/inspect')
def environment_inspect(kind: str, lng: float, lat: float):
    if not _WORK.acquire(timeout=2):
        raise HTTPException(503, 'Karte ir noslogota')
    try:
        return _inspect(kind, lng, lat)
    finally:
        _WORK.release()


def _inspect(kind: str, lng: float, lat: float):
    try:
        point = mercator(lng, lat)
    except ValueError as exc:
        raise HTTPException(400, 'Nederīgas koordinātas') from exc
    # A 50m ground-radius only for coordinate markers, never a parcel-risk conclusion.
    radius = 50 / math.cos(math.radians(lat))
    matches = {}
    for record in records_for(kind):
        if kind == 'pollutionHistorical':
            px, py = record.coordinates[0]
            hit = math.hypot(px-point[0], py-point[1]) <= radius
        else:
            hit = _intersects(record.bbox, (*point, *point)) and _inside(point, record.coordinates) and not any(_inside(point, hole) for hole in record.holes)
        if hit:
            matches.setdefault(record.id, {'id': record.id, 'title': record.title, 'facts': [{'label': a, 'value': b} for a, b in record.facts]})
    return {'items': list(matches.values())[:6], 'limited': len(matches) > 6}


@router.get('/api/v1/map/environment/{kind}/status')
def environment_snapshot_status(kind: str):
    if kind not in SOURCES:
        raise HTTPException(404,'Nezināms slānis')
    if kind not in _DATA:
        disk=_read_snapshot(kind)
        if disk:
            _DATA[kind]=disk
    return snapshot_status(kind)
