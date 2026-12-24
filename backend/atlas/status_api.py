"""Service health and the sources behind the published snapshot."""

from fastapi import APIRouter

from . import services
from .companies import register_facts
from .core.db import engine
from .core.publication import require_publication
from .core.snapshot import snapshot
from .jobs import vacancies

router = APIRouter()


@router.get("/api/v1/health")
def health():
    return services.health()


@router.get("/health", include_in_schema=False)
def health_alias():
    return services.health()


@router.get("/api/v1/sources")
def source_status():
    require_publication()
    with engine().connect() as conn:
        data = snapshot(conn)
        official = register_facts.catalogue(conn) + vacancies.catalogue(conn)
    return {
        "snapshot_at": data["observed_at"].isoformat(),
        "sources": data["sources"] + official,
        "counts": data["counts"],
    }
