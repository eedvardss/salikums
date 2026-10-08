"""National CC0 VMD forest inventory polygons, resumable by official region archive.

Only a complete five-region snapshot becomes forestStands. Raw source archives
are retained; each ZIP member is streamed without extracting its padded DBF.
These are VMD inventory polygons, not a claim of measured present-day tree cover.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, UTC
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import Request, urlopen
import zipfile
import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform
from .map_cache import file_sha256, retry, staging_file, stream_download, write_atomic
from .map_vector_context import FOREST_STORE, ROOT
from .map_vector_store import SCHEMA, publish_snapshot

SOURCE_DIR = ROOT.parent / 'context-vector-sources' / 'forest'
REGIONS = {
    'austrumu': ('584ce572-e3f9-4fb4-94a6-7fc8c4c34330', 175319430),
    'centra': ('392dfb67-eeeb-43c2-b082-35f9cf986128', 156305167),
    'dienvidu': ('bbf4820e-4b77-4563-bc12-dc95df1cec60', 171583858),
    'kurzemes': ('5019d0a9-cf54-4509-8753-d4c159a872a8', 200901471),
    'vidzemes': ('9a755463-7271-41a1-9ee6-fce76e68e146', 239535308),
}
CATALOG = 'https://data.gov.lv/dati/dataset/meza-valsts-registra-meza-dati'
MAX_ARCHIVE = 350 * 1024 * 1024
MAX_EXPANDED = 9 * 1024**3
FIELDS = ['objectid', 'zkat', 'mt', 's10', 'a10', 'gtf']
# Current VMD ZKAT_klasifikators, https://gis.vmd.gov.lv/Public/GetClasificators, checked2026-10-01.
LAND_CATEGORIES = {
    '10': 'Mežaudze',
    '12': 'Iznīkusi mežaudze',
    '14': 'Izcirtums',
    '16': 'Sēklu ieguves plantācija',
    '21': 'Sūnu purvs',
    '22': 'Zāļu purvs',
    '23': 'Pārejas purvs',
    '31': 'Meža lauce',
    '32': 'Meža dzīvnieku barošanas lauce',
    '33': 'Virsājs',
    '34': 'Smiltājs',
    '41': 'Pārplūstošs klajums',
    '42': 'Bebru applūdinājums',
    '542': 'Rekultivēta zeme',
    '543': 'Kokmateriālu krautuves vieta',
    '544': 'Rekreācijas platība',
}


def source_url(region):
    rid, _ = REGIONS[region]
    return f'https://data.gov.lv/dati/dataset/40014c0a-90f5-42be-afb2-fe3c4b8adf92/resource/{rid}/download/{region}.zip'


def download(region, refresh=False):
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    target = SOURCE_DIR / (region + '.zip')
    if target.exists() and not refresh:
        return target
    tmp = target.with_suffix('.tmp')

    def attempt():
        try:
            request = Request(
                source_url(region), headers={'User-Agent': 'Salikums official forest inventory import/1.0'}
            )
            with urlopen(request, timeout=120) as response:
                if not response.url.startswith('https://data.gov.lv/'):
                    raise ValueError('Unexpected archive redirect')
                stream_download(
                    response, tmp, MAX_ARCHIVE, 'Archive exceeds budget', 'Incomplete source archive'
                )
            with zipfile.ZipFile(tmp) as archive:
                validate_archive(archive)
            tmp.replace(target)
            return target
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

    return retry(attempt, 3)


def validate_archive(archive):
    infos = archive.infolist()
    if len(infos) > 200 or sum(i.file_size for i in infos) > MAX_EXPANDED:
        raise ValueError('Source archive exceeds expansion budget')
    if any(
        not re.fullmatch(r'[0-9]{4}\.(?:shp|shx|dbf|prj|cpg|sbn|sbx|shp\.xml)', i.filename) for i in infos
    ):
        raise ValueError('Unexpected archive member')
    names = set(archive.namelist())
    stems = sorted(n[:-4] for n in names if n.endswith('.shp'))
    if not stems or any(not {s + e for e in ('.dbf', '.shx', '.prj', '.cpg')}.issubset(names) for s in stems):
        raise ValueError('Incomplete shapefile set')
    return stems


def archive_features(region, path):
    project = Transformer.from_crs(3059, 3857, always_xy=True).transform
    with zipfile.ZipFile(path) as archive:
        for stem in validate_archive(archive):
            if CRS.from_wkt(archive.read(stem + '.prj').decode()).to_epsg() != 3059:
                raise ValueError('Unexpected forest source CRS')
            if archive.read(stem + '.cpg').decode().strip().upper() != 'UTF-8':
                raise ValueError('Unexpected source encoding')
            expected = (archive.getinfo(stem + '.shx').file_size - 100) // 8
            with archive.open(stem + '.shp') as shp, archive.open(stem + '.dbf') as dbf:
                reader = shapefile.Reader(shp=shp, dbf=dbf, encoding='utf-8')
                if reader.numRecords != expected:
                    raise ValueError('Geometry and attribute counts differ')
                names = {f[0] for f in reader.fields[1:]}
                if not set(FIELDS).issubset(names):
                    raise ValueError('Forest classification schema changed')
                count = 0
                for item in reader.iterShapeRecords(fields=FIELDS):
                    record = item.record.as_dict()
                    geometry = shape(item.shape.__geo_interface__)
                    if geometry.is_empty or geometry.geom_type not in ('Polygon', 'MultiPolygon'):
                        raise ValueError('Invalid inventory polygon')
                    identity = record['objectid']
                    if not isinstance(identity, str) or not identity.isdigit():
                        raise ValueError('Invalid forest object identity')
                    props = {
                        'category': record['zkat'],
                        'forest_type_code': record['mt'],
                        'species_code': record['s10'],
                        'inventory_year': record['gtf'],
                        'age_at_inventory': record['a10'],
                    }
                    yield {
                        'kind': 'forestStands',
                        'source_id': region + ':' + stem + ':' + identity,
                        'geometry': transform(project, geometry),
                        'properties': props,
                    }
                    count += 1
                if count != expected:
                    raise ValueError('Incomplete forest geometry import')
            print(region, stem, count, flush=True)


def region_metadata(region, path):
    return {
        'geometryType': 'Polygon',
        'sourceURL': source_url(region),
        'sourceSHA256': file_sha256(path),
        'licence': 'CC0-1.0',
        'catalogURL': CATALOG,
    }


def prepare_region(region, refresh=False):
    archive = download(region, refresh)
    target = ROOT / ('forest-' + region + '.sqlite')
    meta = region_metadata(region, archive)
    if target.exists() and not refresh:
        with closing(sqlite3.connect(f'file:{target}?mode=ro', uri=True)) as db:
            previous = json.loads(db.execute('SELECT metadata FROM layers').fetchone()[0])
            if previous.get('sourceSHA256') == meta['sourceSHA256']:
                return target
    publish_snapshot(target, {'forestStands': meta}, archive_features(region, archive))
    return target


def combine_snapshots(paths, metadata, target=None):
    """Copy already validated exact WKB/overview bytes, rebuilding IDs and RTree."""
    target = Path(target or FOREST_STORE.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = staging_file(target.parent, 'forest-merge-')
    db = sqlite3.connect(stage)
    digest = hashlib.sha256(json.dumps([metadata, LAND_CATEGORIES], sort_keys=True).encode())
    offset = 0
    repairs = 0
    try:
        db.execute('PRAGMA journal_mode=OFF')
        db.executescript(SCHEMA)
        db.execute('DROP INDEX feature_area')
        db.execute('CREATE TEMP TABLE categories(code TEXT PRIMARY KEY,label TEXT NOT NULL)')
        db.executemany('INSERT INTO categories VALUES(?,?)', LAND_CATEGORIES.items())
        db.commit()
        for path in paths:
            db.execute('ATTACH DATABASE ? AS source', (f'file:{Path(path).resolve()}?mode=ro',))
            source_meta = dict(db.execute('SELECT key,value FROM source.metadata'))
            layer = json.loads(
                db.execute("SELECT metadata FROM source.layers WHERE kind='forestStands'").fetchone()[0]
            )
            count = db.execute('SELECT count(*) FROM source.features').fetchone()[0]
            indexed = db.execute('SELECT count(*) FROM source.spatial').fetchone()[0]
            if (
                source_meta.get('complete') != 'true'
                or layer.get('complete') is not True
                or count != layer.get('featureCount')
                or indexed != count
            ):
                raise ValueError('Incomplete regional snapshot')
            digest.update(source_meta['generation'].encode())
            repairs += layer.get('repairedGeometries', 0)
            db.execute(
                """INSERT INTO features SELECT id+?,kind,source_id,geometry,overview,area,
                json_set(properties,'$.category_code',json_extract(properties,'$.category'),'$.category',
                    coalesce((SELECT label FROM categories WHERE code=json_extract(properties,'$.category')),json_extract(properties,'$.category')))
                FROM source.features""",
                (offset,),
            )
            db.execute('INSERT INTO spatial SELECT id+?,minx,maxx,miny,maxy FROM source.spatial', (offset,))
            offset = db.execute('SELECT max(id) FROM features').fetchone()[0] or 0
            db.commit()
            db.execute('DETACH DATABASE source')
            print('Merged', Path(path).stem, count, flush=True)
        count = db.execute('SELECT count(*) FROM features').fetchone()[0]
        db.execute('CREATE INDEX feature_area ON features(area)')
        full = {
            **metadata['forestStands'],
            'id': 'forestStands',
            'sourceLayer': 'forestStands',
            'complete': True,
            'featureCount': count,
            'repairedGeometries': repairs,
        }
        db.execute('INSERT INTO layers VALUES(?,?)', ('forestStands', json.dumps(full)))
        generation = digest.hexdigest()[:24]
        db.executemany('INSERT INTO metadata VALUES(?,?)', [('complete', 'true'), ('generation', generation)])
        db.commit()
        db.execute('PRAGMA optimize')
        db.close()
        stage.replace(target)
        return {
            'generation': generation,
            'counts': {'forestStands': count},
            'repairedGeometries': {'forestStands': repairs},
        }
    except Exception:
        db.close()
        stage.unlink(missing_ok=True)
        raise


def source_updated():
    # The official CKAN resource timestamps accompany the retained archives.
    path = SOURCE_DIR / 'catalog.json'
    if not path.exists():
        return None
    catalog = json.loads(path.read_text())
    ids = {value[0] for value in REGIONS.values()}
    dates = [r.get('last_modified') for r in catalog.get('resources', []) if r.get('id') in ids]
    return max(dates) if len(dates) == len(REGIONS) and all(dates) else None


def prepare(refresh=False):
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    catalog_path = SOURCE_DIR / 'catalog.json'
    if refresh or not catalog_path.exists():
        url = 'https://data.gov.lv/dati/api/3/action/package_show?id=meza-valsts-registra-meza-dati'
        with urlopen(url, timeout=30) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError('Catalog metadata exceeds budget')
        result = json.loads(raw)
        if not result.get('success') or result['result'].get('license_id') != 'CC0-1.0':
            raise ValueError('Official source licence changed')
        write_atomic(catalog_path, json.dumps(result['result']))
    with ThreadPoolExecutor(max_workers=2) as pool:
        paths = list(pool.map(lambda region: prepare_region(region, refresh), REGIONS))
    metadata = {
        'forestStands': {
            'geometryType': 'Polygon',
            'sourceURL': CATALOG,
            'catalogURL': CATALOG,
            'licence': 'CC0-1.0',
            'fetchedAt': datetime.fromtimestamp(
                min((SOURCE_DIR / (region + '.zip')).stat().st_mtime for region in REGIONS), UTC
            ).isoformat(),
            'sourceUpdated': source_updated(),
            'sourceDescription': 'VMD Meža valsts reģistra inventarizētās zemes; visas piecas virsmežniecības.',
            'classificationURL': 'https://gis.vmd.gov.lv/Public/GetClasificators',
            'classificationNote': 'zkat is the original VMD land-category code; inventory_year and age_at_inventory are source inventory values.',
        }
    }
    return combine_snapshots(paths, metadata)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', action='store_true')
    print(json.dumps(prepare(parser.parse_args().refresh)))
