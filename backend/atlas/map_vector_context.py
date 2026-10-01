"""Local, exact-source environmental vector layers. Only complete imports are advertised."""
from pathlib import Path
from fastapi import APIRouter, HTTPException
from atlas.map_vector_store import VectorStore
from atlas.map_vector_noise_partitions import partition_manifest, router as noise_partitions_router

ROOT = Path(__file__).resolve().parents[2] / '.runtime/context-vectors'
KINDS = ('noiseRiga', 'noiseRigaNight', 'noiseRail', 'noiseAirport')
STORE = VectorStore(ROOT / 'noise.sqlite', KINDS, '/api/v1/map/context-vector')
FLOOD_STORE = VectorStore(ROOT / 'flood.sqlite', ('floodSea','floodSpring','floodIce'), '/api/v1/map/context-vector/flood')
FLOOD_STORES = {kind:VectorStore(ROOT / (kind+'.sqlite'),(kind,),'/api/v1/map/context-vector/flood/'+kind,tight_bounds=True) for kind in ('floodSea','floodSpring','floodIce')}
FOREST_STORE = VectorStore(ROOT / 'forest.sqlite', ('forestStands',), '/api/v1/map/context-vector/forest')
from atlas.map_forest_overview import ForestOverview
FOREST_OVERVIEW = ForestOverview(FOREST_STORE)
router = APIRouter()
router.include_router(noise_partitions_router)

@router.get('/api/v1/map/context-vector/manifest')
def manifest():
    from atlas.warm_map_vectors import prepared_manifest
    forest = FOREST_OVERVIEW.manifest()
    if not forest.get('available'):forest=prepared_manifest(FOREST_STORE)
    manifests = [partition_manifest(STORE) or prepared_manifest(STORE), *[prepared_manifest(store) for store in FLOOD_STORES.values()], forest]
    return {'available':any(m.get('available') for m in manifests),'layers':[layer for m in manifests for layer in m.get('layers',[])]}

@router.get('/api/v1/map/context-vector/{generation}/{z}/{x}/{y}.mvt')
async def vector_tile(generation: str, z: int, x: int, y: int):
    return await STORE.tile_response(generation, z, x, y)

@router.get('/api/v1/map/context-vector/flood/{generation}/{z}/{x}/{y}.mvt')
async def flood_tile(generation: str, z: int, x: int, y: int):
    return await FLOOD_STORE.tile_response(generation, z, x, y)

@router.get('/api/v1/map/context-vector/forest/{generation}/{z}/{x}/{y}.mvt')
async def forest_tile(generation: str, z: int, x: int, y: int):
    return await FOREST_STORE.tile_response(generation, z, x, y)

@router.get('/api/v1/map/context-vector/flood/{kind}/{generation}/{z}/{x}/{y}.mvt')
async def flood_kind_tile(kind: str, generation: str, z: int, x: int, y: int):
    store=FLOOD_STORES.get(kind)
    if store is None:raise HTTPException(404,'Nezināms plūdu slānis.')
    return await store.tile_response(generation,z,x,y)

@router.get('/api/v1/map/context-vector/forest-overview/{generation}/{z}/{x}/{y}.mvt')
async def forest_overview_tile(generation: str,z: int,x: int,y: int):
    return await FOREST_OVERVIEW.tile_response(generation,z,x,y)
