"""Native public DAP geometries. Sensitive OZOLS layers are never imported."""
from pathlib import Path
from fastapi import APIRouter
from .map_vector_store import VectorStore

KINDS = ('protectedAreas', 'natureMonuments', 'notableTrees')
PATH = Path(__file__).resolve().parents[2] / '.runtime' / 'map-vectors' / 'nature.sqlite'
STORE = VectorStore(PATH, KINDS, '/api/v1/map/nature/vector')
router = APIRouter(prefix='/api/v1/map/nature/vector', tags=['map'])

@router.get('/manifest')
def manifest():
    from .warm_map_vectors import prepared_manifest
    return prepared_manifest(STORE)

@router.get('/{generation}/{z}/{x}/{y}.mvt')
async def tile(generation: str, z: int, x: int, y: int):
    return await STORE.tile_response(generation, z, x, y)
