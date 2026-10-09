"""BIS construction cases (BVKB open data, CC0-1.0) for one building or parcel on the map.

A case is attached by the cadastral designation of the building it covers; a
parcel lists the cases of any building on it (first 11 digits). Cases in the idea
stage and restricted cases are not published by the source, and cases of
engineering structures without a designation cannot be placed.
"""

import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import text

from .bis_construction import ACTIVE_STAGES
from .db import engine
from .procurement_activity import source_list

router = APIRouter(prefix="/api/v1/map/construction-cases", tags=["map"])
MAX_ITEMS = 25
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


def cases_for(kind, reference):
    if kind not in ("building", "parcel") or not re.fullmatch(
        r"\d{14}" if kind == "building" else r"\d{11}", reference or ""
    ):
        raise HTTPException(422, "Nederīgs kadastra apzīmējums.")
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='5s'"))
        if not all(
            conn.execute(text("SELECT to_regclass(:t)"), {"t": t}).scalar()
            for t in TABLES
        ):
            return {"available": False, "kind": kind, "reference": reference}
        rows = conn.execute(
            text(f"""SELECT c.* FROM bis_construction_cases c
                WHERE c.case_number IN (SELECT case_number FROM bis_case_buildings WHERE {kind} = :ref)"""),
            {"ref": reference},
        ).mappings().all()  # fmt: skip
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
