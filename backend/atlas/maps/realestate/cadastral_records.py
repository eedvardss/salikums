"""Allowlisted public facts parsed from single VZD cadastral XML items.

Each parser returns rows for the ``facts`` table. Person names never exist in these
resources; ownership keeps only the published legal status and person type.
"""

import math
import re
from datetime import date

NS = "{http://ivis.eps.gov.lv/XMLSchemas/100007/CadastreRegistry/v1-0}"


def _text(element, path):
    value = element.findtext("/".join(NS + part for part in path.split("/")), "")
    return value.strip()[:600]


def _number(value):
    try:
        if isinstance(value, bool) or not re.fullmatch(r"\d+(?:\.\d+)?", str(value)):
            return None
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (ValueError, TypeError):
        return None


def iso_date(value):
    """The date as ISO text, or "" when the source value is not one."""
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        return ""


def _int(value, low=0, high=100_000):
    return int(value) if re.fullmatch(r"-?\d{1,6}", value) and low <= int(value) <= high else None


# Explication areas (BuildingOrPremiseGroupExplicationData) in source nesting order.
_AREAS = {
    "TotalArea": "total",
    "ExpedientArea": "useful",
    "FlatTotalArea": "flats",
    "LivingArea": "living",
    "FlatAuxArea": "flatAuxiliary",
    "FlatOuterArea": "flatOuter",
    "NonlivingTotalArea": "nonResidential",
    "SharedArea": "shared",
}
_ELEMENT_ORDER = [
    "Pamati",
    "Sienas (vertikālā konstrukcija)",
    "Pārsegumi",
    "Jumta nesošā konstrukcija",
    "Jumta segums",
    "Fasāde",
    "Inženierbūve",
    "Neklasificēts",
]


def _building_detail(element, basic):
    facts = _wear_facts(basic)
    count = _int(_text(basic, "BuildingPregCount"))
    if count is not None:
        facts["premiseGroupCount"] = count
    kind = _text(element, "BuildingTypeData/BuildingKind/BuildingKindName")
    if kind:
        facts["kindName"] = kind
    if elements := _construction_elements(element):
        facts["elements"] = elements
    if volume := _volume(element):
        facts["volumeM3"] = volume
    if areas := _explication_areas(element):
        facts["areas"] = areas
    improvements = [
        _text(row, "ImprovementTypeName")
        for row in element.findall(
            f"{NS}ImprovementItemData/{NS}ImprovementList/{NS}ImprovementData"
        )
    ]
    if any(improvements):
        facts["improvements"] = sorted({i for i in improvements if i})[:30]
    # VZD records unauthorised construction in the official building name.
    if "patvaļīga būvniecība" in _text(basic, "BuildingName").lower():
        facts["unauthorised"] = True
    return facts


def _wear_facts(basic):
    facts = {}
    wear = _text(basic, "BuildingDeprecation")
    # Groups V1–V5 are MK 2020-02-18 Nr. 103, annex 6; a few objects carry a bare percentage.
    if re.fullmatch(r"V[1-5]", wear):
        facts["wearGroup"] = wear
    elif _int(wear, 0, 100) is not None:
        facts["wearPercent"] = int(wear)
    if wear and iso_date(_text(basic, "BuildingDepValDate")):
        facts["wearDate"] = iso_date(_text(basic, "BuildingDepValDate"))
    return facts


def _construction_elements(element):
    elements = []
    for row in element.findall(f"{NS}BuildingElementData/{NS}ConstructionDataList"):
        name = _text(row, "BuildingElementName")
        materials = [
            _text(m, "MaterialKindName")
            for m in row.findall(
                f"{NS}BuildingElementMaterialKindList/{NS}BuildingElementMaterialKind"
            )
        ]
        year = _int(_text(row, "BuildingElementExploitYear"), 1000, 2100)
        if name and (any(materials) or year):
            elements.append(
                {"name": name, "materials": [m for m in materials if m][:6], "year": year}
            )
    # Canonical order: duplicate source records list the same elements in varying order.
    elements.sort(
        key=lambda e: (
            _ELEMENT_ORDER.index(e["name"]) if e["name"] in _ELEMENT_ORDER else 99,
            e["name"],
        )
    )
    return elements[:20]


def _volume(element):
    """The last published construction volume in cubic metres, or None."""
    volume = None
    for row in element.findall(f"{NS}BuildingAmountList/{NS}BuildingAmountData"):
        amount = _number(_text(row, "BuildingAmountQuantity"))
        if (
            _text(row, "BuildingAmountKind/AmountKindName") == "Būvtilpums"
            and _text(row, "BuildingAmountMeasure/MeasureKindName") == "kub.m."
            and amount
        ):
            volume = amount
    return volume


def _explication_areas(element):
    explication = element.find(f"{NS}BuildingOrPremiseGroupExplicationData")
    if explication is None:
        return {}
    areas = {}
    for tag, target in _AREAS.items():
        found = explication.find(f".//{NS}{tag}")
        number = _number((found.text or "").strip()) if found is not None else None
        if number is not None:
            areas[target] = number
    return areas


_PERSON_TYPES = ("fiziska persona", "juridiska persona", "valsts", "pašvaldība", "cits")
_OWNERSHIP_STATUSES = (
    "Īpašnieks",
    "Tiesiskais valdītājs",
    "Lietotājs",
    "Apbūves tiesīgais (īpašnieks)",
    "Apbūves tiesīgais (tiesiskais valdītājs)",
)
_PROPERTY_OBJECTS = {
    "Zemes vienība": "parcel",
    "Būve": "building",
    "Būve(FSO)": "building",
    "Telpu grupa": "premisegroup",
}
_OBJECT_PATTERNS = {
    "parcel": r"\d{11}",
    "property": r"\d{11}",
    "building": r"\d{14}",
    "premisegroup": r"\d{17}",
}


def _relation(element, allowed):
    kind = _text(element, "ObjectRelation/ObjectType").lower().replace(" ", "")
    reference = _text(element, "ObjectRelation/ObjectCadastreNr")
    if kind in allowed and re.fullmatch(_OBJECT_PATTERNS[kind], reference):
        return kind, reference
    return None


def _premisegroup_rows(element):
    basic = element.find(f"{NS}PremiseGroupBasicData")
    relation = _relation(element, ("building",))
    if basic is None or relation is None:
        return None
    reference = _text(basic, "PremiseGroupCadastreNr")
    if not re.fullmatch(r"\d{17}", reference):
        return None
    facts = {"reference": reference}
    for target, field in [
        ("name", "PremiseGroupName"),
        ("useCode", "PremiseGroupUseKind/PremiseGroupUseKindId"),
        ("use", "PremiseGroupUseKind/PremiseGroupUseKindName"),
        ("acceptedYears", "PremiseGroupAcceptionYears"),
    ]:
        if value := _text(basic, field):
            facts[target] = value[:200]
    floor = _int(_text(basic, "PremiseGroupBuildingFloor"), -10, 200)
    premises = _int(_text(basic, "PremiseGroupPremiseCount"))
    area = _number(_text(basic, "PremiseGroupArea"))
    facts.update(
        {
            k: v
            for k, v in [("floor", floor), ("premises", premises), ("areaM2", area)]
            if v is not None
        }
    )
    # Child rows are keyed "<building>:<group>" for an indexed range lookup.
    return [("premisegroup", f"{relation[1]}:{reference}", facts)]


def _property_rows(element):
    reference = _text(element, "CadastreObjectIdData/ProCadastreNr")
    kind = _text(element, "CadastreObjectIdData/PropertyKind")
    if not re.fullmatch(r"\d{11}", reference) or not kind:
        return None
    objects = _property_objects(element)
    facts = {"reference": reference, "kind": kind, "objects": objects[:500]}
    if division := _text(element, "CadastreObjectIdData/ShareFlatProperty"):
        facts["division"] = division
    # One summary row plus "<object>:<property>" index rows for reverse lookup.
    return [("property", reference, facts)] + [
        ("property", f"{o['reference']}:{reference}", {}) for o in objects[:500]
    ]


def _property_objects(element):
    objects = []
    for row in element.findall(f"{NS}PropertyContentData/{NS}ObjectList/{NS}ObjectData"):
        typ = _PROPERTY_OBJECTS.get(_text(row, "ObjectKindData"))
        ref = _text(row, "ObjectCadastreNrData")
        if typ and re.fullmatch(_OBJECT_PATTERNS[typ], ref):
            parts, total = (
                _int(_text(row, "ShareParts"), 0, 10**9),
                _int(_text(row, "NrOfShares"), 1, 10**9),
            )
            share = [parts, total] if parts is not None and total else None
            objects.append({"type": typ, "reference": ref, "share": share})
    return objects


def _ownership_rows(element):
    relation = _relation(element, ("property", "building"))
    if relation is None:
        return None
    owners = []
    for row in element.findall(f"{NS}OwnershipStatusKindList/{NS}OwnershipStatusKind"):
        status, person = _text(row, "OwnershipStatus"), _text(row, "PersonStatus")
        # Only the public legal status and person type exist in the source; no names.
        if (
            status in _OWNERSHIP_STATUSES
            and person in _PERSON_TYPES
            and [status, person] not in owners
        ):
            owners.append([status, person])
    return [(*relation, {"owners": owners[:20]})]


def _mark_rows(element):
    relation = _relation(element, ("parcel", "building", "property"))
    if relation is None:
        return None
    marks = []
    for row in element.findall(f"{NS}MarkList/{NS}MarkRecData"):
        code, name = _text(row, "MarkType"), _text(row, "MarkDescription")
        if re.fullmatch(r"\d{2,4}", code) and name:
            marks.append(
                {
                    "code": code,
                    "name": name,
                    "date": iso_date(_text(row, "MarkDate")),
                    "area": _number(_text(row, "MarkArea")),
                }
            )
    return [(*relation, {"marks": marks[:50]})] if marks else None


def _object_relation(element):
    """The (kind, reference) of a parcel or building relation, or None."""
    kind = _text(element, "ObjectRelation/ObjectType")
    reference = _text(element, "ObjectRelation/ObjectCadastreNr")
    if kind not in ("PARCEL", "BUILDING") or not re.fullmatch(
        r"\d{11}" if kind == "PARCEL" else r"\d{14}", reference
    ):
        return None
    return kind.lower(), reference


def _encumbrance_record(element):
    relation = _object_relation(element)
    if relation is None:
        return None
    items = []
    for row in element.findall(f"{NS}EncumbranceList/{NS}EncumbranceRowData"):
        code = _text(row, "EncumbranceKind/EncumbranceKindId")
        name = _text(row, "EncumbranceKind/EncumbranceKindName")
        if not code or not name:
            continue
        items.append(
            {
                "code": code,
                "name": name,
                "date": iso_date(_text(row, "EncumbranceEstablishDate")),
                "area": _number(_text(row, "EncumbranceArea")),
                "unit": _text(row, "EncumbranceMeasure"),
                "number": _text(row, "EncumbranceNr"),
            }
        )
    return *relation, {"encumbrances": items[:100], "encumbranceCount": len(items)}


def _valuation_record(element):
    relation = _object_relation(element)
    if relation is None:
        return None
    values = []
    for row in element.findall(f"{NS}ValuationDataList/{NS}ValuationRowData"):
        typ = _text(row, "ValueType")
        amount = _number(_text(row, "ObjectCadastralValue"))
        dated = iso_date(_text(row, "ObjectCadastralValueDate"))
        # Forecast/projected values are deliberately not represented as current.
        if typ in ("fisc", "univ") and amount is not None and dated:
            values.append(
                {
                    "kind": typ,
                    "amount": amount,
                    "date": dated,
                    "description": _text(row, "ValDescription"),
                }
            )
    return *relation, {"values": values}


_BUILDING_TEXTS = [
    ("name", "BuildingName"),
    ("useCode", "BuildingUseKind/BuildingUseKindId"),
    ("use", "BuildingUseKind/BuildingUseKindName"),
    ("useStartYear", "BuildingExploitYear"),
    ("acceptedYears", "BuildingAcceptionYears"),
    ("surveyDate", "BuildingSurveyDate"),
]
_BUILDING_FLAGS = [
    ("Prereg", "preregistered"),
    ("NotExist", "notExisting"),
    ("NotForLandBook", "notForLandBook"),
]
_BUILDING_NUMBERS = {
    "footprintM2": "BuildingConstrArea",
    "floors": "BuildingGroundFloors",
    "undergroundFloors": "BuildingUndergroundFloors",
}


def _register_record(resource, element):
    """A parcel or building record from its own register resource."""
    stem = resource.title()
    basic = element.find(f"{NS}{stem}BasicData")
    if basic is None:
        return None
    reference = _text(basic, stem + "CadastreNr")
    if not re.fullmatch(r"\d{11}" if resource == "parcel" else r"\d{14}", reference):
        return None
    mappings = {"areaM2": stem + "Area"}
    if resource == "building":
        mappings.update(_BUILDING_NUMBERS)
        facts = _building_facts(element, basic)
    else:
        facts = _parcel_facts(element)
    for target, field in mappings.items():
        number = _number(_text(basic, field))
        if number is not None:
            facts[target] = number
    return resource, reference, facts


def _building_facts(element, basic):
    facts = {target: value for target, field in _BUILDING_TEXTS if (value := _text(basic, field))}
    facts.update({target: True for field, target in _BUILDING_FLAGS if _text(basic, field)})
    facts.update(_building_detail(element, basic))
    # Explicit source relation only: not cadastral-prefix inference.
    relations = [
        _text(relation, "ObjectCadastreNr")
        for relation in element.findall(f"{NS}ObjectRelation")
        if _text(relation, "ObjectType") == "PARCEL"
    ]
    relations = [cad for cad in relations if re.fullmatch(r"\d{11}", cad)]
    if relations:
        facts["parcelReferences"] = sorted(set(relations))
    return facts


def _parcel_facts(element):
    purposes = []
    for purpose in element.findall(f"{NS}LandPurposeList/{NS}LandPurposeData"):
        name = _text(purpose, "LandPurposeKind/LandPurposeKindName")
        code = _text(purpose, "LandPurposeKind/LandPurposeKindId")
        area = _number(_text(purpose, "LandPurposeArea"))
        if name and code:
            purposes.append({"code": code, "name": name, "areaM2": area})
    facts = {"purposes": purposes[:30]}
    surveys = [
        iso_date(_text(e, "SurveyDate")) for e in element.findall(f"{NS}SurveyList/{NS}SurveyData")
    ]
    if any(surveys):
        facts["surveyDate"] = max(surveys)
    return facts


_PARSERS = {
    "premisegroup": _premisegroup_rows,
    "property": _property_rows,
    "ownership": _ownership_rows,
    "mark": _mark_rows,
    "encumbrance": _encumbrance_record,
    "valuation": _valuation_record,
}


def cadastral_record(resource, element):
    """The (kind, reference, facts) row of one source item, a list of such rows, or None."""
    parser = _PARSERS.get(resource)
    return parser(element) if parser else _register_record(resource, element)
