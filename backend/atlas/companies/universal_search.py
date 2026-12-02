"""Literal, typed search over existing public projections; no inferred identities."""

import logging
import re
from typing import Literal
from urllib.parse import quote, urlencode

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .. import services
from ..addresses.search_index import LARGE_PLACES
from ..core.db import engine
from ..core.domain import all_like, search_text
from ..core.publication import (
    PublicationUnavailable,
    person_publication_enabled,
    require_publication,
)
from ..funding import projects as funding_projects
from ..procurement import documents as procurement_documents
from . import discovery
from .industry_catalogue import search_entries

KINDS = ("companies", "people", "projects", "procurement", "addresses", "industries")
Kind = Literal[
    "all", "companies", "people", "projects", "procurement", "addresses", "industries"
]
router = APIRouter()
logger = logging.getLogger(__name__)


def addresses(q, limit, offset):
    """Search registered addresses, not properties or owners. Exact code groups."""
    require_publication()
    terms = [search_text(part) for part in re.split(r"[\s,]+", q.strip()) if part]
    if not terms:
        return {"items": [], "total": 0}
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '4s'"))
        discovery.ready(conn)
        # A house number must not match inside 140 or a postcode such as LV-1040.
        params = {"limit": limit, "offset": offset}
        params.update({f"place{i}": place for i, place in enumerate(LARGE_PLACES)})
        words = [term for term in terms if not term.isdigit()]
        conditions = (
            [all_like("d.search_address", words, "term", params)] if words else []
        )
        for i, term in enumerate(term for term in terms if term.isdigit()):
            params[f"number{i}"] = f"(^|[^0-9]){term}([^0-9]|$)"
            conditions.append(f"d.search_address ~ :number{i}")
        sql = f"""FROM discovery_companies d JOIN companies c USING(registration_number)
          WHERE c.data->>'addressid' ~ '^[0-9]{{9}}$' AND c.address IS NOT NULL
          AND {" AND ".join(conditions)}"""
        # Exact house number (the building, then its flats), then letter suffix
        # or korpuss, then other matches; Rīga and larger cities before the rest.
        places = " ".join(
            f"WHEN min(c.address) LIKE :place{i} || ',%' OR min(c.address) LIKE '%nov., ' || :place{i} || ',%' THEN {i}"
            for i in range(len(LARGE_PLACES))
        )
        order = f"CASE {places} ELSE {len(LARGE_PLACES)} END, "
        number = next((term for term in terms if term.isdigit()), None)
        if number:
            # The house number follows the street word; "- 40" is a flat number.
            house = f"[[:alpha:]] {number}"
            params.update(
                exact=house + "$",
                flat=house + " ?- ?[^,]*$",
                suffix=house + "[^0-9,][^,]*$",
            )
            order = (
                """CASE WHEN min(c.address) ~ :exact THEN 0 WHEN min(c.address) ~ :flat THEN 1
                       WHEN min(c.address) ~ :suffix THEN 2 ELSE 3 END, """
                + order
            )
        total = conn.execute(
            text("SELECT count(DISTINCT c.data->>'addressid') " + sql), params
        ).scalar_one()
        rows = (
            conn.execute(
                text(f"""SELECT c.data->>'addressid' AS code, min(c.address) AS address,
              coalesce(
                min(c.registration_number) FILTER (WHERE c.registration_number ~ '^[0-9]{{11}}$' AND c.status='active'),
                min(c.registration_number) FILTER (WHERE c.registration_number ~ '^[0-9]{{11}}$')) AS company,
              count(*) AS company_count {sql}
              GROUP BY c.data->>'addressid' ORDER BY {order}min(c.address), c.data->>'addressid'
              LIMIT :limit OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
    return {"items": [dict(row) for row in rows], "total": total}


def industries(q, limit, offset):
    term = search_text(q).replace(".", "")
    rows = [
        {"code": code, "name": name}
        for code, name, folded in search_entries()
        if term in folded or code.startswith(term)
    ]
    rows.sort(key=lambda row: (row["code"] != term, row["code"]))
    return {"items": rows[offset : offset + limit], "total": len(rows)}


def _count(count, one, many):
    return f"{count} {one if count == 1 else many}"


def _joined(*parts):
    return " · ".join(filter(None, parts))


def result(kind, row):
    """Only allowlisted fields leave the endpoint; source JSON never does."""
    if kind == "companies":
        number = row["registration_number"]
        return {
            "id": number,
            "title": row["name"],
            "description": _joined(number, row.get("address")),
            "href": f"/company/{quote(number, safe='')}",
            "status": row.get("status"),
        }
    if kind == "people":
        professional = "kind" in row
        roles = (
            _count(row.get("company_count", 0), "uzņēmums", "uzņēmumi")
            + " · reģistra lomas"
        )
        return {
            "id": ("professional:" if professional else "person:") + row["reference"],
            "title": row["name"],
            "description": "Profesionālā reģistra ieraksts" if professional else roles,
            "href": f"/{'professional' if professional else 'person'}/{quote(row['reference'], safe='')}",
        }
    if kind == "projects":
        return {
            "id": row["id"],
            "title": row["name"],
            "description": _joined(
                row.get("program_label"), row.get("number"), row.get("status")
            ),
            "href": f"/funding/{quote(row['id'], safe='')}",
        }
    if kind == "procurement":
        return {
            "id": row["id"],
            "title": row.get("title")
            or row.get("procurement_identifier")
            or "Līguma dokuments",
            "description": _joined(
                row["company"]["name"],
                row.get("procurement_identifier"),
                row.get("lot_title"),
                row.get("document_kind"),
                row.get("signed_on"),
            ),
            "href": "/procurement/contracts/"
            + quote(row.get("history_reference") or row["id"], safe=""),
        }
    if kind == "addresses":
        company = row.get("company")
        return {
            "id": row["code"],
            "title": row["address"],
            "description": _count(
                row["company_count"], "reģistrēts uzņēmums", "reģistrēti uzņēmumi"
            )
            + " · adrese",
            "href": f"/company/{quote(company, safe='')}?section=address#details"
            if company
            else "/companies?"
            + urlencode({"location": row["address"], "status": "all"}),
        }
    return {
        "id": row["code"],
        "title": row["name"],
        "description": "NACE " + row["code"],
        "href": "/companies?" + urlencode({"industry": row["code"]}),
    }


def search(q, kind="all", offset=0):
    require_publication()
    q = q.strip()
    if kind not in ("all", *KINDS) or offset < 0 or offset > 10_000:
        raise HTTPException(422, "Nederīgi meklēšanas parametri.")
    # Company-only mode leaves people out of a mixed search instead of reporting
    # them unavailable; asking for them alone is refused by the people loader.
    kinds = [k for k in KINDS if k != "people" or person_publication_enabled()] if kind == "all" else [kind]
    # Each category owns the same offset. The response is a mixed batch, not a
    # cross-register relevance ranking or a deduplicated count of legal entities.
    limit = 4 if kind == "all" else 20
    if len(q) < 2:
        return {
            "items": [],
            "total": 0,
            "counts": {},
            "unavailable": [],
            "next_offset": None,
            "limited": False,
        }
    loaders = {
        "companies": services.search_companies,
        "people": services.search_person_directory,
        "projects": lambda q, limit, offset: (
            require_publication()
            or funding_projects.search(q=q, limit=limit, offset=offset)
        ),
        "procurement": lambda q, limit, offset: procurement_documents.search(
            q=q, limit=limit, offset=offset
        ),
        "addresses": addresses,
        "industries": industries,
    }
    groups, counts, unavailable = [], {}, []
    for current in kinds:
        try:
            found = loaders[current](q, limit, offset)
            # Companies found only by name similarity (a typo) say so on every hit.
            similar = found.get("match") == "similar"
            groups.append(
                [
                    {**result(current, row), "kind": current, **({"similar": True} if similar else {})}
                    for row in found["items"]
                ]
            )
            counts[current] = found["total"]
        except (PublicationUnavailable, SQLAlchemyError, HTTPException) as exc:
            if kind != "all":
                raise
            # A disabled/unavailable category is not an empty search result.
            logger.warning(
                "Universal search category unavailable: %s (%s)",
                current,
                type(exc).__name__,
            )
            unavailable.append(current)
            counts[current] = None
    if len(unavailable) == len(kinds):
        raise HTTPException(503, "Meklēšana īslaicīgi nav pieejama.")
    items = [item for group in groups for item in group]
    has_more = any(
        total is not None and total > offset + limit for total in counts.values()
    )
    return {
        "items": items,
        "total": sum(n for n in counts.values() if n is not None),
        "counts": counts,
        "unavailable": unavailable,
        # Restart a partial mixed search before paging; otherwise a recovered
        # source would skip the rows at offsets it never successfully served.
        "next_offset": offset + limit
        if has_more and not unavailable and offset + limit <= 10_000
        else None,
        "limited": has_more and offset + limit > 10_000,
    }


@router.get("/api/v1/search")
def universal_search(
    q: str = Query(default="", max_length=200),
    kind: Kind = "all",
    offset: int = Query(default=0, ge=0, le=10_000),
):
    return search(q, kind, offset)
