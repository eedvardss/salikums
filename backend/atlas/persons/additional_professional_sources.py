"""Public professional register adapters; returns snapshots, never writes a database.

LMB publishes its complete table on one public page. LZRA's robots policy currently
excludes its registers: report that restriction without crawling auditor profiles.
No national identifiers, contact details, addresses or unpublished endpoints are used.
"""

import hashlib
import re
from collections import defaultdict
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from ..core.crawler import USER_AGENT
from ..core.registration_numbers import legal_entity_number
from .presentation import name_key
from .professional_importer import (
    COLUMNS,
    clean,
    profile_record,
    source_date,
    stable_id,
    structured_name_keys,
)

LMB_URL = "https://www.lmb.lv/sertificeto-personu-registrs"
LZRA_URL = "https://lzra.lv/sakums/revidentu-registri/zverinatu-revidentu-registrs/"
SOURCE_URLS = {"lmb": LMB_URL, "lzra": LZRA_URL}
ALLOWED_PATHS = {
    "www.lmb.lv": {"/robots.txt", "/sertificeto-personu-registrs"},
    "lzra.lv": {"/robots.txt"},  # No auditor crawling, including via alternate paths.
}
SCOPES = {
    "pills-cadastral_survey": "Kadastrālā uzmērīšana",
    "pills-geodesy": "Ģeodēzija",
    "pills-land_survey": "Zemes ierīcība",
}
HEADERS = [
    "Vārds",
    "Uzvārds",
    "Sertifikāta nr.",
    "Komersants",
    "Komersanta reģistrācijas nr.",
    "Darbības reģions",
]
DETAIL_HEADERS = [*HEADERS[:3], "Termiņš", *HEADERS[3:]]
SOURCE_LICENSE = "Public register; no open-data licence stated"


class SourceAccessError(ValueError):
    """A policy or access check failed; no register requests should follow."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_public_url(url, maximum=4 * 1024 * 1024):
    """One bounded public GET, rejecting redirects before sending a second request."""
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_PATHS
        or parsed.path not in ALLOWED_PATHS[parsed.hostname]
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.port not in (None, 443)
    ):
        raise SourceAccessError("Unapproved professional source URL")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain"})
    with build_opener(_NoRedirect).open(request, timeout=30) as response:
        if response.geturl() != url:
            raise SourceAccessError("Unexpected professional source redirect")
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("Professional source exceeds size limit")
    return body


def source_access_status(source, fetch=read_public_url):
    """Recheck published crawl rules every run. Unavailable policy fails closed."""
    if source not in SOURCE_URLS:
        raise ValueError("Unknown professional source")
    url = SOURCE_URLS[source]
    robots_url = "https://" + urlparse(url).netloc + "/robots.txt"
    try:
        body = fetch(robots_url).decode("utf-8-sig")
    except (OSError, UnicodeError, HTTPError) as exc:
        raise SourceAccessError("Unable to verify professional source robots policy") from exc
    if len(body) > 128 * 1024 or "<html" in body.lower():
        raise SourceAccessError("Unexpected robots response")
    policy = RobotFileParser(robots_url)
    policy.parse(body.splitlines())
    allowed = policy.can_fetch(USER_AGENT, url)
    return {
        "source": source,
        "source_url": url,
        "policy_url": robots_url,
        "status": "allowed" if allowed else "blocked_by_robots",
        "reason": None if allowed else "Public robots policy excludes the register path.",
    }


class _LmbTables(HTMLParser):
    """Read only the published table cells; never capture unrelated page fields."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.divs = []
        self.tables = []
        self.table = self.row = self.cell = self.certificate = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            self.divs.append(attrs.get("id"))
        if tag == "table":
            if self.table is not None:
                raise ValueError("Unexpected nested surveyor table")
            panel = next((p for p in reversed(self.divs) if p in {*SCOPES, "pills-all"}), None)
            self.table = {"panel": panel, "headers": [], "rows": []}
        elif self.table is not None and tag == "tr":
            if self.row is not None:
                raise ValueError("Malformed surveyor row")
            self.row = {"source_id": attrs.get("data-certified_people_id"), "cells": []}
        elif self.row is not None and tag in ("td", "th"):
            if self.cell is not None:
                raise ValueError("Malformed surveyor cell")
            self.cell = {"tag": tag, "text": "", "certificates": []}
        elif self.cell is not None and tag == "span" and "certificate-" in attrs.get("class", ""):
            self.certificate = {
                "text": "",
                "class": attrs.get("class", ""),
                "title": attrs.get("title"),
            }

    def handle_data(self, value):
        if self.cell is not None:
            self.cell["text"] += value
        if self.certificate is not None:
            self.certificate["text"] += value

    def handle_endtag(self, tag):
        if tag == "span" and self.certificate is not None:
            self.cell["certificates"].append(self.certificate)
            self.cell["text"] += " "
            self.certificate = None
        elif tag in ("td", "th") and self.cell is not None:
            self.cell["text"] = clean(self.cell["text"]) or ""
            self.row["cells"].append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.cell is not None:
                raise ValueError("Unclosed surveyor cell")
            if self.row["cells"] and all(c["tag"] == "th" for c in self.row["cells"]):
                self.table["headers"] = [c["text"] for c in self.row["cells"]]
            else:
                self.table["rows"].append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            if self.row is not None:
                raise ValueError("Unclosed surveyor row")
            self.tables.append(self.table)
            self.table = None
        if tag == "div" and self.divs:
            self.divs.pop()


def _certificate(cell):
    certificates = {}
    for item in cell["certificates"]:
        number = clean(item["text"])
        if not number or not re.fullmatch(r"[A-Z]{2}[0-9]{4,8}", number):
            raise ValueError("Unexpected surveyor certificate format")
        classes = item["class"].split()
        if "certificate-normal" in classes and not item["title"]:
            status = "Aktīvs"
        elif "certificate-invalid" in classes and item["title"] in ("Apturēts", "Anulēts"):
            status = item["title"]
        else:
            raise ValueError("Unknown surveyor certificate status")
        if number in certificates and certificates[number] != status:
            raise ValueError("Conflicting surveyor certificate status")
        certificates[number] = status
    if not certificates:
        raise ValueError("Surveyor certificate markup missing")
    return certificates


def _name(value):
    value = clean(value)
    if not value or len(value) > 150 or not all(c.isalpha() or c in " -’'" for c in value):
        raise ValueError("Invalid structured surveyor name")
    return value.title() if value.isupper() else value


def _split_organizations(value):
    # Quoted company names can contain commas. Never align broken name/ID lists.
    result, current, quote = [], [], None
    for char in value:
        if char in '“„«"' and quote is None:
            quote = {"“": "”", "„": "“", "«": "»", '"': '"'}[char]
        elif char == quote:
            quote = None
        if char == "," and quote is None:
            result.append(clean("".join(current)))
            current = []
        else:
            current.append(char)
    if quote is not None:
        return []
    result.append(clean("".join(current)))
    return result


def _lmb_tables(body):
    """The four panel tables (all people plus one per scope), parsed from complete HTML."""
    parser = _LmbTables()
    parser.feed(body.decode("utf-8-sig"))
    parser.close()
    if parser.table is not None or parser.row is not None:
        raise ValueError("Incomplete surveyor HTML")
    tables = [t for t in parser.tables if t["panel"] is not None]
    if len(tables) != 4 or {t["panel"] for t in tables} != {*SCOPES, "pills-all"}:
        raise ValueError("Surveyor table schema changed")
    return tables


def _lmb_row(row, headers, panel):
    """One allowlisted person row; scope tables carry an expiry date and exactly one certificate."""
    detailed = panel != "pills-all"
    if not re.fullmatch(r"[0-9]{1,12}", row["source_id"] or "") or len(row["cells"]) != len(
        headers
    ):
        raise ValueError("Invalid surveyor source row")
    cells = dict(zip(headers, row["cells"], strict=True))
    expires = source_date(cells["Termiņš"]["text"]) if detailed else None
    certificates = _certificate(cells["Sertifikāta nr."])
    if detailed and len(certificates) != 1:
        raise ValueError("Unexpected multiple certificates in surveyor scope row")
    return {
        "source_id": row["source_id"],
        "given_name": _name(cells["Vārds"]["text"]),
        "surname": _name(cells["Uzvārds"]["text"]),
        "certificates": certificates,
        "scope": SCOPES.get(panel),
        "expires_on": expires,
        "organizations": cells["Komersants"]["text"],
        "organization_numbers": cells["Komersanta reģistrācijas nr."]["text"],
    }


def _lmb_table_rows(table):
    headers = DETAIL_HEADERS if table["panel"] != "pills-all" else HEADERS
    if table["headers"] != headers or not table["rows"] or len(table["rows"]) > 10000:
        raise ValueError("Surveyor table schema changed or empty")
    return [_lmb_row(row, headers, table["panel"]) for row in table["rows"]]


def _check_scope_tables_agree(normalized):
    """Every detailed certificate must appear in the all-people table, and vice versa."""
    general, detailed = set(), set()
    for row in normalized:
        target = detailed if row["scope"] else general
        for certificate, status in row["certificates"].items():
            target.add((row["source_id"], row["given_name"], row["surname"], certificate, status))
    if general != detailed:
        raise ValueError("Surveyor summary and scope tables disagree")


def parse_lmb(body):
    """Return allowlisted rows, rejecting changed/incomplete table schemas."""
    normalized = []
    for table in _lmb_tables(body):
        normalized += _lmb_table_rows(table)
    _check_scope_tables_agree(normalized)
    return normalized


def _lmb_reference(row, names):
    """The profile reference; a source ID shared by different names is split by a name hash."""
    reference = "lmb:surveyor:" + row["source_id"]
    if len(names[row["source_id"]]) > 1:
        name = row["given_name"] + " " + row["surname"]
        reference += ":" + hashlib.sha256(name_key(name).encode()).hexdigest()[:12]
    return reference


def _lmb_profile(row, reference, provenance):
    first, last = row["given_name"], row["surname"]
    return profile_record(
        reference, 'surveyor', row['source_id'], first + ' ' + last, structured_name_keys(first, last), provenance,
        given_name=first, surname=last,
    )  # fmt: skip


def _lmb_credentials(row, reference, provenance):
    credentials = []
    for number, status in row["certificates"].items():
        credential = {
            "profile_reference": reference,
            "scope_number": number,
            "scope": row["scope"],
            "status": status,
            "issued_on": None,
            "valid_until": row["expires_on"],
            "issuer_name": "Latvijas Mērnieku biedrības Sertifikācijas centrs",
            "issuer_registration_number": "40008004744",
            "certificate_status": status,
            "certificate_issued_on": None,
            **provenance,
        }
        credential["id"] = stable_id("lmb:credential", credential)
        credentials.append(credential)
    return credentials


def _lmb_affiliation(reference, organization, number, provenance):
    record = {
        "profile_reference": reference,
        "employer_name": organization,
        "employer_country": "LV",
        "employer_registration_number": number,
        "company_registration_number": number,
        "scope_number": None,
        "scope": "Reģistrā norādītais komersants",
        "started_on": None,
        "ended_on": None,
        **provenance,
    }
    record["id"] = stable_id("lmb:affiliation", record)
    return record


def _lmb_affiliations(row, reference, provenance):
    """(company affiliations, count of omitted entries) for one row's employer lists."""
    organizations = _split_organizations(row["organizations"])
    numbers = [clean(n) for n in row["organization_numbers"].split(",")]
    if len(organizations) != len(numbers) or not all(organizations):
        return [], 1
    records, dropped = [], 0
    for organization, number in zip(organizations, numbers, strict=True):
        # Strict allowlist: no personal-code-shaped IDs, placeholders or guesses.
        if not legal_entity_number(number):
            dropped += 1
            continue
        records.append(_lmb_affiliation(reference, organization, number, provenance))
    return records, dropped


def _lmb_source(provenance, row_count):
    return {
        "source_slug": "lmb_certified_surveyors",
        "resource_id": "public-register-html",
        "title": "LMB sertificēto personu reģistrs",
        **provenance,
        "row_count": row_count,
        "license": SOURCE_LICENSE,
    }


def normalize_lmb(rows, acquired_at=None):
    acquired_at = acquired_at or datetime.now(UTC)
    if acquired_at.tzinfo is None or not rows:
        raise ValueError("Surveyor rows and timezone-aware acquisition required")
    provenance = {"source_url": LMB_URL, "source_updated_at": None, "acquired_at": acquired_at}
    snapshot = {table: [] for table in COLUMNS}
    profiles, credentials, affiliations = {}, {}, {}
    names = defaultdict(set)
    for row in rows:
        names[row["source_id"]].add(name_key(row["given_name"] + " " + row["surname"]))
    states = defaultdict(set)
    dropped = 0
    for row in rows:
        if not row["scope"]:
            continue  # The all-people table repeats the scope tables' certificates.
        reference = _lmb_reference(row, names)
        profiles.setdefault(reference, _lmb_profile(row, reference, provenance))
        for credential in _lmb_credentials(row, reference, provenance):
            states[reference].add(credential["status"])
            credentials[credential["id"]] = credential
        row_affiliations, row_dropped = _lmb_affiliations(row, reference, provenance)
        affiliations.update((record["id"], record) for record in row_affiliations)
        dropped += row_dropped
    for reference, profile in profiles.items():
        profile["status"] = next(iter(states[reference])) if len(states[reference]) == 1 else None
    if not profiles or not credentials:
        raise ValueError("Empty normalized surveyor publication")
    snapshot["professional_profiles"] = list(profiles.values())
    snapshot["professional_credentials"] = list(credentials.values())
    snapshot["professional_affiliations"] = list(affiliations.values())
    snapshot["professional_sources"] = [_lmb_source(provenance, len(profiles))]
    snapshot["diagnostics"] = {
        "source_rows": len(rows),
        "ambiguous_source_ids": sum(len(v) > 1 for v in names.values()),
        "omitted_ambiguous_or_noncorporate_affiliations": dropped,
    }
    return snapshot


def fetch_additional_snapshot(sources=("lmb",), fetch=read_public_url):
    """Fetch a bounded extension. Blocked sources do not create empty replacement feeds."""
    if not sources or len(sources) != len(set(sources)):
        raise ValueError("Select distinct professional sources")
    result = {table: [] for table in COLUMNS}
    diagnostics = {"source_access": [], "sources": {}}
    for source in sources:
        access = source_access_status(source, fetch)
        diagnostics["source_access"].append(access)
        if access["status"] != "allowed":
            continue
        if source == "lzra":
            # A future policy change is not automatic approval of an unverified parser.
            access["status"] = "adapter_requires_review"
            access["reason"] = (
                "Auditor register was excluded by robots when this adapter was reviewed."
            )
            continue
        acquired_at = datetime.now(UTC)
        snapshot = normalize_lmb(parse_lmb(fetch(LMB_URL)), acquired_at)
        for table in COLUMNS:
            result[table].extend(snapshot[table])
        diagnostics["sources"][source] = snapshot["diagnostics"]
    result["diagnostics"] = diagnostics
    return result
