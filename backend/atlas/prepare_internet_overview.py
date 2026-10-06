"""Manually prepare public coverage-grid overview tiles; reruns reuse valid cache."""
import json
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from . import map_internet as internet


def prepare(kind):
    west, south, east, north = internet.LAYERS[kind][2]
    z = 8
    def xy(lon, lat):
        return int((lon + 180) / 360 * 2**z), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z)
    x0,y0=xy(west,north);x1,y1=xy(east,south)
    jobs=[(kind,z,x,y) for x in range(x0,x1+1) for y in range(y0,y1+1)]
    failures=[]
    with ThreadPoolExecutor(4) as pool:
        futures={pool.submit(internet._grid_tile,*job):job for job in jobs}
        for index,future in enumerate(as_completed(futures),1):
            job=futures[future]
            try: future.result()
            except Exception as exc: failures.append({'tile':job,'error':str(exc)})
            print(json.dumps({'kind':kind,'processed':index,'selected':len(jobs),'failures':failures}),flush=True)
    if failures: raise RuntimeError(f'{len(failures)} overview tiles failed; rerun to resume')
    for z in (7,6,5):
        def xy(lon, lat):
            return int((lon + 180) / 360 * 2**z), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z)
        x0,y0=xy(west,north);x1,y1=xy(east,south)
        for x in range(x0,x1+1):
            for y in range(y0,y1+1): internet._grid_tile(kind,z,x,y)
    (internet.ROOT/kind/"overview-ready").write_text("ready\n")
    print(json.dumps({'kind':kind,'complete':True}),flush=True)

if __name__=='__main__':
    for kind in internet.GRID_KINDS: prepare(kind)
