"""Download, parse and owner-match the Latvian Patent Office trademark and design registers.

Source: the registers published as CC0 XML on data.gov.lv (package ``lrpv_dati``):
``trademark.xml`` and ``design.xml``. Storage and reads live in ``atlas.registers.ip_rights``.
The patent register in the same package names no applicants or owners, so patents
cannot be linked to companies and are not imported.

Only rights with a legal-entity applicant in Latvia are kept. Natural-person
applicants, representatives (patent attorneys) and designers are never read into
the stored records; a right owned only by natural persons is not stored at all.
"""

import hashlib
import json
import re
from datetime import UTC, date, datetime
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from ..companies.written_names import name_key as fold_name
from ..companies.written_names import parse_entry
from ..core.crawler import USER_AGENT
from ..core.paths import RUNTIME
from .ip_rights import FEEDS, MARK_TYPES, STATUSES

PUBLISHER = "Patentu valde"
ORGANIZATION = "latvijas-republikas-patentu-valde"
PACKAGE = "lrpv_dati"
LICENCE = "CC0-1.0"
CATALOG = f"https://data.gov.lv/dati/api/3/action/package_show?id={PACKAGE}"
DATASET = f"https://data.gov.lv/dati/dataset/{PACKAGE}"
RAW_ROOT = RUNTIME / "ip-sources" / "lrpv"
MAX_BYTES = 600 * 1024 * 1024

# --- Parsing ------------------------------------------------------------------


def day(value):
    """The date of an ISO day; blanks and the register's 0001-01-01 placeholder are None."""
    value = (value or "").strip()
    if not value or value.startswith("0001-"):
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Unexpected date {value!r}")
    return date.fromisoformat(value)


def clean(value):
    return " ".join((value or "").split()) or None


def _owners(element):
    """Legal-entity applicants in Latvia as (name, country); the count of natural persons dropped."""
    owners, withheld = [], 0
    for person in element.iterfind("Persons/Person"):
        if person.get("role") != "Applicant":
            continue  # representatives, designers and licensees are not owners
        if person.get("type") != "Legal Entity":
            withheld += 1
            continue
        name = clean(person.findtext("Company"))
        country = clean(person.findtext("Address/Country"))
        if name and country == "LV":
            owners.append((name, country))
    return owners, withheld


def parse_record(kind, element, source_key):
    """The stored right and its owners; None when no legal-entity owner in Latvia is published."""
    owners, withheld = _owners(element)
    if not owners:
        return None, withheld
    code = element.findtext("Status")
    if code not in STATUSES:
        raise ValueError(f"Unexpected {kind} status {code!r}; review required")
    label, group = STATUSES[code]
    record_id = int(element.findtext("Id"))
    if kind == "trademark":
        title = clean(element.findtext("VerbalName"))
        mark_type = element.findtext("MarkType")
        if mark_type not in MARK_TYPES:
            raise ValueError(f"Unexpected mark type {mark_type!r}; review required")
        classes = sorted({int(c.get("number")) for c in element.iterfind("Nica/Class")})
        published = element.findtext("OfficialPublicationDate")
    else:
        title = clean(element.findtext("Title"))
        mark_type = None
        classes = sorted(
            {clean(c.text) for c in element.iterfind("Locarno/Class") if clean(c.text)}
        )
        published = element.findtext("PublicationDate")
    right = {
        "id": f"{source_key}:{record_id}",
        "source_key": source_key,
        "kind": kind,
        "source_record_id": record_id,
        "application_number": clean(element.findtext("ApplicationNumber")),
        "registration_number": clean(element.findtext("RegistrationNumber")),
        "title": title,
        "mark_type": mark_type,
        "status": code,
        "status_label": label,
        "status_group": group,
        "applied_on": day(element.findtext("ApplicationDate")),
        "registered_on": day(element.findtext("RegistrationDate")),
        "published_on": day(published),
        "expires_on": day(element.findtext("PotentialExpirationDate")),
        "ended_on": day(element.findtext("RegistrationEndDate")),
        "classes": classes,
        "owners": [{"owner_name": name, "owner_country": country} for name, country in owners],
    }
    if not right["application_number"]:
        raise ValueError(f"{kind} {record_id} has no application number")
    return right, withheld


def parse_file(kind, path):
    """Rights with a Latvian legal-entity owner from one register XML, plus diagnostics."""
    feed = FEEDS[kind]
    source_key = f"lrpv:{kind}"
    with open(path, "rb") as handle:
        head = handle.read(4096).lower()
    if b"<!doctype" in head or b"<!entity" in head:
        raise ValueError("Register XML declares a DTD; refused")
    rights, ids = [], set()
    diagnostics = {"records": 0, "stored": 0, "natural_person_owners_dropped": 0}
    for _, element in ElementTree.iterparse(path, events=("end",)):
        if element.tag != feed["element"]:
            continue
        diagnostics["records"] += 1
        right, withheld = parse_record(kind, element, source_key)
        diagnostics["natural_person_owners_dropped"] += withheld
        element.clear()
        if right is None:
            continue
        if right["id"] in ids:
            raise ValueError(f"Duplicate {kind} record {right['id']}")
        ids.add(right["id"])
        rights.append(right)
    diagnostics["stored"] = len(rights)
    if not diagnostics["records"]:
        raise ValueError(f"Empty {kind} register")
    return rights, diagnostics


# --- Owner to company matching --------------------------------------------------


def owner_key(name):
    """(normalised name core, legal-form code) for a written company name, else None.

    "TESTA SALDUMI, AS", 'AS "Testa Saldumi"' and "Akciju sabiedrība TESTA SALDUMI" share one key; a name without a
    recognised legal form, or with one ambiguous form, has no key.
    """
    entry = parse_entry(re.sub(r"\bA/S\b", "AS", name or "", flags=re.IGNORECASE))
    if not entry or entry["kind"] != "name" or len(entry["types"]) != 1:
        return None
    return entry["core"], entry["types"][0]


def company_key(name, quoted, form):
    """The key a company is known by today: its register name in quotes plus legal form."""
    if quoted and form:
        core = fold_name(quoted)
        return (core, form) if core else None
    return owner_key(name)


def build_index(conn, wanted):
    """{key: {company number: method}} for the wanted owner keys, from current and former names."""
    index = {}

    def add(key, number, method):
        if key in wanted:
            methods = index.setdefault(key, {})
            methods[number] = "name" if methods.get(number) == "name" else method

    with conn.cursor(name="ip_company_names") as cursor:
        cursor.execute(
            "SELECT registration_number, name, data->>'name_in_quotes', data->>'type' FROM companies"
        )
        for number, name, quoted, form in cursor:
            # Indexed under both readings of its name: the register's quoted name plus legal form, and the
            # full name read like an owner string. Otherwise a company whose full name keys differently
            # (e.g. 'Latvijas … biedrība' with the form inside its quoted name) is invisible to an owner
            # string equal to its name, which then links to some other company alone.
            for key in {company_key(name, quoted, form), owner_key(name)} - {None}:
                add(key, number, "name")
    with conn.cursor(name="ip_former_names") as cursor:
        cursor.execute(
            "SELECT company_number, data->>'name' FROM source_records WHERE table_name='register_name_history'"
        )
        for number, name in cursor:
            key = owner_key(name)
            if key:
                add(key, number, "former_name")
    return index


def match_owner(name, index):
    """(company number, method, status) for one owner name."""
    key = owner_key(name)
    found = index.get(key) if key else None
    if not found:
        return None, None, "unmatched"
    if len(found) > 1:
        return None, None, "ambiguous"
    number, method = next(iter(found.items()))
    return number, method, "matched"


def link_owners(rights, conn):
    """Add ``owners`` match fields to every right; returns match counts."""
    wanted = {key for r in rights for o in r["owners"] if (key := owner_key(o["owner_name"]))}
    index = build_index(conn, wanted)
    counts = {"matched": 0, "ambiguous": 0, "unmatched": 0}
    for right in rights:
        for position, owner in enumerate(right["owners"]):
            number, method, status = match_owner(owner["owner_name"], index)
            owner.update(
                position=position, company_number=number, match_method=method, match_status=status
            )
            counts[status] += 1
    return counts


# --- Download -------------------------------------------------------------------


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _open(url):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "data.gov.lv"
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Unexpected Patent Office catalogue/resource host")
    return build_opener(NoRedirect).open(
        Request(url, headers={"User-Agent": USER_AGENT}), timeout=120
    )


def timestamp(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def resolve_resources(package):
    """{kind: resource} after the publisher and licence checks."""
    if (package.get("organization") or {}).get("name") != ORGANIZATION:
        raise ValueError("Unexpected Patent Office publisher")
    if str(package.get("license_id", "")).lower() != LICENCE.lower():
        raise ValueError("Patent Office licence changed; review required")
    found = {}
    for resource in package.get("resources", []):
        name = urlparse(resource.get("url") or "").path.rsplit("/", 1)[-1]
        for kind, feed in FEEDS.items():
            if name == feed["file"]:
                found[kind] = resource
    if sorted(found) != sorted(FEEDS):
        raise ValueError("Patent Office registers missing from the catalogue")
    return found


def download(resource, root, kind):
    """Stream one register to disk (content-addressed); returns (sha256, size, path)."""
    root.mkdir(parents=True, exist_ok=True)
    partial = root / f"{kind}.part"
    digest, size = hashlib.sha256(), 0
    with _open(resource["url"]) as response, open(partial, "wb") as out:
        while chunk := response.read(1 << 20):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError("Patent Office register exceeds size limit")
            digest.update(chunk)
            out.write(chunk)
    path = root / f"{kind}-{digest.hexdigest()[:16]}.xml"
    partial.replace(path)
    for old in root.glob(f"{kind}-*.xml"):
        if old != path:
            old.unlink()  # only the newest copy of each register is kept
    return digest.hexdigest(), size, path


def fetch_snapshot(conn, acquired_at=None, root=RAW_ROOT):
    """Download, parse and match both registers before any publication."""
    with _open(CATALOG) as response:
        envelope = json.loads(response.read(1024 * 1024))
    if envelope.get("success") is not True:
        raise ValueError("Patent Office catalogue request failed")
    package = envelope["result"]
    resources = resolve_resources(package)
    acquired = acquired_at or datetime.now(UTC)
    sources, rights, diagnostics = [], [], {}
    for kind, resource in resources.items():
        digest, size, path = download(resource, root, kind)
        records, kind_diagnostics = parse_file(kind, path)
        rights += records
        diagnostics[kind] = {**kind_diagnostics, "raw_file": str(path)}
        sources.append(
            {
                "source_key": f"lrpv:{kind}",
                "kind": kind,
                "title": FEEDS[kind]["title"],
                "publisher": PUBLISHER,
                "dataset_url": DATASET,
                "resource_url": resource["url"],
                "licence_id": package["license_id"],
                "source_modified_at": timestamp(resource.get("last_modified")),
                "metadata_modified_at": timestamp(package.get("metadata_modified")),
                "acquired_at": acquired,
                "sha256": digest,
                "byte_size": size,
                "source_row_count": kind_diagnostics["records"],
                "row_count": len(records),
            }
        )
    diagnostics["owner_matches"] = link_owners(rights, conn)
    return {"sources": sources, "rights": rights, "diagnostics": diagnostics}
