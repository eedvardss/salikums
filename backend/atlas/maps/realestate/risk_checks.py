"""The single checks of the risk summary, one row each, from local stores only.

A row is "signal" when something was found, "clear" when the territory is covered and
nothing was found, and "nodata" when the source does not cover it. ``ctx`` is the
subject from ``risk_sampling.subject`` with the latitude and the cadastral encumbrances.
"""

import json
import math
import re
from functools import lru_cache

from shapely import from_wkb

from ...core.paths import RUNTIME
from ..georiga import layers as georiga_layers
from ..vector.context import FLOOD_STORES
from ..vector.context import STORE as NOISE_STORE
from ..vector.environment import store as ENVIRONMENT_STORE
from ..vector.nature import STORE as NATURE_STORE
from ..vector.planning import store as planning_store
from .risk_sampling import any_within, candidates, imported, layer_metadata, overlaps, window

_ATTRIBUTES = RUNTIME / "map-risk/protected-areas-v1.json"
_ENVIRONMENT = RUNTIME / "map-environment"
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
_HERITAGE_NAMES = {
    "7314010700": "Iekļauts UNESCO pasaules mantojuma sarakstā",
    "7314020101": "Aizsardzības zona ap kultūras pieminekli (lauku apvidū)",
    "7314020102": "Aizsardzības zona ap kultūras pieminekli (pilsētā vai ciemā)",
    "7314020201": "Individuāli noteikta aizsardzības zona ap kultūras pieminekli",
    "7314020202": "UNESCO pasaules mantojuma objekta aizsardzības zona",
}
_FLOOD_10 = "7311020400"
# Building limits from planning documents; listed among nature codes but not protection.
_PLANNING_LIMITS = "7313090100"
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


def _capitalised(text):
    return text[:1].upper() + text[1:]


def _encumbrance_source(ctx):
    date = _day(ctx["encumbrance_date"])
    return _source("VZD · kadastra apgrūtinājumi", _VZD, "CC BY 4.0", date)


def risk_part(label, state, value, date=None):
    return {"label": label, "state": state, "value": value, "date": date}


def risk_row(id, label, parts, sources, state=None, value=None, note=None):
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


def _band_label(low, high):
    return f"{low}–{high}" if high else f"{low}+"


def _noise_peak(db, kind, area):
    """(lowest dB of the loudest band reached on enough of the area, label, year), or None.

    END contours are separate, non-overlapping 5 dB bands, so the share at or above a
    band is the sum of that band and every louder one, not one polygon's share.
    """
    is_point = area.area == 0
    min_share = 0 if is_point else THRESHOLDS["noiseMinShare"]
    peak = None
    hits = [(props, share) for _id, props, share, _ in overlaps(db, area, kind)]
    for props, _share in hits:
        low = props.get("db_min")
        if low is None:
            continue
        reached = sum(s for p, s in hits if p.get("db_min") is not None and p["db_min"] >= low)
        if reached >= min_share and (peak is None or low > peak[0]):
            year = _day(props["period_end"])[:4] if props.get("period_end") else None
            peak = (low, _band_label(low, props.get("db_max")), year)
    return peak


def _noise_year(peak):
    return (peak[2] if peak else None) or "2021"


def _agglomeration_noise(day, night, covered):
    label = "Rīgas aglomerācija (visi avoti)"
    if not covered:
        return risk_part(label, "nodata", None)
    signal = bool(
        (day and day[0] >= THRESHOLDS["noiseLdenDb"])
        or (night and night[0] >= THRESHOLDS["noiseLnightDb"])
    )
    text = " · ".join(
        [
            f"Lden {day[1]} dB" if day else "Lden zem 50 dB",
            f"Lnight {night[1]} dB" if night else "Lnight zem 40 dB",
        ]
    )
    return risk_part(label, "signal" if signal else "clear", text, _noise_year(day))


def _single_source_noise(label, peak, covered, mapped_from_db):
    if not covered:
        return risk_part(label, "nodata", None)
    signal = bool(peak and peak[0] >= THRESHOLDS["noiseLdenDb"])
    return risk_part(
        label,
        "signal" if signal else "clear",
        f"Lden {peak[1]} dB" if peak else f"Lden zem {mapped_from_db} dB",
        _noise_year(peak),
    )


def check_noise(ctx):
    area, lat = ctx["geometry"], ctx["lat"]
    kinds = ("noiseRiga", "noiseRigaNight", "noiseRail", "noiseAirport")
    with NOISE_STORE.connect() as db:
        meta = {kind: layer_metadata(db, kind) for kind in kinds}
        peak = {kind: _noise_peak(db, kind, area) for kind in kinds}
        near_riga_map = any_within(db, area, THRESHOLDS["noiseCoverageM"], lat, "noiseRiga")
        near_airport_map = any_within(db, area, THRESHOLDS["airportCoverageM"], lat, "noiseAirport")
    riga_covered = (
        imported(meta["noiseRiga"]) and imported(meta["noiseRigaNight"]) and near_riga_map
    )
    airport_covered = imported(meta["noiseAirport"]) and near_airport_map
    parts = [
        _agglomeration_noise(peak["noiseRiga"], peak["noiseRigaNight"], riga_covered),
        _single_source_noise(
            "Lielākie dzelzceļi", peak["noiseRail"], imported(meta["noiseRail"]), 45
        ),
        _single_source_noise("Lidosta", peak["noiseAirport"], airport_covered, 50),
    ]
    sources = [
        _source(
            f"LVĢMC · {name}",
            meta[kind].get("catalogURL"),
            meta[kind].get("licence", "CC0-1.0"),
            "2021",
        )
        for kind, name in (
            ("noiseRiga", "Rīgas aglomerācijas trokšņa kartes"),
            ("noiseRail", "Dzelzceļu trokšņa kartes"),
            ("noiseAirport", "Lidostu trokšņa kartes"),
        )
    ]
    note = (
        f"Signāls: Lden ≥ {THRESHOLDS['noiseLdenDb']} dB vai Lnight ≥ {THRESHOLDS['noiseLnightDb']} dB, "
        f"augstākā josla, kas aptver vismaz {round(THRESHOLDS['noiseMinShare'] * 100)} % platības. "
        "Stratēģiskās trokšņa kartes (2021), nevis mērījumi."
    )
    return risk_row("noise", "Troksnis", parts, sources, note=note)


def _modelled_flood(area, lat):
    """({kind: flooded share}, whether any model covers the area, import date)."""
    shares, covered, date = {}, False, None
    for kind, store in FLOOD_STORES.items():
        with store.connect() as db:
            meta = layer_metadata(db, kind)
            if not imported(meta):
                continue
            date = date or _day(meta.get("fetchedAt"))
            hits = overlaps(db, area, kind)
            shares[kind] = sum(share for _id, _props, share, _kind in hits)
            covered = (
                covered
                or bool(hits)
                or any_within(db, area, THRESHOLDS["floodCoverageM"], lat, kind)
            )
    return shares, covered, date


def _hundred_year_flood(area, shares, covered, date):
    label = "Reizi 100 gados (1 %)"
    flooded = {k: min(v, 1.0) for k, v in shares.items() if v >= THRESHOLDS["floodMinShare"]}
    if flooded:
        names = {"floodSea": "jūras", "floodSpring": "pavasara", "floodIce": "sablīvējuma"}
        text = " · ".join(
            f"{names[kind]} plūdi" + (f" {round(share * 100)} % platības" if area.area else "")
            for kind, share in sorted(flooded.items(), key=lambda item: -item[1])
        )
        return risk_part(label, "signal", text, date)
    if covered:
        return risk_part(label, "clear", "nav konstatēts modelētajā teritorijā", date)
    return risk_part(label, "nodata", None, date)


def _ten_year_flood(ctx):
    label = "Reizi 10 gados (10 %)"
    marks = ctx["encumbrance"](lambda items: [i for i in items if i["code"] == _FLOOD_10])
    if marks is None:
        return risk_part(label, "unavailable", None)
    return risk_part(
        label,
        "signal" if marks else "clear",
        "kadastrā atzīmēta applūstoša teritorija" if marks else None,
        _day(ctx["encumbrance_date"]),
    )


def check_flood(ctx):
    area = ctx["geometry"]
    shares, covered, date = _modelled_flood(area, ctx["lat"])
    parts = [_ten_year_flood(ctx), _hundred_year_flood(area, shares, covered, date)]
    sources = [
        _source(
            "LVĢMC · plūdu draudu kartes, 3. cikls",
            "https://data.gov.lv/dati/dataset/3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes1",
            "CC BY 4.0",
            date,
        ),
        _encumbrance_source(ctx),
    ]
    note = (
        "Plūdu kartes aptver tikai modelētos upju un piekrastes posmus; ārpus tiem datu nav. "
        "Scenārijs reizi 200 gados (0,5 %) vēl nav ielādēts."
    )
    return risk_row("flood", "Plūdi", parts, sources, note=note)


@lru_cache(maxsize=4)
def _environment_records(kind, mtime):
    payload = json.loads((_ENVIRONMENT / f"{kind}-v1.json").read_bytes())
    names = {}
    for record in payload["records"]:
        names.setdefault(record["id"], record)
    return names, payload.get("fetched_at")


def _environment_names(kind):
    path = _ENVIRONMENT / f"{kind}-v1.json"
    return _environment_records(kind, path.stat().st_mtime_ns)


def _nearest_site_part(kind, part_label, nearest, date):
    """``nearest`` is (metres, source ID) of the closest listed site, or None."""
    if nearest is None or nearest[0] > THRESHOLDS["siteSearchM"]:
        return risk_part(
            part_label,
            "clear",
            f"nav konstatēts līdz {THRESHOLDS['siteSearchM'] // 1000} km",
            date,
        )
    distance, source_id = nearest
    records, _ = _environment_names(kind)
    record = records.get(source_id, {})
    address = dict(map(tuple, record.get("facts", []))).get("Adrese") or ""
    name = record.get("title") or address or source_id
    metres = f"{int(round(distance, -1) if distance >= 100 else round(distance))} m"
    if distance <= THRESHOLDS["siteDistanceM"]:
        return risk_part(part_label, "signal", f"{name} · {metres}", date)
    return risk_part(
        part_label,
        "clear",
        f"līdz {THRESHOLDS['siteDistanceM']} m nav konstatēts · tuvākā: {name}, {metres}",
        date,
    )


def _nearest_site_row(ctx, kind, label, part_label, in_scope=True):
    area, lat = ctx["geometry"], ctx["lat"]
    historical = kind == "pollutionHistorical"
    with ENVIRONMENT_STORE.connect() as db:
        meta = layer_metadata(db, kind)
        sites = candidates(db, window(area, THRESHOLDS["siteSearchM"], lat), kind)
    date = "2024-10" if historical else _day(meta.get("fetchedAt"))
    source = _source(
        meta.get("attribution", "Avots"),
        meta.get("sourceUrl"),
        "CC0-1.0" if historical else "CC BY 4.0",
        date,
    )
    note = (
        f"Signāls, ja objekts ir ne tālāk par {THRESHOLDS['siteDistanceM']} m no zemes vienības; "
        f"tuvākais meklēts līdz {THRESHOLDS['siteSearchM'] // 1000} km. "
        + (
            "Datu periods: 2024. gada oktobris."
            if historical
            else "Dati aptver tikai Rīgu (Rīgas pašvaldības klasifikācija)."
        )
    )
    if in_scope and imported(meta):
        scale = math.cos(math.radians(lat))
        nearest = min(
            ((from_wkb(raw).distance(area) * scale, source_id) for _k, source_id, raw, _p in sites),
            default=None,
        )
        part = _nearest_site_part(kind, part_label, nearest, date)
    else:
        part = risk_part(part_label, "nodata", None)
    return risk_row(kind, label, [part], [source], note=note)


def check_contamination(ctx):
    return _nearest_site_row(
        ctx,
        "pollutionHistorical",
        "Piesārņota vieta",
        "Piesārņota vai potenciāli piesārņota vieta",
    )


def check_degraded(ctx):
    return _nearest_site_row(
        ctx,
        "degradedBuildings",
        "Degradēta būve",
        "Degradēta būve (Rīga)",
        in_scope=ctx["in_riga"],
    )


def _heritage_names(items):
    return "; ".join(
        dict.fromkeys(
            _HERITAGE_NAMES.get(item["code"]) or _capitalised(item["name"]) for item in items
        )
    )


def check_heritage(ctx):
    items = ctx["encumbrance"](
        lambda rows: [
            r for r in rows if _MONUMENT.fullmatch(r["code"]) or _ZONES.fullmatch(r["code"])
        ]
    )
    sources = [_encumbrance_source(ctx)]
    if items is None:
        return risk_row(
            "heritage",
            "Kultūras mantojums",
            [risk_part("Kadastra atzīmes", "unavailable", None)],
            sources,
            note="Kadastra apgrūtinājumu dati šim novadam vēl tiek sagatavoti; mēģini vēlreiz pēc brīža.",
        )
    unesco = [i for i in items if i["code"] in _UNESCO]
    monument = [i for i in items if _MONUMENT.fullmatch(i["code"]) and i["code"] not in _UNESCO]
    zones = [i for i in items if _ZONES.fullmatch(i["code"]) and i["code"] not in _UNESCO]
    parts = [
        risk_part(
            label,
            "signal" if found else "clear",
            _heritage_names(found) or "nav konstatēts",
            _day(ctx["encumbrance_date"]),
        )
        for label, found in (
            ("Kultūras piemineklis", monument),
            ("UNESCO pasaules mantojums", unesco),
            ("Aizsardzības zona ap pieminekli", zones),
        )
    ]
    return risk_row("heritage", "Kultūras mantojums", parts, sources)


@lru_cache(maxsize=2)
def _protected_attributes(mtime):
    return json.loads(_ATTRIBUTES.read_text())


def _protected_area_names(hits):
    """Names of the overlapping protected areas, largest share first."""
    if not _ATTRIBUTES.is_file():
        return ["Īpaši aizsargājama dabas teritorija"] if hits else []
    areas = _protected_attributes(_ATTRIBUTES.stat().st_mtime_ns).get("areas", {})
    names = []
    for source_id, _props, _share, _kind in sorted(hits, key=lambda hit: -hit[2]):
        name, category, code = areas.get(source_id, [None, None, None])
        label = _CATEGORIES.get(category, "Aizsargājama teritorija")
        natura = " · Natura 2000" if code and re.fullmatch(r"LV\d{7}", code) else ""
        names.append(f"{label} „{name}”{natura}" if name else f"{label}{natura}")
    return list(dict.fromkeys(names))


def _cadastral_nature_part(ctx):
    label = "Kadastra atzīmes"
    date = _day(ctx["encumbrance_date"])
    marks = ctx["encumbrance"](lambda rows: [r for r in rows if _NATURE.fullmatch(r["code"])])
    if marks is None:
        return risk_part(label, "unavailable", None, date)
    names = dict.fromkeys(_capitalised(m["name"]) for m in marks if m["code"] != _PLANNING_LIMITS)
    return risk_part(
        label, "signal" if names else "clear", "; ".join(names) or "nav konstatēts", date
    )


def check_nature(ctx):
    with NATURE_STORE.connect() as db:
        meta = layer_metadata(db, "protectedAreas")
        hits = overlaps(db, ctx["geometry"], "protectedAreas")
    date = _day(meta.get("fetchedAt"))
    sources = [
        _source(
            "DAP · OZOLS · īpaši aizsargājamās dabas teritorijas",
            "https://ozols.gov.lv/pub",
            "publiski pieejami dati",
            date,
        ),
        _encumbrance_source(ctx),
    ]
    names = _protected_area_names(hits)
    parts = [
        risk_part(
            "Aizsargājamās teritorijas (Natura 2000, mikroliegumi)",
            "signal" if names else "clear" if imported(meta) else "nodata",
            "; ".join(names) or ("nav konstatēts" if imported(meta) else None),
            date,
        ),
        _cadastral_nature_part(ctx),
    ]
    return risk_row("nature", "Dabas aizsardzība", parts, sources)


def _riga_zone(area):
    """(title, source) of the Riga plan zone covering most of the area, or None."""
    _state, store = georiga_layers.current("rigaZoningFloors")
    if store is None:
        return None
    with store.connect() as db:
        hits = overlaps(db, area)
        if not hits:
            return None
        zone_id = max(hits, key=lambda hit: hit[2])[0]
        items = georiga_layers.detail_items(db, [zone_id]).get(zone_id, [])
        if not items:
            return None
        meta = layer_metadata(db, "rigaZoningFloors")
    modified = [s.get("resourceModified") for s in meta.get("sources") or []]
    published = next(filter(None, modified), None)
    return items[0]["title"], _source(
        "GEO RĪGA · Rīgas teritorijas plānojums",
        meta.get("sourceUrl"),
        "CC BY 4.0",
        _day(published),
    )


def _national_zone(area):
    """(title, source) of the TAPIS zone covering most of the area, or None."""
    with planning_store("zoning").connect() as db:
        hits = overlaps(db, area, "zoning")
        meta = layer_metadata(db, "zoning")
    if not hits:
        return None
    zone = max(hits, key=lambda hit: hit[2])[1]
    index = zone.get("zone_index")
    label = zone.get("category_group") or zone.get("category") or "Funkcionālais zonējums"
    return f"{index} · {label}" if index else label, _source(
        "TAPIS · funkcionālais zonējums",
        meta.get("sourceUrl"),
        "CC0-1.0",
        _day(zone.get("source_modified")) or _day(meta.get("fetchedAt")),
    )


def check_zone(ctx):
    area = ctx["geometry"]
    zone = _riga_zone(area) or _national_zone(area)
    if zone is None:
        state = "nodata"
        part = risk_part("Funkcionālais zonējums", state, None)
        source = _source("TAPIS / GEO RĪGA", "https://tapis.gov.lv", "CC0-1.0 / CC BY 4.0")
    else:
        state = "info"
        title, source = zone
        part = risk_part("Funkcionālais zonējums", state, title, source["date"])
    return risk_row("zone", "Plānotā izmantošana", [part], [source], state=state)
