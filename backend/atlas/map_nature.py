"""Fixed, bounded anonymous DAP map adapter. Never exposes species observation layers."""
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
import asyncio
from functools import partial
from io import BytesIO
from bisect import bisect_left, bisect_right
from pathlib import Path
import os
import tempfile
import json
import math
import hashlib
import re
import shutil
import sqlite3
from contextlib import closing
import threading
import time
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image, ImageDraw

router = APIRouter(prefix="/api/v1/map/nature", tags=["map"])
_BASE = "https://ozols.gov.lv/arcgis/rest/services/OZOLS_DABASDATI_PUB_DATU_APMAINA/MapServer"
# Explicitly exclude species observations, habitats and microreserve attributes.
LAYERS = {"protectedAreas": (4, 4), "natureMonuments": (5, 4), "notableTrees": (7, 4)}
_FIELDS = {
    "protectedAreas": ("OBJECTID", "NAME", "CATEGORY", "SITE_CODE", "AREA_DOC", "ESTABLISH_DATE"),
    "natureMonuments": ("OBJECTID", "LOCALNAME", "CATEGORY", "SPECIES_LV", "HEIGHT", "VOLUME", "ATIS_DESCRIPTION"),
    "notableTrees": ("OBJECTID", "LOCALNAME", "SPECIES_LV", "HEIGHT", "CIRCUMF_1_3", "CIRC_LAND1_3"),
}
_MAX_BYTES = 2 * 1024 * 1024
_CACHE_BYTES = 24 * 1024 * 1024
_CACHE: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
_FLIGHTS: dict[str, Future] = {}
_LOCK = threading.Lock()
_SLOTS = threading.BoundedSemaphore(6)
_TTL = 3600
# The official renderer suppresses small features at national scales. Keep a
# bounded, geometry-only overview snapshot instead of issuing blank exports.
_DETAIL_ZOOM = {"protectedAreas": 8, "natureMonuments": 12, "notableTrees": 13}
_OVERVIEWS = {}
_OVERVIEW_LOCKS = {kind: threading.Lock() for kind in LAYERS}
_OVERVIEW_LIMIT = 60000
_POINT_INDEXES = {}
_OVERVIEW_FETCHED = {}
_OVERVIEW_REFRESHING = set()
_OVERVIEW_RETRY_AFTER = {}
_REFRESH_LOCK = threading.Lock()
_RASTER_SNAPSHOTS = {}
_RASTER_REFRESHING = set()
_RASTER_RETRY_AFTER = {}
_RASTER_LOCK = threading.Lock()
_DETAIL_CACHE = OrderedDict()
_DETAIL_FLIGHTS = {}
_DETAIL_RETRY_AFTER = {}
_DETAIL_LOCK = threading.Lock()
_DETAIL_MEMORY_BYTES = 16 * 1024 * 1024
_DETAIL_DISK_BYTES = 96 * 1024 * 1024
_DETAIL_DISK_ROWS = 2048
_DETAIL_POOL = ThreadPoolExecutor(max_workers=4,thread_name_prefix="nature-detail")
_LOCAL_POOL = ThreadPoolExecutor(max_workers=4,thread_name_prefix="nature-local")
# Only public, exact point geometries are persisted. Polygon overview centres
# remain overview-only and can never become detailed boundary representations.
_SNAPSHOT_DIR = Path(__file__).resolve().parents[2] / ".runtime" / "map-nature"


def _read_point_snapshot(kind):
    try:
        path = _SNAPSHOT_DIR / (kind + "-v3.json")
        # Existing exact tree snapshots can be reused; never interpret polygon
        # centres as exact point sources.
        if not path.exists() and kind == "notableTrees":
            path = _SNAPSHOT_DIR / (kind + "-v2.json")
        if path.stat().st_size > 4 * 1024 * 1024:
            return None
        raw = json.loads(path.read_bytes())
        fetched = raw["fetched_at"]
        if isinstance(fetched, bool) or not isinstance(fetched, (int,float)) or not math.isfinite(fetched):
            return None
        age = time.time() - fetched
        if age < 0 or not isinstance(raw["points"], list) or len(raw["points"]) > _OVERVIEW_LIMIT:
            return None
        if path.name.endswith('-v3.json') and (raw.get('source') != f"{_BASE}/{LAYERS[kind][0]}" or raw.get('representation') != ('exact-points' if kind == 'notableTrees' else 'overview-centres')):
            return None
        points = tuple(_representative_point({"x": point[0], "y": point[1]}) for point in raw["points"] if len(point) == 2)
        if len(points) != len(raw["points"]):
            return None
        _OVERVIEW_FETCHED[kind] = fetched
        return time.monotonic() + _TTL - age, points
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def _write_point_snapshot(kind, points, fetched_at=None):
    temp = None
    try:
        _SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=_SNAPSHOT_DIR, mode="w", delete=False) as file:
            temp = file.name
            json.dump({"fetched_at": time.time() if fetched_at is None else fetched_at, "points": points,
                       "source": f"{_BASE}/{LAYERS[kind][0]}",
                       "representation": "exact-points" if kind == "notableTrees" else "overview-centres"},
                      file, separators=(",", ":"), allow_nan=False)
        os.replace(temp, _SNAPSHOT_DIR / (kind + "-v3.json"))
    except OSError:
        pass
    finally:
        if temp:
            try:
                os.unlink(temp)
            except OSError:
                pass


def _schedule_overview_refresh(kind):
    with _REFRESH_LOCK:
        if kind in _OVERVIEW_REFRESHING or _OVERVIEW_RETRY_AFTER.get(kind,0) > time.monotonic():
            return
        _OVERVIEW_REFRESHING.add(kind)
    def refresh():
        try:
            _load_overview_points(kind)
        except Exception:
            # A failed/incomplete refresh never evicts the previous complete set.
            with _REFRESH_LOCK:
                _OVERVIEW_RETRY_AFTER[kind] = time.monotonic() + 60
        finally:
            with _REFRESH_LOCK:
                _OVERVIEW_REFRESHING.discard(kind)
    threading.Thread(target=refresh, name=f"nature-refresh-{kind}", daemon=True).start()


def _overview_points(kind):
    _kind(kind)
    cached = _OVERVIEWS.get(kind)
    if cached is None:
        # File parsing is cheap, but ensure simultaneous first tiles don't all
        # parse the same country snapshot independently.
        with _OVERVIEW_LOCKS[kind]:
            cached = _OVERVIEWS.get(kind)
            if cached is None:
                cached = _read_point_snapshot(kind)
                if cached:
                    _OVERVIEWS[kind] = cached
    if cached:
        if cached[0] <= time.monotonic():
            _schedule_overview_refresh(kind)
        return cached[1]
    # First bootstrap only. Normal serving and restarts load persistent data.
    return _load_overview_points(kind, only_if_missing=True)


def overview_status(kind):
    _kind(kind)
    fetched = _OVERVIEW_FETCHED.get(kind)
    return {"available": kind in _OVERVIEWS, "fetchedAt": fetched,
            "stale": fetched is not None and time.time()-fetched >= _TTL,
            "refreshing": kind in _OVERVIEW_REFRESHING,
            "representation": "exact-points" if kind == "notableTrees" else "overview-centres"}



class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected provider redirect")


_HTTP = build_opener(_NoRedirect())


def _download(url: str) -> bytes:
    with _HTTP.open(Request(url, headers={"User-Agent": "Salikums-map/1.0"}), timeout=7) as reply:
        data = reply.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise ValueError("Provider response too large")
    return data


def _cached(key: str, load, *, use_slots: bool = True) -> bytes:
    with _LOCK:
        item = _CACHE.get(key)
        if item and item[0] > time.monotonic():
            _CACHE.move_to_end(key)
            return item[1]
        _CACHE.pop(key, None)
        flight = _FLIGHTS.get(key)
    if flight is not None:
        return flight.result(timeout=30)
    if use_slots and not _SLOTS.acquire(timeout=1):
        raise HTTPException(503, "Dabas datu avots ir aizņemts; mēģiniet vēlreiz")
    owner = False
    try:
        with _LOCK:
            item = _CACHE.get(key)
            if item and item[0] > time.monotonic():
                _CACHE.move_to_end(key)
                return item[1]
            flight = _FLIGHTS.get(key)
            if flight is None:
                flight = Future()
                _FLIGHTS[key] = flight
                owner = True
        if not owner:
            return flight.result(timeout=30)
        try:
            data = load()
            with _LOCK:
                _CACHE[key] = (time.monotonic() + _TTL, data)
                while len(_CACHE) > 256 or sum(len(v[1]) for v in _CACHE.values()) > _CACHE_BYTES:
                    _CACHE.popitem(last=False)
            flight.set_result(data)
            return data
        except Exception as exc:
            flight.set_exception(exc)
            raise
        finally:
            with _LOCK:
                _FLIGHTS.pop(key, None)
    finally:
        if use_slots:
            _SLOTS.release()


def _kind(kind: str):
    if kind not in LAYERS:
        raise HTTPException(404, "Nezināms dabas slānis")
    return LAYERS[kind]


def _bounds(z: int, x: int, y: int):
    span = 40075016.68557849 / 2**z
    west = -20037508.342789244 + x * span
    north = 20037508.342789244 - y * span
    return west, north - span, west + span, north


def _blank():
    out = BytesIO()
    Image.new("RGBA", (256, 256)).save(out, "PNG")
    return out.getvalue()


def _tile(kind: str, z: int, x: int, y: int):
    layer, _ = _kind(kind)
    bounds = _bounds(z, x, y)
    west, south, east, north = bounds
    # Latvia's bounding box in Web Mercator, deliberately slightly generous.
    if east < 2320000 or west > 3160000 or north < 7460000 or south > 8010000:
        return _blank()
    if kind == "notableTrees" or z < _DETAIL_ZOOM[kind]:
        return _overview_tile(kind, bounds)
    local = _local_raster_tile(kind,z,x,y)
    if local is not None:
        return local
    fetched,data = _detail_metatile(kind,z,x-x%2,y-y%2)
    return _crop_detail(data,x%2,y%2)


def _representative_point(geometry):
    """Generalized polygon centre is for overview markers, never hit testing."""
    if not isinstance(geometry, dict):
        raise ValueError("Invalid overview geometry")
    if "x" in geometry and "y" in geometry:
        point = (geometry["x"], geometry["y"])
    else:
        rings = geometry.get("rings")
        if not isinstance(rings, list) or not rings or not isinstance(rings[0], list) or not rings[0]:
            raise ValueError("Invalid overview rings")
        vertices = rings[0]
        if len(vertices) > 10000:
            raise ValueError("Overview geometry exceeds budget")
        for vertex in vertices:
            if not isinstance(vertex, list) or len(vertex) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vertex):
                raise ValueError("Invalid overview vertex")
        # A bounding-box centre is stable for small, possibly simplified rings.
        point = ((min(v[0] for v in vertices) + max(v[0] for v in vertices)) / 2,
                 (min(v[1] for v in vertices) + max(v[1] for v in vertices)) / 2)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in point):
        raise ValueError("Invalid overview coordinates")
    if not (2200000 <= point[0] <= 3300000 and 7300000 <= point[1] <= 8200000):
        raise ValueError("Overview outside Latvia")
    return point


def _load_overview_points(kind, *, only_if_missing=False):
    lock = _OVERVIEW_LOCKS[kind]
    if not lock.acquire(timeout=25):
        raise HTTPException(503, "Dabas pārskats vēl tiek ielādēts")
    try:
        cached = _OVERVIEWS.get(kind)
        if only_if_missing and cached:
            return cached[1]
        layer, _ = _kind(kind)
        points, seen = [], set()
        deadline = time.monotonic() + 20
        for offset in range(0, _OVERVIEW_LIMIT, 3000):
            if time.monotonic() > deadline:
                raise ValueError("Overview source deadline exceeded")
            params = {"f": "json", "where": "1=1", "outFields": "OBJECTID",
                      "returnGeometry": "true", "outSR": 3857,
                      "maxAllowableOffset": 2500, "geometryPrecision": 0,
                      "resultRecordCount": 3000, "resultOffset": offset,
                      "orderByFields": "OBJECTID ASC"}
            if kind == "notableTrees":
                # Point geometry is already cheap. Preserve exact source positions
                # at building zoom rather than rounding them for an overview.
                params.pop("maxAllowableOffset")
                params.pop("geometryPrecision")
            raw = json.loads(_download(f"{_BASE}/{layer}/query?{urlencode(params)}"))
            features = raw.get("features") if isinstance(raw, dict) else None
            if not isinstance(features, list) or "error" in raw or len(features) > 3000:
                raise ValueError("Invalid overview response")
            for feature in features:
                object_id = feature.get("attributes", {}).get("OBJECTID")
                if isinstance(object_id, bool) or not isinstance(object_id, int) or object_id in seen:
                    raise ValueError("Unstable overview pagination")
                seen.add(object_id)
                geometry = feature.get("geometry")
                if geometry is not None:
                    if kind == "notableTrees" and (not isinstance(geometry, dict) or "x" not in geometry or "y" not in geometry):
                        raise ValueError("Tree source must contain exact point geometry")
                    points.append(_representative_point(geometry))
            if not raw.get("exceededTransferLimit"):
                result = tuple(points)
                fetched = time.time()
                _write_point_snapshot(kind, result, fetched)
                _OVERVIEWS[kind] = (time.monotonic() + _TTL, result)
                _OVERVIEW_FETCHED[kind] = fetched
                _OVERVIEW_RETRY_AFTER.pop(kind,None)
                _POINT_INDEXES.pop(kind,None)
                return result
            if not features:
                raise ValueError("Incomplete overview response")
        raise ValueError("Overview source exceeds feature budget")
    finally:
        lock.release()


def _detail_key(kind,z,x,y):
    return f"{kind}:{z}:{x}:{y}:native-v1"


def _read_detail_disk(key):
    path=_SNAPSHOT_DIR/"detail-native-v1.sqlite"
    if not path.exists():
        return None
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro",uri=True,timeout=.25)) as db:
            row=db.execute("SELECT fetched,png FROM tiles WHERE key=?",(key,)).fetchone()
        if row and math.isfinite(row[0]) and 0<=row[0]<=time.time() and len(row[1])<=_MAX_BYTES:
            with Image.open(BytesIO(row[1])) as image:
                if image.format!="PNG" or image.size!=(512,512):
                    return None
                image.verify()
            return row[0],row[1]
    except (OSError,ValueError,sqlite3.Error):
        pass
    return None


def _write_detail_disk(key,fetched,data):
    try:
        _SNAPSHOT_DIR.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(_SNAPSHOT_DIR/"detail-native-v1.sqlite",timeout=1)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.execute("CREATE TABLE IF NOT EXISTS tiles(key TEXT PRIMARY KEY,fetched REAL NOT NULL,png BLOB NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS tile_age ON tiles(fetched)")
            db.execute("INSERT OR REPLACE INTO tiles VALUES(?,?,?)",(key,fetched,data))
            count,size=db.execute("SELECT COUNT(*),COALESCE(SUM(length(png)),0) FROM tiles").fetchone()
            if count>_DETAIL_DISK_ROWS or size>_DETAIL_DISK_BYTES:
                for old,byte_count in db.execute("SELECT key,length(png) FROM tiles ORDER BY fetched").fetchall():
                    if count<=_DETAIL_DISK_ROWS and size<=_DETAIL_DISK_BYTES:
                        break
                    db.execute("DELETE FROM tiles WHERE key=?",(old,))
                    count-=1;size-=byte_count
            db.commit()
    except (OSError,sqlite3.Error):
        # Cache permissions/full disks do not invalidate a successful provider image.
        pass


def _remember_detail(key,item):
    with _DETAIL_LOCK:
        _DETAIL_CACHE[key]=item
        _DETAIL_CACHE.move_to_end(key)
        while len(_DETAIL_CACHE)>256 or sum(len(value[1]) for value in _DETAIL_CACHE.values())>_DETAIL_MEMORY_BYTES:
            _DETAIL_CACHE.popitem(last=False)


def _download_detail(kind,z,x,y):
    layer,_=_kind(kind)
    northwest=_bounds(z,x,y);southeast=_bounds(z,x+1,y+1)
    bounds=(northwest[0],southeast[1],southeast[2],northwest[3])
    # Same geographic pixel size as four independent native z tiles. No
    # resampling, zoom substitution, overview interpolation or blurry upscaling.
    params={"f":"image","bbox":",".join(map(str,bounds)),"bboxSR":3857,
            "imageSR":3857,"size":"512,512","format":"png32","transparent":"true",
            "layers":f"show:{layer}"}
    data=_download(f"{_BASE}/export?{urlencode(params)}")
    with Image.open(BytesIO(data)) as image:
        if image.format!="PNG" or image.size!=(512,512):
            raise ValueError("Invalid native detail image")
        image.verify()
    return data


def _run_detail_load(kind,z,x,y,key,future):
    try:
        data=_download_detail(kind,z,x,y)
        item=(time.time(),data)
        _write_detail_disk(key,*item)
        _remember_detail(key,item)
        with _DETAIL_LOCK:
            _DETAIL_RETRY_AFTER.pop(key,None)
        future.set_result(item)
    except Exception as exc:
        with _DETAIL_LOCK:
            _DETAIL_RETRY_AFTER[key]=time.monotonic()+60
            while len(_DETAIL_RETRY_AFTER)>512:
                _DETAIL_RETRY_AFTER.pop(next(iter(_DETAIL_RETRY_AFTER)))
        future.set_exception(exc)
    finally:
        with _DETAIL_LOCK:
            _DETAIL_FLIGHTS.pop(key,None)


def _begin_detail_load(kind,z,x,y, *, refresh=False):
    key=_detail_key(kind,z,x,y)
    with _DETAIL_LOCK:
        future=_DETAIL_FLIGHTS.get(key)
        if future is not None:
            return future
        cached=_DETAIL_CACHE.get(key)
        if cached and time.time()-cached[0]<_TTL:
            future=Future();future.set_result(cached);return future
        if _DETAIL_RETRY_AFTER.get(key,0)>time.monotonic():
            if refresh:return None
            raise HTTPException(502,"DAP kartes avots pašlaik nav pieejams")
        if len(_DETAIL_FLIGHTS)>=64:
            if refresh:return None
            raise HTTPException(503,"Dabas datu avots ir aizņemts; mēģiniet vēlreiz")
        future=_DETAIL_FLIGHTS[key]=Future()
    _DETAIL_POOL.submit(_run_detail_load,kind,z,x,y,key,future)
    return future


def _schedule_detail_refresh(kind,z,x,y):
    _begin_detail_load(kind,z,x,y,refresh=True)


def _detail_cached_item(kind,z,x,y):
    key=_detail_key(kind,z,x,y)
    with _DETAIL_LOCK:
        item=_DETAIL_CACHE.get(key)
        if item:
            _DETAIL_CACHE.move_to_end(key)
    if item is None:
        item=_read_detail_disk(key)
        if item:
            _remember_detail(key,item)
    if item and time.time()-item[0]>=_TTL:
        _schedule_detail_refresh(kind,z,x,y)
    return item


def _detail_metatile(kind,z,x,y):
    item=_detail_cached_item(kind,z,x,y)
    return item if item else _begin_detail_load(kind,z,x,y).result(timeout=30)


def _crop_detail(data,dx,dy):
    with Image.open(BytesIO(data)) as image:
        cropped=image.crop((dx*256,dy*256,(dx+1)*256,(dy+1)*256))
        out=BytesIO();cropped.save(out,"PNG")
    return out.getvalue()


def _raster_snapshot(kind, z):
    key = (kind,z)
    if key in _RASTER_SNAPSHOTS:
        return _RASTER_SNAPSHOTS[key]
    if key != ("protectedAreas",8):
        return None
    try:
        path = _SNAPSHOT_DIR / "protectedAreas-z8-v1.json"
        if path.stat().st_size > 4096:
            return None
        meta = json.loads(path.read_bytes())
        if meta.get("source") != _BASE + "/export" or meta.get("kind") != kind or meta.get("z") != z or not re.fullmatch(r"[a-f0-9]{16}",meta.get("generation","")):
            return None
        if not isinstance(meta.get("fetched_at"),(int,float)) or not math.isfinite(meta["fetched_at"]) or not 0<=meta["fetched_at"]<=time.time():
            return None
        for name in ("minX","maxX","minY","maxY"):
            if isinstance(meta.get(name),bool) or not isinstance(meta.get(name),int) or not 0<=meta[name]<2**z:
                return None
        if not 0<=meta['maxX']-meta['minX']<12 or not 0<=meta['maxY']-meta['minY']<12:
            return None
        _RASTER_SNAPSHOTS[key] = meta
        return meta
    except (OSError,ValueError,KeyError,TypeError):
        return None


def prepare_protected_raster():
    """One exact-grid official export, split into z8 tiles without resampling."""
    z=8
    tx=lambda lng:int((lng+180)/360*2**z)
    ty=lambda lat:int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**z)
    minx,maxx,miny,maxy=tx(20.8),tx(28.4),ty(58.2),ty(55.5)
    northwest=_bounds(z,minx,miny)
    southeast=_bounds(z,maxx,maxy)
    bbox=(northwest[0],southeast[1],southeast[2],northwest[3])
    width,height=(maxx-minx+1)*256,(maxy-miny+1)*256
    params={"f":"image","bbox":",".join(map(str,bbox)),"bboxSR":3857,"imageSR":3857,
            "size":f"{width},{height}","format":"png32","transparent":"true","layers":"show:4"}
    raw=_download(f"{_BASE}/export?{urlencode(params)}")
    generation=hashlib.sha256(raw).hexdigest()[:16]
    with Image.open(BytesIO(raw)) as image:
        if image.format!="PNG" or image.size!=(width,height):
            raise ValueError("Invalid national protected-area export")
        atlas=image.convert("RGBA")
    _SNAPSHOT_DIR.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix="raster-stage-",dir=_SNAPSHOT_DIR))
    try:
        for x in range(minx,maxx+1):
            for y in range(miny,maxy+1):
                left,top=(x-minx)*256,(y-miny)*256
                atlas.crop((left,top,left+256,top+256)).save(stage/f"{x}-{y}.png","PNG")
        destination=_SNAPSHOT_DIR/f"protectedAreas-z8-{generation}"
        if destination.exists():
            shutil.rmtree(stage)
        else:
            os.replace(stage,destination)
        meta={"source":_BASE+"/export","kind":"protectedAreas","z":8,"generation":generation,
              "fetched_at":time.time(),"minX":minx,"maxX":maxx,"minY":miny,"maxY":maxy,
              "tileCount":(maxx-minx+1)*(maxy-miny+1)}
        with tempfile.NamedTemporaryFile(dir=_SNAPSHOT_DIR,mode="w",delete=False) as file:
            json.dump(meta,file,separators=(",",":"))
            path=file.name
        os.replace(path,_SNAPSHOT_DIR/"protectedAreas-z8-v1.json")
        _RASTER_SNAPSHOTS[("protectedAreas",8)]=meta
        return meta
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def _schedule_raster_refresh():
    key=("protectedAreas",8)
    with _RASTER_LOCK:
        if key in _RASTER_REFRESHING or _RASTER_RETRY_AFTER.get(key,0)>time.monotonic():
            return
        _RASTER_REFRESHING.add(key)
    def refresh():
        try: prepare_protected_raster()
        except Exception:
            _RASTER_RETRY_AFTER[key]=time.monotonic()+60
        finally:
            with _RASTER_LOCK:
                _RASTER_REFRESHING.discard(key)
    threading.Thread(target=refresh,name="nature-raster-refresh",daemon=True).start()


def _local_raster_tile(kind,z,x,y):
    meta=_raster_snapshot(kind,z)
    if not meta or not (meta['minX']<=x<=meta['maxX'] and meta['minY']<=y<=meta['maxY']):
        return None
    path=_SNAPSHOT_DIR/f"protectedAreas-z8-{meta['generation']}"/f"{x}-{y}.png"
    try:
        data=path.read_bytes()
    except OSError:
        return None
    if time.time()-meta['fetched_at']>=_TTL:
        _schedule_raster_refresh()
    return data


def _overview_tile(kind, bounds):
    west, south, east, north = bounds
    width = east - west
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    colors = {"protectedAreas": (38, 113, 67, 210), "natureMonuments": (70, 120, 43, 220), "notableTrees": (34, 121, 76, 210)}
    # Rasterise each pixel location only once, keeping dense national views cheap.
    pixels = set()
    points = _overview_points(kind)
    index = _POINT_INDEXES.get(kind)
    if index is None or index[0] is not points:
        ordered = tuple(sorted(points))
        index = (points, ordered, tuple(point[0] for point in ordered))
        _POINT_INDEXES[kind] = index
    # Binary-search the tile's longitude strip instead of scanning 27k trees
    # for every tile on every zoom. Include a symbol-sized tile-edge buffer.
    pad = width * 4 / 256
    candidates = index[1][bisect_left(index[2], west-pad):bisect_right(index[2], east+pad)]
    radius = 3 if width < 20000 else 1
    for x, y in candidates:
        px, py = round((x-west)/width*256), round((north-y)/width*256)
        if -4 <= px <= 260 and -4 <= py <= 260:
            pixels.add((px, py))
    for px, py in pixels:
        color = colors[kind] if radius == 3 else (*colors[kind][:3], 135)
        draw.ellipse((px-radius, py-radius, px+radius, py+radius), fill=color,
                     outline=(255, 255, 255, 210) if radius == 3 else None)
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def nature_tile(kind: str, z: int, x: int, y: int, *, detail_override=None):
    _, minzoom = _kind(kind)
    if not minzoom <= z <= 18 or not 0 <= x < 2**z or not 0 <= y < 2**z:
        raise HTTPException(400, "Nederīga kartes flīze")
    try:
        # Overview downloads are already serialized per source. Do not occupy
        # the detail-export slots while neighbouring tiles await that snapshot.
        is_overview = kind == "notableTrees" or z < _DETAIL_ZOOM[kind]
        west,south,east,north = _bounds(z,x,y)
        if is_overview and not (east < 2320000 or west > 3160000 or north < 7460000 or south > 8010000):
            _overview_points(kind)
        raster = _raster_snapshot(kind,z) if not is_overview else None
        if raster and time.time()-raster['fetched_at']>=_TTL:
            _schedule_raster_refresh()
        detail = None
        in_latvia = not (east < 2320000 or west > 3160000 or north < 7460000 or south > 8010000)
        if not is_overview and not raster and in_latvia:
            detail = detail_override or _detail_metatile(kind,z,x-x%2,y-y%2)
        version = _OVERVIEW_FETCHED.get(kind) if is_overview else (raster['generation'] if raster else (detail[0] if detail else "blank"))
        data = _cached(f"tile:{kind}:{version}:{z}:{x}:{y}",
                       (lambda:_crop_detail(detail[1],x%2,y%2)) if detail else (lambda:_tile(kind,z,x,y)),
                       use_slots=False)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP kartes avots pašlaik nav pieejams") from exc
    status = overview_status(kind)
    headers = {"Cache-Control": "public, max-age=3600"}
    if kind == "notableTrees" or z < _DETAIL_ZOOM[kind]:
        headers["X-Data-Stale"] = str(status["stale"]).lower()
        if status["fetchedAt"] is not None:
            headers["X-Data-Fetched-At"] = str(status["fetchedAt"])
    elif raster:
        headers["X-Data-Fetched-At"] = str(raster['fetched_at'])
        headers["X-Data-Stale"] = str(time.time()-raster['fetched_at']>=_TTL).lower()
    elif detail:
        headers["X-Data-Fetched-At"] = str(detail[0])
        headers["X-Data-Stale"] = str(time.time()-detail[0]>=_TTL).lower()
    if headers.get("X-Data-Stale") == "true":
        headers["Cache-Control"] = "public, max-age=60"
    return Response(data, media_type="image/png", headers=headers)


@router.get("/{kind}/{z}/{x}/{y}.png")
async def nature_tile_route(kind: str,z: int,x: int,y: int):
    _,minzoom=_kind(kind)
    if not minzoom<=z<=18 or not 0<=x<2**z or not 0<=y<2**z:
        raise HTTPException(400,"Nederīga kartes flīze")
    loop=asyncio.get_running_loop()
    detail=None
    west,south,east,north=_bounds(z,x,y)
    inside=not (east<2320000 or west>3160000 or north<7460000 or south>8010000)
    is_detail=kind!="notableTrees" and z>=_DETAIL_ZOOM[kind]
    try:
        raster=await loop.run_in_executor(_LOCAL_POOL,_raster_snapshot,kind,z) if is_detail else None
        if is_detail and not raster and inside:
            mx,my=x-x%2,y-y%2
            detail=await loop.run_in_executor(_LOCAL_POOL,_detail_cached_item,kind,z,mx,my)
            if detail is None:
                future=_begin_detail_load(kind,z,mx,my)
                # Waiting HTTP requests use no AnyIO worker tokens. Cancellation
                # of one tile must not cancel the export its neighbours share.
                detail=await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)),30)
        return await loop.run_in_executor(_LOCAL_POOL,partial(nature_tile,kind,z,x,y,detail_override=detail))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502,"DAP kartes avots pašlaik nav pieejams") from exc


def _text(value):
    if isinstance(value, str):
        return value.strip()[:500] or None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return str(value)
    return None


def _inspection(kind: str, lng: float, lat: float):
    layer, _ = _kind(kind)
    x = lng * 20037508.342789244 / 180
    y = math.log(math.tan(math.radians(90 + lat) / 2)) * 6378137
    params = {"f": "json", "where": "1=1", "geometry": f"{x-15},{y-15},{x+15},{y+15}",
              "geometryType": "esriGeometryEnvelope", "inSR": 3857, "spatialRel": "esriSpatialRelIntersects",
              "outFields": ",".join(_FIELDS[kind]), "returnGeometry": "false", "resultRecordCount": 7}
    raw = json.loads(_download(f"{_BASE}/{layer}/query?{urlencode(params)}"))
    if "error" in raw or not isinstance(raw.get("features"), list):
        raise ValueError("Invalid provider features")
    items = []
    for feature in raw["features"][:6]:
        p = feature.get("attributes", {})
        facts = []
        for field, label, unit in [("SPECIES_LV", "Koku suga", ""), ("SITE_CODE", "Teritorijas kods", ""),
                                    ("CATEGORY", "Avota kategorija", ""), ("ATIS_DESCRIPTION", "Aizsardzība", ""),
                                    ("AREA_DOC", "Platība dokumentos", " ha"), ("HEIGHT", "Augstums", " m"),
                                    ("VOLUME", "Tilpums", " m³"), ("CIRCUMF_1_3", "Apkārtmērs no sakņu kakla (1,3 m)", " m"),
                                    ("CIRC_LAND1_3", "Apkārtmērs virs zemes (1,3 m)", " m")]:
            value = p.get(field)
            if unit and (not isinstance(value, (int, float)) or value <= 0):
                continue
            text = _text(value)
            if text:
                facts.append({"label": label, "value": text + unit})
        title = _text(p.get("NAME")) or _text(p.get("LOCALNAME")) or _text(p.get("SPECIES_LV")) or "Dabas objekts"
        items.append({"id": f"{kind}-{p.get('OBJECTID', len(items))}", "title": title, "facts": facts})
    return json.dumps({"items": items, "limited": len(raw["features"]) > 6 or bool(raw.get("exceededTransferLimit"))}, ensure_ascii=False).encode()


@router.get("/{kind}/inspect")
def nature_inspect(kind: str, lng: float = Query(..., ge=20.8, le=28.4), lat: float = Query(..., ge=55.5, le=58.2)):
    _kind(kind)
    try:
        # Exact coordinates: rounding could change which side of a boundary was clicked.
        data = _cached(f"inspect:{kind}:{lng}:{lat}", lambda: _inspection(kind, lng, lat))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "DAP dati pašlaik nav pieejami") from exc
    return Response(data, media_type="application/json", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/{kind}/status")
def nature_snapshot_status(kind: str):
    _kind(kind)
    if kind not in _OVERVIEWS:
        disk = _read_point_snapshot(kind)
        if disk:
            _OVERVIEWS[kind] = disk
    return overview_status(kind)
