"""Local, exact-source environmental vector layers. Only complete imports are advertised."""

from pathlib import Path

from fastapi import APIRouter, HTTPException

from .map_forest_overview import ForestOverview
from .map_vector_noise_partitions import partition_manifest
from .map_vector_noise_partitions import router as noise_partitions_router
from .map_vector_store import VectorStore, prepared_manifest

ROOT = Path(__file__).resolve().parents[2] / '.runtime/context-vectors'
PREFIX = '/api/v1/map/context-vector'
KINDS = ('noiseRiga', 'noiseRigaNight', 'noiseRail', 'noiseAirport')
FLOOD_KINDS = ('floodSea', 'floodSpring', 'floodIce')
STORE = VectorStore(ROOT / 'noise.sqlite', KINDS, PREFIX)
FLOOD_STORE = VectorStore(ROOT / 'flood.sqlite', FLOOD_KINDS, f'{PREFIX}/flood')
FLOOD_STORES = {
    kind: VectorStore(ROOT / f'{kind}.sqlite', (kind,), f'{PREFIX}/flood/{kind}', tight_bounds=True)
    for kind in FLOOD_KINDS
}
FOREST_STORE = VectorStore(ROOT / 'forest.sqlite', ('forestStands',), f'{PREFIX}/forest')
FOREST_OVERVIEW = ForestOverview(FOREST_STORE)
router = APIRouter()
router.include_router(noise_partitions_router)


@router.get(f'{PREFIX}/manifest')
def manifest():
    forest = FOREST_OVERVIEW.manifest()
    if not forest.get('available'):
        forest = prepared_manifest(FOREST_STORE)
    manifests = [
        partition_manifest(STORE) or prepared_manifest(STORE),
        *[prepared_manifest(store) for store in FLOOD_STORES.values()],
        forest,
    ]
    return {
        'available': any(m.get('available') for m in manifests),
        'layers': [layer for m in manifests for layer in m.get('layers', [])],
    }


@router.get(PREFIX + '/{generation}/{z}/{x}/{y}.mvt')
async def vector_tile(generation: str, z: int, x: int, y: int):
    return await STORE.tile_response(generation, z, x, y)


@router.get(PREFIX + '/flood/{generation}/{z}/{x}/{y}.mvt')
async def flood_tile(generation: str, z: int, x: int, y: int):
    return await FLOOD_STORE.tile_response(generation, z, x, y)


@router.get(PREFIX + '/forest/{generation}/{z}/{x}/{y}.mvt')
async def forest_tile(generation: str, z: int, x: int, y: int):
    return await FOREST_STORE.tile_response(generation, z, x, y)


@router.get(PREFIX + '/flood/{kind}/{generation}/{z}/{x}/{y}.mvt')
async def flood_kind_tile(kind: str, generation: str, z: int, x: int, y: int):
    store = FLOOD_STORES.get(kind)
    if store is None:
        raise HTTPException(404, 'Nezināms plūdu slānis.')
    return await store.tile_response(generation, z, x, y)


@router.get(PREFIX + '/forest-overview/{generation}/{z}/{x}/{y}.mvt')
async def forest_overview_tile(generation: str, z: int, x: int, y: int):
    return await FOREST_OVERVIEW.tile_response(generation, z, x, y)
