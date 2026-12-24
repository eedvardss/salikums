"""Fixed BIS construction and VZD transaction queries on data.gov.lv, as map features.

Older construction cases are not proof of current works.
"""

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlencode
from urllib.request import Request

from ...core.crawler import USER_AGENT
from ..cache import no_redirect_opener
from ..tiles import LATVIA_LNGLAT
from . import index as realestate_index

_CASES_RESOURCE = "10e7b228-845e-4345-b3c7-4d1774e27b85"
_CASES_SOURCE = "https://data.gov.lv/dati/dataset/bis_04lylzfvt9f25h4divvcfq"
_OBJECTS_RESOURCE = "f41f3ee3-5040-4c65-8c80-f71495c817d9"
_OBJECTS_SOURCE = "https://data.gov.lv/dati/dataset/bis_tln9s3hrpjlnucmjip9r3g"
CONSTRUCTION_KINDS = {"reconstruction": "Pārbūve", "demolition": "Nojaukšana"}


@dataclass(frozen=True)
class _TransactionDataset:
    """One VZD sales dataset: its two CKAN resources, joined on deal and cadastral ID."""

    coordinates: str
    sales: str
    cadastral_field: str
    dataset: str
    title: str


TRANSACTIONS = {
    "apartmentTransactions": _TransactionDataset(
        coordinates="a8167c61-7aea-44a6-ad3a-97cb24b78a20",
        sales="ee3a262f-dfc2-4e87-b74b-440629ee1e31",
        cadastral_field="PregCadNr",
        dataset="darijumi-ar-telpu-grupam",
        title="Dzīvokļa darījums",
    ),
    "landTransactions": _TransactionDataset(
        coordinates="5fc55b35-8957-454d-81f1-623218d6b231",
        sales="a6ea0267-06b6-4f76-93dd-df54d13b5f95",
        cadastral_field="ParCadNr",
        dataset="darijumi-ar-zemes-vienibam",
        title="Zemes darījums",
    ),
    "houseTransactions": _TransactionDataset(
        coordinates="4c429cf3-780a-4e59-9672-c17215d75b96",
        sales="1f84c7ed-be5f-4e53-a939-fcc9ea75f008",
        cadastral_field="BuiCadNr",
        dataset="darijumi-ar-zemes-vienibam-un-buvem",
        title="Zemes un ēku darījums",
    ),
}
LAYER_KINDS = Literal[
    "newBuildings",
    "reconstruction",
    "demolition",
    "apartmentTransactions",
    "landTransactions",
    "houseTransactions",
]
_ENDPOINT = "https://data.gov.lv/dati/api/3/action/datastore_search_sql"
_LNG = "Buves_atrasanas_vieta_geografiskais_garums"
_LAT = "Buves_atrasanas_vieta_geografiskais_platums"
_FIELDS = {
    "_id": "id",
    "Buvniecibas_lietas_numurs": "caseNumber",
    "Buves_nosaukums": "title",
    "Buves_adreses_teksts": "address",
    "Buves_kadastra_apzimejums": "cadastralDesignation",
    "Planotais_buves_galvenais_lietosanas_veids": "plannedUse",
}
_MAX_BYTES = 2 * 1024 * 1024
HTTP = no_redirect_opener()


def _in_latvia(lng, lat):
    west, south, east, north = LATVIA_LNGLAT
    return west <= lng <= east and south <= lat <= north


def outside_latvia(bounds):
    west, south, east, north = bounds
    return east < 20.9 or west > 28.3 or north < 55.6 or south > 58.15


def feature_query(bounds, limit, kind="newBuildings"):
    west, south, east, north = bounds
    if kind in TRANSACTIONS:
        return _transaction_query(bounds, limit, kind)
    if kind == "newBuildings":
        fields = ", ".join(f'"{field}"' for field in (*_FIELDS, _LNG, _LAT))
        resource, condition = _CASES_RESOURCE, ""
    else:
        names = [
            f'"{field}"'
            for field in _FIELDS
            if field not in ("Buves_adreses_teksts", "Planotais_buves_galvenais_lietosanas_veids")
        ]
        fields = ", ".join(
            [
                *names,
                f'"{_LNG}"',
                f'"{_LAT}"',
                '"Buves_objekta_adreses_teksts" AS "Buves_adreses_teksts"',
                '"Buvniecibas_veids"',
            ]
        )
        resource = _OBJECTS_RESOURCE
        condition = f"AND \"Buvniecibas_veids\" = '{CONSTRUCTION_KINDS[kind]}' "
    # Every identifier is a constant and every interpolated value is validated numeric.
    return (
        f'SELECT {fields} FROM "{resource}" '
        f'WHERE "{_LNG}" BETWEEN {west:.8f} AND {east:.8f} '
        f'AND "{_LAT}" BETWEEN {south:.8f} AND {north:.8f} '
        f'{condition}ORDER BY "_id" LIMIT {limit + 1}'
    )


def transaction_scope(bounds, kind):
    west, south, east, north = bounds
    dataset = TRANSACTIONS[kind]
    # Coordinates are source text with empty values; guarded numeric casts avoid
    # lexical edge errors and never infer a point from an address.
    match = 'AND c."PregCadNr" = d."PregCadNr" ' if kind == "apartmentTransactions" else ""
    if kind == "houseTransactions":
        # The data table stores numeric IDs (loses leading zero), coordinates text.
        match = """AND LTRIM(c."BuiCadNr", '0') = d."BuiCadNr"::text """
    if kind == "landTransactions":
        match = """AND (',' || replace(d."ParCadNrList", ' ', '') || ',') LIKE ('%,' || c."ParCadNr" || ',%') """
    category = """AND d."ObjType" = 'Dz' """ if kind == "apartmentTransactions" else ""
    numeric = 'CASE WHEN c."{0}"::text ~ \'^[0-9]+([.][0-9]+)?$\' THEN c."{0}"::numeric END'
    return (
        f'FROM "{dataset.coordinates}" c JOIN "{dataset.sales}" d ON c."DeaId" = d."DeaId" {match}'
        f"WHERE {numeric.format('DdE')} BETWEEN {west:.8f} AND {east:.8f} "
        f"AND {numeric.format('DdN')} BETWEEN {south:.8f} AND {north:.8f} {category}"
    )


def _transaction_query(bounds, limit, kind):
    cad = TRANSACTIONS[kind].cadastral_field
    return (
        f'SELECT DISTINCT c."_id" AS "_id", c."{cad}" AS "cadastralDesignation", '
        'c."DdE", c."DdN", d."DeaId", d."Std", d."DeaDate", d."DeaAmount" '
        + transaction_scope(bounds, kind)
        + f'ORDER BY d."DeaDate" DESC, c."_id" LIMIT {limit + 1}'
    )


_TRANSACTION_FIELDS = (
    ("_id", "id"),
    ("DeaId", "transactionId"),
    ("Std", "address"),
    ("DeaDate", "transactionDate"),
    ("DeaAmount", "transactionAmount"),
    ("cadastralDesignation", "cadastralDesignation"),
)


def _transaction_collection(records, bounds, limit, kind):
    features = []
    west, south, east, north = bounds
    for row in records[:limit]:
        if not isinstance(row, dict):
            continue
        try:
            lng, lat = float(row.get("DdE")), float(row.get("DdN"))
        except (TypeError, ValueError):
            continue
        if not (west <= lng <= east and south <= lat <= north and _in_latvia(lng, lat)):
            continue
        props = {"title": TRANSACTIONS[kind].title}
        for field, target in _TRANSACTION_FIELDS:
            value = row.get(field)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                props[target] = str(value).strip()[:500]
        props["id"] = f"{row.get('DeaId')}-{row.get('_id')}"
        props["amountScope"] = (
            "Visa darījuma summa; darījumā var būt vairāki objekti vai domājamās daļas."
        )
        features.append(
            {
                "type": "Feature",
                "id": f"{row.get('DeaId')}-{row.get('_id')}",
                "geometry": {"type": "Point", "coordinates": [lng, lat]},
                "properties": props,
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "limited": len(records) > limit,
        "limit": limit,
        "source": {
            "name": "VZD",
            "url": "https://data.gov.lv/dati/dataset/" + TRANSACTIONS[kind].dataset,
            "licence": "CC-BY-4.0",
            "fetchedAt": datetime.now(UTC).isoformat(),
            "note": "Reģistrēti pirkuma darījumi; objekta centroīds. Summa attiecas uz visu darījumu.",
        },
    }


def fetch_sql(query, limit, timeout=8):
    request = Request(
        _ENDPOINT + "?" + urlencode({"sql": query}),
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with HTTP.open(request, timeout=timeout) as response:
        raw = response.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise ValueError("Oversized source response")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("success") is not True:
        raise ValueError("Invalid source response")
    records = data.get("result", {}).get("records")
    if not isinstance(records, list) or len(records) > limit:
        raise ValueError("Invalid source records")
    return records


def fetch_features(bounds, limit, kind="newBuildings"):
    return fetch_sql(feature_query(bounds, limit, kind), limit + 1)


def fetch_overview(kind, grid):
    records = fetch_sql(overview_query(kind, grid), _OVERVIEW_MAX + 1, timeout=20)
    return overview_collection(records, kind, grid)


# Two fixed national grids keep both remote work and payloads bounded. Aggregates
# represent source objects, not unique sales: a sale can contain several objects.
_OVERVIEW_MAX = 5000


def overview_query(kind, grid):
    dx, dy = grid
    if kind in TRANSACTIONS:
        objects = (
            'SELECT DISTINCT c."_id", c."DdE"::numeric AS lng, c."DdN"::numeric AS lat '
            + transaction_scope(LATVIA_LNGLAT, kind)
        )
    else:
        resource = _CASES_RESOURCE if kind == "newBuildings" else _OBJECTS_RESOURCE
        condition = (
            ""
            if kind == "newBuildings"
            else f" AND \"Buvniecibas_veids\" = '{CONSTRUCTION_KINDS[kind]}'"
        )
        objects = (
            f'SELECT "{_LNG}" AS lng, "{_LAT}" AS lat FROM "{resource}" '
            f'WHERE "{_LNG}" BETWEEN 20.9 AND 28.3 AND "{_LAT}" BETWEEN 55.6 AND 58.15{condition}'
        )
    return (
        f"SELECT floor(lng / {dx}) AS x, floor(lat / {dy}) AS y, count(*) AS count "
        f"FROM ({objects}) objects GROUP BY 1, 2 ORDER BY 1, 2 LIMIT {_OVERVIEW_MAX + 1}"
    )


def _overview_cell(row, grid):
    """(x, y, count, bounds) of one aggregate row; anything unexpected is refused."""
    try:
        x, y, count = (int(row[key]) for key in ("x", "y", "count"))
        if any(
            isinstance(row[key], bool) or float(row[key]) != value
            for key, value in (("x", x), ("y", y), ("count", count))
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError, OverflowError):
        raise ValueError("Invalid aggregate") from None
    dx, dy = grid
    west, south = round(x * dx, 8), round(y * dy, 8)
    east, north = round(west + dx, 8), round(south + dy, 8)
    if not 0 < count <= 100_000_000 or outside_latvia((west, south, east, north)):
        raise ValueError("Invalid aggregate")
    return x, y, count, (west, south, east, north)


def _overview_feature(x, y, count, bounds, grid):
    west, south, east, north = bounds
    dx, dy = grid
    return {
        "type": "Feature",
        "id": f"overview:{x}:{y}",
        "geometry": {
            "type": "Point",
            "coordinates": [round(west + dx / 2, 8), round(south + dy / 2, 8)],
        },
        "properties": {
            "cluster": True,
            "point_count": count,
            "count": count,
            "title": f"{count} objekti",
            "expansionZoom": 12,
            "cellWest": west,
            "cellSouth": south,
            "cellEast": east,
            "cellNorth": north,
        },
    }


def overview_collection(records, kind, grid):
    if len(records) > _OVERVIEW_MAX:
        raise ValueError("Incomplete overview")
    result = feature_collection([], LATVIA_LNGLAT, 500, kind)
    seen = set()
    total = 0
    for row in records:
        x, y, count, bounds = _overview_cell(row, grid)
        if (x, y) in seen:
            raise ValueError("Invalid aggregate")
        seen.add((x, y))
        total += count
        result["features"].append(_overview_feature(x, y, count, bounds, grid))
    result.update(
        mode="overview", aggregates=True, total=total, countScope="objects", limit=_OVERVIEW_MAX
    )
    result["source"]["note"] += (
        " Pārskatā apkopoti objekti režģa šūnās visā Latvijā; punkts rāda šūnas centru, nevis objekta adresi."
    )
    return result


def feature_collection(records, bounds, limit, kind="newBuildings"):
    if kind in TRANSACTIONS:
        return _transaction_collection(records, bounds, limit, kind)
    features = []
    west, south, east, north = bounds
    for row in records[:limit]:
        if not isinstance(row, dict):
            continue
        lng, lat = row.get(_LNG), row.get(_LAT)
        if (
            isinstance(lng, bool)
            or isinstance(lat, bool)
            or not isinstance(lng, (float, int))
            or not isinstance(lat, (float, int))
            or not (west <= lng <= east and south <= lat <= north)
            or not _in_latvia(lng, lat)
        ):
            continue
        props = {}
        for source, target in _FIELDS.items():
            value = row.get(source)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                text = str(value).strip()[:500]
                if text and text != "-":
                    props[target] = text
        if kind in CONSTRUCTION_KINDS:
            props["constructionType"] = CONSTRUCTION_KINDS[kind]
        props.setdefault("title", "Būvniecības lieta")
        features.append(
            {
                "type": "Feature",
                "id": str(row.get("_id", len(features))),
                "geometry": {"type": "Point", "coordinates": [lng, lat]},
                "properties": props,
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "limited": len(records) > limit,
        "limit": limit,
        "source": {
            "name": "BIS / BVKB",
            "url": _CASES_SOURCE if kind == "newBuildings" else _OBJECTS_SOURCE,
            "licence": "CC0-1.0",
            "fetchedAt": datetime.now(UTC).isoformat(),
            "note": "Būvniecības lietas; dati neapliecina pašreiz notiekošus būvdarbus.",
        },
    }


def _snapshot_pages(kind):
    """Keyset pages preserve all rows sharing a source-coordinate identity."""
    after = 0
    page_size = 2000
    deadline = time.monotonic() + 1200
    for _ in range(1500):
        if time.monotonic() > deadline:
            raise TimeoutError("Snapshot import deadline exceeded")
        query = feature_query(LATVIA_LNGLAT, page_size - 1, kind)
        identity = 'c."_id"' if kind in TRANSACTIONS else '"_id"'
        query = query.replace("WHERE ", f"WHERE {identity} > {after} AND ", 1)
        query = query.replace('ORDER BY d."DeaDate" DESC, c."_id"', 'ORDER BY c."_id"')
        records = fetch_sql(query, page_size, timeout=20)
        if not records:
            return
        last = max(int(row["_id"]) for row in records)
        if len(records) == page_size:
            # A joined coordinate can occur more than once. Re-read the final
            # identity in the next page rather than cutting through its matches.
            records = [row for row in records if int(row["_id"]) < last]
            if not records:
                raise ValueError("Too many matches for one source identity")
        yield feature_collection(records, LATVIA_LNGLAT, len(records), kind)["features"]
        if len(records) < page_size and last == max(int(row["_id"]) for row in records):
            return
        cursor = max(int(row["_id"]) for row in records)
        if cursor <= after:
            raise ValueError("Non-advancing source cursor")
        after = cursor
    raise ValueError("Snapshot page budget exceeded")


def build_property_snapshot(kind):
    source = feature_collection([], LATVIA_LNGLAT, 500, kind)["source"]
    return realestate_index.publish(kind, _snapshot_pages(kind), source)
