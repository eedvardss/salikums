"""Building energy certificates from the BIS open data file, by exact building designation.

The certificate CSV has no CKAN datastore. It is fetched once lazily, retaining an index
of public building facts only; raw rows, addresses and expert names are discarded.
"""

import csv
import json
import re
import threading
import time
from datetime import UTC, date, datetime
from io import BufferedReader, RawIOBase, TextIOWrapper
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from fastapi import APIRouter, HTTPException

from ...core.crawler import USER_AGENT
from .property_source import HTTP

router = APIRouter()

_RESOURCE = "212c0946-a06e-4c2c-8112-833b2969b44b"
_PACKAGE = "075498f5-0136-47d7-af86-0066acb0264c"
_SOURCE = "https://data.gov.lv/dati/dataset/bis_ygdi8jmgg-bneuijz7wiwq"
_INDEX = None
_INDEX_EXPIRES = 0.0
_LOAD_LOCK = threading.Lock()
_MAX_BYTES = 48 * 1024 * 1024
_MAX_ROWS = 150_000
_FIELDS = {
    "Dokumenta_numurs": "documentNumber",
    "Dokumenta_veids": "documentType",
    "Statuss": "sourceStatus",
    "Izdosanas_datums": "issuedAt",
    "Deriguma_termins": "expiresAt",
    "Ekas_energoefektivitates_klase": "energyClass",
    "Novertejuma_veids": "assessmentType",
    "Energija_apkurei_kwh_m_2_gada": "heatingKwhM2Year",
}


def _download_url():
    url = "https://data.gov.lv/dati/api/3/action/resource_show?" + urlencode({"id": _RESOURCE})
    with HTTP.open(Request(url, headers={"Accept": "application/json"}), timeout=8) as response:
        raw = response.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Oversized metadata")
    metadata = json.loads(raw)
    if metadata.get("success") is not True:
        raise ValueError("Invalid metadata")
    resource = metadata.get("result", {})
    if resource.get("id") != _RESOURCE or resource.get("package_id") != _PACKAGE:
        raise ValueError("Unexpected resource identity")
    parsed = urlsplit(resource.get("url", ""))
    expected = f"/dati/dataset/{_PACKAGE}/resource/{_RESOURCE}/download/"
    filename = parsed.path.removeprefix(expected)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "data.gov.lv"
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith(expected)
        or not re.fullmatch(r"eku[-_]energosertifikati[-_][0-9._-]+\.csv", filename)
    ):
        raise ValueError("Unexpected download URL")
    return resource["url"], resource.get("last_modified")


def _parse_certificates(stream):
    reader = csv.DictReader(stream)
    required = {*_FIELDS, "Objektu_identificejosie_kadastra_apzimejumi"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError("Unexpected certificate schema")
    index = {}
    retained_bytes = 0
    for row_count, row in enumerate(reader, start=1):
        if row_count > _MAX_ROWS:
            raise ValueError("Certificate row cap exceeded")
        # Land-unit and room-group IDs must never silently match a whole building.
        listed = (row.get("Objektu_identificejosie_kadastra_apzimejumi") or "").split(";")
        identities = {value.strip() for value in listed if re.fullmatch(r"\d{14}", value.strip())}
        if not identities:
            continue
        facts = {
            target: (row.get(source) or "").strip()[:250] for source, target in _FIELDS.items()
        }
        if not facts["documentNumber"]:
            continue
        # Key by document + assessment: different assessments must not be merged
        # into an invented single rating for a building or certificate.
        key = (facts["documentNumber"], facts["assessmentType"])
        for identity in identities:
            entry = index.setdefault(identity, {})
            if key not in entry:
                retained_bytes += len(json.dumps(facts, ensure_ascii=False).encode("utf-8"))
                if retained_bytes > 32 * 1024 * 1024 or len(index) > 100_000:
                    raise ValueError("Certificate index cap exceeded")
                entry[key] = facts

    def newest_first(records):
        return sorted(
            records.values(),
            key=lambda item: (item["issuedAt"], item["documentNumber"]),
            reverse=True,
        )

    return {identity: newest_first(records) for identity, records in index.items()}


class _BoundedStream(RawIOBase):
    """The download as a stream that fails past the byte cap or the deadline."""

    def __init__(self, raw, deadline):
        self.raw = raw
        self.deadline = deadline
        self.count = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        if time.monotonic() > self.deadline:
            raise TimeoutError("Certificate download deadline exceeded")
        data = self.raw.read(min(len(buffer), 64 * 1024))
        self.count += len(data)
        if self.count > _MAX_BYTES:
            raise ValueError("Certificate download cap exceeded")
        buffer[: len(data)] = data
        return len(data)


def _load_index():
    url, modified = _download_url()
    deadline = time.monotonic() + 30
    request = Request(url, headers={"Accept": "text/csv", "User-Agent": USER_AGENT})
    with (
        HTTP.open(request, timeout=8) as response,
        TextIOWrapper(
            BufferedReader(_BoundedStream(response, deadline)), encoding="utf-8-sig", newline=""
        ) as text,
    ):
        index = _parse_certificates(text)
    return {
        "buildings": index,
        "fetchedAt": datetime.now(UTC).isoformat(),
        "sourceModifiedAt": modified,
    }


def _certificate_index():
    global _INDEX, _INDEX_EXPIRES
    if _INDEX is not None and time.monotonic() < _INDEX_EXPIRES:
        return _INDEX
    if not _LOAD_LOCK.acquire(timeout=15):
        raise HTTPException(503, "Energosertifikātu dati tiek ielādēti. Mēģiniet vēlreiz.")
    try:
        if _INDEX is None or time.monotonic() >= _INDEX_EXPIRES:
            loaded = _load_index()
            _INDEX = loaded
            _INDEX_EXPIRES = time.monotonic() + 24 * 60 * 60
        return _INDEX
    finally:
        _LOAD_LOCK.release()


def _validity(record, today):
    try:
        expiry = date.fromisoformat(record["expiresAt"][:10])
    except (ValueError, TypeError, KeyError):
        expiry = None
    if expiry is not None and expiry < today:
        return "expired"
    if record.get("sourceStatus", "").casefold() != "ir spēkā":
        return "notCurrent"
    if expiry is None:
        return "unknown"
    return "current"


@router.get("/api/v1/map/property-layers/building-energy/{designation}")
def building_energy(designation: str):
    if not re.fullmatch(r"\d{14}", designation):
        raise HTTPException(400, "Norādiet precīzu būves kadastra apzīmējumu.")
    try:
        loaded = _certificate_index()
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - any upstream failure becomes an error response
        raise HTTPException(
            502, "Energosertifikātu dati šobrīd nav pieejami. Mēģiniet vēlreiz."
        ) from None
    records = loaded["buildings"].get(designation, [])
    today = date.today()
    items = [{**record, "validity": _validity(record, today)} for record in records[:5]]
    return {
        "designation": designation,
        "items": items,
        "total": len(records),
        "limited": len(records) > 5,
        "source": {
            "name": "BIS / BVKB",
            "url": _SOURCE,
            "licence": "CC0-1.0",
            "fetchedAt": loaded["fetchedAt"],
            "modifiedAt": loaded["sourceModifiedAt"],
            "note": "Precīza būves kadastra apzīmējuma sakritība; neatrasts ieraksts neapliecina sertifikāta neesību.",
        },
    }
