"""Native public DAP geometries. Sensitive OZOLS layers are never imported."""

from pathlib import Path

from .map_vector_store import VectorStore, prepared_router

KINDS = ('protectedAreas', 'natureMonuments', 'notableTrees')
PATH = Path(__file__).resolve().parents[2] / '.runtime' / 'map-vectors' / 'nature.sqlite'
STORE = VectorStore(PATH, KINDS, '/api/v1/map/nature/vector')
router = prepared_router('/api/v1/map/nature/vector', STORE, tags=['map'])
