"""Exact third-cycle 1% flood polygons from the official LVĢMC open ArcGIS service.

Resumable bounded pages are validated against the source object-ID inventory.
No raster tracing, coordinate rounding or future-climate scenario substitution.
"""
import argparse
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import time
import sqlite3
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from shapely.geometry import shape, mapping, box
from shapely import get_num_coordinates, make_valid, from_wkb, to_wkb, geos_version_string
from shapely.ops import transform
from pyproj import Transformer
import shapefile
from atlas.map_vector_context import ROOT, FLOOD_STORE, FLOOD_STORES
from atlas.map_vector_store import publish_snapshot

SERVICES = {
 'floodSea':('Juras_pludu_kartes_3_cikls',1,'Juras_pludi_100_3_cikls'),
 'floodSpring':('Pavasara_pludu_kartes_3_cikls',2,'Pavasara_palu_100_3_cikls'),
 'floodIce':('ledus_pludu_kartes_3_cikls',1,'Ledus_pludu_100_3_cikls'),
}
PAGE_SIZE=250
MAX_BYTES=64*1024*1024
CACHE=ROOT/'flood-source'

def source_url(kind):
    service,layer,_=SERVICES[kind]
    return f'https://geodata.lvgmc.lv/server/rest/services/Atvertie_dati/{service}/MapServer/{layer}'

def fetch(url,params,retries=3):
    for attempt in range(retries):
        try:
            with urlopen(Request(url,data=urlencode(params).encode(),headers={'User-Agent':'Salikums official flood import/1.0','Content-Type':'application/x-www-form-urlencoded'}),timeout=90) as response:
                if not response.url.startswith('https://geodata.lvgmc.lv/'):raise ValueError('Unexpected source redirect')
                raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError('Source page exceeds budget')
            result=json.loads(raw)
            if 'error' in result:raise ValueError(str(result['error']))
            return result
        except Exception:
            if attempt==retries-1:raise
            time.sleep(attempt+1)

def atomic_json(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,separators=(',',':')));tmp.replace(path)

def native_geojson(data):
    # GeoJSON export fails for some valid source records on this ArcGIS server.
    # Read native ESRI rings (same clockwise shell convention as shapefiles)
    # and reproject locally; no precision reduction or raster conversion.
    if data.get('geometryType')!='esriGeometryPolygon' or data.get('spatialReference',{}).get('wkid')!=3059:
        raise ValueError('Unexpected native flood geometry CRS')
    if data.get('exceededTransferLimit'):raise ValueError('Truncated native source page')
    project=Transformer.from_crs(3059,3857,always_xy=True).transform
    features=[]
    quantization=data.get('transform')
    if quantization and (quantization.get('originPosition')!='upperLeft' or quantization.get('scale')!=[0.01,0.01] or len(quantization.get('translate',[]))!=2):raise ValueError('Unexpected source coordinate quantization')
    for feature in data.get('features',[]):
        rings=feature.get('geometry',{}).get('rings')
        if not isinstance(rings,list) or not rings:raise ValueError('Missing native source rings')
        native=shapefile.Shape(shapeType=shapefile.POLYGON);native.points=[];native.parts=[]
        for ring in rings:
            if quantization:
                x=y=0;decoded=[]
                for dx,dy in ring:
                    x+=dx;y+=dy
                    decoded.append([quantization['translate'][0]+x*.01,quantization['translate'][1]-y*.01])
                ring=decoded
            if not isinstance(ring,list) or len(ring)<4 or ring[0]!=ring[-1]:raise ValueError('Unclosed native source ring')
            native.parts.append(len(native.points));native.points.extend(ring)
        geometry=transform(project,shape(native.__geo_interface__))
        properties=dict(feature.get('attributes',{}))
        if quantization:properties['source_coordinate_grid_m']=0.01
        features.append({'type':'Feature','properties':properties,'geometry':mapping(geometry)})
    return {'type':'FeatureCollection','features':features}


def prepare_source(kind,refresh=False):
    directory=CACHE/kind;directory.mkdir(parents=True,exist_ok=True)
    meta_path=directory/'source.json'
    if meta_path.exists() and not refresh:meta=json.loads(meta_path.read_text())
    else:
        meta=fetch(source_url(kind),{'f':'json'})
        if meta.get('name')!=SERVICES[kind][2] or meta.get('geometryType')!='esriGeometryPolygon':raise ValueError('Flood scenario/schema mismatch')
        atomic_json(meta_path,meta)
    if meta.get('name')!=SERVICES[kind][2] or meta.get('geometryType')!='esriGeometryPolygon':raise ValueError('Flood scenario/schema mismatch')
    ids_path=directory/'ids.json'
    if ids_path.exists() and not refresh:ids=json.loads(ids_path.read_text())
    else:
        data=fetch(source_url(kind)+'/query',{'f':'json','where':'1=1','returnIdsOnly':'true'})
        ids=sorted(data.get('objectIds',[]))
        count=fetch(source_url(kind)+'/query',{'f':'json','where':'1=1','returnCountOnly':'true'})['count']
        if len(ids)!=count or not 0<len(ids)<200000 or len(set(ids))!=len(ids):raise ValueError('Incomplete source ID inventory')
        atomic_json(ids_path,ids)
    if not isinstance(ids,list) or not 0<len(ids)<200000 or any(type(i) is not int for i in ids) or len(set(ids))!=len(ids):raise ValueError('Invalid source ID inventory')
    for start in range(0,len(ids),PAGE_SIZE):
        path=directory/f'{start:07d}.json';expected=ids[start:start+PAGE_SIZE]
        if not path.exists() or refresh:
            params={'f':'json','objectIds':','.join(map(str,expected)), 'outFields':'objectid','returnGeometry':'true'}
            try:data=native_geojson(fetch(source_url(kind)+'/query',params,retries=1))
            except Exception:
                # Large batches can exceed provider serialization limits. Retry
                # individual records and retain exact coordinates when possible.
                features=[]
                for identity in expected:
                    saved=directory/f'record-{identity}.json'
                    if saved.exists():raw=json.loads(saved.read_text())
                    else:
                        one={**params,'objectIds':str(identity)}
                        try:raw=fetch(source_url(kind)+'/query',one,retries=1)
                        except Exception:
                            one['quantizationParameters']=json.dumps({'mode':'view','originPosition':'upperLeft','tolerance':0.01,'extent':meta['extent']})
                            raw=fetch(source_url(kind)+'/query',one)
                        if [f.get('attributes',{}).get('objectid') for f in raw.get('features',[])]!=[identity]:raise ValueError('Invalid individual source export')
                        atomic_json(saved,raw)
                    converted=native_geojson(raw);features.extend(validate_page(converted,[identity]))
                    print(kind,'recovered record',identity,flush=True)
                data={'type':'FeatureCollection','features':features}
            validate_page(data,expected);atomic_json(path,data)
        else:validate_page(json.loads(path.read_text()),expected)
        if start%2500==0:print(kind,start,len(ids),flush=True)
    return len(ids)

def validate_page(data,expected):
    if data.get('type')!='FeatureCollection' or data.get('exceededTransferLimit'):raise ValueError('Incomplete GeoJSON source page')
    features=data.get('features',[])
    actual=[f.get('properties',{}).get('objectid') for f in features]
    if len(actual)!=len(expected) or set(actual)!=set(expected):raise ValueError('Source IDs missing or duplicated')
    for f in features:
        geometry=shape(f['geometry'])
        if geometry.is_empty or geometry.geom_type not in ('Polygon','MultiPolygon'):raise ValueError('Flood source geometry is not polygonal')
    return features

def repaired_geometry(geometry):
    if geometry.is_valid:return geometry
    if get_num_coordinates(geometry)<20000:
        return make_valid(geometry,method='structure',keep_collapsed=False)
    raw=to_wkb(geometry);key=hashlib.sha256(raw+geos_version_string.encode()+b':structure-v1').hexdigest()
    directory=ROOT/'flood-repairs';directory.mkdir(parents=True,exist_ok=True);path=directory/(key+'.wkb')
    if path.exists():return from_wkb(path.read_bytes())
    repaired=make_valid(geometry,method='structure',keep_collapsed=False)
    if repaired.is_empty:raise ValueError('Unusable source geometry repair')
    # GEOS make_valid guarantees valid output. Each small indexed part is
    # validated again by publish_snapshot; avoid a second all-rings scan here.
    tmp=path.with_suffix('.tmp');tmp.write_bytes(to_wkb(repaired));tmp.replace(path)
    return repaired


def subdivide_geometry(geometry,max_vertices=20000,max_span=4000):
    """Exact polygon subdivision; source archive and parent identity are retained."""
    def polygons(geom):
        if geom.is_empty:return []
        if geom.geom_type=='Polygon':return [geom]
        if geom.geom_type in ('MultiPolygon','GeometryCollection'):
            return [p for child in geom.geoms for p in polygons(child)]
        return []
    pending=[repaired_geometry(geometry)]
    while pending:
        geom=pending.pop();left,bottom,right,top=geom.bounds
        if get_num_coordinates(geom)<=max_vertices or max(right-left,top-bottom)<=max_span:
            yield from polygons(geom);continue
        if right-left>=top-bottom:
            middle=(left+right)/2;areas=[box(left,bottom,middle,top),box(middle,bottom,right,top)]
        else:
            middle=(bottom+top)/2;areas=[box(left,bottom,right,middle),box(left,middle,right,top)]
        pending.extend(part for area in areas if not (part:=geom.intersection(area)).is_empty)


def iter_features(kinds=None,stats=None):
    for kind in (kinds or SERVICES):
        directory=CACHE/kind;ids=json.loads((directory/'ids.json').read_text())
        for start in range(0,len(ids),PAGE_SIZE):
            data=json.loads((directory/f'{start:07d}.json').read_text())
            for f in validate_page(data,ids[start:start+PAGE_SIZE]):
                identity=str(f['properties']['objectid']);geometry=shape(f['geometry']);invalid=not geometry.is_valid
                if stats is not None:
                    stats['sourceGeometryRepairCount']=stats.get('sourceGeometryRepairCount',0)+int(invalid)
                    stats['sourceGridFeatureCount']=stats.get('sourceGridFeatureCount',0)+int(bool(f['properties'].get('source_coordinate_grid_m')))
                properties={'category':'1% annual probability','probability':1,'cycle':3,'color':'#63faf2',**({'source_coordinate_grid_m':0.01} if f['properties'].get('source_coordinate_grid_m') else {})}
                if invalid:properties['geometry_repair']='structure'
                if get_num_coordinates(geometry)>20000 and max(geometry.bounds[2]-geometry.bounds[0],geometry.bounds[3]-geometry.bounds[1])>4000:
                    for index,part in enumerate(subdivide_geometry(geometry)):
                        yield {'kind':kind,'source_id':identity+':'+str(index),'geometry':part,'visibility_area':max(geometry.area,0),'properties':{**properties,'parent_source_id':identity,'subdivided':True}}
                else:yield {'kind':kind,'source_id':identity,'geometry':repaired_geometry(geometry),'properties':properties}

def prepare_kind(kind,refresh=False):
    count=prepare_source(kind,refresh)
    metadata={kind:{'geometryType':'Polygon','sourceURL':source_url(kind),'sourceLayerName':SERVICES[kind][2],
        'sourceFeatureCount':count,'fetchedAt':datetime.fromtimestamp((CACHE/kind/'ids.json').stat().st_mtime,timezone.utc).isoformat(),'annualProbabilityPercent':1,'cycle':3,
        'areaPriorityPolicy':'parent-polygon-v1',
        'geometryPartitioning':'Complex contours are split into exact spatial parts; parent_source_id retains source identity. featureCount counts parts, sourceFeatureCount counts original objects.',
        'repairPolicy':'GEOS structure repair preserves the declared exterior/hole interpretation. The source archive remains available.',
        'coordinatePolicy':'Native coordinates; provider export fallback, when needed, uses a 0.01m grid recorded per feature.',
        'catalogURL':'https://data.gov.lv/dati/dataset/3-cikla-latvijas-pldu-postjumu-vietu-un-pldu-riska-kartes1'}}
    return publish_snapshot(FLOOD_STORES[kind].path,metadata,iter_features([kind],metadata[kind]))


def apply_parent_visibility(kind):
    """Upgrade an already complete split snapshot without repeating geometry work."""
    store=FLOOD_STORES[kind]
    with store.connect() as source:
        layer=json.loads(source.execute('SELECT metadata FROM layers').fetchone()[0])
        if layer.get('areaPriorityPolicy')=='parent-polygon-v1':return store.manifest()
        handle=tempfile.NamedTemporaryFile(prefix=kind+'-priority-',suffix='.sqlite',dir=store.path.parent,delete=False)
        stage=Path(handle.name);handle.close();db=sqlite3.connect(stage)
        try:
            source.backup(db)
            db.execute('CREATE TEMP TABLE priorities(id TEXT PRIMARY KEY,area REAL NOT NULL)')
            db.execute("INSERT INTO priorities SELECT json_extract(properties,'$.parent_source_id'),sum(area) FROM features WHERE json_extract(properties,'$.subdivided')=1 GROUP BY json_extract(properties,'$.parent_source_id')")
            priorities=db.execute('SELECT id,area FROM priorities ORDER BY id').fetchall()
            db.execute("UPDATE features SET area=max(area,(SELECT p.area FROM priorities p WHERE p.id=json_extract(features.properties,'$.parent_source_id'))) WHERE json_extract(properties,'$.subdivided')=1")
            old=db.execute("SELECT value FROM metadata WHERE key='generation'").fetchone()[0]
            generation=hashlib.sha256((old+':parent-polygon-v1:'+json.dumps(priorities)).encode()).hexdigest()[:24]
            layer['areaPriorityPolicy']='parent-polygon-v1'
            db.execute('UPDATE layers SET metadata=?',(json.dumps(layer),));db.execute("UPDATE metadata SET value=? WHERE key='generation'",(generation,))
            db.commit();db.close();stage.replace(store.path)
        except Exception:
            db.close();stage.unlink(missing_ok=True);raise
    return store.manifest()


def prepare(refresh=False,kinds=None):
    # Publish independent scenarios: one provider failure cannot disable others.
    result={}
    for kind in (kinds or SERVICES):result[kind]=prepare_kind(kind,refresh)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--refresh',action='store_true');p.add_argument('--kind',choices=SERVICES,action='append');p.add_argument('--warm',action='store_true');a=p.parse_args()
    print(json.dumps(prepare(a.refresh,a.kind)))
    if a.warm:
        from atlas.warm_map_vectors import warm_store
        for kind in (a.kind or SERVICES):print(json.dumps(warm_store(FLOOD_STORES[kind],maxzoom=8,workers=2)))
