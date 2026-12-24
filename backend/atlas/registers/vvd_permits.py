"""Valsts vides dienests (VVD) environmental permits, licences and registrations.

Source: the CC0 dataset ``izsniegtas-atlaujas-un-licences`` on data.gov.lv (a High Value
Dataset). The catalogue is checked (publisher, licence) before any file is read; the CSV
exports live at ``registri.vvd.gov.lv/opendata`` and the greenhouse-gas permit workbook on
data.gov.lv. Raw downloads are kept, content-addressed by SHA-256, under the ignored
``.runtime/environment-sources/vvd/`` directory.

Family -> what a parent permit and its children are:

* ``ab`` A/B pollution permits: one permit per number and operator, children = permitted
  pollution activities (code, description, A/B/C category).
* ``c`` C-category registrations: children = activities and combustion plants.
* ``waste`` waste management permits (children = permitted operations), ``waste_trade``
  waste dealer/broker registrations (children = waste classes), ``subsoil`` state subsoil
  licences, ``minerals`` municipal common-mineral permits (children = minerals/extra
  sites), ``water`` water-resource permits, ``nature`` natural-resource permits,
  ``refrigerants`` refrigerant-handling licences, ``ghg`` greenhouse-gas emission permits.

A child row is never counted as a permit. Permit numbers are not unique in the exports
(municipal numbers repeat across issuers, a few state numbers repeat across operators), so
a parent is identified by number + operator (+ issuer where needed). Only operators with a
Latvian legal-entity number are stored; rows without one (natural persons) are dropped.
Coordinates are LKS-92 TM (EPSG:3059; the ``x`` column is the northing) and are converted
to WGS 84 only when the result lies inside Latvia. Export files carry no per-permit
history: a snapshot is the current register, not an event log.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

from ..core.paths import RUNTIME
from .environment import read_url as read_bytes
from .vvd_permit_parsing import FAMILIES, REGISTER, parse_family

PUBLISHER = "Valsts vides dienests"
ORGANIZATION = "vvd"
PACKAGE = "izsniegtas-atlaujas-un-licences"
LICENCE = "CC0-1.0"
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"
DATASET_URL = "https://data.gov.lv/dati/dataset/" + PACKAGE
OPENDATA = "https://registri.vvd.gov.lv/opendata/"
HOSTS = ("data.gov.lv", "registri.vvd.gov.lv")
RAW_ROOT = RUNTIME / "environment-sources" / REGISTER
MAX_BYTES = 32 * 1024 * 1024

PLANTS = "permits/c/combustionplant.csv"


def read_url(url, maximum=MAX_BYTES):
    return read_bytes(url, HOSTS, maximum)


def timestamp(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def resolve_package(read=read_url):
    envelope = json.loads(read(CATALOG + urlencode({"id": PACKAGE}), 1024 * 1024))
    if envelope.get("success") is not True:
        raise ValueError("VVD catalogue request failed")
    package = envelope["result"]
    if (package.get("organization") or {}).get("name") != ORGANIZATION:
        raise ValueError("Unexpected VVD publisher")
    if str(package.get("license_id", "")).lower() != LICENCE.lower():
        raise ValueError("VVD licence changed; review required")
    return package


def resource_for(package, family):
    """The catalogue resource that lists this family's file."""
    path = FAMILIES[family][0]
    for resource in package.get("resources", []):
        if path and resource.get("url") == OPENDATA + path:
            return resource
        if (
            not path
            and str(resource.get("format", "")).upper() == "XLSX"
            and "Siltumnīcefekta" in (resource.get("name") or "")
        ):
            return resource
    raise ValueError(f"VVD resource missing from the catalogue: {family}")


def archive_raw(family, body, extension, root=RAW_ROOT):
    digest = hashlib.sha256(body).hexdigest()
    folder = Path(root) / family
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{digest[:16]}.{extension}"
    existing = next(folder.glob(f"*-{digest[:16]}.{extension}"), None)
    if existing:
        return digest, existing
    path.write_bytes(body)
    return digest, path


def fetch_snapshot(read=read_url, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate every family before any publication."""
    package = resolve_package(read)
    sources, permits, items, diagnostics = [], [], [], {}
    for family, (path, title, kind, _) in FAMILIES.items():
        resource = resource_for(package, family)
        url = OPENDATA + path if path else resource["url"]
        body = read(url, MAX_BYTES)
        acquired = acquired_at or datetime.now(UTC)
        digest, raw = archive_raw(family, body, "csv" if path else "xlsx", raw_root)
        parents, children, counts = parse_family(
            family, body, read(OPENDATA + PLANTS, MAX_BYTES) if family == "c" else None
        )
        permits += parents
        items += children
        diagnostics[family] = {**counts, "raw_file": str(raw), "child_rows": len(children)}
        sources.append(
            {
                "source_key": f"{REGISTER}:{family}",
                "register": REGISTER,
                "family": family,
                "kind": kind,
                "title": title,
                "publisher": PUBLISHER,
                "dataset_url": DATASET_URL,
                "package_name": PACKAGE,
                "resource_id": resource["id"],
                "resource_url": url,
                "licence_id": package["license_id"],
                "source_modified_at": timestamp(resource.get("last_modified")),
                "metadata_modified_at": timestamp(package.get("metadata_modified")),
                "acquired_at": acquired,
                "sha256": digest,
                "byte_size": len(body),
                "row_count": len(parents),
                "labels": {"family": title, **FAMILY_LABELS.get(family, {})},
            }
        )
    return {"sources": sources, "permits": permits, "items": items, "diagnostics": diagnostics}


# Source column wording for the dates a family publishes (shown instead of generic names).
FAMILY_LABELS = {
    'ab': {'issued_on': 'Izsniegšanas datums', 'suspended_on': 'Apturēšanas datums', 'valid_until': 'Derīguma termiņš'},
    'c': {'issued_on': 'Reģistrācijas datums'},
    'waste': {'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz', 'suspended_on': 'Apturēšanas datums'},
    'waste_trade': {'issued_on': 'Reģistrācijas datums', 'cancelled_on': 'Izslēgšanas datums'},
    'subsoil': {'issued_on': 'Saņemšanas datums', 'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz', 'cancelled_on': 'Atcelšanas datums'},
    'minerals': {'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz', 'cancelled_on': 'Atcelšanas datums'},
    'water': {'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz'},
    'nature': {'issued_on': 'Izsniegšanas datums', 'valid_from': 'Darbības uzsākšanas datums', 'valid_until': 'Darbības termiņš'},
    'refrigerants': {'issued_on': 'Izsniegšanas datums', 'valid_until': 'Derīga līdz'},
    'ghg': {'issued_on': 'Izsniegšanas datums', 'valid_until': 'Derīguma termiņš'},
}  # fmt: skip
