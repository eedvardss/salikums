"""Prepare complete native public nature geometry before serving map traffic.

Run: PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.vector.import_nature
Only public layers 4, 5 and 7 are accessed. No scale simplification is requested.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pyproj import Transformer
from shapefile import organize_polygon_rings
from shapely.geometry import shape
from shapely.ops import transform

from ...core.crawler import USER_AGENT
from ..cache import retry, write_atomic
from .nature import PATH
from .snapshot import publish_snapshot

BASE = "https://ozols.gov.lv/arcgis/rest/services/OZOLS_DABASDATI_PUB_DATU_APMAINA/MapServer"
LAYERS = {"protectedAreas": 4, "natureMonuments": 5, "notableTrees": 7}
TO_MERCATOR = Transformer.from_crs(4326, 3857, always_xy=True).transform
MAX_BATCH_BYTES = 32 * 1024 * 1024
BATCH_SIZE = 150


def fetch(layer, params):
    if layer not in LAYERS.values():
        raise ValueError("Layer is not public allowlisted nature geometry")
    request = Request(
        f"{BASE}/{layer}/query?{urlencode(params)}", headers={"User-Agent": USER_AGENT}
    )

    def attempt():
        with urlopen(request, timeout=70) as response:
            raw = response.read(MAX_BATCH_BYTES + 1)
        if len(raw) > MAX_BATCH_BYTES:
            raise ValueError("Source batch exceeds byte limit")
        data = json.loads(raw)
        if data.get("error"):
            raise ValueError(f"Source error: {data['error']}")
        return data

    return retry(attempt, 4)


def identities(layer):
    ids = fetch(layer, {"f": "json", "where": "1=1", "returnIdsOnly": "true"}).get("objectIds")
    if (
        not isinstance(ids, list)
        or not ids
        or len(ids) > 60000
        or any(type(i) is not int for i in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("Incomplete or invalid official source identity list")
    return sorted(ids)


def native_geojson(data):
    """Losslessly group ESRI native rings using their documented orientation."""
    if data.get("exceededTransferLimit"):
        raise ValueError("Truncated native geometry batch")
    features = []
    for source in data.get("features", []):
        raw = source.get("geometry")
        geometry = None
        if raw:
            if "rings" in raw:
                if raw["rings"]:
                    geometry = {
                        "type": "MultiPolygon",
                        "coordinates": organize_polygon_rings(raw["rings"]),
                    }
            elif "x" in raw and "y" in raw:
                geometry = {"type": "Point", "coordinates": [raw["x"], raw["y"]]}
            else:
                raise ValueError("Unsupported native geometry")
        features.append(
            {"type": "Feature", "properties": source.get("attributes", {}), "geometry": geometry}
        )
    return {"type": "FeatureCollection", "features": features}


def validate_batch(data, expected, kind):
    features = data.get("features")
    if (
        data.get("exceededTransferLimit")
        or data.get("type") != "FeatureCollection"
        or not isinstance(features, list)
    ):
        raise ValueError("Truncated geometry response")
    received = [f.get("properties", {}).get("OBJECTID") for f in features]
    if len(received) != len(set(received)) or set(received) != set(expected):
        raise ValueError("Geometry identities differ from requested official objects")
    allowed = ("Point", "MultiPoint") if kind == "notableTrees" else ("Polygon", "MultiPolygon")
    for item in features:
        geometry = item.get("geometry")
        if geometry and geometry.get("type") not in allowed:
            raise ValueError("Unexpected official geometry type")
    return features


def _batch(kind, layer, folder, resume, numbered):
    """Archive one verified batch; reuse an archived file only when its IDs match exactly."""
    index, chunk = numbered
    path = folder / f"{index:05}.json"
    if resume and path.exists():
        try:
            validate_batch(json.loads(path.read_bytes()), chunk, kind)
            return path
        except (ValueError, KeyError, TypeError):
            pass
    data = native_geojson(
        fetch(
            layer,
            {
                "f": "json",
                "where": "1=1",
                "objectIds": ",".join(map(str, chunk)),
                "outFields": "OBJECTID",
                "returnGeometry": "true",
                "outSR": 4326,
            },
        )
    )
    validate_batch(data, chunk, kind)
    write_atomic(path, json.dumps(data, separators=(",", ":")))
    return path


def _records(files):
    for kind, paths in files.items():
        for path in paths:
            for feature in json.loads(path.read_bytes())["features"]:
                if feature.get("geometry"):
                    yield {
                        "kind": kind,
                        "source_id": feature["properties"]["OBJECTID"],
                        "geometry": transform(TO_MERCATOR, shape(feature["geometry"])),
                        "properties": {},
                    }


def run(*, resume=False):
    started = datetime.now(UTC).isoformat()
    archive = PATH.parent / "nature-source"
    archive.mkdir(parents=True, exist_ok=True)
    metadata, files = {}, {}
    for kind, layer in LAYERS.items():
        ids = identities(layer)
        chunks = [ids[i : i + BATCH_SIZE] for i in range(0, len(ids), BATCH_SIZE)]
        folder = archive / kind
        folder.mkdir(exist_ok=True)
        print(f"{kind}: {len(ids)} exact objects, {len(chunks)} bounded batches", flush=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(pool.map(partial(_batch, kind, layer, folder, resume), enumerate(chunks)))
        if identities(layer) != ids:
            raise ValueError("Source changed during retrieval; publication cancelled")
        nulls = sum(
            1
            for path in paths
            for f in json.loads(path.read_bytes())["features"]
            if not f.get("geometry")
        )
        files[kind] = paths
        metadata[kind] = {
            "complete": True,
            "geometryType": "point" if kind == "notableTrees" else "polygon",
            "sourceUrl": f"{BASE}/{layer}",
            "attribution": "Dabas aizsardzības pārvalde (OZOLS)",
            "sourceRecordCount": len(ids),
            "omittedGeometryCount": nulls,
            "retrievalStartedAt": started,
            "fetchedAt": datetime.fromtimestamp(
                min(path.stat().st_mtime for path in paths), UTC
            ).isoformat(),
            "retrievalCompletedAt": datetime.now(UTC).isoformat(),
            "representation": "native-source-geometry",
            "sourceTermsUrl": "https://ozols.gov.lv/pub",
        }
        print(
            f"{kind}: validated {len(ids)} identities; {nulls} source null geometries", flush=True
        )
    print(json.dumps(publish_snapshot(PATH, metadata, _records(files))), flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse verified batches from an interrupted import; do not use for a refresh",
    )
    run(resume=parser.parse_args().resume)
