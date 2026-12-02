"""Parsers for the international XML sanctions lists: EU, UN, OFAC and UK.

Each parser takes the downloaded bytes and returns ``(entries, version)``. A
changed root element fails closed with ``ValueError``, so a new schema is never
silently read as an empty list.
"""

import re
import xml.etree.ElementTree as ET

from .sanctions_entries import clean, entry, iso, unique
from .sanctions_sources import SOURCES

# Each list's published date formats (see sanctions_entries.iso).
ISO_DATE = ("%Y-%m-%d",)  # EU and UN
OFAC_PUBLISH_DATE = ("%m/%d/%Y",)
OFAC_BIRTH_DATE = ("%d %b %Y",)
UK_DATE = ("%d/%m/%Y",)

def _text(element, path):
    found = element.find(path) if element is not None else None
    return clean(found.text) if found is not None and found.text else None


def _texts(element, path):
    return [value for node in element.findall(path) if (value := clean(node.text))]


# --- EU -----------------------------------------------------------------------

EU_NS = "{http://eu.europa.ec/fpi/fsd/export}"
# Identification types that are organisation numbers (personal documents are never kept).
EU_ID_TYPES = ("regnumber", "taxid", "euvat", "fiscalcode", "tradelic")


def parse_eu(body):
    root = ET.fromstring(body)
    if root.tag != f"{EU_NS}export":
        raise ValueError("EU sanctions schema changed")
    version = root.get("generationDate")
    entries = [
        item
        for node in root.findall(f"{EU_NS}sanctionEntity")
        if (item := _eu_entry(node)) is not None
    ]
    return entries, version


def _eu_names(node):
    """(strong names with Latin-script ones first, weak names)."""
    names, weak = [], []
    for alias in node.findall(f"{EU_NS}nameAlias"):
        whole = clean(alias.get("wholeName"))
        (names if alias.get("strong", "true") == "true" else weak).append(whole)
    # Latin-script names first: the primary name shown is then readable and matchable.
    return sorted(unique(names), key=lambda n: not re.search("[A-Za-z]", n)), weak


def _eu_identifiers(node):
    identifiers = []
    for ident in node.findall(f"{EU_NS}identification"):
        if ident.get("identificationTypeCode") not in EU_ID_TYPES:
            continue
        number = clean(ident.get("number"))
        if number:
            identifiers.append({
                'type': ident.get('identificationTypeDescription') or ident.get('identificationTypeCode'),
                'number': number,
                'country': ident.get('countryIso2Code') if ident.get('countryIso2Code') != '00' else None,
            })  # fmt: skip
    return identifiers


def _eu_entry(node):
    """One sanctionEntity as an entry; None when it has no strong name."""
    subject = node.find(f"{EU_NS}subjectType")
    code = subject.get("code") if subject is not None else None
    names, weak = _eu_names(node)
    if not names:
        return None
    regulations = node.findall(f"{EU_NS}regulation")
    listed = node.get("designationDate") or min(
        (r.get("publicationDate") for r in regulations if r.get("publicationDate")),
        default=None,
    )
    first = regulations[0] if regulations else None
    return entry(
        "eu_fsf",
        node.get("euReferenceNumber") or node.get("logicalId"),
        "person" if code == "person" else "entity",
        names[0],
        aliases=names[1:],
        weak_aliases=weak,
        identifiers=_eu_identifiers(node),
        birth_dates=[
            b.get("birthdate") or b.get("year")
            for b in node.findall(f"{EU_NS}birthdate")
        ],
        nationalities=[
            c.get("countryDescription") for c in node.findall(f"{EU_NS}citizenship")
        ],
        regimes=[r.get("programme") for r in regulations],
        legal_reference="; ".join(unique(r.get("numberTitle") for r in regulations))
        or None,
        listed_on=iso(listed, ISO_DATE),
        url=_text(first, f"{EU_NS}publicationUrl") if first is not None else None,
        countries=[
            a.get("countryDescription") for a in node.findall(f"{EU_NS}address")
        ],
        details={"un_reference": node.get("unitedNationId") or None},
    )


# --- UN -----------------------------------------------------------------------

UN_SUBJECTS = (
    ("person", "INDIVIDUAL", "INDIVIDUAL_ALIAS"),
    ("entity", "ENTITY", "ENTITY_ALIAS"),
)


def parse_un(body):
    root = ET.fromstring(body)
    if root.tag != "CONSOLIDATED_LIST":
        raise ValueError("UN sanctions schema changed")
    entries = [
        item
        for kind, tag, alias_tag in UN_SUBJECTS
        for node in root.iter(tag)
        if (item := _un_entry(node, kind, tag, alias_tag)) is not None
    ]
    return entries, root.get("dateGenerated")


def _un_aliases(node, alias_tag):
    """(good aliases, low-quality aliases)."""
    good, low = [], []
    for alias in node.findall(alias_tag):
        value = _text(alias, "ALIAS_NAME")
        (low if _text(alias, "QUALITY") == "Low" else good).append(value)
    return good, low


def _un_entry(node, kind, tag, alias_tag):
    """One INDIVIDUAL/ENTITY node as an entry; None when it has no name."""
    parts = [
        _text(node, f) for f in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")
    ]
    name = clean(" ".join(p for p in parts if p))
    if not name:
        return None
    good, low = _un_aliases(node, alias_tag)
    births = [
        _text(birth, "DATE") or _text(birth, "YEAR")
        for birth in node.findall("INDIVIDUAL_DATE_OF_BIRTH")
    ]
    reference = _text(node, "REFERENCE_NUMBER")
    return entry(
        "un_sc",
        reference or _text(node, "DATAID"),
        kind,
        name,
        aliases=good,
        weak_aliases=low,
        birth_dates=[b[:10] if b else b for b in births],
        nationalities=_texts(node, "NATIONALITY/VALUE"),
        regimes=[_text(node, "UN_LIST_TYPE")],
        legal_reference=f"ANO DP saraksts {reference}" if reference else None,
        listed_on=iso(_text(node, "LISTED_ON"), ISO_DATE),
        url=SOURCES["un_sc"]["list_url"],
        countries=_texts(node, f"{tag}_ADDRESS/COUNTRY"),
    )


# --- OFAC ---------------------------------------------------------------------

OFAC_DETAILS = "https://sanctionssearch.ofac.treas.gov/Details.aspx?id="
OFAC_TYPES = {
    "Individual": "person",
    "Entity": "entity",
    "Vessel": "vessel",
    "Aircraft": "aircraft",
}
OFAC_ID_TYPES = (
    "Registration Number",
    "Tax ID No.",
    "V.A.T. Number",
    "Business Registration Number",
    "Company Number",
)


def parse_ofac(source, body):
    root = ET.fromstring(body)
    ns = root.tag[: root.tag.index("}") + 1] if root.tag.startswith("{") else ""
    if not root.tag.endswith("sdnList"):
        raise ValueError("OFAC schema changed")
    version = iso(_text(root, f"{ns}publshInformation/{ns}Publish_Date"), OFAC_PUBLISH_DATE)
    entries = [
        item
        for node in root.findall(f"{ns}sdnEntry")
        if (item := _ofac_entry(source, node, ns)) is not None
    ]
    return entries, version


def _ofac_name(node, ns):
    return clean(
        " ".join(
            filter(None, (_text(node, f"{ns}firstName"), _text(node, f"{ns}lastName")))
        )
    )


def _ofac_aliases(node, ns):
    """(strong aliases, weak aliases)."""
    strong, weak = [], []
    for aka in node.findall(f"{ns}akaList/{ns}aka"):
        (weak if _text(aka, f"{ns}category") == "weak" else strong).append(
            _ofac_name(aka, ns)
        )
    return strong, weak


def _ofac_identifiers(node, ns):
    return [
        {
            "type": _text(i, f"{ns}idType"),
            "number": _text(i, f"{ns}idNumber"),
            "country": _text(i, f"{ns}idCountry"),
        }
        for i in node.findall(f"{ns}idList/{ns}id")
        if _text(i, f"{ns}idType") in OFAC_ID_TYPES and _text(i, f"{ns}idNumber")
    ]


def _ofac_entry(source, node, ns):
    """One sdnEntry as an entry; None without a UID or a name."""
    uid = _text(node, f"{ns}uid")
    name = _ofac_name(node, ns)
    if not uid or not name:
        return None
    strong, weak = _ofac_aliases(node, ns)
    programs = _texts(node, f"{ns}programList/{ns}program")
    return entry(
        source,
        uid,
        OFAC_TYPES.get(_text(node, f"{ns}sdnType"), "entity"),
        name,
        aliases=strong,
        weak_aliases=weak,
        identifiers=_ofac_identifiers(node, ns),
        birth_dates=[
            iso(v, OFAC_BIRTH_DATE) or v
            for v in _texts(
                node, f"{ns}dateOfBirthList/{ns}dateOfBirthItem/{ns}dateOfBirth"
            )
        ],
        nationalities=_texts(node, f"{ns}nationalityList/{ns}nationality/{ns}country")
        + _texts(node, f"{ns}citizenshipList/{ns}citizenship/{ns}country"),
        regimes=programs,
        legal_reference=", ".join(programs) or None,
        url=OFAC_DETAILS + uid,
        countries=_texts(node, f"{ns}addressList/{ns}address/{ns}country"),
    )


# --- UK -----------------------------------------------------------------------

UK_TYPES = {"Individual": "person", "Entity": "entity", "Ship": "vessel"}


def parse_uk(body):
    root = ET.fromstring(body)
    if root.tag != "Designations":
        raise ValueError("UK sanctions schema changed")
    entries = [
        item
        for node in root.findall("Designation")
        if (item := _uk_entry(node)) is not None
    ]
    return entries, iso(_text(root, "DateGenerated"), UK_DATE)


def _uk_names(node):
    """(primary name, other names, low-strength aliases); the first other name stands in
    for a missing primary name."""
    names, weak, primary = [], [], None
    for item in node.findall("Names/Name"):
        value = clean(" ".join(_text(item, f"Name{i}") or "" for i in range(1, 7)))
        kind = (_text(item, "NameType") or "").casefold()
        if kind == "primary name" and primary is None:
            primary = value
        elif (_text(item, "AliasStrength") or "").startswith("Low"):
            weak.append(value)
        else:
            names.append(value)
    return primary or (names[0] if names else None), names, weak


def _uk_entry(node):
    """One Designation as an entry; None without a unique ID or a name."""
    unique_id = _text(node, "UniqueID")
    primary, names, weak = _uk_names(node)
    if not unique_id or not primary:
        return None
    identifiers = [
        {"type": "Business Registration Number", "number": value, "country": None}
        for value in _texts(
            node,
            "EntityDetails/Entity/BusinessRegistrationNumbers/BusinessRegistrationNumber",
        )
    ]
    return entry(
        "uk_fcdo",
        unique_id,
        UK_TYPES.get(_text(node, "IndividualEntityShip"), "entity"),
        primary,
        aliases=names,
        weak_aliases=weak,
        identifiers=identifiers,
        birth_dates=[
            iso(v, UK_DATE) or v for v in _texts(node, "IndividualDetails/Individual/DOBs/DOB")
        ],
        nationalities=_texts(
            node, "IndividualDetails/Individual/Nationalities/Nationality"
        ),
        regimes=[_text(node, "RegimeName")],
        legal_reference=_text(node, "RegimeName"),
        listed_on=iso(_text(node, "DateDesignated"), UK_DATE),
        url=SOURCES["uk_fcdo"]["list_url"],
        countries=_texts(node, "Addresses/Address/AddressCountry"),
        details={"sanctions_imposed": _text(node, "SanctionsImposed")},
    )
