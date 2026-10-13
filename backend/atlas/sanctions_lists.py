"""Official sanctions lists: download, archive and parse into normalized entries.

Sources (never OpenSanctions, whose licence forbids commercial reuse):

* ``eu_fsf``  — EU Financial Sanctions Files consolidated list (XML 1.1), European
  Commission reuse notice (Decision 2011/833/EU, attribution).
* ``un_sc``   — UN Security Council Consolidated List (XML), UN terms of use.
* ``ofac_sdn`` / ``ofac_cons`` — US Treasury OFAC SDN and consolidated non-SDN
  lists (XML), US Government works in the public domain.
* ``uk_fcdo`` — UK Sanctions List (FCDO, XML), Open Government Licence v3.0.
* ``lv_fid``  — FID data.gov.lv dataset of sanctions subjects whose funds or
  economic resources are frozen in Latvia (XLSX), CC0.
* ``lv_ur``   — UR data.gov.lv "Informācija par sankciju riskiem" (CSV), CC0:
  persons in UR registers subject to sanctions and the entities they hold roles in.

Each adapter returns entries with the list's own entry ID, subject type, primary
name, matchable aliases (low-quality/weak aliases are kept but never matched),
organisation identifiers, regimes, legal reference, listing date and an official
link. Personal identity documents and personal codes are never kept; dates of
birth are kept only as published, to let a reader tell namesakes apart.
Raw downloads are archived by SHA-256 under ``.runtime/sanctions-sources/``.
"""

import csv
import hashlib
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .crawler import USER_AGENT

RAW_ROOT = Path(__file__).resolve().parents[2] / ".runtime" / "sanctions-sources"
MAX_BYTES = 96 * 1024 * 1024
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"
LV_REGISTRATION = re.compile(r"(?<!\d)([459]\d{10})(?!\d)")
SUBJECT_TYPES = ("person", "entity", "vessel", "aircraft")

SOURCES = {
    "eu_fsf": {
        "title": "ES finanšu sankciju konsolidētais saraksts",
        "short": "ES",
        "publisher": "Eiropas Komisija",
        "list_url": "https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions",
        "resource_url": "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw",
        "hosts": ("webgate.ec.europa.eu",),
        "licence": "Eiropas Komisijas atkalizmantošanas paziņojums (Lēmums 2011/833/ES)",
        "licence_url": "https://commission.europa.eu/legal-notice_en",
    },
    "un_sc": {
        "title": "ANO Drošības padomes konsolidētais sankciju saraksts",
        "short": "ANO",
        "publisher": "ANO Drošības padome",
        "list_url": "https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list",
        "resource_url": "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
        "hosts": ("scsanctions.un.org", "unsolprodfiles.blob.core.windows.net"),
        "licence": "ANO tīmekļa vietnes lietošanas noteikumi",
        "licence_url": "https://www.un.org/en/about-us/terms-of-use",
    },
    "ofac_sdn": {
        "title": "OFAC SDN saraksts",
        "short": "OFAC SDN",
        "publisher": "ASV Valsts kases OFAC",
        "list_url": "https://ofac.treasury.gov/sanctions-list-service",
        "resource_url": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.XML",
        "hosts": (
            "sanctionslistservice.ofac.treas.gov",
            "wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com",
        ),
        "licence": "ASV valdības darbs, publiskais īpašums",
        "licence_url": "https://www.usa.gov/government-copyright",
    },
    "ofac_cons": {
        "title": "OFAC konsolidētais (ne-SDN) saraksts",
        "short": "OFAC ne-SDN",
        "publisher": "ASV Valsts kases OFAC",
        "list_url": "https://ofac.treasury.gov/sanctions-list-service",
        "resource_url": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONSOLIDATED.XML",
        "hosts": (
            "sanctionslistservice.ofac.treas.gov",
            "wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com",
        ),
        "licence": "ASV valdības darbs, publiskais īpašums",
        "licence_url": "https://www.usa.gov/government-copyright",
    },
    "uk_fcdo": {
        "title": "Apvienotās Karalistes sankciju saraksts",
        "short": "AK",
        "publisher": "AK Ārlietu, Sadraudzības un attīstības birojs (FCDO)",
        "list_url": "https://www.gov.uk/government/publications/the-uk-sanctions-list",
        "resource_url": "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml",
        "hosts": ("sanctionslist.fcdo.gov.uk",),
        "licence": "Open Government Licence v3.0",
        "licence_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
    },
    "lv_fid": {
        "title": "FID: Latvijā iesaldēti sankciju subjektu līdzekļi",
        "short": "FID iesaldētie līdzekļi",
        "publisher": "Finanšu izlūkošanas dienests",
        "list_url": "https://data.gov.lv/dati/dataset/sankciju-subjektu-lidzekli-un-saimnieciskie-resursi-kas-iesaldeti-latvija",
        "package": "sankciju-subjektu-lidzekli-un-saimnieciskie-resursi-kas-iesaldeti-latvija",
        "organization": "finansu-izlukosanas-dienests",
        "hosts": ("data.gov.lv",),
        "licence": "CC0 1.0",
        "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    },
    "lv_ur": {
        "title": "UR: informācija par sankciju riskiem",
        "short": "UR sankciju riski",
        "publisher": "Uzņēmumu reģistrs",
        "list_url": "https://data.gov.lv/dati/dataset/sanctions",
        "package": "sanctions",
        "organization": "ur",
        "hosts": ("data.gov.lv",),
        "licence": "CC0 1.0",
        "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    },
}
OFAC_DETAILS = "https://sanctionssearch.ofac.treas.gov/Details.aspx?id="
# FID resources (CKAN resource names) kept as entries: subjects, and frozen UR shares.
FID_RESOURCES = {
    "Sankciju subjekti (Excel)": "subjects",
    "UR dati par piemērotajām sankcijām (Excel)": "shares",
}


def clean(value):
    value = " ".join(unicodedata.normalize("NFC", str(value or "")).split())
    return value or None


def _text(element, path):
    found = element.find(path) if element is not None else None
    return clean(found.text) if found is not None and found.text else None


def _texts(element, path):
    return [value for node in element.findall(path) if (value := clean(node.text))]


def _unique(values):
    return list(dict.fromkeys(value for value in values if value))


def lv_numbers(text):
    """Latvian legal-entity registration numbers written in an identifier text."""
    return LV_REGISTRATION.findall(re.sub(r"(?<=\d)[\s-](?=\d)", "", text or ""))


def entry(source, entry_id, subject_type, name, **fields):
    if subject_type not in SUBJECT_TYPES:
        subject_type = "entity"
    aliases = [alias for alias in _unique(fields.pop("aliases", [])) if alias != name]
    weak = [
        alias
        for alias in _unique(fields.pop("weak_aliases", []))
        if alias != name and alias not in aliases
    ]
    return {
        "id": f"{source}:{entry_id}",
        "source_key": source,
        "entry_id": str(entry_id),
        "subject_type": subject_type,
        "name": name,
        "aliases": aliases,
        "weak_aliases": weak,
        "identifiers": fields.pop("identifiers", []),
        "birth_dates": _unique(fields.pop("birth_dates", [])),
        "nationalities": _unique(fields.pop("nationalities", [])),
        "regimes": _unique(fields.pop("regimes", [])),
        "legal_reference": fields.pop("legal_reference", None),
        "listed_on": fields.pop("listed_on", None),
        "url": fields.pop("url", None),
        # Address and registration countries, used to recognise a Latvian connection.
        "details": {
            **fields.pop("details", {}),
            "countries": _unique(fields.pop("countries", [])),
        },
    }


def iso(value, formats=("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y.", "%d.%m.%Y", "%m/%d/%Y")):
    value = clean(value)
    if not value:
        return None
    for pattern in formats:
        try:
            return (
                datetime.strptime(
                    value[:10] if pattern == "%Y-%m-%d" else value, pattern
                )
                .date()
                .isoformat()
            )
        except ValueError:
            continue
    return None


# --- EU -----------------------------------------------------------------------

EU_NS = "{http://eu.europa.ec/fpi/fsd/export}"


def parse_eu(body):
    root = ET.fromstring(body)
    if root.tag != f"{EU_NS}export":
        raise ValueError("EU sanctions schema changed")
    version = root.get("generationDate")
    entries = []
    for node in root.findall(f"{EU_NS}sanctionEntity"):
        subject = node.find(f"{EU_NS}subjectType")
        code = subject.get("code") if subject is not None else None
        names, weak = [], []
        for alias in node.findall(f"{EU_NS}nameAlias"):
            whole = clean(alias.get("wholeName"))
            (names if alias.get("strong", "true") == "true" else weak).append(whole)
        # Latin-script names first: the primary name shown is then readable and matchable.
        names = sorted(_unique(names), key=lambda n: not re.search("[A-Za-z]", n))
        if not names:
            continue
        regulations = node.findall(f"{EU_NS}regulation")
        identifiers = []
        for ident in node.findall(f"{EU_NS}identification"):
            if ident.get("identificationTypeCode") not in (
                "regnumber",
                "taxid",
                "euvat",
                "fiscalcode",
                "tradelic",
            ):
                continue
            number = clean(ident.get("number"))
            if number:
                identifiers.append({
                    'type': ident.get('identificationTypeDescription') or ident.get('identificationTypeCode'),
                    'number': number,
                    'country': ident.get('countryIso2Code') if ident.get('countryIso2Code') != '00' else None,
                })  # fmt: skip
        listed = node.get("designationDate") or min(
            (r.get("publicationDate") for r in regulations if r.get("publicationDate")),
            default=None,
        )
        first = regulations[0] if regulations else None
        entries.append(
            entry(
                "eu_fsf",
                node.get("euReferenceNumber") or node.get("logicalId"),
                "person" if code == "person" else "entity",
                names[0],
                aliases=names[1:],
                weak_aliases=weak,
                identifiers=identifiers,
                birth_dates=[
                    b.get("birthdate") or b.get("year")
                    for b in node.findall(f"{EU_NS}birthdate")
                ],
                nationalities=[
                    c.get("countryDescription")
                    for c in node.findall(f"{EU_NS}citizenship")
                ],
                regimes=[r.get("programme") for r in regulations],
                legal_reference="; ".join(
                    _unique(r.get("numberTitle") for r in regulations)
                )
                or None,
                listed_on=iso(listed),
                url=_text(first, f"{EU_NS}publicationUrl")
                if first is not None
                else None,
                countries=[
                    a.get("countryDescription") for a in node.findall(f"{EU_NS}address")
                ],
                details={"un_reference": node.get("unitedNationId") or None},
            )
        )
    return entries, version


# --- UN -----------------------------------------------------------------------


def parse_un(body):
    root = ET.fromstring(body)
    if root.tag != "CONSOLIDATED_LIST":
        raise ValueError("UN sanctions schema changed")
    entries = []
    for kind, tag, alias_tag in (
        ("person", "INDIVIDUAL", "INDIVIDUAL_ALIAS"),
        ("entity", "ENTITY", "ENTITY_ALIAS"),
    ):
        for node in root.iter(tag):
            parts = [
                _text(node, f)
                for f in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")
            ]
            name = clean(" ".join(p for p in parts if p))
            if not name:
                continue
            good, low = [], []
            for alias in node.findall(alias_tag):
                value = _text(alias, "ALIAS_NAME")
                (low if _text(alias, "QUALITY") == "Low" else good).append(value)
            births = []
            for birth in node.findall("INDIVIDUAL_DATE_OF_BIRTH"):
                births.append(_text(birth, "DATE") or _text(birth, "YEAR"))
            reference = _text(node, "REFERENCE_NUMBER")
            entries.append(
                entry(
                    "un_sc",
                    reference or _text(node, "DATAID"),
                    kind,
                    name,
                    aliases=good,
                    weak_aliases=low,
                    birth_dates=[b[:10] if b else b for b in births],
                    nationalities=_texts(node, "NATIONALITY/VALUE"),
                    regimes=[_text(node, "UN_LIST_TYPE")],
                    legal_reference=f"ANO DP saraksts {reference}"
                    if reference
                    else None,
                    listed_on=iso(_text(node, "LISTED_ON")),
                    url=SOURCES["un_sc"]["list_url"],
                    countries=_texts(node, f"{tag}_ADDRESS/COUNTRY"),
                )
            )
    return entries, root.get("dateGenerated")


# --- OFAC ---------------------------------------------------------------------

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


def _ofac_name(node, ns):
    return clean(
        " ".join(
            filter(None, (_text(node, f"{ns}firstName"), _text(node, f"{ns}lastName")))
        )
    )


def parse_ofac(source, body):
    root = ET.fromstring(body)
    ns = root.tag[: root.tag.index("}") + 1] if root.tag.startswith("{") else ""
    if not root.tag.endswith("sdnList"):
        raise ValueError("OFAC schema changed")
    version = iso(_text(root, f"{ns}publshInformation/{ns}Publish_Date"), ("%m/%d/%Y",))
    entries = []
    for node in root.findall(f"{ns}sdnEntry"):
        uid = _text(node, f"{ns}uid")
        name = _ofac_name(node, ns)
        if not uid or not name:
            continue
        strong, weak = [], []
        for aka in node.findall(f"{ns}akaList/{ns}aka"):
            (weak if _text(aka, f"{ns}category") == "weak" else strong).append(
                _ofac_name(aka, ns)
            )
        identifiers = [
            {
                "type": _text(i, f"{ns}idType"),
                "number": _text(i, f"{ns}idNumber"),
                "country": _text(i, f"{ns}idCountry"),
            }
            for i in node.findall(f"{ns}idList/{ns}id")
            if _text(i, f"{ns}idType") in OFAC_ID_TYPES and _text(i, f"{ns}idNumber")
        ]
        programs = _texts(node, f"{ns}programList/{ns}program")
        entries.append(
            entry(
                source,
                uid,
                OFAC_TYPES.get(_text(node, f"{ns}sdnType"), "entity"),
                name,
                aliases=strong,
                weak_aliases=weak,
                identifiers=identifiers,
                birth_dates=[
                    iso(v, ("%d %b %Y",)) or v
                    for v in _texts(
                        node, f"{ns}dateOfBirthList/{ns}dateOfBirthItem/{ns}dateOfBirth"
                    )
                ],
                nationalities=_texts(
                    node, f"{ns}nationalityList/{ns}nationality/{ns}country"
                )
                + _texts(node, f"{ns}citizenshipList/{ns}citizenship/{ns}country"),
                regimes=programs,
                legal_reference=", ".join(programs) or None,
                url=OFAC_DETAILS + uid,
                countries=_texts(node, f"{ns}addressList/{ns}address/{ns}country"),
            )
        )
    return entries, version


# --- UK -----------------------------------------------------------------------

UK_TYPES = {"Individual": "person", "Entity": "entity", "Ship": "vessel"}


def parse_uk(body):
    root = ET.fromstring(body)
    if root.tag != "Designations":
        raise ValueError("UK sanctions schema changed")
    entries = []
    for node in root.findall("Designation"):
        unique = _text(node, "UniqueID")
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
        primary = primary or (names[0] if names else None)
        if not unique or not primary:
            continue
        identifiers = [
            {"type": "Business Registration Number", "number": value, "country": None}
            for value in _texts(
                node,
                "EntityDetails/Entity/BusinessRegistrationNumbers/BusinessRegistrationNumber",
            )
        ]
        entries.append(
            entry(
                "uk_fcdo",
                unique,
                UK_TYPES.get(_text(node, "IndividualEntityShip"), "entity"),
                primary,
                aliases=names,
                weak_aliases=weak,
                identifiers=identifiers,
                birth_dates=[
                    iso(v) or v
                    for v in _texts(node, "IndividualDetails/Individual/DOBs/DOB")
                ],
                nationalities=_texts(
                    node, "IndividualDetails/Individual/Nationalities/Nationality"
                ),
                regimes=[_text(node, "RegimeName")],
                legal_reference=_text(node, "RegimeName"),
                listed_on=iso(_text(node, "DateDesignated")),
                url=SOURCES["uk_fcdo"]["list_url"],
                countries=_texts(node, "Addresses/Address/AddressCountry"),
                details={"sanctions_imposed": _text(node, "SanctionsImposed")},
            )
        )
    return entries, iso(_text(root, "DateGenerated"), ("%d/%m/%Y",))


# --- Latvia: FID frozen assets and UR sanctions risks -------------------------

FID_COLUMNS = {
    'subjects': ('subject', 'number', 'country', 'assets', 'basis', 'listed_name', 'listed_on', 'act', 'checked', 'first_published'),
    'shares': ('subject', 'number', 'country', 'assets', 'basis', 'listed_name', 'listed_birth', 'listed_on', 'act', 'checked', 'first_published'),
}  # fmt: skip
FID_HEADER = {"subjects": "1. Sankciju subjekts", "shares": "1. Sankciju subjekts"}


def parse_fid(sheet, body):
    """FID XLSX rows: header row starts with '1. Sankciju subjekts'."""
    import openpyxl

    book = openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    rows = list(book.worksheets[0].iter_rows(values_only=True))
    version = None
    if len(book.worksheets) > 1:
        for cell, *_rest in book.worksheets[1].iter_rows(values_only=True):
            match = re.search(r"atjaunota (\d{2}\.\d{2}\.\d{4})", str(cell or ""))
            if match:
                version = iso(match.group(1))
                break
    header = next(
        (
            i
            for i, row in enumerate(rows)
            if str(row[0] or "").startswith(FID_HEADER[sheet])
        ),
        None,
    )
    if header is None:
        raise ValueError(f"FID {sheet} schema changed")
    columns = FID_COLUMNS[sheet]
    if sum(1 for cell in rows[header] if clean(cell)) != len(columns):
        raise ValueError(f"FID {sheet} column count changed")
    entries = []
    for row in rows[header + 1 :]:
        values = dict(zip(columns, (clean(cell) for cell in row)))
        name = values.get("subject")
        if not name:
            continue
        number = values.get("number") or ""
        registration = (
            lv_numbers(number) if "Latvija" in (values.get("country") or "") else []
        )
        # Column 2 holds a date of birth for people and a registration number otherwise;
        # without either, a "Given SURNAME" name is a person.
        person = not registration and bool(
            iso(number)
            or re.search(r"\d{4}\. gada", number)
            or (
                not re.search(r"\d", number)
                and re.fullmatch(r"[A-ZĀ-Ž][a-zā-ž]+(?: \S+)* [A-ZĀ-Ž]{2,}", name)
                and not re.search(
                    r"\b(?:PJSC|O?JSC|LLC|LTD|PLC|AG|N?V|BV|INC|OOO|AO|SIA|AS)\b", name
                )
            )
        )
        digest = hashlib.sha256(
            f"{name}|{number}|{values.get('listed_name')}".encode()
        ).hexdigest()[:16]
        entries.append(
            entry(
                "lv_fid",
                f"{sheet}:{digest}",
                "person" if person else "entity",
                name,
                identifiers=[
                    {"type": "Reģistrācijas numurs", "number": n, "country": "LV"}
                    for n in registration
                ],
                birth_dates=[iso(number) or number]
                if person and re.search(r"\d{4}", number)
                else [],
                nationalities=[
                    c.strip() for c in (values.get("country") or "").split(",")
                ],
                regimes=[values.get("act")],
                legal_reference=values.get("act"),
                listed_on=iso(values.get("listed_on")),
                url=SOURCES["lv_fid"]["list_url"],
                details={
                    "table": sheet,
                    "assets": values.get("assets"),
                    "basis": values.get("basis"),
                    "listed_name": values.get("listed_name"),
                    "checked": values.get("checked"),
                    "first_published": iso(values.get("first_published")),
                },
            )
        )
    if not entries:
        raise ValueError(f"Empty FID {sheet} table")
    return entries, version


UR_COLUMNS = (
    'id', 'registered_on', 'entity_type', 'name', 'birth_date', 'legal_entity_registration_number',
    'legal_entity_name', 'position', 'position_text_lv', 'sanctions_subject_registration_number',
    'sanctions_subject_name', 'list', 'list_text', 'program', 'entry_date', 'legal_base', 'legal_base_url',
)  # fmt: skip


def parse_ur(body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), delimiter=";")
    missing = [c for c in UR_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"UR sanctions schema changed; missing {missing}")
    entries = []
    for row in reader:
        row = {key: clean(value) for key, value in row.items() if key}
        person = row["entity_type"] == "NATURAL_PERSON"
        name = row["name"] if person else row["legal_entity_name"] or row["name"]
        if not row["id"] or not name:
            continue
        identifiers = [
            {"type": "Reģistrācijas numurs", "number": n, "country": "LV"}
            for n in lv_numbers(row["legal_entity_registration_number"])
        ]
        related = lv_numbers(row["sanctions_subject_registration_number"])
        entries.append(
            entry(
                "lv_ur",
                row["id"],
                "person" if person else "entity",
                name,
                identifiers=identifiers,
                # UR publishes the date of birth with the record; the masked personal code is not kept.
                birth_dates=[row["birth_date"]] if person else [],
                nationalities=[row.get("nationality")] if person else [],
                regimes=[row["program"]],
                legal_reference=row["legal_base"],
                listed_on=iso(row["entry_date"]),
                url=row["legal_base_url"] or SOURCES["lv_ur"]["list_url"],
                details={
                    "list": row["list_text"] or row["list"],
                    "position": row["position_text_lv"],
                    "related_registration_number": related[0] if related else None,
                    "related_name": row["sanctions_subject_name"],
                    "registered_on": iso(row["registered_on"]),
                },
            )
        )
    return entries, None


# --- Fetching -----------------------------------------------------------------


class _CheckedRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_url(url, hosts):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.username
        or parsed.password
    ):
        raise ValueError(f"Unexpected sanctions source host: {parsed.hostname}")


def read_url(url, hosts, maximum=MAX_BYTES):
    _check_url(url, hosts)
    request = Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    with build_opener(_CheckedRedirect(hosts)).open(request, timeout=180) as response:
        modified = response.headers.get("Last-Modified")
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("Sanctions source exceeds size limit")
    return body, modified


def archive_raw(source, name, body, root=RAW_ROOT):
    """Keep the exact bytes; identical content is stored once. Returns (sha256, path)."""
    digest = hashlib.sha256(body).hexdigest()
    folder = Path(root) / source
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest[:16]}-{name}"
    if not path.exists():
        path.write_bytes(body)
    return digest, path


def _timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        try:
            parsed = datetime.strptime(value, "%a, %d %b %Y %H:%M:%S GMT")
        except ValueError:
            return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _version_time(version):
    """Publication time from a list's own version (ISO timestamp or ISO date)."""
    if not version:
        return None
    return _timestamp(version if "T" in version else f"{version}T00:00:00+00:00")


def _ckan_resources(source, read):
    config = SOURCES[source]
    body, _ = read(CATALOG + urlencode({"id": config["package"]}), config["hosts"])
    envelope = json.loads(body)
    if envelope.get("success") is not True:
        raise ValueError(f"{source}: catalogue request failed")
    package = envelope["result"]
    if (package.get("organization") or {}).get("name") != config["organization"]:
        raise ValueError(f"{source}: unexpected publisher")
    if str(package.get("license_id", "")).lower() != "cc0-1.0":
        raise ValueError(f"{source}: licence changed; review required")
    return package["resources"]


def fetch_source(source, read=read_url, raw_root=RAW_ROOT, acquired_at=None):
    """Download, archive and parse one list. Raises on any validation failure."""
    config = SOURCES[source]
    acquired = acquired_at or datetime.now(UTC)
    files, entries, version, modified = [], [], None, None
    if source in ("lv_fid", "lv_ur"):
        resources = _ckan_resources(source, read)
        if source == "lv_ur":
            wanted = [
                (r, None)
                for r in resources
                if str(r.get("format", "")).upper() == "CSV"
            ]
        else:
            wanted = [
                (r, FID_RESOURCES[r.get("name")])
                for r in resources
                if r.get("name") in FID_RESOURCES
            ]
        if len(wanted) != (1 if source == "lv_ur" else len(FID_RESOURCES)):
            raise ValueError(f"{source}: expected resources not found")
        for resource, sheet in wanted:
            body, _ = read(resource["url"], config["hosts"])
            digest, path = archive_raw(
                source, Path(urlparse(resource["url"]).path).name, body, raw_root
            )
            parsed, sheet_version = (
                parse_ur(body) if sheet is None else parse_fid(sheet, body)
            )
            entries += parsed
            stamp = _timestamp(resource.get("last_modified"))
            modified = max(filter(None, (modified, stamp)), default=None)
            version = max(filter(None, (version, sheet_version)), default=None)
            files.append(
                {
                    "url": resource["url"],
                    "sha256": digest,
                    "bytes": len(body),
                    "raw_file": str(path),
                }
            )
    else:
        body, last_modified = read(config["resource_url"], config["hosts"])
        digest, path = archive_raw(source, f"{source}.xml", body, raw_root)
        parser = {"eu_fsf": parse_eu, "un_sc": parse_un, "uk_fcdo": parse_uk}.get(
            source
        )
        entries, version = parser(body) if parser else parse_ofac(source, body)
        modified = _timestamp(last_modified)
        files.append(
            {
                "url": config["resource_url"],
                "sha256": digest,
                "bytes": len(body),
                "raw_file": str(path),
            }
        )
    if not entries:
        raise ValueError(f"{source}: no entries parsed")
    published = _version_time(version) or modified
    combined = (
        hashlib.sha256("".join(f["sha256"] for f in files).encode()).hexdigest()
        if len(files) > 1
        else files[0]["sha256"]
    )
    return {
        "source": {
            "source_key": source,
            "title": config["title"],
            "short_title": config["short"],
            "publisher": config["publisher"],
            "list_url": config["list_url"],
            "licence": config["licence"],
            "licence_url": config["licence_url"],
            "version": version,
            "source_published_at": published,
            "acquired_at": acquired,
            "sha256": combined,
            "byte_size": sum(f["bytes"] for f in files),
            "entry_count": len(entries),
            "files": files,
        },
        "entries": entries,
    }
