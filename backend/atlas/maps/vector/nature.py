"""Native public DAP geometries. Sensitive OZOLS layers are never imported."""


from ...core.paths import RUNTIME
from .store import VectorStore, prepared_router

KINDS = ('protectedAreas', 'natureMonuments', 'notableTrees')
PATH = RUNTIME / 'map-vectors' / 'nature.sqlite'
STORE = VectorStore(PATH, KINDS, '/api/v1/map/nature/vector')
router = prepared_router('/api/v1/map/nature/vector', STORE, tags=['map'])
