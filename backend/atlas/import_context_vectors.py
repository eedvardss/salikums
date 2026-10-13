"""Import complete official CC0 noise contour GeoPackages; never trace WMS pixels.

Run: PYTHONPATH=backend backend/.venv/bin/python -m atlas.import_context_vectors
Downloads are bounded, retained for resumption, and atomically replaced. Published
SQLite remains usable until every selected layer was parsed successfully.
"""

import argparse
import json
import re
import sqlite3
import struct
from contextlib import closing
from datetime import UTC, datetime
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from pyproj import Transformer
from shapely import force_2d, from_wkb
from shapely.ops import transform

from .crawler import USER_AGENT
from .map_cache import file_sha256, retry, stream_download
from .map_vector_context import ROOT, STORE
from .map_vector_store import publish_snapshot

CATALOG = 'https://data.gov.lv/dati/api/3/action/package_show?id=vides-troksnis'
SOURCE_ROOT = ROOT.parent / 'context-vector-sources'
RESOURCES = {
    'riga': ('07f113df-8caa-4608-ba92-f145ceda83f0', 'lv_r_ag1_df4_8.gpkg'),
    'rail': ('41669668-54c7-45a3-ae83-6a045a9ba9c5', 'majorrailways-strategicnoisemaps_lv1.gpkg'),
    'airport': ('a259266b-3f88-489a-80fb-b424bb546388', 'majorairports-strategicnoisemaps.gpkg'),
}
LAYERS = {
    'noiseRiga': (
        'riga',
        'NoiseContours_allSourcesInAgglomeration_Lden',
        'geom',
        'allSourcesInAgglomeration',
        'Lden',
    ),
    'noiseRigaNight': (
        'riga',
        'NoiseContours_allSourcesInAgglomeration_Lnight',
        'geom',
        'allSourcesInAgglomeration',
        'Lnight',
    ),
    'noiseRail': (
        'rail',
        'NoiseContours_majorRailwaysIncludingAgglomeration_Lden',
        'geom',
        'majorRailwaysIncludingAgglomeration',
        'Lden',
    ),
    'noiseAirport': (
        'airport',
        'NoiseContours_majorAirportsIncludingAgglomeration_Lden',
        'location',
        'majorAirportsIncludingAgglomeration',
        'Lden',
    ),
}
MAX_FILE = 160 * 1024 * 1024
# Official LVĢMC ArcGIS renderers, verified 2026-10-01.
NOISE_COLORS = {
    'noiseRiga': {
        'Lden5054': '#ffebd6',
        'Lden5559': '#f2c5a7',
        'Lden6064': '#e69a7a',
        'Lden6569': '#db6d51',
        'Lden7074': '#cf3c2b',
        'LdenGreaterThan75': '#c40a0a',
    },
    'noiseRigaNight': {
        'Lnight4044': '#d6d6ff',
        'Lnight4549': '#a6abed',
        'Lnight5054': '#7b88db',
        'Lnight5559': '#556cc9',
        'Lnight6064': '#3357b8',
        'Lnight6569': '#1747a6',
        'LnightGreaterThan70': '#003994',
    },
    'noiseRail': {
        'Lden4549': '#ffebd6',
        'Lden5054': '#f5cbae',
        'Lden5559': '#eba988',
        'Lden6064': '#e08465',
        'Lden6569': '#d65d45',
        'Lden7074': '#cc3527',
        'LdenGreaterThan75': '#c40a0a',
    },
    'noiseAirport': {
        'Lden5054': '#ffebd6',
        'Lden5559': '#f2c5a7',
        'Lden6064': '#e69a7a',
        'Lden6569': '#db6d51',
        'Lden7074': '#cf3c2b',
        'LdenGreaterThan75': '#c40a0a',
    },
}


def source_url(resource):
    rid, filename = RESOURCES[resource]
    return f'https://data.gov.lv/dati/lv/dataset/0b280033-85ff-4cb5-af56-58fdc6146f31/resource/{rid}/download/{filename}'


def download(resource, refresh=False):
    SOURCE_ROOT.mkdir(parents=True, exist_ok=True)
    target = SOURCE_ROOT / (RESOURCES[resource][0] + '.gpkg')
    if target.is_file() and not refresh:
        return target
    tmp = target.with_suffix('.tmp')

    def attempt():
        try:
            request = Request(
                source_url(resource), headers={'User-Agent': USER_AGENT}
            )
            with urlopen(request, timeout=120) as response:
                if urlparse(response.url).hostname != 'data.gov.lv':
                    raise ValueError('Unexpected download redirect')
                stream_download(
                    response,
                    tmp,
                    MAX_FILE,
                    'Official source exceeds download budget',
                    'Incomplete official download',
                )
            with tmp.open('rb') as stream:
                if stream.read(16) != b'SQLite format 3\x00':
                    raise ValueError('Expected GeoPackage SQLite file')
            tmp.replace(target)
            return target
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

    return retry(attempt, 3)


def gpkg_geometry(raw, expected_srid=3035):
    if not isinstance(raw, bytes) or len(raw) < 9 or raw[:3] != b'GP\x00':
        raise ValueError('Invalid GeoPackage geometry header')
    flags = raw[3]
    if flags & 0b11110000:
        raise ValueError('Empty or extended GeoPackage geometry')
    envelope = (flags >> 1) & 7
    if envelope > 4:
        raise ValueError('Invalid GeoPackage envelope')
    srid = struct.unpack('<i' if flags & 1 else '>i', raw[4:8])[0]
    if srid != expected_srid:
        raise ValueError('Unexpected source geometry CRS')
    offset = 8 + (0, 32, 48, 48, 64)[envelope]
    if len(raw) <= offset:
        raise ValueError('Truncated GeoPackage geometry')
    geometry = force_2d(from_wkb(raw[offset:]))
    if geometry.is_empty or geometry.geom_type not in ('Polygon', 'MultiPolygon'):
        raise ValueError('Expected nonempty noise contour polygons')
    return geometry


def category_properties(category, indicator):
    clean = category.strip() if isinstance(category, str) else ''
    match = re.fullmatch(re.escape(indicator) + r'(?:(\d{2})(\d{2})|GreaterThan(\d{2}))', clean)
    if not match:
        raise ValueError('Unexpected noise classification')
    low = int(match[1] or match[3])
    high = int(match[2]) if match[2] else None
    if high is not None and high != low + 4:
        raise ValueError('Invalid noise band')
    return {'category': clean, 'indicator': indicator, 'db_min': low, 'db_max': high}


def _dataset_defaults(db, table):
    """GeoPackage-wide measurement dates; explicit per-feature dates take precedence."""
    defaults = {}
    for row in db.execute('SELECT * FROM DatasetDefaultProperties'):
        values = list(row)
        if table in values:
            for name in ('measureTime_beginPosition', 'measureTime_endPosition'):
                if name in values and isinstance(values[-1], str):
                    defaults[name] = values[-1]
    return defaults


def iter_features(paths):
    project = Transformer.from_crs(3035, 3857, always_xy=True).transform
    for kind, (resource, table, column, source, indicator) in LAYERS.items():
        with closing(sqlite3.connect(f'file:{paths[resource]}?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            definition = db.execute(
                'SELECT column_name,geometry_type_name,srs_id FROM gpkg_geometry_columns WHERE table_name=?',
                (table,),
            ).fetchone()
            if definition != (column, 'POLYGON', 3035):
                raise ValueError('Official contour schema changed')
            defaults = _dataset_defaults(db, table)
            count = 0
            # Table/column strings come only from the static definitions above.
            rows = db.execute(
                f'SELECT id,"{column}",category,source,measureTime_beginPosition,'
                f'measureTime_endPosition FROM "{table}" ORDER BY id'
            )
            for fid, raw, category, actual_source, begin, end in rows:
                if actual_source != source:
                    raise ValueError('Noise source classification changed')
                props = category_properties(category, indicator)
                props["color"] = NOISE_COLORS[kind][props["category"]]
                props.update(
                    source_id=str(fid),
                    period_start=begin or defaults.get('measureTime_beginPosition'),
                    period_end=end or defaults.get('measureTime_endPosition'),
                )
                yield {
                    'kind': kind,
                    'source_id': str(fid),
                    'geometry': transform(project, gpkg_geometry(raw)),
                    'properties': props,
                }
                count += 1
            expected = db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
            if count != expected or count == 0:
                raise ValueError('Incomplete source contours')


def prepare(refresh=False):
    paths = {name: download(name, refresh) for name in RESOURCES}
    metadata = {
        kind: {
            'geometryType': 'Polygon',
            'sourceURL': source_url(resource),
            'catalogURL': 'https://data.gov.lv/dati/dataset/vides-troksnis',
            'licence': 'CC0-1.0',
            'sourceLayerName': table,
            'indicator': indicator,
            'fetchedAt': datetime.fromtimestamp(paths[resource].stat().st_mtime, UTC).isoformat(),
            'sourceSHA256': file_sha256(paths[resource]),
            'periodNote': 'Feature measurement dates override dataset defaults; not live noise measurements.',
        }
        for kind, (resource, table, _, _, indicator) in LAYERS.items()
    }
    return publish_snapshot(STORE.path, metadata, iter_features(paths))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--status', action='store_true')
    args = parser.parse_args()
    print(json.dumps(STORE.manifest() if args.status else prepare(args.refresh), ensure_ascii=False))


if __name__ == '__main__':
    main()
