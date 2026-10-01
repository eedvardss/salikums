"""Prepare persistent cadastral tiles outside requests, including occupied detail."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import json
import math
import sqlite3
import time
from . import map_vector_cadastre as tiles


def build(item):
    generation,z,x,y=item
    response=tiles.get_tile(generation,z,x,y)
    persisted=tiles.tile_path(generation,z,x,y)
    if not persisted.is_file() or persisted.stat().st_size!=len(response.body):
        raise OSError(f'Prepared cadastral tile was not persisted: {persisted}')
    return len(response.body)


def occupied_tiles(minzoom,maxzoom):
    result=set()
    with tiles.connect() as db:
        for z in range(minzoom,maxzoom+1):
            span=2*tiles.HALF_WORLD/2**z;padding=span*8/4096
            query='''SELECT DISTINCT CAST((minx+?)/? AS INTEGER),CAST((maxx+?)/? AS INTEGER),
                CAST((?-maxy)/? AS INTEGER),CAST((?-miny)/? AS INTEGER) FROM spatial'''
            parameters=(tiles.HALF_WORLD-padding,span,tiles.HALF_WORLD+padding,span,
                        tiles.HALF_WORLD-padding,span,tiles.HALF_WORLD+padding,span)
            for firstx,lastx,firsty,lasty in db.execute(query,parameters):
                for x in range(max(0,firstx),min(2**z-1,lastx)+1):
                    for y in range(max(0,firsty),min(2**z-1,lasty)+1):result.add((z,x,y))
                if len(result)>100000:raise ValueError('Preparation exceeds 100000-tile limit')
    return sorted(result)


def warm(minzoom=4,maxzoom=10,workers=4,occupied=False):
    if not 4<=minzoom<=maxzoom<=16:raise ValueError('Invalid zoom range')
    if not 1<=workers<=4:raise ValueError('Use one to four workers')
    current=tiles.manifest()
    if not current.get('complete'):raise ValueError('Finish nationwide import first')
    generation=current['generation'];started=time.monotonic()
    if occupied:coordinates=occupied_tiles(minzoom,maxzoom)
    else:
        west,south,east,north=current['bounds'];coordinates=[]
        for z in range(minzoom,maxzoom+1):
            tx=lambda lng:int((lng+180)/360*2**z)
            ty=lambda lat:int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**z)
            coordinates.extend((z,x,y) for x in range(tx(west),tx(east)+1) for y in range(ty(north),ty(south)+1))
    tasks=[(generation,*coordinate) for coordinate in coordinates]
    print(json.dumps({'total':len(tasks),'minzoom':minzoom,'maxzoom':maxzoom,'occupied':occupied}),flush=True)
    total=0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count,size in enumerate(pool.map(build,tasks),1):
            total+=size
            if count%25==0 or count==len(tasks):print(json.dumps({'prepared':count,'total':len(tasks),'bytes':total}),flush=True)
    if tiles.manifest()['generation']!=generation:raise ValueError('Source changed during preparation')
    result={'complete':True,'generation':generation,'minzoom':minzoom,'maxzoom':maxzoom,
            'tiles':len(tasks),'bytes':total,'seconds':round(time.monotonic()-started,3),
            'coverage':'all-imported-feature-bounds' if occupied else 'country-bounds'}
    marker=tiles.DB_PATH.with_suffix('.occupied.ready.json' if occupied else '.overview.ready.json')
    temporary=marker.with_suffix('.tmp');temporary.write_text(json.dumps(result));temporary.replace(marker)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--minzoom',type=int,default=4)
    parser.add_argument('--maxzoom',type=int,default=10)
    parser.add_argument('--workers',type=int,default=4,choices=range(1,5))
    parser.add_argument('--occupied',action='store_true')
    args=parser.parse_args()
    with sqlite3.connect(tiles.DB_PATH,timeout=30) as db:
        db.execute('CREATE INDEX IF NOT EXISTS feature_area ON features(area)')
    print(json.dumps(warm(args.minzoom,args.maxzoom,args.workers,args.occupied)),flush=True)

if __name__=='__main__':main()
