"""Exact, typed VZD property facts for one parcel or building.

Fiscal/universal values stay distinct from prices.
"""

import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response

from .cadastral_packets import load_facts, region_of

router = APIRouter(prefix="/api/v1/map/cadastre/profile", tags=["map"])


def profile(kind, reference):
    region = region_of(kind, reference)
    result = {
        "kind": kind,
        "reference": reference,
        "facts": {},
        "values": [],
        "encumbrances": [],
        "encumbranceCount": 0,
        "sources": [],
        "unavailable": [],
    }
    for resource in (kind, "valuation", "encumbrance"):
        try:
            data, source = load_facts(resource, region, kind, reference)
            result["sources"].append(source)
            if resource == "valuation":
                result["values"] = data.get("values", [])
            elif resource == "encumbrance":
                result["encumbrances"] = data.get("encumbrances", [])
                result["encumbranceCount"] = data.get("encumbranceCount", 0)
            else:
                result["facts"] = data
        except Exception:  # noqa: BLE001 - one failed source is reported as unavailable
            result["unavailable"].append(resource)
    if len(result["unavailable"]) == 3:
        raise HTTPException(503, "Kadastra papilddati šobrīd nav pieejami.")
    return result


@router.get("/{kind}/{reference}")
def get_profile(kind: Literal["parcel", "building"], reference: str, response: Response):
    if not re.fullmatch(r"\d{11}" if kind == "parcel" else r"\d{14}", reference):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    result = profile(kind, reference)
    response.headers["Cache-Control"] = (
        "no-store" if result["unavailable"] else "public, max-age=900"
    )
    return result
