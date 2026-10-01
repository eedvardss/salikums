"""Prepare complete native public nature geometry before serving map traffic.

Run: PYTHONPATH=backend backend/.venv/bin/python -m atlas.import_nature_vectors
Only public layers 4, 5 and 7 are accessed. No scale simplification is requested.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from pyproj import Transformer
from shapely.geometry import shape
from shapefile import organize_polygon_rings
from shapely.ops import transform
from .map_vector_nature import PATH
from .map_vector_store import publish_snapshot

BASE = 'https://ozols.gov.lv/arcgis/rest/services/OZOLS_DABASDATI_PUB_DATU_APMAINA/MapServer'
LAYERS = {'protectedAreas': 4, 'natureMonuments': 5, 'notableTrees': 7}
TO_MERCATOR = Transformer.from_crs(4326,3857,always_xy=True).transform


def fetch(layer, params):
    if layer not in LAYERS.values():
        raise ValueError('Layer is not public allowlisted nature geometry')
    url = f'{BASE}/{layer}/query?{urlencode(params)}'
    for attempt in range(4):
        try:
            with urlopen(Request(url,headers={'User-Agent':'Salikums-public-geometry/1.0'}),timeout=70) as response:
                raw = response.read(32*1024*1024+1)
            if len(raw)>32*1024*1024:raise ValueError('Source batch exceeds byte limit')
            data=json.loads(raw)
            if data.get('error'):raise ValueError(f'Source error: {data["error"]}')
            return data
        except Exception:
            if attempt==3:raise
            time.sleep(1+attempt)


def identities(layer):
    data=fetch(layer,{'f':'json','where':'1=1','returnIdsOnly':'true'})
    ids=data.get('objectIds')
    if not isinstance(ids,list) or not ids or len(ids)>60000 or any(type(i) is not int for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('Incomplete or invalid official source identity list')
    return sorted(ids)


def native_geojson(data):
    """Losslessly group ESRI native rings using their documented orientation."""
    if data.get('exceededTransferLimit'):raise ValueError('Truncated native geometry batch')
    features=[]
    for source in data.get('features',[]):
        raw=source.get('geometry');geometry=None
        if raw:
            if 'rings' in raw:
                rings=raw['rings']
                if rings:
                    polygons=organize_polygon_rings(rings)
                    geometry={'type':'MultiPolygon','coordinates':polygons}
            elif 'x' in raw and 'y' in raw:
                geometry={'type':'Point','coordinates':[raw['x'],raw['y']]}
            else:raise ValueError('Unsupported native geometry')
        features.append({'type':'Feature','properties':source.get('attributes',{}),'geometry':geometry})
    return {'type':'FeatureCollection','features':features}


def validate_batch(data, expected, kind):
    features=data.get('features')
    if data.get('exceededTransferLimit') or data.get('type')!='FeatureCollection' or not isinstance(features,list):
        raise ValueError('Truncated geometry response')
    received=[f.get('properties',{}).get('OBJECTID') for f in features]
    if len(received)!=len(set(received)) or set(received)!=set(expected):
        raise ValueError('Geometry identities differ from requested official objects')
    allowed=('Point','MultiPoint') if kind=='notableTrees' else ('Polygon','MultiPolygon')
    for item in features:
        geometry=item.get('geometry')
        if geometry and geometry.get('type') not in allowed:
            raise ValueError('Unexpected official geometry type')
    return features


def run(*, resume=False):
    started=datetime.now(timezone.utc).isoformat()
    archive=PATH.parent/'nature-source';archive.mkdir(parents=True,exist_ok=True)
    metadata={};files={}
    for kind,layer in LAYERS.items():
        ids=identities(layer)
        chunks=[ids[i:i+150] for i in range(0,len(ids),150)]
        folder=archive/kind;folder.mkdir(exist_ok=True)
        print(f'{kind}: {len(ids)} exact objects, {len(chunks)} bounded batches',flush=True)
        def batch(pair):
            index,chunk=pair
            path=folder/f'{index:05}.json'
            # Archive files are reused only when requested IDs match exactly.
            data=None
            if resume and path.exists():
                try:
                    candidate=json.loads(path.read_bytes());validate_batch(candidate,chunk,kind);data=candidate
                except (ValueError,KeyError,TypeError):pass
            if data is None:
                data=native_geojson(fetch(layer,{'f':'json','where':'1=1','objectIds':','.join(map(str,chunk)),
                    'outFields':'OBJECTID','returnGeometry':'true','outSR':4326}))
                validate_batch(data,chunk,kind)
                temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,separators=(',',':')));temporary.replace(path)
            return path
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths=list(pool.map(batch,enumerate(chunks)))
        if identities(layer)!=ids:raise ValueError('Source changed during retrieval; publication cancelled')
        nulls=sum(1 for path in paths for f in json.loads(path.read_bytes())['features'] if not f.get('geometry'))
        files[kind]=paths
        metadata[kind]={'complete':True,'geometryType':'point' if kind=='notableTrees' else 'polygon',
            'sourceUrl':f'{BASE}/{layer}','attribution':'Dabas aizsardzības pārvalde (OZOLS)',
            'sourceRecordCount':len(ids),'omittedGeometryCount':nulls,'retrievalStartedAt':started,
            'fetchedAt':datetime.fromtimestamp(min(path.stat().st_mtime for path in paths),timezone.utc).isoformat(),
            'retrievalCompletedAt':datetime.now(timezone.utc).isoformat(),'representation':'native-source-geometry',
            'sourceTermsUrl':'https://ozols.gov.lv/pub'}
        print(f'{kind}: validated {len(ids)} identities; {nulls} source null geometries',flush=True)
    def records():
        for kind,paths in files.items():
            for path in paths:
                for feature in json.loads(path.read_bytes())['features']:
                    if not feature.get('geometry'):continue
                    geom=transform(TO_MERCATOR,shape(feature['geometry']))
                    yield {'kind':kind,'source_id':feature['properties']['OBJECTID'],'geometry':geom,'properties':{}}
    result=publish_snapshot(PATH,metadata,records())
    print(json.dumps(result),flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',action='store_true',help='Reuse verified batches from an interrupted import; do not use for a refresh')
    run(resume=parser.parse_args().resume)
