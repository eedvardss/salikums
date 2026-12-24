"""Generic CC0 LAD professional snapshot; no name-only company affiliation joins."""

import hashlib
import io
import json
import re
import zipfile
from datetime import UTC, date, datetime
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from openpyxl import load_workbook

from ..core.crawler import USER_AGENT
from .presentation import name_key
from .professional_importer import PublishedName, profile_record

PACKAGE = "lopkopiba-sertificeto-personu-sarakstss"
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?id=" + PACKAGE
HEADERS = ("Novads", "Pagasts", "Sertifikāta nr.", "Persona", "Darbības", "Derīguma termiņš")
PREFIX = "lad:livestock:"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, maximum):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "data.gov.lv"
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Unexpected LAD catalogue/resource host")
    with build_opener(NoRedirect).open(
        Request(url, headers={"User-Agent": USER_AGENT}), timeout=45
    ) as response:
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("LAD source exceeds size limit")
    return body


def timestamp(value):
    if not value:
        raise ValueError("Missing source publication timestamp")
    result = datetime.fromisoformat(value)
    return result.replace(tzinfo=UTC) if result.tzinfo is None else result


def _check_expanded_size(body):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 64 * 1024 * 1024:
            raise ValueError("Expanded LAD workbook too large")


def _sheet_rows(workbook):
    """Data rows of the single sheet, after checking its header."""
    if len(workbook.worksheets) != 1:
        raise ValueError("Unexpected LAD workbook sheets")
    rows = workbook.active.iter_rows(values_only=True)
    if tuple(next(rows, ())) != HEADERS:
        raise ValueError("Unexpected LAD workbook schema")
    return rows


def _checked_row(row):
    """(certificate, name, activity, expiry date) with whitespace collapsed; malformed rows are refused."""
    _, _, certificate, name, activity, expiry = row
    if not all(isinstance(v, str) and v.strip() for v in (certificate, name, activity)):
        raise ValueError("Incomplete LAD professional record")
    certificate, name, activity = (" ".join(v.split()) for v in (certificate, name, activity))
    # Refuse a national-code-shaped value in the public certificate field.
    if re.fullmatch(r"\d{6}-?\d{5}", certificate):
        raise ValueError("Unexpected identifier in LAD certificate field")
    if isinstance(expiry, datetime):
        expiry = expiry.date()
    if not isinstance(expiry, date):
        raise ValueError("Missing or malformed LAD expiry date")
    return certificate, name, activity, expiry


def _credential(ref, activity, expiry, provenance):
    key = hashlib.sha256((ref + "\0" + activity + "\0" + expiry.isoformat()).encode()).hexdigest()
    return key, {
        "id": PREFIX + key,
        "profile_reference": ref,
        "scope_number": None,
        "scope": activity,
        "valid_until": expiry,
        "status": None,
        "issued_on": None,
        "issuer_name": None,
        "issuer_registration_number": None,
        "certificate_status": None,
        "certificate_issued_on": None,
        **provenance,
    }


def _snapshot(profiles, credentials, resource, count, provenance):
    return {
        "professional_profiles": list(profiles.values()),
        "professional_credentials": list(credentials.values()),
        "professional_affiliations": [],
        "professional_status_history": [],
        "professional_sources": [
            {
                "source_slug": PACKAGE,
                "resource_id": resource["id"],
                "title": "Lopkopībā sertificēto personu saraksts",
                "license": "CC0-1.0",
                "row_count": count,
                **provenance,
            }
        ],
    }


def parse_workbook(body, resource, acquired_at):
    _check_expanded_size(body)
    updated = timestamp(resource.get("last_modified"))
    provenance = {
        "source_url": resource["url"],
        "source_updated_at": updated,
        "acquired_at": acquired_at,
    }
    status = "Datu kopija no " + updated.strftime("%d.%m.%Y.")
    profiles, credentials = {}, {}
    workbook = load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    try:
        count = 0
        for row in _sheet_rows(workbook):
            if not any(value is not None for value in row):
                continue
            count += 1
            if count > 100000 or len(row) != len(HEADERS):
                raise ValueError("Unexpected LAD row bounds")
            certificate, name, activity, expiry = _checked_row(row)
            identity = hashlib.sha256((certificate + "\0" + name_key(name)).encode()).hexdigest()[
                :24
            ]
            ref = PREFIX + identity
            # The spreadsheet supplies one name field: preserve it, never guess its order.
            profiles[ref] = profile_record(
                ref,
                "livestock_specialist",
                certificate,
                PublishedName(name, [name_key(name)]),
                provenance,
                status=status,
            )
            key, credential = _credential(ref, activity, expiry, provenance)
            credentials[key] = credential
    finally:
        workbook.close()
    if not profiles:
        raise ValueError("Empty LAD snapshot")
    return _snapshot(profiles, credentials, resource, count, provenance)


def fetch_snapshot(read=fetch, acquired_at=None):
    package = json.loads(read(CATALOG, 1024 * 1024))
    if package.get("success") is not True:
        raise ValueError("LAD catalogue request failed")
    package = package["result"]
    if str(package.get("license_id", "")).lower() != "cc0-1.0":
        raise ValueError("LAD licence changed; review required")
    resources = [
        r
        for r in package.get("resources", [])
        if str(r.get("format", "")).lower().lstrip(".") == "xlsx" and r.get("last_modified")
    ]
    if not resources:
        raise ValueError("No dated LAD workbook")
    # Resolve the current resource from official metadata, not a dated file name.
    resource = max(resources, key=lambda r: timestamp(r["last_modified"]))
    return parse_workbook(
        read(resource["url"], 8 * 1024 * 1024), resource, acquired_at or datetime.now(UTC)
    )
