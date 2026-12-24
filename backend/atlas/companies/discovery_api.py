"""The filtered company list, its CSV export and the TOP rankings."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from ..core.publication import require_publication
from ..core.query_params import Offset
from . import discovery, discovery_export, rankings

router = APIRouter()
DiscoverySelection = Annotated[discovery.DiscoveryFilters, Depends()]


@router.get("/api/v1/discovery/options")
def discovery_options():
    require_publication()
    return {**discovery.options(), "export_limit": discovery_export.EXPORT_LIMIT}


@router.get("/api/v1/discovery")
def company_discovery(
    selection: DiscoverySelection,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
    offset: Offset = 0,
):
    require_publication()
    return discovery.discover(selection, limit=limit, offset=offset)


@router.get("/api/v1/discovery.csv")
def company_discovery_export(selection: DiscoverySelection):
    require_publication()
    total, filename, chunks, close = discovery_export.export(selection)
    return StreamingResponse(
        chunks,
        media_type="text/csv; charset=utf-8",
        headers={
            # Built from the validated year and snapshot date only.
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Total-Count": str(total),
            "Cache-Control": "no-store",
        },
        # Releases the connection even when the body is never iterated.
        background=BackgroundTask(close),
    )


@router.get("/api/v1/rankings/options")
def ranking_options():
    require_publication()
    return rankings.options()


@router.get("/api/v1/rankings")
def company_rankings(
    metric: Literal[tuple(rankings.METRICS)] = "turnover",  # type: ignore[valid-type]
    year: Annotated[int | None, Query(ge=1900, le=2200)] = None,
    industry: Annotated[str, Query(pattern=r"^[0-9]{0,2}(?:\.?[0-9]{0,2})$")] = "",
    municipality: Annotated[str, Query(pattern=r"^(?:[0-9]{3})?$")] = "",
    status: Literal["active", "all"] = "active",
    limit: Annotated[int, Query(ge=1, le=rankings.MAX_LIMIT)] = rankings.MAX_LIMIT,
):
    """TOP companies by one metric, with standard competition ranks and cohort coverage."""
    require_publication()
    try:
        return rankings.rank(metric, year, industry, municipality, status, limit)
    except rankings.RankingError as error:
        raise HTTPException(422, str(error)) from None
