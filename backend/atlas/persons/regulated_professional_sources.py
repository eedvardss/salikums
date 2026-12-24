"""Bounded public-register adapters. No database writes or identity merging.

VID supports individual corporate searches, with conditional human verification.
VI currently requires Turnstile; only its official manual lookup is exposed.
Provider licences are returned separately, never as a person's certificate.
"""

import re
import threading
import time
from datetime import UTC, datetime
from hashlib import sha256
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    Request,
    build_opener,
)
from zoneinfo import ZoneInfo

from ..core.crawler import USER_AGENT
from ..core.registration_numbers import legal_entity_number
from .presentation import name_key
from .professional_importer import COLUMNS, PublishedName, clean, profile_record, stable_id

VID_URL = "https://www6.vid.gov.lv/LAGR"
VI_URL = "https://registri.vi.gov.lv/apd"
VID_TITLE = "VID licencēto ārpakalpojuma grāmatvežu reģistrs"
HEADERS = (
    "Vārds, uzvārds",
    "Licences Nr.",
    "Licences statuss",
    "Licences izsniegšanas datums",
    "Licence derīga no",
    "Plānotais licences beigu datums",
    "Licences anulēšana",
)


class SourceUnavailable(ValueError):
    """Unrecognised source output must not be treated as an empty register."""


class HumanVerificationRequired(SourceUnavailable):
    pass


def corporate_number(value):
    # Reject personal-code-shaped identifiers; caller must use a known company.
    if not legal_entity_number(value):
        raise ValueError("A Latvian corporate registration number is required")
    return value


def company_scope(number):
    return "vid:accountant:" + corporate_number(number) + ":"


class _Tables(HTMLParser):
    """Read only table cell text, never scripts, links or raw HTML into records."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.text = [], []
        self.table = self.row = self.cell = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "table":
            if self.table is not None:
                raise SourceUnavailable("Unexpected nested register table")
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(clean("".join(self.cell)) or "")
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)
            if self.cell is not None:
                self.cell.append(data)


def _date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%d.%m.%Y").date()
    except ValueError as exc:
        raise SourceUnavailable("Unexpected VID licence date") from exc


def _empty_snapshot():
    return {table: [] for table in COLUMNS}


def _reject_unusable_response(html):
    """Fail closed on oversized pages, human-verification challenges and redirect instructions."""
    if len(html) > 2 * 1024 * 1024:
        raise SourceUnavailable("VID response exceeds size limit")
    stripped = html.strip()
    if (
        stripped.startswith("check_code")
        or "cf-turnstile" in stripped
        or "recaptcha_widget" in stripped
    ):
        raise HumanVerificationRequired("Official register requires human verification")
    if stripped.startswith("redirect"):
        raise SourceUnavailable("Unexpected VID redirect instruction")


def _lookup_result(status, number, snapshot, licenses, acquired_at):
    return {
        "status": status,
        "company_registration_number": number,
        "scope_prefix": company_scope(number),
        "snapshot": snapshot,
        "provider_licenses": licenses,
        "source_url": VID_URL,
        "acquired_at": acquired_at,
    }


def _company_name(tables, number):
    """The provider's name from the one two-column description table for the requested company."""
    descriptions = [
        dict(rows)
        for rows in tables
        if rows
        and all(len(row) == 2 for row in rows)
        and any(row[0] == "Reģistrācijas kods" for row in rows)
    ]
    if len(descriptions) != 1 or descriptions[0].get("Reģistrācijas kods") != number:
        raise SourceUnavailable("VID result does not identify the requested company")
    company_name = descriptions[0].get("Nosaukums")
    if not company_name:
        raise SourceUnavailable("VID result is not a legal-person provider")
    return company_name


def _accountant_rows(tables):
    """Data rows of the single accountant table."""
    matched = [rows for rows in tables if rows and tuple(rows[0]) == HEADERS]
    if len(matched) != 1 or len(matched[0]) < 2:
        raise SourceUnavailable("VID accountant table is missing or changed")
    return matched[0][1:]


def _source_updated(text):
    updated = re.search(r"Informācija atjaunota:\s*(\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2})", text)
    if not updated:
        return None
    return datetime.strptime(updated[1], "%d.%m.%Y %H:%M:%S").replace(
        tzinfo=ZoneInfo("Europe/Riga")
    )


def _checked_accountant_row(row):
    """The row's seven fields, after rejecting anything that is not a person name and an AGL licence."""
    if len(row) != len(HEADERS):
        raise SourceUnavailable("VID accountant row shape changed")
    full_name, licence, status = row[0], row[1], row[2]
    # National identifiers/contact strings must never become person names.
    if (
        not full_name
        or len(full_name) > 200
        or any(c.isdigit() for c in full_name)
        or "@" in full_name
        or not re.fullmatch(r"AGL[0-9]{1,20}", licence)
        or status not in ("Spēkā", "Apturēta", "Anulēta")
    ):
        raise SourceUnavailable("Unexpected VID accountant or licence fields")
    return row


def _accountant_affiliation(reference, number, company_name, provenance):
    affiliation = {
        "profile_reference": reference,
        "employer_name": company_name,
        "employer_country": "LV",
        "employer_registration_number": number,
        "company_registration_number": number,
        "scope_number": None,
        "scope": "Atbildīgais ārpakalpojuma grāmatvedis",
        "started_on": None,
        "ended_on": None,
        **provenance,
    }
    affiliation["id"] = stable_id("vid-accountant-affiliation", affiliation)
    return affiliation


def _provider_licence(row, number, reference, provenance):
    _, licence, status, issued, valid_from, expires, _ = row
    return {
        "company_registration_number": number,
        "licence_number": licence,
        "status": status,
        "issued_on": _date(issued),
        "valid_from": _date(valid_from),
        "expires_on": _date(expires),
        "responsible_profile_reference": reference,
        **provenance,
    }


def _accountant_reference(number, full_name):
    """(scoped profile reference, name key) for one accountant at one company."""
    key = name_key(full_name)
    name_hash = sha256(key.encode()).hexdigest()[:16]
    return company_scope(number) + name_hash, key


def _accountant_profile(reference, key, number, full_name, provenance):
    # The source labels combined given-name/surname order but gives no
    # boundary for multipart names. Do not invent structured components.
    display_name = full_name.title() if full_name.isupper() else full_name
    name = PublishedName(display_name, [key])
    return profile_record(reference, "responsible_accountant", number, name, provenance)


def _accountants_source(number, provenance, row_count):
    return {
        "source_slug": "vid_" + number + "_accountants",
        "resource_id": "LAGR:company:" + number,
        "title": VID_TITLE,
        **provenance,
        "row_count": row_count,
        "license": "Public lookup; no open bulk licence verified",
    }


def parse_vid_company(html, number, acquired_at=None):
    """Parse the actual public company-result schema, fail closed on drift.

    Returns an allowlisted snapshot and separate provider_licenses. Multi-part
    names stay intact: the source supplies a combined name, not structured fields.
    """
    number = corporate_number(number)
    _reject_unusable_response(html)
    parser = _Tables()
    parser.feed(html)
    text = clean(" ".join(parser.text)) or ""
    acquired_at = acquired_at or datetime.now(UTC)
    if acquired_at.tzinfo is None:
        raise ValueError("Acquisition time must include a timezone")
    snapshot = _empty_snapshot()
    not_found = "Ārpakalpojuma grāmatvedim nav izsniegta licence ārpakalpojuma grāmatveža darbībai"
    if not_found in text and not parser.tables:
        return _lookup_result("not_found", number, snapshot, [], acquired_at)
    company_name = _company_name(parser.tables, number)
    rows = _accountant_rows(parser.tables)
    provenance = {
        "source_url": VID_URL,
        "source_updated_at": _source_updated(text),
        "acquired_at": acquired_at,
    }
    profiles, affiliations, licenses = {}, {}, {}
    for row in rows:
        full_name, licence = _checked_accountant_row(row)[:2]
        reference, key = _accountant_reference(number, full_name)
        profiles[reference] = _accountant_profile(reference, key, number, full_name, provenance)
        affiliation = _accountant_affiliation(reference, number, company_name, provenance)
        affiliations[affiliation["id"]] = affiliation
        licenses[(licence, reference)] = _provider_licence(row, number, reference, provenance)
    snapshot["professional_profiles"] = list(profiles.values())
    snapshot["professional_affiliations"] = list(affiliations.values())
    snapshot["professional_sources"] = [_accountants_source(number, provenance, len(profiles))]
    return _lookup_result("found", number, snapshot, list(licenses.values()), acquired_at)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceUnavailable("Unexpected public-register redirect")


class VIDCompanyLookup:
    """One company at a time; cached 24h, globally serialised per instance.

    Reuse this instance. There is no retry/challenge solver or batch enumeration.
    `transport(path, fields)` injection exists for offline contract tests.
    """

    def __init__(self, transport=None, clock=time.monotonic, ttl=86400, interval=3):
        self._opener = build_opener(_NoRedirect(), HTTPCookieProcessor(CookieJar()))
        self._transport = transport or self._request
        self._clock, self._ttl, self._interval = clock, ttl, interval
        self._cache, self._last, self._lock = {}, None, threading.Lock()

    def _request(self, path, fields=None):
        if path not in ("LAGR", "ReqCode?check=true&pageName=LAGRJP", "LAGR/Data"):
            raise ValueError("Unrecognised public lookup path")
        body = urlencode(fields).encode() if fields is not None else None
        request = Request(
            "https://www6.vid.gov.lv/" + path,
            data=body,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": VID_URL,
            },
        )
        with self._opener.open(request, timeout=20) as response:
            final = urlsplit(response.geturl())
            if final.scheme != "https" or final.hostname != "www6.vid.gov.lv":
                raise SourceUnavailable("Unexpected register response host")
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise SourceUnavailable("VID response exceeds size limit")
        return raw.decode("utf-8-sig")

    def lookup(self, number):
        number = corporate_number(number)
        with self._lock:
            now = self._clock()
            cached = self._cache.get(number)
            if cached and now - cached[0] < self._ttl:
                return cached[1]
            base = {
                "company_registration_number": number,
                "source_url": VID_URL,
                "snapshot": None,
                "provider_licenses": [],
                "scope_prefix": company_scope(number),
            }
            if self._last is not None and now - self._last < self._interval:
                return {**base, "status": "rate_limited"}
            self._last = now
            try:
                form = self._transport("LAGR", None)
                if 'action="/LAGR/Data"' not in form or 'JPVIDPDBPageName = "LAGRJP"' not in form:
                    raise SourceUnavailable("VID company lookup form changed")
                check = self._transport("ReqCode?check=true&pageName=LAGRJP", None).strip()
                if check == "true":
                    raise HumanVerificationRequired("Human verification is required")
                if check != "false":
                    raise SourceUnavailable("Unknown human-verification response")
                html = self._transport(
                    "LAGR/Data",
                    {
                        "IsPhysicalPerson": "false",
                        "IsLegalPerson": "true",
                        "Name": "",
                        "Surname": "",
                        "Code": number,
                        "submit": "yes",
                        "search": "Atlasīt",
                    },
                )
                result = parse_vid_company(html, number)
            except HumanVerificationRequired:
                result = {**base, "status": "human_verification_required"}
            except (HTTPError, URLError, TimeoutError, UnicodeError, SourceUnavailable):
                result = {**base, "status": "unavailable"}
            # Cache both unavailable and successful states to avoid probing.
            self._cache[number] = (now, result)
            return result


_default_vid_lookup = VIDCompanyLookup()


def lookup_company_accountants(number):
    return _default_vid_lookup.lookup(number)


def medical_register_access():
    """Honest source capability, not an empty imported medical register."""
    return {
        "status": "manual_lookup_required",
        "source_url": VI_URL,
        "registration_url": "https://registri.vi.gov.lv/rap",
        "snapshot": None,
        "reason": "turnstile_required_no_public_bulk_feed_verified",
    }
