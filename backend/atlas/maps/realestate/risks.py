"""One compact "risks and surroundings" summary for a clicked parcel or building.

Every check samples an already integrated local store (vector snapshots, cadastral
packets, GEO RĪGA and TAPIS layers) in parallel; nothing reaches an external service.
Each row says which of three things is true: a signal was found, the territory is
covered and nothing was found ("clear"), or the source does not cover it ("nodata").
Thresholds are fixed and listed in ``THRESHOLDS``. The card never rates property value.
"""

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from pyproj import Transformer
from shapely import from_wkb, make_valid, prepared
from shapely.errors import GEOSException
from shapely.geometry import Point
from shapely.ops import unary_union

from ...core.paths import RUNTIME
from ..georiga import layers as georiga_layers
from ..vector import cadastre
from ..vector.context import FLOOD_STORES
from ..vector.context import STORE as NOISE_STORE
from ..vector.environment import store as ENVIRONMENT_STORE
from ..vector.nature import STORE as NATURE_STORE
from ..vector.planning import store as planning_store
from . import cadastral_profile

router = APIRouter(prefix="/api/v1/map/property-risks", tags=["map"])
_TO_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True).transform
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="property-risks")
_ATTRIBUTES = RUNTIME / "map-risk/protected-areas-v1.json"
_ENVIRONMENT = RUNTIME / "map-environment"
_SLOW_SECONDS = 12

THRESHOLDS = {
    "noiseLdenDb": 55,
    "noiseLnightDb": 50,
    "noiseMinShare": 0.1,
    "floodMinShare": 0.01,
    "siteDistanceM": 100,
    "siteSearchM": 2000,
    "noiseCoverageM": 2000,
    "floodCoverageM": 3000,
    "airportCoverageM": 15000,
}
# VZD encumbrance classifier (7314...): cultural monuments, UNESCO and their protection zones.
_UNESCO = {"7314010700", "7314020202"}
_ZONES = re.compile(r"7314020\d{3}")
_MONUMENT = re.compile(r"731401\d{4}")
_NATURE = re.compile(r"7313(?:0\d|10)\d{4}")  # nature reserves, parks, micro-reserves and buffers
_FLOOD_10 = "7311020400"
_CATEGORIES = {
    "ML": "Mikroliegums",
    "DR": "Dabas rezervāts",
    "NP": "Nacionālais parks",
    "DL": "Dabas liegums",
    "DP": "Dabas parks",
    "AAA": "Aizsargājamo ainavu apvidus",
    "BR": "Biosfēras rezervāts",
    "AJT": "Aizsargājamā jūras teritorija",
    "DPie:DA": "Dabas piemineklis (alejas)",
    "DPie:ĢĢ": "Dabas piemineklis (ģeoloģiskais veidojums)",
    "DPie:DS": "Dabas piemineklis (dendroloģiskie stādījumi)",
}
_VZD = "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati"


def _source(name, url, licence, date=None):
    return {"name": name, "url": url, "licence": licence, "date": date}


def _day(value):
    return str(value)[:10] if value else None


def _part(label, state, value, date=None):
    return {"label": label, "state": state, "value": value, "date": date}


def _row(id, label, parts, sources, state=None, value=None, note=None):
    """A row's state follows its parts unless given: signal beats clear beats nodata."""
    if state is None:
        states = {p["state"] for p in parts}
        state = next(
            (s for s in ("signal", "clear", "unavailable", "nodata") if s in states),
            "nodata",
        )
        if state == "unavailable" and "clear" in states:
            state = "clear"
    return {
        "id": id,
        "label": label,
        "state": state,
        "value": value,
        "parts": parts,
        "sources": sources,
        "note": note,
    }


# --- geometry -------------------------------------------------------------------------


def _union(rows):
    return unary_union([from_wkb(row[0]) for row in rows]) if rows else None


def subject(kind, reference, lng, lat):
    """The checked area (EPSG:3857) with the parcel and building references it came from."""
    result = {
        "parcel": None,
        "building": None,
        "geometry": None,
        "point": Point(*_TO_MERCATOR(lng, lat)),
    }
    if reference:
        table = "parcels" if kind == "parcel" else "buildings"
        with cadastre.connect() as db:
            rows = db.execute(
                "SELECT geometry,properties FROM features WHERE kind=? AND reference=?",
                (table, reference),
            ).fetchall()
            if not rows:
                raise HTTPException(404, "Kadastra objekts nav atrasts.")
            result["geometry"] = _union(rows)
            if kind == "parcel":
                result["parcel"] = reference
            else:
                result["building"] = reference
                parent = json.loads(rows[0][1]).get("parcel_reference")
                result["parcel"] = parent if re.fullmatch(r"\d{11}", str(parent or "")) else None
    if result["geometry"] is None:
        result["geometry"] = result["point"]
        with cadastre.connect() as db:
            west, south, east, north = result["point"].bounds
            rows = db.execute(
                "SELECT f.reference,f.geometry FROM spatial s JOIN features f ON f.id=s.id WHERE f.kind='parcels' "
                "AND s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? LIMIT 64",
                (east, west, north, south),
            ).fetchall()
            result["parcel"] = next(
                (ref for ref, raw in rows if from_wkb(raw).covers(result["point"])), None
            )
    result["geometry"] = (
        result["geometry"] if result["geometry"].is_valid else make_valid(result["geometry"])
    )
    return result


def _window(geometry, metres, lat):
    pad = metres / math.cos(math.radians(lat))
    west, south, east, north = geometry.bounds
    return west - pad, south - pad, east + pad, north + pad


def _candidates(db, bounds, kind=None, limit=5000):
    west, south, east, north = bounds
    sql = (
        "SELECT f.kind,f.source_id,f.geometry,f.properties FROM spatial s JOIN features f ON f.id=s.id "
        "WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"
    )
    args = [east, west, north, south]
    if kind:
        sql += " AND f.kind=?"
        args.append(kind)
    return db.execute(sql + " LIMIT ?", [*args, limit]).fetchall()


def _share(geometry, area, fast):
    """Share of the checked area covered by a source polygon (1 or 0 for a point)."""
    if not fast.intersects(area):
        return 0.0
    if area.area == 0:
        return 1.0
    try:
        return geometry.intersection(area).area / area.area
    except GEOSException:
        return geometry.buffer(0).intersection(area).area / area.area


def overlaps(db, area, kind=None, bounds=None):
    """[(source_id, properties, share)] of polygons overlapping ``area``."""
    found = []
    for _kind, source_id, raw, props in _candidates(db, bounds or area.bounds, kind):
        geometry = from_wkb(raw)
        share = _share(geometry, area, prepared.prep(geometry))
        if share > 0:
            found.append((source_id, json.loads(props), share, _kind))
    return found


def _any_within(db, area, metres, lat, kind=None):
    """True when a source geometry lies within ``metres`` (ground) of ``area``.

    The spatial index only narrows candidates: a long river reach or contour has a
    bounding box far larger than the territory it models.
    """
    west, south, east, north = _window(area, metres, lat)
    sql = (
        "SELECT f.geometry FROM spatial s JOIN features f ON f.id=s.id "
        "WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?"
    )
    args = [east, west, north, south]
    if kind:
        sql += " AND f.kind=?"
        args.append(kind)
    scale = math.cos(math.radians(lat))
    return any(from_wkb(raw).distance(area) * scale <= metres for (raw,) in db.execute(sql, args))


def _layer(store_db, kind):
    row = store_db.execute("SELECT metadata FROM layers WHERE kind=?", (kind,)).fetchone()
    return json.loads(row[0]) if row else {}


def _imported(meta):
    """A layer counts only when its snapshot recorded it as completely imported."""
    return meta.get("complete") is True


# --- checks -----------------------------------------------------------------------------


def _band(props):
    low, high = props.get("db_min"), props.get("db_max")
    return low, f"{low}–{high}" if high else f"{low}+"


def _noise_peak(db, kind, area, point_only):
    """(lowest dB of the loudest band reached on enough of the area, label, date).

    END contours are separate, non-overlapping 5 dB bands, so the share at or above a
    band is the sum of that band and every louder one, not one polygon's share.
    """
    best = None
    hits = [(props, share) for _id, props, share, _ in overlaps(db, area, kind)]
    for props, _share in hits:
        low, text = _band(props)
        if low is None:
            continue
        reached = sum(s for p, s in hits if p.get("db_min") is not None and p["db_min"] >= low)
        enough = reached >= (0 if point_only else THRESHOLDS["noiseMinShare"])
        if enough and (best is None or low > best[0]):
            best = (
                low,
                text,
                _day(props.get("period_end"))[:4] if props.get("period_end") else None,
            )
    return best


def check_noise(ctx):
    area, lat, point_only = ctx["geometry"], ctx["lat"], ctx["geometry"].area == 0
    thresholds, sources = THRESHOLDS, []
    with NOISE_STORE.connect() as db:
        meta = {
            kind: _layer(db, kind)
            for kind in ("noiseRiga", "noiseRigaNight", "noiseRail", "noiseAirport")
        }
        peak = {kind: _noise_peak(db, kind, area, point_only) for kind in meta}
        covered = {
            "noiseRiga": _any_within(db, area, thresholds["noiseCoverageM"], lat, "noiseRiga"),
            "noiseAirport": _any_within(
                db, area, thresholds["airportCoverageM"], lat, "noiseAirport"
            ),
        }

    def year(kind):
        return (peak[kind][2] if peak[kind] else None) or "2021"

    def agglomeration():
        if (
            not (_imported(meta["noiseRiga"]) and _imported(meta["noiseRigaNight"]))
            or not covered["noiseRiga"]
        ):
            return _part("Rīgas aglomerācija (visi avoti)", "nodata", None)
        day, night = peak["noiseRiga"], peak["noiseRigaNight"]
        signal = bool(
            (day and day[0] >= thresholds["noiseLdenDb"])
            or (night and night[0] >= thresholds["noiseLnightDb"])
        )
        text = " · ".join(
            [f"Lden {day[1]} dB" if day else "Lden zem 50 dB"]
            + [f"Lnight {night[1]} dB" if night else "Lnight zem 40 dB"]
        )
        return _part(
            "Rīgas aglomerācija (visi avoti)",
            "signal" if signal else "clear",
            text,
            year("noiseRiga"),
        )

    def single(kind, label, floor):
        if not _imported(meta[kind]) or (kind == "noiseAirport" and not covered["noiseAirport"]):
            return _part(label, "nodata", None)
        band = peak[kind]
        signal = bool(band and band[0] >= thresholds["noiseLdenDb"])
        return _part(
            label,
            "signal" if signal else "clear",
            f"Lden {band[1]} dB" if band else f"Lden zem {floor} dB",
            year(kind),
        )

    parts = [
        agglomeration(),
        single("noiseRail", "Lielākie dzelzceļi", 45),
        single("noiseAirport", "Lidosta", 50),
    ]
    for kind, name in (
        ("noiseRiga", "Rīgas aglomerācijas trokšņa kartes"),
        ("noiseRail", "Dzelzceļu trokšņa kartes"),
        ("noiseAirport", "Lidostu trokšņa kartes"),
    ):
        sources.append(
            _source(
                f"LVĢMC · {name}",
                meta[kind].get("catalogURL"),
                meta[kind].get("licence", "CC0-1.0"),
                "2021",
            )
        )
    note = (
        f"Signāls: Lden ≥ {thresholds['noiseLdenDb']} dB vai Lnight ≥ {thresholds['noiseLnightDb']} dB, "
        f"augstākā josla, kas aptver vismaz {round(thresholds['noiseMinShare'] * 100)} % platības. "
        "Stratēģiskās trokšņa kartes (2021), nevis mērījumi."
    )
    return _row("noise", "Troksnis", parts, sources, note=note)


def check_flood(ctx):
    area, lat = ctx["geometry"], ctx["lat"]
    thresholds = THRESHOLDS
    shares, covered, date = {}, False, None
    for kind, store in FLOOD_STORES.items():
        with store.connect() as db:
            meta = _layer(db, kind)
            if not _imported(meta):
                continue
            date = date or _day(meta.get("fetchedAt"))
            hits = overlaps(db, area, kind)
            shares[kind] = sum(h[2] for h in hits)
            covered = (
                covered
                or bool(hits)
                or _any_within(db, area, thresholds["floodCoverageM"], lat, kind)
            )
    names = {"floodSea": "jūras", "floodSpring": "pavasara", "floodIce": "sablīvējuma"}
    flooded = {k: min(v, 1.0) for k, v in shares.items() if v >= thresholds["floodMinShare"]}
    if flooded:
        text = " · ".join(
            f"{names[k]} plūdi" + (f" {round(v * 100)} % platības" if area.area else "")
            for k, v in sorted(flooded.items(), key=lambda i: -i[1])
        )
        one = _part("Reizi 100 gados (1 %)", "signal", text, date)
    else:
        one = _part(
            "Reizi 100 gados (1 %)",
            "clear" if covered else "nodata",
            "nav konstatēts modelētajā teritorijā" if covered else None,
            date,
        )
    ten = ctx["encumbrance"](lambda items: [i for i in items if i["code"] == _FLOOD_10])
    ten_part = (
        _part("Reizi 10 gados (10 %)", "unavailable", None)
        if ten is None
        else _part(
            "Reizi 10 gados (10 %)",
            "signal" if ten else "clear",
            "kadastrā atzīmēta applūstoša teritorija" if ten else None,
            _day(ctx["encumbrance_date"]),
        )
    )
    parts = [ten_part, one]
    sources = [
        _source(
            "LVĢMC · plūdu draudu kartes, 3. cikls",
            "https://data.gov.lv/dati/dataset/3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes1",
            "CC BY 4.0",
            date,
        ),
        _source(
            "VZD · kadastra apgrūtinājumi",
            _VZD,
            "CC BY 4.0",
            _day(ctx["encumbrance_date"]),
        ),
    ]
    note = (
        "Plūdu kartes aptver tikai modelētos upju un piekrastes posmus; ārpus tiem datu nav. "
        "Scenārijs reizi 200 gados (0,5 %) vēl nav ielādēts."
    )
    return _row("flood", "Plūdi", parts, sources, note=note)


@lru_cache(maxsize=4)
def _names(kind, mtime):
    payload = json.loads((_ENVIRONMENT / f"{kind}-v1.json").read_bytes())
    names = {}
    for record in payload["records"]:
        names.setdefault(record["id"], record)
    return names, payload.get("fetched_at")


def _environment_names(kind):
    path = _ENVIRONMENT / f"{kind}-v1.json"
    return _names(kind, path.stat().st_mtime_ns)


def _nearest(ctx, kind, label, noun, in_scope=True):
    area, lat = ctx["geometry"], ctx["lat"]
    thresholds = THRESHOLDS
    with ENVIRONMENT_STORE.connect() as db:
        meta = _layer(db, kind)
        rows = _candidates(db, _window(area, thresholds["siteSearchM"], lat), kind)
    date = "2024-10" if kind == "pollutionHistorical" else _day(meta.get("fetchedAt"))
    source = _source(
        meta.get("attribution", "Avots"),
        meta.get("sourceUrl"),
        "CC0-1.0" if kind == "pollutionHistorical" else "CC BY 4.0",
        date,
    )
    note = (
        f"Signāls, ja objekts ir ne tālāk par {thresholds['siteDistanceM']} m no zemes vienības; "
        f"tuvākais meklēts līdz {thresholds['siteSearchM'] // 1000} km. "
        + (
            "Datu periods: 2024. gada oktobris."
            if kind == "pollutionHistorical"
            else "Dati aptver tikai Rīgu (Rīgas pašvaldības klasifikācija)."
        )
    )
    if not in_scope or not _imported(meta):
        return _row(
            kind,
            label,
            [_part(noun, "nodata", None)],
            [source],
            note=note,
        )
    scale = math.cos(math.radians(lat))
    nearest = min(
        ((from_wkb(raw).distance(area) * scale, source_id) for _k, source_id, raw, _p in rows),
        default=None,
    )
    if nearest is None or nearest[0] > thresholds["siteSearchM"]:
        part = _part(
            noun,
            "clear",
            f"nav konstatēts līdz {thresholds['siteSearchM'] // 1000} km",
            date,
        )
    else:
        distance, source_id = nearest
        names, _ = _environment_names(kind)
        record = names.get(source_id, {})
        address = dict(map(tuple, record.get("facts", []))).get("Adrese") or ""
        detail = record.get("title") or address or source_id
        metres = f"{int(round(distance, -1) if distance >= 100 else round(distance))} m"
        if distance <= thresholds["siteDistanceM"]:
            part = _part(noun, "signal", f"{detail} · {metres}", date)
        else:
            part = _part(
                noun,
                "clear",
                f"līdz {thresholds['siteDistanceM']} m nav konstatēts · tuvākā: {detail}, {metres}",
                date,
            )
    return _row(kind, label, [part], [source], note=note)


def check_contamination(ctx):
    return _nearest(
        ctx,
        "pollutionHistorical",
        "Piesārņota vieta",
        "Piesārņota vai potenciāli piesārņota vieta",
    )


def check_degraded(ctx):
    return _nearest(
        ctx,
        "degradedBuildings",
        "Degradēta būve",
        "Degradēta būve (Rīga)",
        in_scope=ctx["in_riga"],
    )


def check_heritage(ctx):
    items = ctx["encumbrance"](
        lambda rows: [
            r for r in rows if _MONUMENT.fullmatch(r["code"]) or _ZONES.fullmatch(r["code"])
        ]
    )
    date = _day(ctx["encumbrance_date"])
    sources = [_source("VZD · kadastra apgrūtinājumi", _VZD, "CC BY 4.0", date)]
    if items is None:
        return _row(
            "heritage",
            "Kultūras mantojums",
            [_part("Kadastra atzīmes", "unavailable", None)],
            sources,
            note="Kadastra apgrūtinājumu dati šim novadam vēl tiek sagatavoti; mēģini vēlreiz pēc brīža.",
        )

    def named(rows):
        short = {
            "7314010700": "Iekļauts UNESCO pasaules mantojuma sarakstā",
            "7314020101": "Aizsardzības zona ap kultūras pieminekli (lauku apvidū)",
            "7314020102": "Aizsardzības zona ap kultūras pieminekli (pilsētā vai ciemā)",
            "7314020201": "Individuāli noteikta aizsardzības zona ap kultūras pieminekli",
            "7314020202": "UNESCO pasaules mantojuma objekta aizsardzības zona",
        }
        return "; ".join(
            dict.fromkeys(
                short.get(r["code"]) or r["name"][:1].upper() + r["name"][1:] for r in rows
            )
        )

    unesco = [i for i in items if i["code"] in _UNESCO]
    monument = [i for i in items if _MONUMENT.fullmatch(i["code"]) and i["code"] not in _UNESCO]
    zones = [i for i in items if _ZONES.fullmatch(i["code"]) and i["code"] not in _UNESCO]
    parts = [
        _part(
            "Kultūras piemineklis",
            "signal" if monument else "clear",
            named(monument) or "nav konstatēts",
            date,
        ),
        _part(
            "UNESCO pasaules mantojums",
            "signal" if unesco else "clear",
            named(unesco) or "nav konstatēts",
            date,
        ),
        _part(
            "Aizsardzības zona ap pieminekli",
            "signal" if zones else "clear",
            named(zones) or "nav konstatēts",
            date,
        ),
    ]
    return _row("heritage", "Kultūras mantojums", parts, sources)


@lru_cache(maxsize=2)
def _protected(mtime):
    return json.loads(_ATTRIBUTES.read_text())


def check_nature(ctx):
    area = ctx["geometry"]
    attributes = _protected(_ATTRIBUTES.stat().st_mtime_ns) if _ATTRIBUTES.is_file() else None
    with NATURE_STORE.connect() as db:
        meta = _layer(db, "protectedAreas")
        hits = overlaps(db, area, "protectedAreas")
    date = _day(meta.get("fetchedAt"))
    sources = [
        _source(
            "DAP · OZOLS · īpaši aizsargājamās dabas teritorijas",
            "https://ozols.gov.lv/pub",
            "publiski pieejami dati",
            date,
        ),
        _source(
            "VZD · kadastra apgrūtinājumi",
            _VZD,
            "CC BY 4.0",
            _day(ctx["encumbrance_date"]),
        ),
    ]
    listed = []
    for source_id, _p, share, _k in sorted(hits, key=lambda h: -h[2]):
        name, category, code = (
            (attributes or {}).get("areas", {}).get(source_id, [None, None, None])
        )
        label = _CATEGORIES.get(category, "Aizsargājama teritorija")
        natura = " · Natura 2000" if code and re.fullmatch(r"LV\d{7}", code) else ""
        listed.append(f"{label} „{name}”{natura}" if name else f"{label}{natura}")
    if attributes is None and hits:
        listed = ["Īpaši aizsargājama dabas teritorija"]
    cadastral = ctx["encumbrance"](lambda rows: [r for r in rows if _NATURE.fullmatch(r["code"])])
    registered = (
        []
        if cadastral is None
        else [
            r["name"][:1].upper() + r["name"][1:]
            for r in cadastral
            if r["code"] not in {"7313090100"}
        ]
    )
    parts = [
        _part(
            "Aizsargājamās teritorijas (Natura 2000, mikroliegumi)",
            "signal" if listed else "clear" if _imported(meta) else "nodata",
            "; ".join(dict.fromkeys(listed)) or ("nav konstatēts" if _imported(meta) else None),
            date,
        ),
        _part(
            "Kadastra atzīmes",
            "unavailable" if cadastral is None else "signal" if registered else "clear",
            "; ".join(dict.fromkeys(registered))
            or ("nav konstatēts" if cadastral is not None else None),
            _day(ctx["encumbrance_date"]),
        ),
    ]
    return _row("nature", "Dabas aizsardzība", parts, sources)


def check_zone(ctx):
    area = ctx["geometry"]
    zone = None
    _state, store = georiga_layers.current("rigaZoningFloors")
    if store is not None:
        with store.connect() as db:
            hits = overlaps(db, area)
            if hits:
                best = max(hits, key=lambda h: h[2])
                items = georiga_layers.detail_items(db, [best[0]]).get(best[0], [])
                if items:
                    meta = _layer(db, "rigaZoningFloors")
                    published = next(
                        (
                            s.get("resourceModified")
                            for s in meta.get("sources") or []
                            if s.get("resourceModified")
                        ),
                        None,
                    )
                    zone = (
                        items[0]["title"],
                        "GEO RĪGA · Rīgas teritorijas plānojums",
                        "CC BY 4.0",
                        _day(published),
                        meta.get("sourceUrl"),
                    )
    if zone is None:
        store = planning_store("zoning")
        with store.connect() as db:
            hits = overlaps(db, area, "zoning")
            meta = _layer(db, "zoning")
        if hits:
            best = max(hits, key=lambda h: h[2])[1]
            index = best.get("zone_index")
            label = best.get("category_group") or best.get("category") or "Funkcionālais zonējums"
            zone = (
                f"{index} · {label}" if index else label,
                "TAPIS · funkcionālais zonējums",
                "CC0-1.0",
                _day(best.get("source_modified")) or _day(meta.get("fetchedAt")),
                meta.get("sourceUrl"),
            )
    if zone is None:
        return _row(
            "zone",
            "Plānotā izmantošana",
            [_part("Funkcionālais zonējums", "nodata", None)],
            [_source("TAPIS / GEO RĪGA", "https://tapis.gov.lv", "CC0-1.0 / CC BY 4.0")],
            state="nodata",
        )
    title, name, licence, date, url = zone
    return _row(
        "zone",
        "Plānotā izmantošana",
        [_part("Funkcionālais zonējums", "info", title, date)],
        [_source(name, url, licence, date)],
        state="info",
    )


# --- orchestration ---------------------------------------------------------------------


class _Encumbrances:
    """Lazy, shared cadastral profile of the parcel; None when the packet is unavailable."""

    def __init__(self, parcel):
        self.parcel = parcel
        self.date = None
        self.error = None
        self.items = None
        if parcel:
            try:
                data = cadastral_profile.profile("parcel", parcel)
                if "encumbrance" not in data["unavailable"]:
                    self.items = data["encumbrances"]
                    # profile() reads (parcel, valuation, encumbrance) in that order and
                    # appends a source per available packet, so the encumbrance source is
                    # last. Other packets may be newer; their date is not this one's.
                    self.date = data["sources"][-1].get("preparedAt") or None
            except Exception as error:  # noqa: BLE001 - reported as an unavailable source
                self.error = error

    def select(self, predicate):
        return None if self.items is None else predicate(self.items)


def risks(kind, reference, lng, lat):
    ctx = subject(kind, reference, lng, lat)
    ctx["lat"] = lat
    georiga_state = georiga_layers.current("rigaZoningFloors")[1]
    ctx["in_riga"] = bool(
        (ctx["parcel"] or ctx["building"] or "").startswith("0100")
        or (
            not reference
            and georiga_state is not None
            and _riga_point(georiga_state, ctx["geometry"])
        )
    )
    future = _POOL.submit(_Encumbrances, ctx["parcel"])
    try:
        enc = future.result(timeout=_SLOW_SECONDS)
    except FutureTimeout:
        enc = None
    ctx["encumbrance"] = (lambda pick: enc.select(pick)) if enc else (lambda pick: None)
    ctx["encumbrance_date"] = enc.date if enc else None
    checks = [
        check_heritage,
        check_noise,
        check_flood,
        check_contamination,
        check_degraded,
        check_nature,
        check_zone,
    ]
    futures = [(check, _POOL.submit(check, ctx)) for check in checks]
    rows = []
    for check, job in futures:
        try:
            rows.append(job.result(timeout=_SLOW_SECONDS))
        except Exception:  # noqa: BLE001 - one failed source must not hide the others
            name = check.__name__.removeprefix("check_")
            rows.append(
                _row(
                    name,
                    name,
                    [_part(name, "unavailable", None)],
                    [],
                    state="unavailable",
                )
            )
    counted = [r["state"] for r in rows]
    summary = {
        "signals": counted.count("signal"),
        "clear": counted.count("clear"),
        "nodata": counted.count("nodata") + counted.count("unavailable"),
    }
    return {
        "subject": {
            "kind": kind if reference else "point",
            "reference": reference,
            "parcel": ctx["parcel"],
        },
        "rows": rows,
        "summary": summary,
        "thresholds": THRESHOLDS,
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _riga_point(store, geometry):
    with store.connect() as db:
        return bool(overlaps(db, geometry))


@router.get("")
def get_risks(
    lng: float = Query(ge=20, le=29),
    lat: float = Query(ge=55, le=59),
    kind: str = Query(default="parcel", pattern="^(parcel|building)$"),
    reference: str = Query(default="", pattern=r"^(\d{11}|\d{14})?$"),
):
    if reference and len(reference) != (11 if kind == "parcel" else 14):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    return risks(kind, reference, lng, lat)
