"""Counted overview markers for objects suppressed in exact native rendering.

Each source object contributes once at its bounding-box centre. This is a derived
representative position, never an asserted individual location or source geometry.
Native vector bytes and generation identifiers are unchanged.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import time

from fastapi import APIRouter,HTTPException,Response
import mapbox_vector_tile
from shapely.geometry import Point

from .map_vector_store import VectorStore,tile_bounds,WORLD,EXTENT

ROOT=Path(__file__).resolve().parents[2]/'.runtime'
CONFIG={
    'notableTrees':(ROOT/'map-vectors/nature.sqlite','points'),
    'pollutionHistorical':(ROOT/'map-vectors/environment.sqlite','points'),
    'natureMonuments':(ROOT/'map-vectors/nature.sqlite','small-polygons'),
    'degradedBuildings':(ROOT/'map-vectors/environment.sqlite','small-polygons'),
    'buildings':(ROOT/'cadastre.sqlite','cadastre-buildings'),
}
router=APIRouter(prefix='/api/v1/map/vector-summaries',tags=['map'])
_STORES={}


class SummaryStore(VectorStore):
    def __init__(self,path,kind,mode):
        self.kind=kind;self.mode=mode
        super().__init__(path,[kind+'_summary'],f'/api/v1/map/vector-summaries/{kind}',maxzoom=10 if mode=='points' else 12)

    def generation(self,snapshot):
        return hashlib.sha256(f'{snapshot}:counted-centres-2:{self.kind}:{self.mode}'.encode()).hexdigest()[:16]

    @property
    def ready_path(self):return self.path.parent/'summary-readiness'/f'{self.kind}.json'

    def manifest(self):
        if not self.path.is_file():return {'available':False,'complete':False,'kind':self.kind}
        with self.connect() as db:
            metadata=dict(db.execute('SELECT key,value FROM metadata'))
            source={}
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='layers'").fetchone():
                row=db.execute('SELECT metadata FROM layers WHERE kind=?',(self.kind,)).fetchone()
                if row:source=json.loads(row[0])
            else:
                source={'attribution':'Valsts zemes dienests · CC BY 4.0',
                        'sourceUrl':'https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati'}
        generation=self.generation(metadata.get('generation',''));ready=False
        try:
            marker=json.loads(self.ready_path.read_text())
            ready=(marker.get('generation')==generation and marker.get('complete') is True
                   and marker.get('minzoom')==4 and marker.get('maxzoom')==self.maxzoom)
        except (OSError,ValueError):pass
        complete=metadata.get('complete')=='true'
        return {**source,'id':self.kind,'kind':self.kind,'available':complete and ready,'complete':complete,
            'generation':generation,'sourceLayer':self.kind+'_summary','minzoom':4,'maxzoom':self.maxzoom,
            'displayMaxzoom':self.maxzoom+1,'replaceNativePointsBelow':11 if self.mode=='points' else None,
            'tiles':[f'{self.tile_prefix}/{generation}/{{z}}/{{x}}/{{y}}.mvt'],
            'bounds':json.loads(metadata.get('geographic_bounds','[20.8,55.5,28.4,58.2]')),
            'representation':'counted-object-centres','countScope':'source_objects','anchors':'object_bounds_centres',
            'geometryType':'point'}

    def predicate(self,z):
        span=2*WORLD/2**z
        if self.mode=='points' or self.mode=='cadastre-buildings' and z<12:return 'f.kind=?',(self.kind,)
        cutoff=(span/256)**2*(2 if self.mode=='cadastre-buildings' else .15)
        return 'f.kind=? AND f.area>0 AND f.area<?',(self.kind,cutoff)

    def encode(self,db,z,x,y):
        bounds=tile_bounds(z,x,y,self.maxzoom);span=bounds[2]-bounds[0];cell=span/32
        predicate,params=self.predicate(z)
        query='''SELECT min(31,CAST((cx-?)/? AS INTEGER)) bx,min(31,CAST((cy-?)/? AS INTEGER)) by,
                 avg(cx),avg(cy),count(*) FROM (
                 SELECT (s.minx+s.maxx)/2 cx,(s.miny+s.maxy)/2 cy FROM spatial s
                 CROSS JOIN features f ON f.id=s.id
                 WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? AND '''+predicate+''')
                 WHERE cx>=? AND cx<? AND cy>? AND cy<=? GROUP BY bx,by ORDER BY bx,by'''
        args=(bounds[0],cell,bounds[1],cell,bounds[2],bounds[0],bounds[3],bounds[1],*params,
              bounds[0],bounds[2],bounds[1],bounds[3])
        features=[]
        for bx,by,cx,cy,count in db.execute(query,args):
            features.append({'geometry':Point(cx,cy),'properties':{
                'kind':self.kind,'point_count':count,'aggregate':True,
                'count_scope':'source_objects','anchor':'object_bounds_center'}})
        return gzip.compress(mapbox_vector_tile.encode([{'name':self.kind+'_summary','features':features}],
            default_options={'quantize_bounds':bounds,'extents':EXTENT}),compresslevel=3,mtime=0)

    def occupied(self):
        result=[]
        with self.connect() as db:
            for z in range(4,self.maxzoom+1):
                span=2*WORLD/2**z;predicate,params=self.predicate(z)
                query='''SELECT DISTINCT CAST(((s.minx+s.maxx)/2+?)/? AS INTEGER),
                    CAST((?-(s.miny+s.maxy)/2)/? AS INTEGER) FROM features f
                    CROSS JOIN spatial s ON s.id=f.id WHERE '''+predicate
                result.extend((z,x,y) for x,y in db.execute(query,(WORLD,span,WORLD,span,*params)))
        return sorted(result)


def store(kind):
    if kind not in CONFIG:raise HTTPException(404,'Nezināms pārskata slānis.')
    if kind not in _STORES:_STORES[kind]=SummaryStore(CONFIG[kind][0],kind,CONFIG[kind][1])
    return _STORES[kind]


@router.get('/manifest')
def manifest(response:Response=None):
    if response is not None:response.headers['Cache-Control']='no-cache'
    return {'layers':{kind:store(kind).manifest() for kind in CONFIG}}


@router.get('/{kind}/{generation}/{z}/{x}/{y}.mvt')
async def tile(kind:str,generation:str,z:int,x:int,y:int):
    return await store(kind).tile_response(generation,z,x,y)


def _prepare(task):
    path,kind,mode,generation,z,x,y=task;s=SummaryStore(path,kind,mode)
    destination=s.path.parent/(s.path.stem+'-tiles')/generation/str(z)/str(x)/f'{y}.mvt.gz'
    try:
        with s.connect() as db:
            db.execute('BEGIN');meta=dict(db.execute('SELECT key,value FROM metadata'))
            if meta.get('complete')!='true' or s.generation(meta.get('generation',''))!=generation:raise ValueError('Snapshot changed')
            if destination.is_file():return destination.stat().st_size
            data=s.encode(db,z,x,y)
        destination.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as handle:
            temporary=Path(handle.name);handle.write(data)
        try:temporary.replace(destination)
        finally:temporary.unlink(missing_ok=True)
        if destination.stat().st_size!=len(data):raise OSError('Summary tile persistence failed')
        return len(data)
    finally:s.pool.shutdown()


def prepare(s,workers=4):
    if not 1<=workers<=4:raise ValueError('Use one to four preparation workers')
    current=s.manifest()
    if not current.get('complete'):raise ValueError('Complete native snapshot required')
    generation=current['generation'];started=time.monotonic();coordinates=s.occupied()
    tasks=[(str(s.path),s.kind,s.mode,generation,*coordinate) for coordinate in coordinates]
    print(json.dumps({'kind':s.kind,'tiles':len(tasks)}),flush=True);total=0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,size in enumerate(pool.map(_prepare,tasks),1):
            total+=size
            if i%100==0:print(json.dumps({'kind':s.kind,'prepared':i,'total':len(tasks)}),flush=True)
    if s.manifest()['generation']!=generation:raise ValueError('Source changed during preparation')
    result={'complete':True,'generation':generation,'minzoom':4,'maxzoom':s.maxzoom,'tiles':len(tasks),
            'bytes':total,'seconds':round(time.monotonic()-started,2),'coverage':'all-eligible-object-centres'}
    s.ready_path.parent.mkdir(parents=True,exist_ok=True);temporary=s.ready_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(result));temporary.replace(s.ready_path)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('kind',choices=['all',*CONFIG],default='all',nargs='?')
    parser.add_argument('--workers',type=int,choices=range(1,5),default=4);args=parser.parse_args()
    for kind in CONFIG if args.kind=='all' else [args.kind]:print(json.dumps(prepare(store(kind),args.workers)),flush=True)

if __name__=='__main__':main()
