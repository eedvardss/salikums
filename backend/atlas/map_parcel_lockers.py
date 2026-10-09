"""Parcel lockers and staffed pickup points from the carriers' own public feeds.

Each carrier feed is normalised independently and kept as a last-good snapshot.
The published layer combines those snapshots; HTTP requests only serve local
files, and only ``atlas.import_parcel_lockers`` contacts the carriers.
Third-party aggregators are deliberately not a source.
"""

import hashlib
import json
import math
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .map_cache import encode_snapshot, write_atomic
from .map_mobility import now, text

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "map-parcel-lockers"
LAYER_FILE = "parcelLockers.geojson"
MANIFEST_FILE = "manifest.json"
MAX_BYTES = 20 * 1024 * 1024
LAYER_MAX_BYTES = 8 * 1024 * 1024
# A feed that suddenly shrinks this much is treated as partial, not as closures.
MIN_RETAINED_SHARE = 0.6
MAX_REJECTED_SHARE = 0.05
KINDS = ("locker", "pickupPoint", "postOffice")
KIND_LABELS = {"locker": "pakomāts", "pickupPoint": "saņemšanas punkts", "postOffice": "pasta nodaļa"}

CARRIERS = {
    "omniva": {
        "label": "Omniva",
        "url": "https://www.omniva.ee/locations.json",
        "website": "https://www.omniva.lv/",
        "usedBy": "Omniva e-veikalu moduļi (mijora/omniva-woocommerce, LOCATIONS_URL)",
        "terms": "Plūsmai nav publicētas licences vai atkalizmantošanas noteikumu; publiska, bez API atslēgas.",
    },
    "venipak": {
        "label": "Venipak",
        "url": "https://go.venipak.lt/ws/get_pickup_points?country=LV",
        "website": "https://www.venipak.lv/",
        "usedBy": "Venipak e-veikalu moduļi (ws/get_pickup_points)",
        "terms": "Plūsmai nav publicētas licences vai atkalizmantošanas noteikumu; publiska, bez API atslēgas.",
    },
    "smartposti": {
        "label": "SmartPosti",
        "url": (
            "https://delivery.plugins.itella.com/api/locations?countryCode=LV"
            "&types=SMARTPOST&types=LOCKER&types=POSTOFFICE&types=PICKUPPOINT"
        ),
        "website": "https://www.smartposti.lv/",
        "usedBy": "SmartPosti (Itella) e-veikalu moduļi (ItellaPlugins, Locations\\PickupPoints)",
        "terms": "Plūsmai nav publicētas licences vai atkalizmantošanas noteikumu; publiska, bez API atslēgas.",
    },
    "latvijasPasts": {
        "label": "Latvijas Pasts",
        "url": "https://express.pasts.lv/stationApi/index",
        "website": "https://pasts.lv/",
        "usedBy": "Latvijas Pasta pakomātu izvēle e-veikalos (express.pasts.lv/stationApi)",
        "terms": "Plūsmai nav publicētas licences vai atkalizmantošanas noteikumu; publiska, bez API atslēgas.",
    },
}
# Recorded in every manifest so the map can say what is missing and why.
EXCLUDED = {
    "dpd": "DPD Latvija: pakomātu saraksts pieejams tikai ar DPD līgumu un API piekļuves datiem.",
    "unisend": (
        "Unisend: termināļu API prasa OAuth piekļuvi (līgumklientiem). Latvijas Pasta plūsmā "
        "iekļautie Unisend partneru pakomāti rādīti ar atzīmi."
    ),
    "udrop": "uDrop: tikai vietnes iekšēja karte, nav publicētas plūsmas e-veikaliem vai noteikumu.",
    "latvijasPastsPostOffices": (
        "Latvijas Pasta nodaļas: nav publicētas e-veikalu plūsmas; mans.pasts.lv karte izmanto "
        "iekšēju lietotnes API."
    ),
}

LATVIA = (20.8, 55.6, 28.3, 58.2)
DAYS = ("P", "O", "T", "C", "Pk", "S", "Sv")
TIME = re.compile(r"^\s*(\d{1,2})[:.](\d{2})\s*$")


def clean(value, limit=300):
    return text(value)[:limit]


def point(lng, lat):
    x, y = float(lng), float(lat)
    west, south, east, north = LATVIA
    if not (math.isfinite(x) and math.isfinite(y) and west <= x <= east and south <= y <= north):
        raise ValueError("Coordinate outside Latvia")
    return round(x, 6), round(y, 6)


def postal(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return f"LV-{digits}" if len(digits) == 4 else None


def title_case(value):
    """Some feeds publish municipalities in capitals; keep mixed case as given."""
    value = clean(value, 120)
    return value.title() if value and value.upper() == value else value


def _minutes(value):
    match = TIME.match(str(value or ""))
    if not match:
        return None
    hours, minutes = int(match[1]), int(match[2])
    if hours > 24 or minutes > 59 or (hours == 24 and minutes):
        return None
    return hours * 60 + minutes


def _range(start, end):
    """One opening interval as text; ambiguous or invalid intervals are unknown."""
    a, b = _minutes(start), _minutes(end)
    if a is None or b is None or a == b:
        return None
    if a == 0 and b in (24 * 60, 23 * 60 + 59):
        return "visu diennakti"
    if b < a:
        return None
    return f"{a // 60}:{a % 60:02d}–{b // 60}:{b % 60:02d}"


def format_hours(days):
    """Group consecutive weekdays (1=P … 7=Sv) with identical hours.

    Days absent from the source stay absent: an unlisted day is unknown, not
    "closed".
    """
    known = {day: value for day, value in days.items() if value and 1 <= day <= 7}
    if not known:
        return None
    parts, day = [], 1
    while day <= 7:
        if day not in known:
            day += 1
            continue
        end = day
        while end + 1 <= 7 and known.get(end + 1) == known[day]:
            end += 1
        label = DAYS[day - 1] if end == day else f"{DAYS[day - 1]}–{DAYS[end - 1]}"
        parts.append(f"{label} {known[day]}")
        day = end + 1
    return " · ".join(parts)


def _record(carrier, ident, name, kind, address, city, postal_code, lng, lat, **extra):
    if kind not in KINDS:
        raise ValueError("Unknown location kind")
    ident, name = clean(ident, 80), clean(name, 200)
    if not ident or not name:
        raise ValueError("Missing identifier or name")
    x, y = point(lng, lat)
    record = {
        "carrier": carrier,
        "id": ident,
        "name": name,
        "kind": kind,
        "address": clean(address, 200) or None,
        "city": clean(city, 120) or None,
        "postalCode": postal_code,
        "lng": x,
        "lat": y,
        "hours": extra.pop("hours", None),
        "active": extra.pop("active", None),
    }
    record.update({key: value for key, value in extra.items() if value not in (None, "")})
    return record


def _rows(raw, path=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("Feed too large")
    data = json.loads(raw)
    for key in path or ():
        if not isinstance(data, dict) or key not in data:
            raise ValueError("Unexpected feed structure")
        data = data[key]
    if not isinstance(data, list):
        raise ValueError("Unexpected feed structure")
    if not all(isinstance(row, dict) for row in data):
        raise ValueError("Unexpected feed row")
    return data


def _require(rows, fields):
    if rows and not fields.issubset(rows[0]):
        raise ValueError("Feed schema changed: " + ", ".join(sorted(fields - set(rows[0]))))


def normalize_omniva(raw):
    rows = _rows(raw)
    _require(rows, {"ZIP", "NAME", "TYPE", "A0_NAME", "X_COORDINATE", "Y_COORDINATE"})
    records, rejected, modified = [], 0, []
    for row in rows:
        if row.get("A0_NAME") != "LV":
            continue
        try:
            kind = {"0": "locker", "1": "postOffice"}[str(row.get("TYPE"))]
            street = " ".join(filter(None, [clean(row.get("A5_NAME")), clean(row.get("A7_NAME"))]))
            levels = [clean(row.get(key)) for key in ("A3_NAME", "A2_NAME", "A1_NAME")]
            city = next(
                (v for v in levels if v and not v.endswith(("pagasts", "novads"))),
                next((v for v in levels if v), ""),
            )
            records.append(
                _record(
                    "omniva",
                    row["ZIP"],
                    row["NAME"],
                    kind,
                    street or clean(row.get("A6_NAME")),
                    city,
                    # ZIP is Omniva's location code, not a postal code.
                    None,
                    row["X_COORDINATE"],
                    row["Y_COORDINATE"],
                    hours=clean(row.get("SERVICE_HOURS")) or None,
                    note=clean(row.get("comment_lav")),
                    modifiedAt=clean(row.get("MODIFIED"), 40),
                )
            )
            if row.get("MODIFIED"):
                modified.append(row["MODIFIED"])
        except (KeyError, ValueError, TypeError):
            rejected += 1
    return records, rejected, {"updatedAt": max(modified) if modified else None}


def normalize_venipak(raw):
    rows = _rows(raw)
    _require(rows, {"id", "name", "type", "lat", "lng", "country"})
    records, rejected = [], 0
    for row in rows:
        if row.get("country") != "LV":
            continue
        try:
            kind = {3: "locker", 1: "pickupPoint"}[int(row["type"])]
            days = {}
            hours_raw = row.get("working_hours")
            for item in json.loads(hours_raw) if isinstance(hours_raw, str) and hours_raw else []:
                days[int(item["dayOfWeek"])] = _range(item.get("openTime"), item.get("closeTime"))
            records.append(
                _record(
                    "venipak",
                    row["id"],
                    clean(row.get("display_name")) or row["name"],
                    kind,
                    row.get("address"),
                    row.get("city"),
                    postal(row.get("zip")),
                    row["lng"],
                    row["lat"],
                    hours=format_hours(days),
                    note=clean(row.get("description")),
                )
            )
        except (KeyError, ValueError, TypeError):
            rejected += 1
    return records, rejected, {}


def normalize_smartposti(raw):
    data = json.loads(raw) if len(raw) <= MAX_BYTES else None
    if not isinstance(data, dict) or data.get("status") != "ok":
        raise ValueError("SmartPosti feed status not ok")
    rows = _rows(raw, ("locations",))
    _require(rows, {"id", "type", "countryCode", "location", "publicName", "address"})
    records, rejected, inactive = [], 0, 0
    types = {"LOCKER": "locker", "SMARTPOST": "locker", "POSTOFFICE": "postOffice", "PICKUPPOINT": "pickupPoint"}

    def lv(value):
        if isinstance(value, dict):
            return value.get("lv") or value.get("en") or next(iter(value.values()), None)
        return value

    for row in rows:
        if row.get("countryCode") != "LV":
            continue
        try:
            availability = str(row.get("availability") or "").upper()
            active = None if not availability else availability == "OPEN"
            if active is False:
                inactive += 1
                continue
            address = lv(row["address"]) or {}
            intervals, unclear = {}, set()
            for item in row.get("openingTimes") or []:
                day = int(item["weekday"])
                interval = _range(item.get("timeFrom"), item.get("timeTo"))
                if interval:
                    intervals.setdefault(day, []).append(interval)
                else:
                    unclear.add(day)
            # A day with a break lists both intervals; one unclear interval
            # makes that whole day unknown rather than misleadingly short.
            days = {day: ", ".join(v) for day, v in intervals.items() if day not in unclear}
            records.append(
                _record(
                    "smartposti",
                    row["id"],
                    lv(row["publicName"]),
                    types[str(row["type"]).upper()],
                    address.get("address"),
                    title_case(address.get("municipality") or address.get("postalCodeName")),
                    postal(address.get("postalCode") or row.get("postalCode")),
                    row["location"]["lon"],
                    row["location"]["lat"],
                    hours=format_hours(days),
                    active=active,
                    pupCode=clean(row.get("pupCode"), 40),
                    note=clean(lv(row.get("additionalInfo"))),
                    modifiedAt=clean(row.get("lastUpdatedAt"), 40),
                )
            )
        except (KeyError, ValueError, TypeError, AttributeError):
            rejected += 1
    return records, rejected, {"updatedAt": data.get("last_updated_at"), "inactive": inactive}


def normalize_latvijas_pasts(raw):
    rows = _rows(raw)
    _require(rows, {"code", "name", "lat", "long", "owner"})
    records, rejected = [], 0
    weekdays = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    for row in rows:
        try:
            if not str(row["code"]).startswith("LV"):
                continue
            days = {}
            for index, day in enumerate(weekdays, 1):
                value = str(row.get("working_" + day) or "")
                start, _, end = value.partition("-")
                days[index] = _range(start, end) if end else None
            owner = clean(row.get("owner"), 40)
            records.append(
                _record(
                    "latvijasPasts",
                    row["code"],
                    row["name"],
                    "locker",
                    " ".join(filter(None, [clean(row.get("street")), clean(row.get("house"))]))
                    or clean(row.get("address")),
                    row.get("city"),
                    postal(row.get("zipcode")),
                    row["long"],
                    row["lat"],
                    hours=format_hours(days),
                    note=clean(row.get("additional_information")),
                    placement={"Ārpusē": "ārpusē", "T/C telpās": "tirdzniecības centra telpās"}.get(
                        clean(row.get("location"))
                    ),
                    # The LP list includes partner lockers owned by another network.
                    owner=None if owner in ("", "LP") else owner,
                )
            )
        except (KeyError, ValueError, TypeError):
            rejected += 1
    return records, rejected, {}


NORMALIZERS = {
    "omniva": normalize_omniva,
    "venipak": normalize_venipak,
    "smartposti": normalize_smartposti,
    "latvijasPasts": normalize_latvijas_pasts,
}


def carrier_snapshot(carrier, raw, download=None, previous_count=None):
    """Validate one carrier publication; raises instead of returning a partial list."""
    records, rejected, extra = NORMALIZERS[carrier](raw)
    inactive = extra.pop("inactive", 0)
    total = len(records) + rejected
    if not records:
        raise ValueError(f"{carrier}: no Latvian locations")
    if rejected > max(2, MAX_REJECTED_SHARE * total):
        raise ValueError(f"{carrier}: {rejected} of {total} rows failed validation")
    unique, duplicates = {}, 0
    for record in records:
        existing = unique.get(record["id"])
        if existing is None:
            unique[record["id"]] = record
        elif existing == record:
            duplicates += 1
        else:
            raise ValueError(f"{carrier}: conflicting rows for id {record['id']}")
    if previous_count and len(unique) < MIN_RETAINED_SHARE * previous_count:
        raise ValueError(f"{carrier}: {len(unique)} locations, previously {previous_count}; looks partial")
    download = download or {}
    kinds = {kind: sum(r["kind"] == kind for r in unique.values()) for kind in KINDS}
    return {
        "carrier": carrier,
        "source": {
            "publisher": CARRIERS[carrier]["label"],
            "url": CARRIERS[carrier]["url"],
            "website": CARRIERS[carrier]["website"],
            "usedBy": CARRIERS[carrier]["usedBy"],
            "terms": CARRIERS[carrier]["terms"],
            "fetchedAt": download.get("fetchedAt") or now(),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            **{key: value for key, value in extra.items() if value},
            **{
                key: download[key]
                for key in ("lastModified", "etag")
                if download.get(key)
            },
        },
        "count": len(unique),
        "kinds": {kind: count for kind, count in kinds.items() if count},
        "rejected": rejected,
        "inactiveDropped": inactive,
        "duplicatesDropped": duplicates,
        "records": sorted(unique.values(), key=lambda r: r["id"]),
    }


def feature(record):
    properties = {
        "id": f"{record['carrier']}:{record['id']}",
        # ``kind`` names the map layer, as in the other GeoJSON layers.
        "kind": "parcelLockers",
        "carrier": record["carrier"],
        "sourceId": record["id"],
        "title": record["name"],
        "locationType": record["kind"],
    }
    for key in ("address", "city", "postalCode", "hours", "note", "placement", "owner"):
        if record.get(key):
            properties[key] = record[key]
    return {
        "type": "Feature",
        "id": properties["id"],
        "geometry": {"type": "Point", "coordinates": [record["lng"], record["lat"]]},
        "properties": properties,
    }


def build_layer(snapshots, statuses, built_at=None):
    """Combine per-carrier snapshots; carriers are never merged with each other."""
    features, carriers = [], {}
    for carrier in CARRIERS:
        snapshot = snapshots.get(carrier)
        if not snapshot:
            continue
        features.extend(feature(record) for record in snapshot["records"])
        carriers[carrier] = {
            "label": CARRIERS[carrier]["label"],
            "count": snapshot["count"],
            "kinds": snapshot["kinds"],
            "source": snapshot["source"],
            **statuses.get(carrier, {"status": "ok"}),
        }
    if not features:
        raise ValueError("No carrier snapshot available")
    unavailable = {
        carrier: {"label": CARRIERS[carrier]["label"], **status}
        for carrier, status in statuses.items()
        if carrier in CARRIERS and carrier not in carriers
    }
    xs = [f["geometry"]["coordinates"][0] for f in features]
    ys = [f["geometry"]["coordinates"][1] for f in features]
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "count": len(features),
            "builtAt": built_at or now(),
            "bounds": [min(xs), min(ys), max(xs), max(ys)],
            "kinds": {kind: sum(f["properties"]["locationType"] == kind for f in features) for kind in KINDS},
            "carriers": carriers,
            **({"unavailable": unavailable} if unavailable else {}),
            "excluded": EXCLUDED,
        },
    }


def snapshot_path(root, carrier):
    return Path(root) / "sources" / f"{carrier}.json"


def load_snapshot(root, carrier):
    path = snapshot_path(root, carrier)
    if not path.is_file():
        return None
    data = json.loads(path.read_bytes())
    if data.get("carrier") != carrier or not isinstance(data.get("records"), list):
        raise ValueError(f"Corrupt last-good snapshot: {carrier}")
    return data


def publish(fresh, statuses, root=ROOT, built_at=None):
    """Replace refreshed carrier snapshots, then the combined layer and manifest.

    Failed carriers keep their last-good snapshot. Everything is validated and
    encoded before the first file is replaced.
    """
    root = Path(root)
    snapshots = {carrier: load_snapshot(root, carrier) for carrier in CARRIERS}
    snapshots.update(fresh)
    layer = build_layer(snapshots, statuses, built_at)
    payloads = {
        snapshot_path(root, carrier): encode_snapshot(data, MAX_BYTES, "Carrier snapshot too large")
        for carrier, data in fresh.items()
    }
    layer_payload = encode_snapshot(layer, LAYER_MAX_BYTES, "Parcel locker layer too large")
    manifest = {**layer["metadata"], "layerSha256": hashlib.sha256(layer_payload).hexdigest()}
    manifest_payload = encode_snapshot(manifest, MAX_BYTES, "Manifest too large")
    for path, payload in payloads.items():
        write_atomic(path, payload, durable=True)
    write_atomic(root / LAYER_FILE, layer_payload, durable=True)
    write_atomic(root / MANIFEST_FILE, manifest_payload, durable=True)
    return layer


router = APIRouter(prefix="/api/v1/map/parcel-lockers", tags=["map"])


def _serve(name, media_type):
    path = ROOT / name
    if not path.is_file():
        raise HTTPException(503, "Parcel locker layer not imported")
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/parcelLockers.geojson")
def layer():
    return _serve(LAYER_FILE, "application/geo+json")


@router.get("/manifest.json")
def manifest():
    return _serve(MANIFEST_FILE, "application/json")
