"""BIS construction cases (BVKB open data, CC0-1.0) for one building or parcel on the map.

A case is attached by the cadastral designation of the building it covers; a
parcel lists the cases of the buildings the property panel shows on it: VZD's own
building-to-parcel relation, never the first 11 digits of the building code
(which name the parcel the building was first registered on). Cases in the idea
stage and restricted cases are not published by the source, and cases of
engineering structures without a designation cannot be placed.
"""

import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import text

from ...core.db import engine
from ...procurement.activity import source_list
from ...procurement.bis_construction import ACTIVE_STAGES
from ..vector import cadastre as store
from .context import group_objects, index_rows

router = APIRouter(prefix="/api/v1/map/construction-cases", tags=["map"])
MAX_ITEMS = 25
MAX_NEARBY = 20000
BIS_URL = "https://bis.gov.lv/bisp/lv/planned_constructions"
SOURCE_KEYS = ("bis_cases", "bis_objects")
TABLES = ("bis_construction_cases", "bis_case_buildings")


def _present(row):
    return {
        "case_number": row["case_number"],
        "stage": row["stage"],
        "active": row["stage"] in ACTIVE_STAGES,
        "construction_kind": row["construction_kind"],
        "application_type": row["application_type"],
        "name": row["object_name"],
        "authority": row["authority"],
        "created_on": row["created_on"].isoformat() if row["created_on"] else None,
    }


def parcel_buildings(reference):
    """Buildings on a parcel, chosen as in the property panel (map_property_context).

    The publisher's parcel crosswalk decides; a building without one counts when its
    footprint overlaps the parcel. Raises 503 while the local cadastre is unavailable.
    """
    with store.connect() as db:
        rows = db.execute(
            "SELECT kind,reference,geometry,properties,region FROM features WHERE kind='parcels' AND reference=?",
            (reference,),
        ).fetchall()
        if not rows:
            return []
        parcel = group_objects(rows)[0]
        nearby = index_rows(db, parcel["geometry"].bounds, "buildings", limit=MAX_NEARBY + 1)
    if len(nearby) > MAX_NEARBY:
        raise HTTPException(422, "Zemes vienībā ir pārāk daudz būvju.")
    found = []
    for item in group_objects(nearby):
        source = str(item["properties"].get("parcel_reference") or "")
        if source == reference or (
            not source and item["geometry"].intersection(parcel["geometry"]).area > 0
        ):
            found.append(item["reference"])
    return sorted(found)


def cases_for(kind, reference):
    if kind not in ("building", "parcel") or not re.fullmatch(
        r"\d{14}" if kind == "building" else r"\d{11}", reference or ""
    ):
        raise HTTPException(422, "Nederīgs kadastra apzīmējums.")
    buildings = [reference] if kind == "building" else parcel_buildings(reference)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='5s'"))
        if not all(
            conn.execute(text("SELECT to_regclass(:t)"), {"t": t}).scalar()
            for t in TABLES
        ):
            return {"available": False, "kind": kind, "reference": reference}
        rows = conn.execute(
            text("""SELECT c.* FROM bis_construction_cases c
                WHERE c.case_number IN (SELECT case_number FROM bis_case_buildings WHERE building = ANY(:refs))"""),
            {"refs": buildings},
        ).mappings().all() if buildings else []  # fmt: skip
        sources = source_list(conn, SOURCE_KEYS, "construction_sources")
    # Cases in progress first, then newest first.
    items = sorted((_present(r) for r in rows), key=lambda i: i["case_number"])
    items.sort(key=lambda i: i["created_on"] or "", reverse=True)
    items.sort(key=lambda i: not i["active"])
    return {
        "available": True,
        "kind": kind,
        "reference": reference,
        "count": len(items),
        "active": sum(1 for i in items if i["active"]),
        "items": items[:MAX_ITEMS],
        "bis_url": BIS_URL,
        "sources": sources,
    }


@router.get("/{kind}/{reference}")
def get_cases(kind: Literal["building", "parcel"], reference: str, response: Response):
    response.headers["Cache-Control"] = "public, max-age=3600"
    return cases_for(kind, reference)
