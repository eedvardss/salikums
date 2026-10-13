"""Exact third-cycle 1% flood polygons from the official LVĢMC open ArcGIS service.

Resumable bounded pages are validated against the source object-ID inventory.
No raster tracing, coordinate rounding or future-climate scenario substitution.
"""

import argparse
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import shapefile
from pyproj import Transformer
from shapely import (
    from_wkb,
    geos_version_string,
    get_num_coordinates,
    make_valid,
    to_wkb,
)
from shapely.geometry import box, mapping, shape
from shapely.ops import transform

from .crawler import USER_AGENT
from .map_cache import retry, staging_file, write_atomic
from .map_vector_context import FLOOD_STORES, ROOT
from .map_vector_store import publish_snapshot

SERVICES = {
    'floodSea': ('Juras_pludu_kartes_3_cikls', 1, 'Juras_pludi_100_3_cikls'),
    'floodSpring': ('Pavasara_pludu_kartes_3_cikls', 2, 'Pavasara_palu_100_3_cikls'),
    'floodIce': ('ledus_pludu_kartes_3_cikls', 1, 'Ledus_pludu_100_3_cikls'),
}
PAGE_SIZE = 250
MAX_BYTES = 64 * 1024 * 1024
CACHE = ROOT / 'flood-source'


def source_url(kind):
    service, layer, _ = SERVICES[kind]
    return f'https://geodata.lvgmc.lv/server/rest/services/Atvertie_dati/{service}/MapServer/{layer}'


def fetch(url, params, retries=3):
    request = Request(
        url,
        data=urlencode(params).encode(),
        headers={
            'User-Agent': USER_AGENT,
            'Content-Type': 'application/x-www-form-urlencoded',
        },
    )

    def attempt():
        with urlopen(request, timeout=90) as response:
            if not response.url.startswith('https://geodata.lvgmc.lv/'):
                raise ValueError('Unexpected source redirect')
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Source page exceeds budget')
        result = json.loads(raw)
        if 'error' in result:
            raise ValueError(str(result['error']))
        return result

    return retry(attempt, retries)


def atomic_json(path, data):
    write_atomic(path, json.dumps(data, separators=(',', ':')))


def _decode_ring(ring, quantization):
    """Absolute coordinates of an ESRI ring, undoing optional delta quantization."""
    if not quantization:
        return ring
    x = y = 0
    decoded = []
    for dx, dy in ring:
        x += dx
        y += dy
        decoded.append([quantization['translate'][0] + x * 0.01, quantization['translate'][1] - y * 0.01])
    return decoded


def native_geojson(data):
    # GeoJSON export fails for some valid source records on this ArcGIS server.
    # Read native ESRI rings (same clockwise shell convention as shapefiles)
    # and reproject locally; no precision reduction or raster conversion.
    if (
        data.get('geometryType') != 'esriGeometryPolygon'
        or data.get('spatialReference', {}).get('wkid') != 3059
    ):
        raise ValueError('Unexpected native flood geometry CRS')
    if data.get('exceededTransferLimit'):
        raise ValueError('Truncated native source page')
    project = Transformer.from_crs(3059, 3857, always_xy=True).transform
    quantization = data.get('transform')
    if quantization and (
        quantization.get('originPosition') != 'upperLeft'
        or quantization.get('scale') != [0.01, 0.01]
        or len(quantization.get('translate', [])) != 2
    ):
        raise ValueError('Unexpected source coordinate quantization')
    features = []
    for feature in data.get('features', []):
        rings = feature.get('geometry', {}).get('rings')
        if not isinstance(rings, list) or not rings:
            raise ValueError('Missing native source rings')
        native = shapefile.Shape(shapeType=shapefile.POLYGON)
        native.points = []
        native.parts = []
        for ring in rings:
            ring = _decode_ring(ring, quantization)
            if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError('Unclosed native source ring')
            native.parts.append(len(native.points))
            native.points.extend(ring)
        properties = dict(feature.get('attributes', {}))
        if quantization:
            properties['source_coordinate_grid_m'] = 0.01
        geometry = transform(project, shape(native.__geo_interface__))
        features.append({'type': 'Feature', 'properties': properties, 'geometry': mapping(geometry)})
    return {'type': 'FeatureCollection', 'features': features}


def _cached_json(path, refresh, load):
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    value = load()
    atomic_json(path, value)
    return value


def _source_ids(kind):
    query = source_url(kind) + '/query'
    ids = sorted(fetch(query, {'f': 'json', 'where': '1=1', 'returnIdsOnly': 'true'}).get('objectIds', []))
    count = fetch(query, {'f': 'json', 'where': '1=1', 'returnCountOnly': 'true'})['count']
    if len(ids) != count or not 0 < len(ids) < 200000 or len(set(ids)) != len(ids):
        raise ValueError('Incomplete source ID inventory')
    return ids


def _recover_records(kind, directory, params, expected, meta):
    """Large batches can exceed provider serialization limits. Export records
    individually and retain exact coordinates whenever the provider allows."""
    features = []
    for identity in expected:
        saved = directory / f'record-{identity}.json'
        if saved.exists():
            raw = json.loads(saved.read_text())
        else:
            one = {**params, 'objectIds': str(identity)}
            try:
                raw = fetch(source_url(kind) + '/query', one, retries=1)
            except Exception:  # noqa: BLE001 - a failed query is retried with simplified geometry
                one['quantizationParameters'] = json.dumps(
                    {
                        'mode': 'view',
                        'originPosition': 'upperLeft',
                        'tolerance': 0.01,
                        'extent': meta['extent'],
                    }
                )
                raw = fetch(source_url(kind) + '/query', one)
            if [f.get('attributes', {}).get('objectid') for f in raw.get('features', [])] != [identity]:
                raise ValueError('Invalid individual source export')
            atomic_json(saved, raw)
        features.extend(validate_page(native_geojson(raw), [identity]))
        print(kind, 'recovered record', identity, flush=True)
    return {'type': 'FeatureCollection', 'features': features}


def _valid_scenario(kind, meta):
    if meta.get('name') != SERVICES[kind][2] or meta.get('geometryType') != 'esriGeometryPolygon':
        raise ValueError('Flood scenario/schema mismatch')
    return meta


def prepare_source(kind, refresh=False):
    directory = CACHE / kind
    directory.mkdir(parents=True, exist_ok=True)
    meta = _valid_scenario(
        kind,
        _cached_json(
            directory / 'source.json',
            refresh,
            lambda: _valid_scenario(kind, fetch(source_url(kind), {'f': 'json'})),
        ),
    )
    ids = _cached_json(directory / 'ids.json', refresh, lambda: _source_ids(kind))
    if (
        not isinstance(ids, list)
        or not 0 < len(ids) < 200000
        or any(type(i) is not int for i in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError('Invalid source ID inventory')
    for start in range(0, len(ids), PAGE_SIZE):
        path = directory / f'{start:07d}.json'
        expected = ids[start : start + PAGE_SIZE]
        if path.exists() and not refresh:
            validate_page(json.loads(path.read_text()), expected)
        else:
            params = {
                'f': 'json',
                'objectIds': ','.join(map(str, expected)),
                'outFields': 'objectid',
                'returnGeometry': 'true',
            }
            try:
                data = native_geojson(fetch(source_url(kind) + '/query', params, retries=1))
            except Exception:  # noqa: BLE001 - a failed page is rebuilt from saved records
                data = _recover_records(kind, directory, params, expected, meta)
            validate_page(data, expected)
            atomic_json(path, data)
        if start % 2500 == 0:
            print(kind, start, len(ids), flush=True)
    return len(ids)


def validate_page(data, expected):
    if data.get('type') != 'FeatureCollection' or data.get('exceededTransferLimit'):
        raise ValueError('Incomplete GeoJSON source page')
    features = data.get('features', [])
    actual = [f.get('properties', {}).get('objectid') for f in features]
    if len(actual) != len(expected) or set(actual) != set(expected):
        raise ValueError('Source IDs missing or duplicated')
    for f in features:
        geometry = shape(f['geometry'])
        if geometry.is_empty or geometry.geom_type not in ('Polygon', 'MultiPolygon'):
            raise ValueError('Flood source geometry is not polygonal')
    return features


def repaired_geometry(geometry):
    if geometry.is_valid:
        return geometry
    if get_num_coordinates(geometry) < 20000:
        return make_valid(geometry, method='structure', keep_collapsed=False)
    raw = to_wkb(geometry)
    key = hashlib.sha256(raw + geos_version_string.encode() + b':structure-v1').hexdigest()
    path = ROOT / 'flood-repairs' / (key + '.wkb')
    if path.exists():
        return from_wkb(path.read_bytes())
    repaired = make_valid(geometry, method='structure', keep_collapsed=False)
    if repaired.is_empty:
        raise ValueError('Unusable source geometry repair')
    # GEOS make_valid guarantees valid output. Each small indexed part is
    # validated again by publish_snapshot; avoid a second all-rings scan here.
    write_atomic(path, to_wkb(repaired))
    return repaired


def _polygons(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == 'Polygon':
        return [geom]
    if geom.geom_type in ('MultiPolygon', 'GeometryCollection'):
        return [p for child in geom.geoms for p in _polygons(child)]
    return []


def subdivide_geometry(geometry, max_vertices=20000, max_span=4000):
    """Exact polygon subdivision; source archive and parent identity are retained."""
    pending = [repaired_geometry(geometry)]
    while pending:
        geom = pending.pop()
        left, bottom, right, top = geom.bounds
        if get_num_coordinates(geom) <= max_vertices or max(right - left, top - bottom) <= max_span:
            yield from _polygons(geom)
            continue
        if right - left >= top - bottom:
            middle = (left + right) / 2
            areas = [box(left, bottom, middle, top), box(middle, bottom, right, top)]
        else:
            middle = (bottom + top) / 2
            areas = [box(left, bottom, right, middle), box(left, middle, right, top)]
        pending.extend(part for area in areas if not (part := geom.intersection(area)).is_empty)


def iter_features(kinds=None, stats=None):
    for kind in kinds or SERVICES:
        directory = CACHE / kind
        ids = json.loads((directory / 'ids.json').read_text())
        for start in range(0, len(ids), PAGE_SIZE):
            data = json.loads((directory / f'{start:07d}.json').read_text())
            for f in validate_page(data, ids[start : start + PAGE_SIZE]):
                identity = str(f['properties']['objectid'])
                geometry = shape(f['geometry'])
                invalid = not geometry.is_valid
                gridded = bool(f['properties'].get('source_coordinate_grid_m'))
                if stats is not None:
                    stats['sourceGeometryRepairCount'] = stats.get('sourceGeometryRepairCount', 0) + int(
                        invalid
                    )
                    stats['sourceGridFeatureCount'] = stats.get('sourceGridFeatureCount', 0) + int(gridded)
                properties = {
                    'category': '1% annual probability',
                    'probability': 1,
                    'cycle': 3,
                    'color': '#63faf2',
                    **({'source_coordinate_grid_m': 0.01} if gridded else {}),
                }
                if invalid:
                    properties['geometry_repair'] = 'structure'
                west, south, east, north = geometry.bounds
                if get_num_coordinates(geometry) > 20000 and max(east - west, north - south) > 4000:
                    for index, part in enumerate(subdivide_geometry(geometry)):
                        yield {
                            'kind': kind,
                            'source_id': f'{identity}:{index}',
                            'geometry': part,
                            'visibility_area': max(geometry.area, 0),
                            'properties': {**properties, 'parent_source_id': identity, 'subdivided': True},
                        }
                else:
                    yield {
                        'kind': kind,
                        'source_id': identity,
                        'geometry': repaired_geometry(geometry),
                        'properties': properties,
                    }


def prepare_kind(kind, refresh=False):
    count = prepare_source(kind, refresh)
    fetched = datetime.fromtimestamp((CACHE / kind / 'ids.json').stat().st_mtime, UTC).isoformat()
    metadata = {
        kind: {
            'geometryType': 'Polygon',
            'sourceURL': source_url(kind),
            'sourceLayerName': SERVICES[kind][2],
            'sourceFeatureCount': count,
            'fetchedAt': fetched,
            'annualProbabilityPercent': 1,
            'cycle': 3,
            'areaPriorityPolicy': 'parent-polygon-v1',
            'geometryPartitioning': (
                'Complex contours are split into exact spatial parts; parent_source_id retains '
                'source identity. featureCount counts parts, sourceFeatureCount counts original '
                'objects.'
            ),
            'repairPolicy': (
                'GEOS structure repair preserves the declared exterior/hole interpretation. '
                'The source archive remains available.'
            ),
            'coordinatePolicy': (
                'Native coordinates; provider export fallback, when needed, uses a 0.01m grid '
                'recorded per feature.'
            ),
            'catalogURL': 'https://data.gov.lv/dati/dataset/3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes1',
        }
    }
    return publish_snapshot(FLOOD_STORES[kind].path, metadata, iter_features([kind], metadata[kind]))


def apply_parent_visibility(kind):
    """Upgrade an already complete split snapshot without repeating geometry work."""
    store = FLOOD_STORES[kind]
    parent = "json_extract(properties,'$.parent_source_id')"
    with store.connect() as source:
        layer = json.loads(source.execute('SELECT metadata FROM layers').fetchone()[0])
        if layer.get('areaPriorityPolicy') == 'parent-polygon-v1':
            return store.manifest()
        stage = staging_file(store.path.parent, kind + '-priority-')
        db = sqlite3.connect(stage)
        try:
            source.backup(db)
            db.execute('CREATE TEMP TABLE priorities(id TEXT PRIMARY KEY,area REAL NOT NULL)')
            db.execute(
                f"INSERT INTO priorities SELECT {parent},sum(area) FROM features "
                f"WHERE json_extract(properties,'$.subdivided')=1 GROUP BY {parent}"
            )
            priorities = db.execute('SELECT id,area FROM priorities ORDER BY id').fetchall()
            db.execute(
                "UPDATE features SET area=max(area,(SELECT p.area FROM priorities p "
                "WHERE p.id=json_extract(features.properties,'$.parent_source_id'))) "
                "WHERE json_extract(properties,'$.subdivided')=1"
            )
            old = db.execute("SELECT value FROM metadata WHERE key='generation'").fetchone()[0]
            generation = hashlib.sha256(
                (old + ':parent-polygon-v1:' + json.dumps(priorities)).encode()
            ).hexdigest()[:24]
            layer['areaPriorityPolicy'] = 'parent-polygon-v1'
            db.execute('UPDATE layers SET metadata=?', (json.dumps(layer),))
            db.execute("UPDATE metadata SET value=? WHERE key='generation'", (generation,))
            db.commit()
            db.close()
            stage.replace(store.path)
        except Exception:
            db.close()
            stage.unlink(missing_ok=True)
            raise
    return store.manifest()


def prepare(refresh=False, kinds=None):
    # Publish independent scenarios: one provider failure cannot disable others.
    return {kind: prepare_kind(kind, refresh) for kind in (kinds or SERVICES)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--kind', choices=SERVICES, action='append')
    parser.add_argument('--warm', action='store_true')
    args = parser.parse_args()
    print(json.dumps(prepare(args.refresh, args.kind)))
    if args.warm:
        from .warm_map_vectors import warm_store

        for kind in args.kind or SERVICES:
            print(json.dumps(warm_store(FLOOD_STORES[kind], maxzoom=8, workers=2)))
