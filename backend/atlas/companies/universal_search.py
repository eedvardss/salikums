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
from ..funding import published_projects
from ..procurement import documents as procurement_documents
from . import discovery
from .industry_catalogue import search_entries

KINDS = ("companies", "people", "projects", "procurement", "addresses", "industries")
Kind = Literal["all", "companies", "people", "projects", "procurement", "addresses", "industries"]
MAX_OFFSET = 10_000
router = APIRouter()
logger = logging.getLogger(__name__)


def _address_conditions(terms, params):
    """Every typed word and house number occurs in the address; fills ``params``."""
    words = [term for term in terms if not term.isdigit()]
    conditions = [all_like("d.search_address", words, "term", params)] if words else []
    # A house number must not match inside 140 or a postcode such as LV-1040.
    for i, term in enumerate(term for term in terms if term.isdigit()):
        params[f"number{i}"] = f"(^|[^0-9]){term}([^0-9]|$)"
        conditions.append(f"d.search_address ~ :number{i}")
    return " AND ".join(conditions)


def _address_order(terms, params):
    """Exact house number (the building, then its flats), then letter suffix
    or korpuss, then other matches; Rīga and larger cities before the rest."""
    params.update({f"place{i}": place for i, place in enumerate(LARGE_PLACES)})
    places = " ".join(
        f"WHEN min(c.address) LIKE :place{i} || ',%' OR min(c.address) LIKE '%nov., ' || :place{i} || ',%' THEN {i}"
        for i in range(len(LARGE_PLACES))
    )
    by_place = f"CASE {places} ELSE {len(LARGE_PLACES)} END"
    number = next((term for term in terms if term.isdigit()), None)
    if not number:
        return by_place
    # The house number follows the street word; "- 40" is a flat number.
    house = f"[[:alpha:]] {number}"
    params.update(
        exact=house + "$",
        flat=house + " ?- ?[^,]*$",
        suffix=house + "[^0-9,][^,]*$",
    )
    return f"""CASE WHEN min(c.address) ~ :exact THEN 0 WHEN min(c.address) ~ :flat THEN 1
        WHEN min(c.address) ~ :suffix THEN 2 ELSE 3 END, {by_place}"""


def addresses(q, limit, offset):
    """Search registered addresses, not properties or owners. Exact code groups."""
    require_publication()
    terms = [search_text(part) for part in re.split(r"[\s,]+", q.strip()) if part]
    if not terms:
        return {"items": [], "total": 0}
    params = {"limit": limit, "offset": offset}
    matching = f"""FROM discovery_companies d JOIN companies c USING(registration_number)
          WHERE c.data->>'addressid' ~ '^[0-9]{{9}}$' AND c.address IS NOT NULL
          AND {_address_conditions(terms, params)}"""
    order = _address_order(terms, params)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '4s'"))
        discovery.ready(conn)
        total = conn.execute(
            text("SELECT count(DISTINCT c.data->>'addressid') " + matching), params
        ).scalar_one()
        rows = (
            conn.execute(
                text(f"""SELECT c.data->>'addressid' AS code, min(c.address) AS address,
              coalesce(
                min(c.registration_number) FILTER (WHERE c.registration_number ~ '^[0-9]{{11}}$' AND c.status='active'),
                min(c.registration_number) FILTER (WHERE c.registration_number ~ '^[0-9]{{11}}$')) AS company,
              count(*) AS company_count {matching}
              GROUP BY c.data->>'addressid' ORDER BY {order}, min(c.address), c.data->>'addressid'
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


def _company_result(row):
    number = row["registration_number"]
    return {
        "id": number,
        "title": row["name"],
        "description": _joined(number, row.get("address")),
        "href": f"/company/{quote(number, safe='')}",
        "status": row.get("status"),
    }


def _person_result(row):
    reference = row["reference"]
    # Directory rows of professional registers carry a "kind"; UR role profiles do not.
    if "kind" in row:
        return {
            "id": "professional:" + reference,
            "title": row["name"],
            "description": "Profesionālā reģistra ieraksts",
            "href": f"/professional/{quote(reference, safe='')}",
        }
    return {
        "id": "person:" + reference,
        "title": row["name"],
        "description": _count(row.get("company_count", 0), "uzņēmums", "uzņēmumi")
        + " · reģistra lomas",
        "href": f"/person/{quote(reference, safe='')}",
    }


def _project_result(row):
    return {
        "id": row["id"],
        "title": row["name"],
        "description": _joined(row.get("program_label"), row.get("number"), row.get("status")),
        "href": f"/funding/{quote(row['id'], safe='')}",
    }


def _procurement_result(row):
    return {
        "id": row["id"],
        "title": row.get("title") or row.get("procurement_identifier") or "Līguma dokuments",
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


def _address_result(row):
    company = row.get("company")
    return {
        "id": row["code"],
        "title": row["address"],
        "description": _count(row["company_count"], "reģistrēts uzņēmums", "reģistrēti uzņēmumi")
        + " · adrese",
        "href": f"/company/{quote(company, safe='')}?section=address#details"
        if company
        else "/companies?" + urlencode({"location": row["address"], "status": "all"}),
    }


def _industry_result(row):
    return {
        "id": row["code"],
        "title": row["name"],
        "description": "NACE " + row["code"],
        "href": "/companies?" + urlencode({"industry": row["code"]}),
    }


_RESULT_VIEWS = {
    "companies": _company_result,
    "people": _person_result,
    "projects": _project_result,
    "procurement": _procurement_result,
    "addresses": _address_result,
    "industries": _industry_result,
}


def result(kind, row):
    """Only allowlisted fields leave the endpoint; source JSON never does."""
    return _RESULT_VIEWS[kind](row)


def _find(kind, q, limit, offset):
    """The category's own search: ``{items, total}`` in its source shape."""
    if kind == "companies":
        return services.search_companies(q, limit, offset)
    if kind == "people":
        return services.search_person_directory(q, limit, offset)
    if kind == "projects":
        require_publication()
        return published_projects.search(q=q, limit=limit, offset=offset)
    if kind == "procurement":
        return procurement_documents.search(q=q, limit=limit, offset=offset)
    if kind == "addresses":
        return addresses(q, limit, offset)
    return industries(q, limit, offset)


def _category_results(kind, q, limit, offset):
    """(results in the shared shape, total) of one category."""
    found = _find(kind, q, limit, offset)
    # Companies found only by name similarity (a typo) say so on every hit.
    similar = {"similar": True} if found.get("match") == "similar" else {}
    items = [{**result(kind, row), "kind": kind, **similar} for row in found["items"]]
    return items, found["total"]


def _requested_kinds(kind):
    if kind != "all":
        return [kind]
    # Company-only mode leaves people out of a mixed search instead of reporting
    # them unavailable; asking for them alone is refused by the people service.
    return [k for k in KINDS if k != "people" or person_publication_enabled()]


def search(q, kind="all", offset=0):
    require_publication()
    q = q.strip()
    if kind not in ("all", *KINDS) or offset < 0 or offset > MAX_OFFSET:
        raise HTTPException(422, "Nederīgi meklēšanas parametri.")
    kinds = _requested_kinds(kind)
    if len(q) < 2:
        return {
            "items": [],
            "total": 0,
            "counts": {},
            "unavailable": [],
            "next_offset": None,
            "limited": False,
        }
    # Each category owns the same offset. The response is a mixed batch, not a
    # cross-register relevance ranking or a deduplicated count of legal entities.
    limit = 4 if kind == "all" else 20
    items, counts, unavailable = [], {}, []
    for category in kinds:
        try:
            results, counts[category] = _category_results(category, q, limit, offset)
            items += results
        except (PublicationUnavailable, SQLAlchemyError, HTTPException) as exc:
            if kind != "all":
                raise
            # A disabled/unavailable category is not an empty search result.
            logger.warning(
                "Universal search category unavailable: %s (%s)",
                category,
                type(exc).__name__,
            )
            unavailable.append(category)
            counts[category] = None
    if len(unavailable) == len(kinds):
        raise HTTPException(503, "Meklēšana īslaicīgi nav pieejama.")
    next_offset = offset + limit
    has_more = any(total is not None and total > next_offset for total in counts.values())
    return {
        "items": items,
        "total": sum(n for n in counts.values() if n is not None),
        "counts": counts,
        "unavailable": unavailable,
        # Restart a partial mixed search before paging; otherwise a recovered
        # source would skip the rows at offsets it never successfully served.
        "next_offset": next_offset
        if has_more and not unavailable and next_offset <= MAX_OFFSET
        else None,
        "limited": has_more and next_offset > MAX_OFFSET,
    }


@router.get("/api/v1/search")
def universal_search(
    q: str = Query(default="", max_length=200),
    kind: Kind = "all",
    offset: int = Query(default=0, ge=0, le=MAX_OFFSET),
):
    return search(q, kind, offset)
