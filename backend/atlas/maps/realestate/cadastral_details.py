"""Building, premises, ownership-type, mark and value-composition facts for one cadastral object.

Reads the remaining VZD cadastre open-data resources (Property, Ownership, PremiseGroup, Mark)
through the bounded municipal-packet index in map_cadastral_profile. Ownership is limited to
the public legal status and person type the source publishes; no names or codes exist there.
"""

import json
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response

from . import cadastral_profile as cadastre
from .tax import LAW_URL, estimate

router = APIRouter(prefix="/api/v1/map/cadastre/details", tags=["map"])
FLAT_PROPERTIES = ("Dzīvokļa īpašums", "Paātrināti privatizēts dzīvoklis")
BUILDING_FIELDS = (
    "kindName",
    "wearGroup",
    "wearPercent",
    "wearDate",
    "elements",
    "volumeM3",
    "areas",
    "premiseGroupCount",
    "improvements",
    "unauthorised",
    "notForLandBook",
)
RIGA_RULES = "https://www.riga.lv/lv/nekustama-ipasuma-nodoklis"


def municipality(region):
    from ..vector.cadastre import connect

    with connect() as db:
        for (value,) in db.execute("SELECT value FROM regions"):
            row = json.loads(value)
            if row.get("code") == region:
                return re.sub(r"^\d+\.\s*", "", row.get("name", ""))
    return ""


def mark_label(code, name):
    # Mark types 1001–1299 / 2001–2099 name a public lake / river (Civillikuma 1. pielikums).
    if re.fullmatch(r"1[0-2]\d\d", code):
        return f"Publiskais ezers · {name}"
    if re.fullmatch(r"20\d\d", code):
        return f"Publiskā upe · {name}"
    return name


def _ownership(properties, owners, building_owners):
    groups = {}
    whole = []
    for ref, prop in sorted(properties.items()):
        pairs = owners.get(ref, {}).get("owners", [])
        if prop["kind"] in FLAT_PROPERTIES:
            group = groups.setdefault(
                prop["kind"],
                {"kind": prop["kind"], "count": 0, "persons": {}, "mixed": 0, "unknown": 0},
            )
            group["count"] += 1
            persons = {person for _, person in pairs}
            for person in persons:
                group["persons"][person] = group["persons"].get(person, 0) + 1
            group["mixed"] += len(persons) > 1
            group["unknown"] += not persons
        else:
            whole.append(
                {
                    "reference": ref,
                    "kind": prop["kind"],
                    "division": prop.get("division", ""),
                    "owners": pairs,
                }
            )
    return {
        "properties": whole[:10],
        "flats": list(groups.values()),
        "building": building_owners,
    }


class _Attempts:
    """Run source lookups, recording each resource's preparation date or its unavailability."""

    def __init__(self, unavailable):
        self.unavailable = unavailable
        self.prepared = {}

    def __call__(self, resource, call):
        try:
            value, source = call()
            self.prepared[resource] = source.get("preparedAt", "")
            return value
        except Exception:  # noqa: BLE001 - any source failure is reported as unavailable
            if resource not in self.unavailable:
                self.unavailable.append(resource)
            return None

    def sources(self):
        return [{"resource": k, "preparedAt": v} for k, v in sorted(self.prepared.items()) if v]


def details(kind, reference):
    region = cadastre.region_of(kind, reference)
    result = {
        "kind": kind,
        "reference": reference,
        "municipality": municipality(region),
        "building": None,
        "premiseGroups": [],
        "premiseGroupsLimited": False,
        "ownership": None,
        "marks": [],
        "composition": None,
        "tax": None,
        "sources": [],
        "unavailable": [],
    }
    attempt = _Attempts(result["unavailable"])
    if kind == "building":
        result.update(_building_facts(attempt, region, reference))
    properties, owners = _linked_properties(attempt, region, reference)
    building_owners = _building_owners(attempt, region, reference) if kind == "building" else []
    if owners is not None and not {"property", "ownership"} & set(result["unavailable"]):
        result["ownership"] = _ownership(properties, owners, building_owners)

    whole = [p for p in properties.values() if p["kind"] not in FLAT_PROPERTIES]
    marks = _marks(attempt, region, kind, reference, whole)
    if marks is not None:
        result["marks"] = marks

    # Value composition: the undivided property holding this object, else the object itself.
    holder = whole[0] if len(whole) == 1 else None
    objects, values = _valued_objects(
        attempt, region, _composition_objects(holder, kind, reference)
    )
    if objects:
        rows = _composition_rows(attempt, region, objects, values)
        result["composition"] = _composition(holder, rows)
        result["tax"] = _tax(holder, rows, owners, region)
    result["sources"] = attempt.sources()
    return result


def _building_facts(attempt, region, reference):
    facts = (
        attempt("building", lambda: cadastre.load_facts("building", region, "building", reference))
        or {}
    )
    detail = {key: facts[key] for key in BUILDING_FIELDS if key in facts}
    found = {"building": detail or None}
    groups = attempt(
        "premisegroup",
        lambda: cadastre.child_facts("premisegroup", region, "premisegroup", reference, 1001),
    )
    if groups:
        found["premiseGroups"] = [facts for _, facts in groups[:1000]]
        found["premiseGroupsLimited"] = len(groups) > 1000
    return found


def _linked_properties(attempt, region, reference):
    """Properties holding this object and their ownership; ownership is None when it failed to load."""
    links = (
        attempt(
            "property",
            lambda: cadastre.child_facts("property", region, "property", reference, 1001),
        )
        or []
    )
    numbers = [number for number, _ in links[:1000]]
    if not numbers:
        return {}, {}
    properties = (
        attempt("property", lambda: cadastre.lookup_facts("property", region, "property", numbers))
        or {}
    )
    owners = attempt(
        "ownership", lambda: cadastre.lookup_facts("ownership", region, "property", numbers)
    )
    return properties, owners


def _building_owners(attempt, region, reference):
    direct = attempt(
        "ownership", lambda: cadastre.lookup_facts("ownership", region, "building", [reference])
    )
    return (direct or {}).get(reference, {}).get("owners", [])


def _marks(attempt, region, kind, reference, whole):
    """Marks on the object and its undivided properties, or None when the mark source failed."""
    marks = attempt("mark", lambda: cadastre.lookup_facts("mark", region, kind, [reference]))
    if marks is None:
        return None
    found = [(kind, m) for m in marks.get(reference, {}).get("marks", [])]
    if whole:
        extra = attempt(
            "mark",
            lambda: cadastre.lookup_facts(
                "mark", region, "property", [p["reference"] for p in whole]
            ),
        )
        found += [
            ("property", m) for facts in (extra or {}).values() for m in facts.get("marks", [])
        ]
    return [
        {"scope": scope, "label": mark_label(m["code"], m["name"]), "date": m["date"]}
        for scope, m in found[:50]
    ]


def _composition_objects(holder, kind, reference):
    if not holder:
        return [{"type": kind, "reference": reference}]
    return sorted(
        (o for o in holder["objects"] if o["type"] in ("parcel", "building")),
        key=lambda o: (o["type"] != "parcel", o["reference"]),
    )[:50]


def _valued_objects(attempt, region, objects):
    """Look up valuations per object type; no objects are returned when any lookup failed."""
    values = {}
    for typ in ("parcel", "building"):
        refs = [o["reference"] for o in objects if o["type"] == typ]
        if refs:
            found = attempt(
                "valuation",
                lambda typ=typ, refs=refs: cadastre.lookup_facts("valuation", region, typ, refs),
            )
            if found is None:
                return [], values
            values.update(found)
    return objects, values


def _composition_rows(attempt, region, objects, values):
    building_refs = [o["reference"] for o in objects if o["type"] == "building"]
    buildings = (
        attempt(
            "building", lambda: cadastre.lookup_facts("building", region, "building", building_refs)
        )
        if building_refs
        else {}
    ) or {}
    return [_composition_row(o, values, buildings) for o in objects]


def _composition_row(item, values, buildings):
    fiscal = [v for v in values.get(item["reference"], {}).get("values", []) if v["kind"] == "fisc"]
    facts = buildings.get(item["reference"], {})
    return {
        "type": item["type"],
        "reference": item["reference"],
        "use": facts.get("use", ""),
        "useCode": facts.get("useCode", ""),
        "flatArea": facts.get("areas", {}).get("flats"),
        "value": fiscal[0]["amount"] if len(fiscal) == 1 else None,
        "date": fiscal[0]["date"] if len(fiscal) == 1 else "",
    }


def _composition(holder, rows):
    complete = all(r["value"] is not None for r in rows)
    return {
        "property": holder["reference"] if holder else "",
        "propertyKind": holder["kind"] if holder else "",
        "divided": holder.get("division", "") if holder else "",
        "objects": [{k: v for k, v in r.items() if k not in ("useCode", "flatArea")} for r in rows],
        "total": round(sum(r["value"] for r in rows), 2) if complete else None,
    }


def _tax(holder, rows, owners, region):
    if not holder:
        tax = {"reason": "no-property"}
    elif holder.get("division"):
        tax = {"reason": "divided"}
    else:
        tax = estimate(rows)
        tax["owners"] = sorted(
            {p for _, p in (owners or {}).get(holder["reference"], {}).get("owners", [])}
        )
    tax["law"] = LAW_URL
    tax["rules"] = RIGA_RULES if region == "0001000" else ""
    return tax


@router.get("/{kind}/{reference}")
def get_details(kind: Literal["parcel", "building"], reference: str, response: Response):
    if not re.fullmatch(r"\d{11}" if kind == "parcel" else r"\d{14}", reference):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    result = details(kind, reference)
    response.headers["Cache-Control"] = (
        "no-store" if result["unavailable"] else "public, max-age=900"
    )
    return result
