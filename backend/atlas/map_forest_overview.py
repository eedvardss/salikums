"""Lossless category coverage for forest overview; original detail remains intact."""
import asyncio
from collections import OrderedDict
import gzip
import hashlib
import json

from fastapi import HTTPException
import mapbox_vector_tile
from shapely import make_valid, union_all
from shapely.geometry import shape, MultiPolygon

from .map_vector_store import VectorStore, tile_bounds

VERSION = 'forest-category-coverage-2'


def polygons(geometry):
    if geometry.is_empty:return []
    if geometry.geom_type=='Polygon':return [geometry]
    return [p for g in getattr(geometry,'geoms',()) for p in polygons(g)]


def dissolve_tile(payload):
    """Union category coverage without removing components, holes or vertices.

    Different fill-color runs remain in their original painter order. All current
    inventory categories use one fill color, but future styles cannot reorder
    overlapping differently colored geometry through this optimization.
    """
    layer=mapbox_vector_tile.decode(gzip.decompress(payload))['forestStands']
    groups=OrderedDict();previous=object();run=-1
    for feature in layer['features']:
        props=feature['properties'];color=props.get('color')
        if color!=previous:run+=1;previous=color
        grouped={k:props[k] for k in ('category','category_code','color','kind') if k in props}
        grouped.update(overview=True,grouped=True,representation='category-coverage',source_id='overview:'+str(props.get('category_code',props.get('category','unknown')))+':'+str(run))
        key=(run,json.dumps(grouped,sort_keys=True))
        geometry=shape(feature['geometry'])
        if not geometry.is_valid:geometry=make_valid(geometry)
        groups.setdefault(key,[]).extend(polygons(geometry))
    features=[]
    for index,((run,properties),geometries) in enumerate(groups.items()):
        geometry=MultiPolygon(polygons(union_all(geometries)))
        if not geometry.is_empty:
            features.append({'id':index,'geometry':geometry,'properties':json.loads(properties)})
    raw=mapbox_vector_tile.encode([{'name':'forestStands','features':features}],
                                 default_options={'extents':layer['extent']})
    return gzip.compress(raw,compresslevel=3,mtime=0)


class ForestOverview(VectorStore):
    def __init__(self,native):
        super().__init__(native.path,('forestStands',),'/api/v1/map/context-vector/forest-overview',maxzoom=native.maxzoom)
        self.native=native

    def generation(self,snapshot):
        return hashlib.sha256(f'{self.native.generation(snapshot)}:{VERSION}'.encode()).hexdigest()[:16]

    def manifest(self):
        result=super().manifest();prepared=False
        try:
            ready=json.loads(self.path.with_suffix('.forest-overview.ready.json').read_text())
            prepared=(ready.get('complete') is True and ready.get('generation')==result.get('generation')
                      and ready.get('minzoom')==4 and ready.get('maxzoom')==9 and bool(ready.get('files')))
            if prepared:
                root=self.path.parent/(self.path.stem+'-tiles')/result['generation']
                expected=set(country_tiles(result['bounds']))
                files=ready['files']
                prepared=(len(files)==len(expected) and {(f['z'],f['x'],f['y']) for f in files}==expected
                          and all((root/str(f['z'])/str(f['x'])/(str(f['y'])+'.mvt.gz')).stat().st_size==f['bytes'] for f in files))
        except (OSError,ValueError,KeyError,TypeError):prepared=False
        result['available']=bool(result.get('complete') and prepared)
        result['overviewPrepared']=prepared
        result['layers']=[{**layer,'available':result['available'],'representation':'category-coverage',
                          'overviewMaxzoom':9,'exactGeometryMinzoom':10} for layer in result.get('layers',[])]
        return result

    def encode(self,db,z,x,y):
        if z>=10:return self.native.encode(db,z,x,y)
        metadata=dict(db.execute('SELECT key,value FROM metadata'))
        native=self.native.tile(self.native.generation(metadata['generation']),z,x,y)
        return dissolve_tile(native)

    def native_generation(self,generation):
        with self.connect() as db:
            db.execute('BEGIN');metadata=dict(db.execute('SELECT key,value FROM metadata'))
            if metadata.get('complete')!='true' or self.generation(metadata.get('generation',''))!=generation:
                raise HTTPException(404,'Datu versija ir mainījusies.')
            return self.native.generation(metadata['generation'])

    def tile(self,generation,z,x,y):
        tile_bounds(z,x,y,self.maxzoom)
        if z>=10:return self.native.tile(self.native_generation(generation),z,x,y)
        return super().tile(generation,z,x,y)

    async def tile_response(self,generation,z,x,y):
        tile_bounds(z,x,y,self.maxzoom)
        if z>=10:
            native_generation=await asyncio.to_thread(self.native_generation,generation)
            return await self.native.tile_response(native_generation,z,x,y)
        return await super().tile_response(generation,z,x,y)


def country_tiles(bounds):
    import math
    west,south,east,north=bounds
    for z in range(4,10):
        tx=lambda lng:int((lng+180)/360*2**z)
        ty=lambda lat:int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**z)
        for x in range(tx(west),tx(east)+1):
            for y in range(ty(north),ty(south)+1):yield z,x,y
