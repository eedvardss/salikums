"""REST entry points for the bounded public address map."""
from fastapi import APIRouter, Query

from . import map_service

router = APIRouter()


@router.get("/api/v1/map/search")
def address_search(q: str = Query(default="", max_length=120),
                   limit: int = Query(default=20, ge=1, le=20)):
    return map_service.search_addresses(q, limit)


@router.get("/api/v1/map/address/{code}")
def address_detail(code: str, limit: int = Query(default=20, ge=1, le=50),
                   offset: int = Query(default=0, ge=0, le=10000)):
    return map_service.get_address(code, limit, offset)
