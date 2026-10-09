"""Recorded-sale timeline for one building or parcel from the local VZD snapshot.

Each VZD deal ID is listed once, even when the source repeats it for every
building, flat or premises group in a bundled sale. Price per m² is shown only
for a single whole object; the building median uses those sales only.
Buyer/seller fields are the publisher's legal status and kind, never identities.
"""

import json
import math
import re
import sqlite3
import statistics
from contextlib import closing
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response

from .import_property_deals import SCHEMA_VERSION, SNAPSHOT
from .map_market import _start

router = APIRouter(prefix="/api/v1/map/property-deals", tags=["map"])
MAX_DEALS = 200
MINIMUM_MEDIAN = 3
_KINDS = {"building": ("apartment", "house"), "parcel": ("land", "house")}
_DATASET_NAMES = {
    "apartment": "Darījumi ar telpu grupām",
    "house": "Darījumi ar zemes vienībām un būvēm",
    "land": "Darījumi ar zemes vienībām",
}
_OBJECTS = {
    "Dz": "Dzīvoklis",
    "T": "Telpu grupa",
    "Z": "Zeme",
    "ZE": "Zeme un ēkas",
    "E": "Ēkas",
    "IB": "Inženierbūves",
    "EIB": "Ēkas un inženierbūves",
    "ZEIB": "Zeme, ēkas un inženierbūves",
    "ZIB": "Zeme un inženierbūves",
}


def _whole(share):
    return not share or share[0] == share[1]


def _fraction(share):
    return None if _whole(share) else f"{share[0]}/{share[1]}"


def _plural(count, one, many):
    return f"{count} {one if count % 10 == 1 and count % 100 != 11 else many}"


def _party(value, labels):
    if not value:
        return None
    count, kind, kinds = value
    kind = labels.get(kind) or ""
    # "Fiziskā(s) persona(s)" is the publisher's singular/plural form.
    kind = (
        kind.replace("(s)", "")
        if (count or 1) <= 1
        else kind.replace("(", "").replace(")", "")
    )
    return {
        "count": count,
        "type": kind or None,
        "kinds": [
            {"label": labels[label], "count": n}
            for label, n in kinds
            if label in labels
        ],
    }


def _unit_label(address, unit, single, flat):
    # The deal address names the flat only when the deal has one object;
    # bundles share one property address, so use the cadastral group number.
    match = re.search(r" - ([^,]{1,12}),", address or "") if single and flat else None
    return f"Dz. {match.group(1)}" if match else f"Telpu grupa {int(unit[-3:])}"


def _object(row, data, labels, single):
    kind = row["kind"]
    item = {
        "type": labels.get(data.get("use")) if kind != "land" else "Zeme",
        "areaM2": data.get("area"),
    }
    if kind == "apartment":
        floor = data.get("floor")
        item.update(
            reference=row["unit"],
            label=_unit_label(
                row["address"], row["unit"], single, row["object"] == "Dz"
            ),
            type="Dzīvoklis"
            if row["object"] == "Dz"
            else ("Telpu grupa · " + item["type"] if item["type"] else "Telpu grupa"),
            rooms=data.get("rooms") or None,
            share=_fraction(data.get("unitShare")),
            floor=None
            if not floor
            else str(floor[0])
            if floor[0] == floor[1]
            else f"{floor[0]}–{floor[1]}",
        )
        if data.get("landShare") or data.get("landArea"):
            item["land"] = {
                "share": _fraction(data.get("landShare")),
                "areaM2": data.get("landArea"),
            }
    elif kind == "house":
        item.update(
            reference=row["building"],
            label="Ēka",
            floors=data.get("floors"),
            share=_fraction(data.get("buildingShare")),
        )
    else:
        item.update(
            reference=None,
            label="Zeme",
            areaM2=data.get("landArea"),
            share=_fraction(data.get("landShare")),
        )
    return {key: value for key, value in item.items() if value is not None}


def _composition(kind, data, rows_in_source):
    """Every object in the whole deal, not only those at the clicked property."""
    if kind == "apartment":
        flats, groups = data.get("flats") or 0, data.get("groups") or 0
        total = max(flats + groups, rows_in_source)
        return total, _plural(total, "objekts", "objekti") if total > 1 else None
    parcels, buildings = data.get("parcelCount") or 0, data.get("buildings") or 0
    parts = []
    if parcels:
        parts.append(_plural(parcels, "zemes vienība", "zemes vienības"))
    if buildings:
        parts.append(_plural(buildings, "būve", "būves"))
    total = parcels + buildings
    return total, " · ".join(parts) if total > 1 else None


def _price(kind, data, total):
    if total != 1 or not math.isfinite(data.get("amount") or math.nan):
        return None
    if (
        kind == "apartment"
        and _whole(data.get("unitShare"))
        or kind == "house"
        and _whole(data.get("buildingShare"))
        and _whole(data.get("landShare"))
    ):
        area = data.get("area")
    elif kind == "land" and _whole(data.get("landShare")):
        area = data.get("landArea")
    else:
        return None
    return round(data["amount"] / area, 2) if area else None


def _source_counts(db, deals):
    counts = {}
    deals = sorted(deals)
    for start in range(0, len(deals), 500):
        chunk = deals[start : start + 500]
        sql = f"SELECT kind,deal,count(DISTINCT coalesce(unit,building,id)) FROM deals WHERE deal IN ({','.join('?' * len(chunk))}) GROUP BY kind,deal"
        counts.update({(kind, deal): n for kind, deal, n in db.execute(sql, chunk)})
    return counts


def _median(deals, since=None):
    prices = [
        deal["priceM2"]
        for deal in deals
        if deal.get("priceM2") and (since is None or deal["date"] >= since)
    ]
    return {
        "count": len(prices),
        "medianPriceM2": round(statistics.median(prices), 2)
        if len(prices) >= MINIMUM_MEDIAN
        else None,
    }


def timeline_from(db, kind, reference, unit=None, today=None):
    today = today or date.today()
    row = db.execute("SELECT value FROM metadata WHERE key='snapshot'").fetchone()
    snapshot = json.loads(row[0]) if row else {}
    if snapshot.get("schema_version") != SCHEMA_VERSION:
        raise HTTPException(503, "Darījumu vēsture vēl nav sagatavota.")
    db.row_factory = sqlite3.Row
    kinds = _KINDS[kind]
    rows = db.execute(
        f"""SELECT d.* FROM links l JOIN deals d ON d.id=l.row
        WHERE l.ref=? AND d.kind IN ({",".join("?" * len(kinds))}) ORDER BY d.date DESC, d.deal DESC, d.id""",
        (("b:" if kind == "building" else "p:") + reference, *kinds),
    ).fetchall()
    labels = dict(db.execute("SELECT id,text FROM labels").fetchall()) if rows else {}
    counts = _source_counts(db, {row["deal"] for row in rows})
    groups = {}
    for row in rows:
        data = json.loads(row["data"])
        # A repeated ID with a different date or amount is kept apart, not merged.
        key = (row["deal"], row["date"], row["amount"])
        group = groups.setdefault(key, {"rows": [], "seen": set()})
        identity = (row["kind"], row["unit"] or row["building"] or "land")
        if identity not in group["seen"]:
            group["seen"].add(identity)
            group["rows"].append((row, data))
    deals = []
    for (ident, sold, amount), group in groups.items():
        first, data = group["rows"][0]
        total, composition = max(
            (
                _composition(row["kind"], data, counts.get((row["kind"], ident), 1))
                for row, data in group["rows"]
            ),
            key=lambda item: item[0],
        )
        deals.append(
            {
                "id": str(ident),
                "date": sold,
                "amount": amount,
                "address": first["address"],
                "kind": first["kind"],
                "propertyType": _OBJECTS.get(first["object"] or ""),
                "objectCount": total,
                "composition": composition,
                "priceM2": _price(first["kind"], {**data, "amount": amount}, total)
                if len(group["rows"]) == 1
                else None,
                "objects": [
                    _object(row, data, labels, total == 1)
                    for row, data in group["rows"]
                ],
                "seller": _party(data.get("seller"), labels),
                "buyer": _party(data.get("buyer"), labels),
            }
        )
    # Residential flats have the comparable €/m²; otherwise any single whole object.
    flats = [deal for deal in deals if deal["propertyType"] == "Dzīvoklis"]
    basis = flats or deals
    since = _start(today).isoformat()
    units = {}
    for deal in deals:
        for item in deal["objects"]:
            if deal["kind"] == "apartment":
                entry = units.setdefault(
                    item["reference"],
                    {
                        "reference": item["reference"],
                        "label": item["label"],
                        "count": 0,
                    },
                )
                entry["count"] += 1
                if item["label"].startswith("Dz."):
                    entry["label"] = item["label"]
    if unit:
        deals = [
            deal
            for deal in deals
            if any(item.get("reference") == unit for item in deal["objects"])
        ]
    sources = {resource["kind"]: resource for resource in snapshot.get("resources", [])}
    return {
        "kind": kind,
        "reference": reference,
        "unit": unit,
        "count": len(deals),
        "limited": len(deals) > MAX_DEALS,
        "deals": deals[:MAX_DEALS],
        "units": sorted(
            units.values(),
            key=lambda entry: (
                not entry["label"].startswith("Dz."),
                _natural(entry["label"]),
                entry["reference"],
            ),
        ),
        "summary": {
            "basis": "flats" if flats else "all",
            "recent": {"from": since, **_median(basis, since)},
            "all": _median(basis),
        },
        "source": {
            "publisher": "Valsts zemes dienests",
            "licence": "CC BY 4.0",
            "importedAt": snapshot.get("imported_at"),
            "datasets": [
                {
                    "name": _DATASET_NAMES[name],
                    "url": sources[name]["dataset"],
                    "modifiedAt": sources[name]["source_modified_at"],
                    "from": sources[name]["from"],
                    "to": sources[name]["to"],
                }
                for name in kinds
                if name in sources
            ],
        },
    }


def _natural(label):
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", label)]


def timeline(kind, reference, unit=None, path=None):
    if (
        kind not in _KINDS
        or not re.fullmatch(
            r"\d{14}" if kind == "building" else r"\d{11}", reference or ""
        )
        or (
            unit
            and (kind != "building" or not re.fullmatch(reference + r"\d{3}", unit))
        )
    ):
        raise HTTPException(422, "Nederīgs kadastra apzīmējums.")
    path = path or SNAPSHOT
    try:
        with closing(
            sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        ) as db:
            return timeline_from(db, kind, reference, unit or None)
    except (sqlite3.Error, ValueError, KeyError):
        raise HTTPException(503, "Darījumu vēsture vēl nav sagatavota.") from None


@router.get("/{kind}/{reference}")
def get_timeline(
    kind: Literal["building", "parcel"],
    reference: str,
    response: Response,
    unit: str = Query("", max_length=17),
):
    response.headers["Cache-Control"] = "public, max-age=3600"
    return timeline(kind, reference, unit)
