"""Resumable, bounded official TAPIS WFS imports; publish only complete layers.

PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.vector.import_planning
The staging database is not served. A failed import leaves its last complete
published database untouched. Public geometry/classification fields only.
"""

import argparse
import json
import math
import sqlite3
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from urllib.parse import urlencode
from urllib.request import Request

from shapely import from_wkb, make_valid, to_wkb
from shapely.geometry import shape

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import no_redirect_opener, write_json_atomic
from ..tiles import country_tiles
from .cadastre import polygonal_parts
from .store import VectorStore, publish_snapshot

ROOT = RUNTIME / "planning-vectors"
SOURCE = (
    "https://geo-dpps.viss.gov.lv/api/DPPSPackage/client/Teritorija_454_4DUoZx/"
    "e4ab2161-88bf-4f35-85b8-f1ca8dd5ebb3"
)
CATALOG = (
    "https://data.gov.lv/dati/dataset/"
    "teritorijas-attstbas-plnoanas-informcijas-sistmas-tapis-eotelpiskie-dati-wfs"
)
LAYERS = {
    "riskZones": ("riska_teritorijas", None, "tapis_id"),
    "localPlans": ("speka_esosu_planojumu_teritorijas", "kods='40603'", "dok_id"),
    "detailedPlans": ("speka_esosu_planojumu_teritorijas", "kods='40605'", "dok_id"),
    "specialConditions": ("teritorijas_ar_ipasiem_noteikumiem", None, "tapis_id"),
    "restrictions": ("apgrutinatas_teritorijas", None, "tapis_id"),
    "zoning": ("funkcionalais_zonejums", None, "tapis_id"),
}
# Exact fill colors from official GetStyles/funkcionalais_zonejums, 2026-10-01.
ZONE_COLORS = {
    "10101": "#FFF591",
    "10102": "#FFD77D",
    "10103": "#D7A087",
    "10104": "#FF7382",
    "10105": "#CD649B",
    "10106": "#C39BD7",
    "10107": "#E1E1E1",
    "10108": "#C8C8C8",
    "10109": "#AAFF2D",
    "10110": "#D2E6B4",
    "10111": "#FFFFE1",
    "10112": "#CDEBFF",
}
PAGE_SIZE = 1000
MAX_PAGE_BYTES = 64 * 1024 * 1024
MAX_FEATURES = 1_000_000
PREPARED_MAX_ZOOM = 10
PREPARED_BOUNDS = (20.8, 55.5, 28.4, 58.2)
HTTP = no_redirect_opener("Unexpected source redirect")
_FETCH_SLOTS = threading.BoundedSemaphore(4)


def layer_store(kind, root=None):
    root = ROOT if root is None else root
    return VectorStore(root / f"{kind}.sqlite", [kind], f"/api/v1/map/planning/vector/{kind}")


def fetch(params):
    request = Request(SOURCE + "?" + urlencode(params), headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with _FETCH_SLOTS, HTTP.open(request, timeout=60) as response:
                data = response.read(MAX_PAGE_BYTES + 1)
            if len(data) > MAX_PAGE_BYTES:
                raise ValueError("Source page exceeds 64 MiB budget")
            return data
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def params_for(kind):
    layer, cql, _ = LAYERS[kind]
    params = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": layer}
    if cql:
        params["CQL_FILTER"] = cql
    return params


def source_count(kind):
    raw = fetch({**params_for(kind), "RESULTTYPE": "hits"})
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unsafe XML")
    count = int(ET.fromstring(raw).attrib["numberMatched"])
    if not 0 < count <= MAX_FEATURES:
        raise ValueError("Unexpected source count")
    return count


def page(kind, offset):
    sort = LAYERS[kind][2]
    plans = kind in ("localPlans", "detailedPlans")
    fields = ["the_geom" if plans else "geom", sort, "kods", "dok_id", "ped_izmain"]
    if not plans:
        fields += ["veids"]
    if kind in ("zoning", "specialConditions", "restrictions"):
        fields += ["grupa_nos", "grupa_kods"]
    if kind in ("zoning", "specialConditions"):
        fields += ["indekss"]
    params = params_for(kind)
    params.update(
        COUNT=PAGE_SIZE,
        STARTINDEX=offset,
        OUTPUTFORMAT="application/json",
        SRSNAME="EPSG:3857",
        SORTBY=sort + " A",
        PROPERTYNAME=",".join(dict.fromkeys(fields)),
    )
    raw = json.loads(fetch(params))
    features = raw.get("features")
    if (
        raw.get("type") != "FeatureCollection"
        or not isinstance(features, list)
        or len(features) > PAGE_SIZE
    ):
        raise ValueError("Invalid WFS feature collection")
    return features


def parse_feature(kind, feature):
    layer, _, sort = LAYERS[kind]
    source_id = feature.get("id")
    if (
        not isinstance(source_id, str)
        or not source_id.startswith(layer + ".")
        or len(source_id) > 200
    ):
        raise ValueError("Invalid source identity")
    source = feature.get("properties", {})
    ordinal = source.get(sort)
    if isinstance(ordinal, bool) or not isinstance(ordinal, int):
        raise ValueError("Invalid ordered source identity")
    geom, repaired = _repaired_geometry(_checked_geometry(feature["geometry"]))
    return source_id, ordinal, geom, _feature_properties(kind, source), repaired


def _checked_geometry(geometry):
    """Shape a WFS geometry, refusing non-polygons and coordinates outside Latvia's Mercator box."""
    geom = shape(geometry)
    if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty:
        raise ValueError("Source geometry is not polygonal")
    if not all(math.isfinite(v) for v in geom.bounds):
        raise ValueError("Nonfinite source geometry")
    west, south, east, north = geom.bounds
    if not (1_500_000 <= west <= east <= 4_000_000 and 6_000_000 <= south <= north <= 10_000_000):
        raise ValueError("Source coordinates outside expected Mercator coverage")
    return geom


def _repaired_geometry(geom):
    """Return (geometry, repaired) where repaired is 0 valid, 1 repaired, 2 unrepairable."""
    if geom.is_valid:
        return geom, 0
    valid = polygonal_parts(make_valid(geom))
    if valid is None or valid.is_empty:
        # Retain the original record in the source archive. A zero-area
        # degenerate polygon cannot honestly be turned into a visible area.
        return geom, 2
    return valid, 1


def _feature_properties(kind, source):
    properties = {
        "code": str(source.get("kods", "")),
        "plan_id": source.get("dok_id"),
        "source_modified": source.get("ped_izmain"),
        "kind": kind,
    }
    for field, target in [
        ("veids", "category"),
        ("grupa_nos", "category_group"),
        ("indekss", "zone_index"),
    ]:
        if isinstance(source.get(field), str):
            properties[target] = source[field][:500]
    if kind == "zoning" and str(source.get("grupa_kods")) in ZONE_COLORS:
        properties["color"] = ZONE_COLORS[str(source["grupa_kods"])]
        properties["category_code"] = str(source["grupa_kods"])
    return {key: value for key, value in properties.items() if value is not None}


def warm_layer(kind, root=None):
    root = ROOT if root is None else root
    store = layer_store(kind, root)
    generation = store.manifest()["generation"]
    count = 0
    for z in range(4, PREPARED_MAX_ZOOM + 1):
        for tile in country_tiles(PREPARED_BOUNDS, z, z):
            store.persist_prepared(generation, *tile)
            count += 1
        print(json.dumps({"kind": kind, "preparedZoom": z, "preparedTiles": count}), flush=True)
    write_json_atomic(
        root / f"{kind}.ready.json",
        {
            "generation": generation,
            "complete": True,
            "tiles": count,
            "minzoom": 4,
            "maxzoom": PREPARED_MAX_ZOOM,
        },
    )
    return count


def _open_stage(stage, kind, count):
    """Resumable staging DB; refuses to resume across a changed source count."""
    db = sqlite3.connect(stage)
    db.execute("PRAGMA journal_mode=WAL")
    # Committed pages survive process crashes; a power loss only refetches a page.
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS source(id TEXT PRIMARY KEY,ordinal INTEGER UNIQUE NOT NULL,"
        "geometry BLOB NOT NULL,properties TEXT NOT NULL,repaired INTEGER NOT NULL)"
    )
    metadata = dict(db.execute("SELECT key,value FROM metadata"))
    expected = {"source": SOURCE, "kind": kind, "source_count": str(count), "version": "1"}
    if metadata and any(metadata.get(key) != value for key, value in expected.items()):
        db.close()
        raise ValueError(
            f"{kind}: source count/config changed; remove staging database before restarting"
        )
    if not metadata:
        metadata = {**expected, "started_at": datetime.now(UTC).isoformat()}
        db.executemany("INSERT INTO metadata VALUES(?,?)", metadata.items())
        db.commit()
    return db, metadata


def _download_pages(db, kind, count):
    offset = db.execute("SELECT count(*) FROM source").fetchone()[0]
    last = db.execute("SELECT max(ordinal) FROM source").fetchone()[0]
    with ThreadPoolExecutor(max_workers=4) as pages:
        while offset < count:
            offsets = list(range(offset, min(offset + 4 * PAGE_SIZE, count), PAGE_SIZE))
            batch = [pages.submit(page, kind, start) for start in offsets]
            for start, future in zip(offsets, batch, strict=True):
                features = future.result()
                if len(features) != min(PAGE_SIZE, count - start):
                    raise ValueError("Source pagination incomplete or changed")
                rows = []
                for feature in features:
                    sid, ordinal, geom, props, repaired = parse_feature(kind, feature)
                    if last is not None and ordinal <= last:
                        raise ValueError("Source pagination is not strictly ordered")
                    last = ordinal
                    rows.append(
                        (
                            sid,
                            ordinal,
                            to_wkb(geom),
                            json.dumps(props, ensure_ascii=False),
                            int(repaired),
                        )
                    )
                with db:
                    db.executemany("INSERT INTO source VALUES(?,?,?,?,?)", rows)
                offset += len(features)
                print(json.dumps({"kind": kind, "imported": offset, "expected": count}), flush=True)
    return offset


def import_layer(kind, refresh=False):
    ROOT.mkdir(parents=True, exist_ok=True)
    target = ROOT / f"{kind}.sqlite"
    if target.exists() and not refresh:
        current = layer_store(kind).manifest()
        if current.get("complete"):
            print(json.dumps({"kind": kind, "status": "already-complete"}), flush=True)
            warm_layer(kind)
            return current
    count = source_count(kind)
    stage = ROOT / f"{kind}.staging.sqlite"
    db, metadata = _open_stage(stage, kind, count)
    try:
        offset = _download_pages(db, kind, count)
        if source_count(kind) != count:
            raise ValueError("Source count changed during import; not publishing")
        repaired = db.execute("SELECT count(*) FROM source WHERE repaired=1").fetchone()[0]
        omitted = db.execute("SELECT count(*) FROM source WHERE repaired=2").fetchone()[0]

        def features():
            rows = db.execute(
                "SELECT id,geometry,properties FROM source WHERE repaired<>2 ORDER BY ordinal"
            )
            for sid, raw, props in rows:
                yield {
                    "kind": kind,
                    "source_id": sid,
                    "geometry": from_wkb(raw),
                    "properties": json.loads(props),
                }

        meta = {
            kind: {
                "complete": True,
                "sourceUrl": CATALOG,
                "downloadUrl": SOURCE,
                "licence": "CC0-1.0",
                "sourceCount": count,
                "featureCount": offset - omitted,
                "sourceRecordCount": offset,
                "omittedGeometryCount": omitted,
                "repairedGeometryCount": repaired,
                "fetchedAt": datetime.now(UTC).isoformat(),
                "retrievalStartedAt": metadata["started_at"],
                "geometryType": "polygon",
                "attribution": "TAPIS / ĢeoLatvija · CC0",
            }
        }
        # Prepare the replacement completely before touching the active snapshot.
        # Failed imports/encoding/disk writes keep the old complete map available.
        candidate_root = ROOT / ".prepared" / kind
        candidate_root.mkdir(parents=True, exist_ok=True)
        candidate = candidate_root / f"{kind}.sqlite"
        result = publish_snapshot(candidate, meta, features())
        warm_layer(kind, root=candidate_root)
        ready_path = candidate_root / f"{kind}.ready.json"
        generation = json.loads(ready_path.read_text())["generation"]
        destination = ROOT / f"{kind}-tiles" / generation
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            (candidate_root / f"{kind}-tiles" / generation).replace(destination)
        candidate.replace(target)
        ready_path.replace(ROOT / f"{kind}.ready.json")
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.close()
        stage.replace(ROOT / f"{kind}.source.sqlite")
        print(
            json.dumps(
                {
                    "kind": kind,
                    "status": "published",
                    "featureCount": offset - omitted,
                    "sourceRecordCount": offset,
                    "omittedGeometryCount": omitted,
                    "repairedGeometryCount": repaired,
                }
            ),
            flush=True,
        )
        return result
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kinds", nargs="+", choices=list(LAYERS), default=list(LAYERS))
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    failures = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = {pool.submit(import_layer, kind, args.refresh): kind for kind in args.kinds}
        for task in as_completed(tasks):
            try:
                task.result()
            except Exception as error:  # noqa: BLE001 - one failing item must not stop the run
                failures.append(tasks[task])
                print(json.dumps({"kind": tasks[task], "error": str(error)}), flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
