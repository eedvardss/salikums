"""Import every reviewed GEO RĪGA open dataset into local vector-tile snapshots.

    python -m atlas.maps.georiga.import_layers                 # all layers
    python -m atlas.maps.georiga.import_layers rigaTrees ...   # selected layers
    python -m atlas.maps.georiga.import_layers --list          # catalogue only

Only data.gov.lv CKAN metadata and its resource downloads are requested; the
map serves the result from .runtime/map-georiga without upstream calls. Every
layer is validated (publisher, CC BY 4.0 licence, tables, columns, CRS,
geometry) and prepared in its own versioned directory. ``active.json`` is
switched only after the new snapshot and its overview tiles are complete; the
previous version stays on disk as the last good snapshot.
"""

import argparse
import hashlib
import io
import json
import re
import shutil
import sqlite3
import struct
import sys
import tempfile
import zipfile
from collections import Counter, OrderedDict
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

import numpy
import shapely
from pyproj import Transformer
from shapely import from_wkb
from shapely.ops import unary_union

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME
from ..cache import no_redirect_opener, write_atomic, write_json_atomic
from ..tiles import country_tiles
from ..vector.store import VectorStore, publish_snapshot
from .catalog import ATTRIBUTION, LAYERS, LICENCE, PAGE, PUBLISHER

ROOT = RUNTIME / "map-georiga"
CACHE = RUNTIME / "georiga-sources" / "cache"
CKAN = "https://data.gov.lv/dati/api/3/action/package_show"
CODE_VERSION = "georiga-1"
MAX_BYTES = 200 * 1024 * 1024
MAX_EXPANDED = 400 * 1024 * 1024
MAX_ROWS = 400_000
SRIDS = {3059, 10306, 4326}
DOWNLOAD = re.compile(
    r"/dati/dataset/[0-9a-f-]{36}/resource/[0-9a-f-]{36}/download/[A-Za-z0-9_.-]+"
)
_HTTP = no_redirect_opener()
_TRANSFORMERS = {srid: Transformer.from_crs(srid, 3857, always_xy=True) for srid in SRIDS}


class SourceError(ValueError):
    """The publication changed or is not usable; the previous snapshot stays active."""


# ------------------------------------------------------------------ network


def validate_url(url):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname != "data.gov.lv"
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
        or parts.fragment
        or not (parts.path == "/dati/api/3/action/package_show" or DOWNLOAD.fullmatch(parts.path))
    ):
        raise SourceError(f"Unexpected GEO RĪGA source URL: {url}")
    return url


def fetch(url, limit=MAX_BYTES):
    validate_url(url)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with _HTTP.open(request, timeout=120) as response:
        declared = int(response.headers.get("Content-Length") or 0)
        if declared > limit:
            raise SourceError("Publication too large")
        chunks, size = [], 0
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise SourceError("Publication too large")
            chunks.append(chunk)
        if declared and size != declared:
            raise SourceError("Incomplete download")
        headers = {key.lower(): value for key, value in response.headers.items()}
    return b"".join(chunks), headers


def package(name, cache=CACHE, refresh=False, fetcher=fetch):
    """CKAN package metadata; the publisher and licence must be unchanged."""
    path = cache / "ckan" / f"{name}.json"
    if path.exists() and not refresh:
        raw = path.read_bytes()
    else:
        raw, _ = fetcher(CKAN + "?" + urlencode({"id": name}), 5 * 1024 * 1024)
    payload = json.loads(raw)
    result = payload.get("result") or {}
    if payload.get("success") is not True or result.get("name") != name:
        raise SourceError(f"{name}: catalogue entry not found")
    if result.get("license_id") != LICENCE:
        raise SourceError(
            f"{name}: licence changed to {result.get('license_id')!r}; review before import"
        )
    if (result.get("organization") or {}).get("title") != PUBLISHER:
        raise SourceError(f"{name}: publisher changed; review before import")
    if not path.exists() or refresh:
        write_atomic(path, raw)
    return result


def resource_entry(catalog, spec):
    matches = [
        item
        for item in catalog.get("resources", [])
        if urlsplit(item.get("url", "")).path.rsplit("/", 1)[-1] == spec.filename
    ]
    if len(matches) > 1:
        matches = [item for item in matches if (item.get("format") or "").upper() == spec.fmt]
    if len(matches) != 1:
        raise SourceError(f"{catalog['name']}: resource {spec.filename} not found exactly once")
    validate_url(matches[0]["url"])
    return matches[0]


def download(catalog, spec, cache=CACHE, refresh=False, fetcher=fetch):
    """Resource bytes plus provenance; unchanged catalogue entries reuse the cache."""
    entry = resource_entry(catalog, spec)
    folder = cache / catalog["name"]
    data_path = folder / f"{entry['id']}-{spec.filename}"
    meta_path = data_path.with_name(data_path.name + ".json")
    if data_path.exists() and meta_path.exists() and not refresh:
        meta = json.loads(meta_path.read_text())
        raw = data_path.read_bytes()
        if (
            meta.get("url") == entry["url"]
            and meta.get("resourceModified") == entry.get("last_modified")
            and meta.get("sha256") == hashlib.sha256(raw).hexdigest()
        ):
            return raw, meta
    raw, headers = fetcher(entry["url"])
    modified = headers.get("last-modified")
    meta = {
        "package": catalog["name"],
        "packageTitle": catalog.get("title"),
        "packageUrl": f"https://data.gov.lv/dati/lv/dataset/{catalog['name']}",
        "url": entry["url"],
        "resourceName": entry.get("name"),
        "resourceModified": entry.get("last_modified"),
        "resourceCreated": entry.get("created"),
        "httpLastModified": parsedate_to_datetime(modified).isoformat() if modified else None,
        "fetchedAt": datetime.now(UTC).isoformat(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "licence": catalog.get("license_id"),
        "publisher": (catalog.get("organization") or {}).get("title"),
    }
    folder.mkdir(parents=True, exist_ok=True)
    write_atomic(data_path, raw)
    write_json_atomic(meta_path, meta)
    return raw, meta


# ------------------------------------------------------------- GeoPackage


def geopackage_bytes(raw):
    """The single GeoPackage of a resource, unpacking a bounded ZIP if needed."""
    if raw.startswith(b"SQLite format 3\x00"):
        return raw
    if not raw.startswith(b"PK"):
        raise SourceError("Resource is neither a GeoPackage nor a ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        if sum(info.file_size for info in infos) > MAX_EXPANDED:
            raise SourceError("ZIP expands beyond the allowed size")
        members = [
            info for info in infos if info.filename.lower().endswith(".gpkg") and not info.is_dir()
        ]
        if len(members) != 1:
            raise SourceError("Expected exactly one GeoPackage in the ZIP")
        data = archive.read(members[0])
    if not data.startswith(b"SQLite format 3\x00"):
        raise SourceError("Invalid GeoPackage in ZIP")
    return data


def _geometry(blob, srid):
    if not isinstance(blob, bytes) or len(blob) < 8 or blob[:2] != b"GP":
        raise SourceError("Invalid GeoPackage geometry")
    flags = blob[3]
    if flags & 0x20:
        raise SourceError("Extended GeoPackage geometry is not supported")
    if flags & 0x10:
        return None
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get((flags >> 1) & 7)
    if envelope is None:
        raise SourceError("Invalid GeoPackage envelope")
    endian = "<" if flags & 1 else ">"
    if struct.unpack(endian + "i", blob[4:8])[0] != srid:
        raise SourceError("Geometry CRS differs from its table")
    geometry = shapely.force_2d(from_wkb(blob[8 + envelope :]))
    if geometry.is_empty:
        return None
    transformer = _TRANSFORMERS[srid]
    return shapely.transform(
        geometry, lambda xy: numpy.column_stack(transformer.transform(xy[:, 0], xy[:, 1]))
    )


def read_tables(raw, spec, counters):
    """Yield (table, row, EPSG:3857 geometry) for the resource's reviewed tables."""
    data = geopackage_bytes(raw)
    with tempfile.TemporaryDirectory(prefix="salikums-georiga-") as directory:
        path = Path(directory) / "source.gpkg"
        path.write_bytes(data)
        db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.row_factory = sqlite3.Row
            tables = {
                row["table_name"]: (row["column_name"], row["srs_id"])
                for row in db.execute(
                    "SELECT table_name,column_name,srs_id FROM gpkg_geometry_columns"
                )
            }
            wanted = spec.tables or tuple(tables)
            if spec.tables is None and len(tables) != 1:
                raise SourceError(
                    f"{spec.filename}: expected one feature table, found {len(tables)}"
                )
            missing = [name for name in wanted if name not in tables]
            if missing:
                raise SourceError(f"{spec.filename}: missing tables {missing}")
            rows = 0
            for table in wanted:
                column, srid = tables[table]
                if srid not in SRIDS:
                    raise SourceError(f"{spec.filename}: unsupported CRS EPSG:{srid}")
                if not all(re.fullmatch(r"[A-Za-z0-9_]+", value) for value in (table, column)):
                    raise SourceError("Invalid GeoPackage identifier")
                columns = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
                absent = [name for name in spec.required if name not in columns]
                if absent:
                    raise SourceError(f"{spec.filename}/{table}: schema changed, missing {absent}")
                for row in db.execute(f'SELECT rowid AS "__rowid",* FROM "{table}"'):
                    rows += 1
                    if rows > MAX_ROWS:
                        raise SourceError("Too many source rows")
                    values = dict(row)
                    geometry = _geometry(values.pop(column), srid)
                    if geometry is None:
                        counters["emptyGeometries"] += 1
                        continue
                    yield table, values, geometry
        finally:
            db.close()


# ----------------------------------------------------------------- building


def collect(layer, sources):
    """Validated features, details and provenance counters for one layer."""
    counters = Counter()
    features = OrderedDict()
    legend = OrderedDict()
    for index, (spec, raw) in enumerate(sources):
        tables = {}
        for table, row, geometry in read_tables(raw, spec, counters):
            table_index = tables.setdefault(table, len(tables))
            record = layer.record(row, spec, table)
            counters["sourceRows"] += 1
            if record is None:
                counters["skippedRows"] += 1
                continue
            legend.setdefault(record.title, record.color)
            item = {
                "title": record.title,
                "facts": record.facts,
                **({"url": record.url} if record.url else {}),
            }
            key = record.key or f"{index}.{table_index}.{row['__rowid']}"
            if key in features:
                feature = features[key]
                feature["parts"].append(geometry)
                if item not in feature["items"]:
                    feature["items"].append(item)
                feature["designations"].update(record.designations)
            else:
                features[key] = {
                    "color": record.color,
                    "parts": [geometry],
                    "items": [item],
                    "designations": set(record.designations),
                }
    if not features:
        raise SourceError(f"{layer.kind}: no usable features")
    result = []
    for number, (key, feature) in enumerate(features.items()):
        parts = feature["parts"]
        geometry = parts[0] if len(parts) == 1 else unary_union(parts)
        result.append(
            {
                "source_id": key if len(key) <= 120 else hashlib.sha1(key.encode()).hexdigest(),
                "geometry": geometry,
                "color": feature["color"],
                "items": feature["items"],
                "designations": sorted(feature["designations"]),
                "order": number,
            }
        )
    if layer.extra.get("legendFromData"):

        def lower(label):
            match = re.search(r"\d+", label)
            return int(match.group()) if match else 0

        ordered = sorted(legend.items(), key=lambda pair: lower(pair[0]))
        legend_entries = [[label.replace(" dB(A)", " dB"), color] for label, color in ordered][:14]
    else:
        legend_entries = [list(entry) for entry in layer.legend]
    return result, counters, legend_entries


def token_for(layer, metas):
    """Snapshot identity: source bytes plus the reviewed presentation code."""
    digest = hashlib.sha256(CODE_VERSION.encode() + layer.kind.encode())
    for module in (Path(__file__), Path(__file__).with_name("catalog.py")):
        digest.update(hashlib.sha256(module.read_bytes()).digest())
    for meta in metas:
        digest.update(meta["sha256"].encode())
    return digest.hexdigest()[:16]


def prepared_zooms(layer):
    low = max(4, layer.minzoom)
    return range(low, max(12, low) + 1)


def build(layer, sources, metas, directory):
    """Write layer.sqlite, its details and overview tiles into ``directory``."""
    features, counters, legend = collect(layer, sources)
    geometry_types = Counter(item["geometry"].geom_type for item in features)
    now = datetime.now(UTC).isoformat()
    meta = {
        "complete": True,
        "title": layer.title,
        "geometryType": layer.geometry,
        "attribution": ATTRIBUTION,
        "sourceUrl": PAGE + layer.page + "/",
        "licence": LICENCE,
        "publisher": PUBLISHER,
        "displayMinzoom": layer.minzoom,
        "legend": legend,
        "sources": [
            {
                key: meta.get(key)
                for key in (
                    "package",
                    "packageTitle",
                    "packageUrl",
                    "url",
                    "resourceName",
                    "resourceModified",
                    "httpLastModified",
                    "fetchedAt",
                    "sha256",
                    "bytes",
                )
            }
            for meta in metas
        ],
        "sourceRows": counters["sourceRows"],
        "emptyGeometries": counters["emptyGeometries"],
        "skippedRows": counters["skippedRows"],
        "geometryTypes": dict(geometry_types),
        "importedAt": now,
        "cadastral": layer.cadastral,
    }
    path = directory / "layer.sqlite"

    def stream():
        for item in features:
            yield {
                "kind": layer.kind,
                "source_id": item["source_id"],
                "geometry": item["geometry"],
                "properties": {"color": item["color"]},
            }

    result = publish_snapshot(path, {layer.kind: meta}, stream())
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE details(source_id TEXT PRIMARY KEY,items TEXT NOT NULL)")
        db.execute("CREATE TABLE designations(designation TEXT NOT NULL,source_id TEXT NOT NULL)")
        db.executemany(
            "INSERT INTO details VALUES(?,?)",
            (
                (
                    item["source_id"],
                    json.dumps(item["items"], ensure_ascii=False, separators=(",", ":")),
                )
                for item in features
            ),
        )
        db.executemany(
            "INSERT INTO designations VALUES(?,?)",
            ((code, item["source_id"]) for item in features for code in item["designations"]),
        )
        db.execute("CREATE INDEX designation_lookup ON designations(designation)")
    store = layer_store(layer.kind, path)
    manifest = store.manifest()
    generation = manifest["generation"]
    tiles = 0
    for z in prepared_zooms(layer):
        for tile in country_tiles(manifest["bounds"], z, z):
            store.persist_prepared(generation, *tile)
            tiles += 1
    ready = {
        "complete": True,
        "generation": generation,
        "snapshot": result["generation"],
        "featureCount": result["counts"][layer.kind],
        "preparedTiles": tiles,
        "preparedZooms": [min(prepared_zooms(layer)), max(prepared_zooms(layer))],
        "preparedAt": datetime.now(UTC).isoformat(),
    }
    write_json_atomic(directory / "ready.json", ready)
    return {**ready, **{key: meta[key] for key in ("sourceRows", "emptyGeometries", "skippedRows")}}


def layer_store(kind, path):
    return VectorStore(
        path, (kind,), f"/api/v1/map/georiga/vector/{kind}", maxzoom=16, tight_bounds=True
    )


def active(kind, root=ROOT):
    try:
        state = json.loads((root / kind / "active.json").read_text())
        directory = root / kind / state["token"]
        ready = json.loads((directory / "ready.json").read_text())
    except (OSError, ValueError, KeyError):
        return None
    if ready.get("complete") is not True or not (directory / "layer.sqlite").is_file():
        return None
    return {**state, "directory": directory, "ready": ready}


def directory_size(path):
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def import_layer(kind, cache=CACHE, root=ROOT, refresh=False, allow_drop=False, fetcher=fetch):
    layer = LAYERS[kind]
    catalogs, sources, metas = {}, [], []
    for spec in layer.resources:
        if spec.package not in catalogs:
            catalogs[spec.package] = package(spec.package, cache, refresh, fetcher)
        raw, meta = download(catalogs[spec.package], spec, cache, refresh, fetcher)
        sources.append((spec, raw))
        metas.append(meta)
    token = token_for(layer, metas)
    current = active(kind, root)
    if current and current["token"] == token:
        return {"kind": kind, "status": "unchanged", "token": token, **current["ready"]}
    folder = root / kind
    folder.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{token}-", dir=folder))
    try:
        summary = build(layer, sources, metas, stage)
        previous = (current or {}).get("ready", {}).get("featureCount")
        if previous and summary["featureCount"] < previous * 0.5 and not allow_drop:
            raise SourceError(
                f"{kind}: {summary['featureCount']} features after {previous}; rerun with --allow-drop after review"
            )
        target = folder / token
        if target.exists():
            shutil.rmtree(target)
        stage.replace(target)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    write_json_atomic(
        folder / "active.json",
        {
            "token": token,
            "previous": (current or {}).get("token"),
            "activatedAt": datetime.now(UTC).isoformat(),
        },
    )
    keep = {token, (current or {}).get("token")}
    for child in folder.iterdir():
        if child.is_dir() and child.name not in keep:
            shutil.rmtree(child, ignore_errors=True)
    return {
        "kind": kind,
        "status": "published",
        "token": token,
        "bytes": directory_size(folder / token),
        **summary,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "kinds", nargs="*", metavar="kind", help="Layer kinds (default: all; see --list)"
    )
    parser.add_argument(
        "--refresh", action="store_true", help="Download catalogue entries and files again"
    )
    parser.add_argument(
        "--allow-drop", action="store_true", help="Accept a layer losing over half its features"
    )
    parser.add_argument("--input-dir", type=Path, default=CACHE, help="Download cache directory")
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument(
        "--list", action="store_true", help="Print the reviewed layer catalogue and exit"
    )
    args = parser.parse_args(argv)
    if args.list:
        for kind, layer in LAYERS.items():
            print(kind, "·", layer.title, "·", ", ".join(spec.filename for spec in layer.resources))
        return 0
    unknown = [kind for kind in args.kinds if kind not in LAYERS]
    if unknown:
        parser.error(f"unknown layer(s): {', '.join(unknown)}; see --list")
    failures = []
    for kind in args.kinds or list(LAYERS):
        try:
            result = import_layer(
                kind, args.input_dir, args.output_dir, args.refresh, args.allow_drop
            )
            print(json.dumps(result, ensure_ascii=False), flush=True)
        except Exception as error:  # noqa: BLE001 - one failing item must not stop the run
            failures.append(kind)
            print(json.dumps({"kind": kind, "error": str(error)}, ensure_ascii=False), flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
