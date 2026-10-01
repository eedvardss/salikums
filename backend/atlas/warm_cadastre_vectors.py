"""Build persistent overview tiles outside user requests after an import."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import math
import sqlite3
from .map_vector_cadastre import get_tile,manifest,DB_PATH


def build(item):
    generation,z,x,y=item
    data=get_tile(generation,z,x,y)
    return len(data.body)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--maxzoom',type=int,default=10)
    args=parser.parse_args()
    current=manifest()
    if not current.get('complete'):
        raise SystemExit('Finish nationwide import first')
    with sqlite3.connect(DB_PATH,timeout=30) as db:
        db.execute('CREATE INDEX IF NOT EXISTS feature_area ON features(area)')
    west,south,east,north=current['bounds']
    tasks=[]
    for z in range(4,min(args.maxzoom,16)+1):
        tx=lambda lng:int((lng+180)/360*2**z)
        ty=lambda lat:int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*2**z)
        tasks.extend((current['generation'],z,x,y) for x in range(tx(west),tx(east)+1) for y in range(ty(north),ty(south)+1))
    with ProcessPoolExecutor(max_workers=4) as pool:
        total=0
        for i,size in enumerate(pool.map(build,tasks),1):
            total+=size
            if i%25==0 or i==len(tasks):
                print(f'{i}/{len(tasks)} tiles; {total} compressed bytes',flush=True)

if __name__=='__main__':
    main()
