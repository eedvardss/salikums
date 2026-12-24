"""Offline recorded-sale price grids. No estimated prices or interpolated gaps.

Run python -m atlas.maps.realestate.prices to atomically refresh the local snapshot.
Serving requests only read precomputed summaries, never call the source.
"""

import hashlib
import json
import math
import os
import sqlite3
import statistics
import time
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from functools import lru_cache
from urllib.error import URLError

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pyproj import Transformer

from ...core.paths import RUNTIME
from .import_deals import building_code
from .index import ROOT as POINT_ROOT
from .market import MARKET_RESOURCES, market_source, positive, whole_ratio, window_start
from .property_source import fetch_sql

ROOT = RUNTIME / "map-prices"
SIZES = (1000, 5000, 20000)
MINIMUM = 5
TO_METRES = Transformer.from_crs(4326, 3059, always_xy=True)
TO_GEO = Transformer.from_crs(3059, 4326, always_xy=True)
router = APIRouter(prefix="/api/v1/map/prices", tags=["map"])
FIELDS = {
    "land": [
        "ParCount",
        "ParCadNrList",
        "ParShareParts",
        "ParNrOfShares",
        "ParTotalArea",
        "PurCode",
    ],
    "house": [
        "ParCount",
        "ParShareParts",
        "ParNrOfShares",
        "BuiCount",
        "BuiShareParts",
        "BuiNrOfShares",
        "BuiTotalArea",
        "BuiUtCode",
        "BuiCadNr",
    ],
    "apartment": [
        "FlatCount",
        "PregCount",
        "PregShareParts",
        "PregNrOfShares",
        "FlatTotalArea",
        "PregCadNr",
        "ObjType",
    ],
}


def eligible(row, kind, today):
    try:
        sold = date.fromisoformat(str(row["DeaDate"])[:10])
        ident = str(row["DeaId"])
    except (ValueError, KeyError):
        return None
    amount = positive(row.get("DeaAmount"))
    if not ident.isdigit() or not amount or not window_start(today) <= sold <= today:
        return None
    if kind == "land":
        ok = row.get("ParCount") == 1 and whole_ratio(
            row.get("ParShareParts"), row.get("ParNrOfShares")
        )
        ref = str(row.get("ParCadNrList", "")).strip()
        area = positive(row.get("ParTotalArea"))
    elif kind == "house":
        ok = (
            row.get("BuiCount") == 1
            and row.get("ParCount") == 1
            and row.get("BuiUtCode") == 1110
            and whole_ratio(row.get("BuiShareParts"), row.get("BuiNrOfShares"))
            and whole_ratio(row.get("ParShareParts"), row.get("ParNrOfShares"))
        )
        ref = building_code(row.get("BuiCadNr")) or ""
        area = positive(row.get("BuiTotalArea"))
    else:
        ok = (
            row.get("ObjType") == "Dz"
            and row.get("FlatCount") == 1
            # PregCount counts non-flat premises groups sold with the flat: a bundle.
            and row.get("PregCount") == 0
            and whole_ratio(row.get("PregShareParts"), row.get("PregNrOfShares"))
        )
        ref = str(row.get("PregCadNr", "")).strip()
        area = positive(row.get("FlatTotalArea"))
    length = {"land": 11, "house": 14, "apartment": 17}[kind]
    if (
        not ok
        or not area
        or not ref.isdigit()
        or len(ref) != length
        or not math.isfinite(amount / area)
    ):
        return None
    return {
        "id": ident,
        "reference": ref,
        "date": sold.isoformat(),
        "amount": amount,
        "area": area,
        "price": amount / area,
    }


def select_sales(rows, locations, kind, today):
    sales, conflicts = {}, set()
    for row in rows:
        sale = eligible(row, kind, today)
        if not sale:
            continue
        ident = sale["id"]
        if ident in sales and sales[ident] != sale:
            conflicts.add(ident)
        sales[ident] = sale
    result = []
    for ident, sale in sales.items():
        coords = locations.get((ident, sale["reference"]), set())
        if ident in conflicts or len(coords) != 1:
            continue
        x, y = next(iter(coords))
        if not (20.9 <= x <= 28.3 and 55.6 <= y <= 58.15):
            continue
        result.append(dict(sale, coordinates=[x, y]))
    return result


def collection(sales, size, metadata):
    cells = defaultdict(list)
    for sale in sales:
        x, y = TO_METRES.transform(*sale["coordinates"])
        cells[(math.floor(x / size), math.floor(y / size))].append(sale)
    features = []
    for (x, y), group in sorted(cells.items()):
        if len(group) < MINIMUM:
            continue
        ring = [
            list(TO_GEO.transform((x + dx) * size, (y + dy) * size))
            for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1), (0, 0))
        ]
        prices = [s["price"] for s in group]
        features.append(
            {
                "type": "Feature",
                "id": f"{x}:{y}",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {
                    "median": round(statistics.median(prices), 2),
                    "count": len(group),
                    "from": min(s["date"] for s in group),
                    "to": max(s["date"] for s in group),
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": dict(metadata, cellSizeM=size, minimumSample=MINIMUM),
    }


def fetch_page(query, limit):
    for attempt in range(3):
        try:
            return fetch_sql(query, limit, timeout=60)
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def source_rows(kind, today):
    _, rid, _ = MARKET_RESOURCES[kind]
    fields = ",".join(
        '"' + f + '"' for f in ["_id", "DeaId", "DeaDate", "DeaAmount"] + FIELDS[kind]
    )
    condition = f"\"DeaDate\" >= '{window_start(today)}' AND \"DeaDate\" < '{today}'::date + interval '1 day'"

    def count():
        return int(fetch_page(f'SELECT count(*) AS n FROM "{rid}" WHERE {condition}', 1)[0]["n"])

    expected, cursor, total = count(), 0, 0
    while True:
        rows = fetch_page(
            f'SELECT {fields} FROM "{rid}" WHERE {condition} AND "_id" > {cursor} ORDER BY "_id" LIMIT 1000',
            1000,
        )
        if not rows:
            break
        new_cursor = int(rows[-1]["_id"])
        if new_cursor <= cursor or total + len(rows) > 1000000:
            raise ValueError("Invalid source pagination")
        cursor = new_cursor
        total += len(rows)
        if total % 10000 == 0:
            print(f"{kind}: {total}/{expected} source rows", flush=True)
        yield from rows
    if total != expected or count() != expected:
        raise ValueError("Source changed or incomplete download; snapshot not published")


def build(kind, today=None):
    today = today or date.today()
    layer, _, _ = MARKET_RESOURCES[kind]
    locations = defaultdict(set)
    with sqlite3.connect(f"file:{POINT_ROOT / (layer + '.sqlite')}?mode=ro", uri=True) as db:
        for payload, x, y in db.execute(
            "SELECT payload,lng,lat FROM features WHERE date >= ?", (str(window_start(today)),)
        ):
            props = json.loads(payload)["properties"]
            locations[(str(props["transactionId"]), props["cadastralDesignation"])].add(
                (round(x, 7), round(y, 7))
            )
    source = market_source(kind)
    sales = select_sales(source_rows(kind, today), locations, kind, today)
    if not sales:
        raise ValueError("No verified sales; preserve previous snapshot")
    metadata = {
        "kind": kind,
        "source": source,
        "fromDate": str(window_start(today)),
        "toDate": str(today),
        "saleCount": len(sales),
        "generatedAt": datetime.now(UTC).isoformat(),
    }
    # One file per property type keeps every resolution and its metadata atomic.
    raw = json.dumps(
        {str(size): collection(sales, size, metadata) for size in SIZES},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()
    ROOT.mkdir(parents=True, exist_ok=True)
    temp = ROOT / f"{kind}.{uuid.uuid4().hex}.tmp"
    try:
        temp.write_bytes(raw)
        os.replace(temp, ROOT / f"{kind}.json")
    finally:
        temp.unlink(missing_ok=True)
    print(f"{kind}: {len(sales)} verified sales, {len(raw)} bytes", flush=True)


@lru_cache(maxsize=9)
def read_snapshot(kind, size, version):
    result = json.loads((ROOT / f"{kind}.json").read_bytes())[str(size)]
    return json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode()


@router.get("/{kind}.json")
def price_snapshot(kind: str):
    if kind not in MARKET_RESOURCES:
        raise HTTPException(404)
    path = ROOT / f"{kind}.json"
    if not path.is_file():
        raise HTTPException(503, "Price snapshot unavailable")
    return FileResponse(
        path, media_type="application/json", headers={"Cache-Control": "public, max-age=300"}
    )


@router.get("/{kind}/{size}.json")
def prices(kind: str, size: int):
    if kind not in MARKET_RESOURCES or size not in SIZES:
        raise HTTPException(404)
    try:
        path = ROOT / f"{kind}.json"
        raw = read_snapshot(kind, size, path.stat().st_mtime_ns)
    except (FileNotFoundError, ValueError, KeyError):
        raise HTTPException(503, "Price snapshot unavailable") from None
    return Response(
        raw,
        media_type="application/geo+json",
        headers={
            "Cache-Control": "public, max-age=300",
            "ETag": '"' + hashlib.sha256(raw).hexdigest() + '"',
        },
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=list(MARKET_RESOURCES))
    args = parser.parse_args()
    for kind in [args.kind] if args.kind else MARKET_RESOURCES:
        build(kind)
