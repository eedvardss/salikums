"""Persist a finite exact vector pyramid only where imported feature bounds occur.

This prepares mid/detail scales without requesting any provider or changing the
renderer, native geometry, source identities or immutable tile generation.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import tempfile
import time
from .map_vector_store import VectorStore, WORLD


def occupied_tiles(store, minzoom=11, maxzoom=13):
    if not 4<=minzoom<=maxzoom<=store.maxzoom:raise ValueError('Invalid zoom range')
    tiles=set()
    with store.connect() as db:
        for z in range(minzoom,maxzoom+1):
            span=2*WORLD/2**z
            # Group millions of RTree rows into occupied tile ranges in SQLite;
            # never allocate an all-source bounds list in Python.
            padding=span*16/8192
            query="""SELECT DISTINCT CAST((minx+?)/? AS INTEGER),CAST((maxx+?)/? AS INTEGER),
                CAST((?-maxy)/? AS INTEGER),CAST((?-miny)/? AS INTEGER) FROM spatial"""
            parameters=(WORLD-padding,span,WORLD+padding,span,WORLD-padding,span,WORLD+padding,span)
            for firstx,lastx,firsty,lasty in db.execute(query,parameters):
                for x in range(max(0,firstx),min(2**z-1,lastx)+1):
                    for y in range(max(0,firsty),min(2**z-1,lasty)+1):
                        tiles.add((z,x,y))
                if len(tiles)>100000:raise ValueError('Preparation exceeds bounded100000-tile job limit')
    return sorted(tiles)


def _prepare(task):
    path,kinds,prefix,maxzoom,generation,z,x,y=task
    store=VectorStore(path,kinds,prefix,maxzoom=maxzoom)
    destination=store.path.parent/(store.path.stem+'-tiles')/generation/str(z)/str(x)/f'{y}.mvt.gz'
    try:
        with store.connect() as db:
            db.execute('BEGIN')
            metadata=dict(db.execute('SELECT key,value FROM metadata'))
            if metadata.get('complete')!='true' or store.generation(metadata.get('generation',''))!=generation:
                raise ValueError('Source snapshot changed during tile preparation')
            if destination.is_file():return len(destination.read_bytes())
            data=store.encode(db,z,x,y)
        destination.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as handle:
            handle.write(data);temporary=Path(handle.name)
        temporary.replace(destination)
        return len(data)
    finally:store.pool.shutdown(wait=True)


def warm_occupied(store,minzoom=11,maxzoom=13,workers=2):
    manifest=store.manifest()
    if not manifest.get('complete'):raise ValueError('Import must be complete before preparation')
    if not 1<=workers<=4:raise ValueError('Use one to four preparation workers')
    generation=manifest['generation'];started=time.monotonic()
    tiles=occupied_tiles(store,minzoom,maxzoom)
    tasks=[(str(store.path),store.layer_names,store.tile_prefix,store.maxzoom,generation,*tile) for tile in tiles]
    total=0
    print(json.dumps({'snapshot':store.path.stem,'occupiedTiles':len(tiles),'minzoom':minzoom,'maxzoom':maxzoom}),flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count,size in enumerate(pool.map(_prepare,tasks),1):
            total+=size
            if count%25==0 or count==len(tasks):
                print(json.dumps({'prepared':count,'total':len(tasks),'bytes':total}),flush=True)
    if store.manifest().get('generation')!=generation:raise ValueError('Source changed during preparation')
    result={'complete':True,'generation':generation,'minzoom':minzoom,'maxzoom':maxzoom,
            'tiles':len(tiles),'bytes':total,'seconds':round(time.monotonic()-started,3),'coverage':'all-imported-feature-bounds'}
    path=store.path.with_suffix('.occupied.ready.json');temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(result));temporary.replace(path)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',choices=['noise','nature','planning','forest','flood'])
    parser.add_argument('--flood-kind',choices=['floodSea','floodSpring','floodIce'])
    parser.add_argument('--planning-kind',choices=['zoning','restrictions','specialConditions','riskZones','localPlans','detailedPlans'])
    parser.add_argument('--workers',type=int,default=2,choices=range(1,5))
    parser.add_argument('--minzoom',type=int,default=11)
    parser.add_argument('--maxzoom',type=int,default=13)
    args=parser.parse_args()
    if args.source=='noise':from .map_vector_context import STORE
    elif args.source=='nature':from .map_vector_nature import STORE
    elif args.source=='forest':from .map_vector_context import FOREST_STORE as STORE
    elif args.source=='flood':
        from .map_vector_context import FLOOD_STORES
        if not args.flood_kind:parser.error('--flood-kind is required')
        STORE=FLOOD_STORES[args.flood_kind]
    else:
        from .map_vector_planning import store
        if not args.planning_kind:parser.error('--planning-kind is required')
        STORE=store(args.planning_kind)
    print(json.dumps(warm_occupied(STORE,args.minzoom,args.maxzoom,args.workers)),flush=True)

if __name__=='__main__':main()
