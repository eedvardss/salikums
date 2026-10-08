"""Serve reviewed, manually imported community layers without upstream requests."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "map-community"
KINDS = {
    "buildingEnergy",
    "cycling",
    "populationDensity",
    "regionalBuses",
    "trains",
    "shelters",
    "internetCoverage",
}
router = APIRouter(prefix="/api/v1/map/community", tags=["map"])


@router.get("/{kind}.geojson")
def snapshot(kind: str):
    if kind not in KINDS:
        raise HTTPException(404, "Unknown map layer")
    path = ROOT / f"{kind}.geojson"
    if not path.is_file():
        raise HTTPException(503, "Slāņa dati vēl nav sagatavoti.")
    return FileResponse(
        path, media_type="application/geo+json", headers={"Cache-Control": "public, max-age=3600"}
    )
