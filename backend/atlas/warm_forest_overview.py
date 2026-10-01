"""Prepare every country forest overview tile before atomic activation."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import time
from .map_forest_overview import ForestOverview,country_tiles
from .map_vector_store import VectorStore


def _prepare(task):
    path,prefix,generation,z,x,y=task
    native=VectorStore(path,['forestStands'],prefix);overview=ForestOverview(native)
    try:
        data=overview.tile(generation,z,x,y)
        path=native.path.parent/(native.path.stem+'-tiles')/generation/str(z)/str(x)/f'{y}.mvt.gz'
        if not path.is_file() or path.stat().st_size!=len(data):raise OSError(f'Forest tile not persisted: {path}')
        return {'z':z,'x':x,'y':y,'bytes':len(data)}
    finally:overview.pool.shutdown();native.pool.shutdown()


def prepare(native,workers=4):
    if not 1<=workers<=4:raise ValueError('Use one to four workers')
    overview=ForestOverview(native);manifest=overview.manifest()
    if not manifest.get('complete'):raise ValueError('Complete forest snapshot required')
    generation=manifest['generation'];tasks=[(str(native.path),native.tile_prefix,generation,*tile) for tile in country_tiles(manifest['bounds'])]
    started=time.monotonic();files=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count,file in enumerate(pool.map(_prepare,tasks),1):
            files.append(file)
            if count%10==0 or count==len(tasks):print(json.dumps({'prepared':count,'total':len(tasks),'bytes':sum(f['bytes'] for f in files)}),flush=True)
    if overview.manifest().get('generation')!=generation:raise ValueError('Source changed during preparation')
    result={'complete':True,'generation':generation,'minzoom':4,'maxzoom':9,'tiles':len(files),'files':files,
            'bytes':sum(f['bytes'] for f in files),'seconds':round(time.monotonic()-started,2)}
    path=native.path.with_suffix('.forest-overview.ready.json');temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(result));temporary.replace(path)
    return {k:v for k,v in result.items() if k!='files'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workers',type=int,default=4,choices=range(1,5));args=p.parse_args()
    from .map_vector_context import FOREST_STORE
    print(json.dumps(prepare(FOREST_STORE,args.workers)),flush=True)
