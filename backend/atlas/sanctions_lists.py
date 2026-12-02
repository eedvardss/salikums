"""Fetch one official sanctions list into a snapshot ready for validation and publication.

``fetch_source`` downloads a list (``atlas.sanctions_download``), archives the
raw bytes, parses them (``atlas.sanctions_parse_xml`` / ``atlas.sanctions_parse_lv``)
and describes the list version: registry metadata from ``atlas.sanctions_sources``,
publication time, SHA-256 and size of the files read. The list parsers and the
entry helpers are re-exported here for existing callers.
"""

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from .sanctions_download import RAW_ROOT, archive_raw, ckan_resources, read_url
from .sanctions_entries import entry, lv_numbers
from .sanctions_parse_lv import parse_fid, parse_ur
from .sanctions_parse_xml import parse_eu, parse_ofac, parse_uk, parse_un
from .sanctions_sources import SOURCES

__all__ = [
    "SOURCES",
    "entry",
    "fetch_source",
    "lv_numbers",
    "parse_eu",
    "parse_fid",
    "parse_ofac",
    "parse_uk",
    "parse_un",
    "parse_ur",
]

DATA_GOV_LV = ("lv_fid", "lv_ur")
# FID resources (CKAN resource names) kept as entries: subjects, and frozen UR shares.
FID_RESOURCES = {
    "Sankciju subjekti (Excel)": "subjects",
    "UR dati par piemērotajām sankcijām (Excel)": "shares",
}
XML_PARSERS = {"eu_fsf": parse_eu, "un_sc": parse_un, "uk_fcdo": parse_uk}


def fetch_source(source, read=read_url, raw_root=RAW_ROOT, acquired_at=None):
    """Download, archive and parse one list. Raises on any validation failure."""
    config = SOURCES[source]
    acquired = acquired_at or datetime.now(UTC)
    download = _fetch_data_gov_lv if source in DATA_GOV_LV else _fetch_list_file
    entries, files, version, modified = download(source, read, raw_root)
    if not entries:
        raise ValueError(f"{source}: no entries parsed")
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
            "source_published_at": _version_time(version) or modified,
            "acquired_at": acquired,
            "sha256": _combined_sha256(files),
            "byte_size": sum(f["bytes"] for f in files),
            "entry_count": len(entries),
            "files": files,
        },
        "entries": entries,
    }


def _fetch_list_file(source, read, raw_root):
    """(entries, files, version, Last-Modified time) of a list published as one XML file."""
    config = SOURCES[source]
    body, last_modified = read(config["resource_url"], config["hosts"])
    digest, path = archive_raw(source, f"{source}.xml", body, raw_root)
    parser = XML_PARSERS.get(source)
    entries, version = parser(body) if parser else parse_ofac(source, body)
    files = [_file_record(config["resource_url"], body, digest, path)]
    return entries, files, version, _timestamp(last_modified)


def _fetch_data_gov_lv(source, read, raw_root):
    """(entries, files, newest version, newest modification time) of a data.gov.lv list."""
    config = SOURCES[source]
    files, entries, version, modified = [], [], None, None
    for resource, sheet in _wanted_resources(source, ckan_resources(source, read)):
        body, _ = read(resource["url"], config["hosts"])
        digest, path = archive_raw(
            source, Path(urlparse(resource["url"]).path).name, body, raw_root
        )
        parsed, sheet_version = parse_ur(body) if sheet is None else parse_fid(sheet, body)
        entries += parsed
        stamp = _timestamp(resource.get("last_modified"))
        modified = max(filter(None, (modified, stamp)), default=None)
        version = max(filter(None, (version, sheet_version)), default=None)
        files.append(_file_record(resource["url"], body, digest, path))
    return entries, files, version, modified


def _wanted_resources(source, resources):
    """[(resource, FID sheet or None for the UR CSV)]; ValueError unless all are present."""
    if source == "lv_ur":
        wanted = [
            (r, None) for r in resources if str(r.get("format", "")).upper() == "CSV"
        ]
    else:
        wanted = [
            (r, FID_RESOURCES[r.get("name")])
            for r in resources
            if r.get("name") in FID_RESOURCES
        ]
    if len(wanted) != (1 if source == "lv_ur" else len(FID_RESOURCES)):
        raise ValueError(f"{source}: expected resources not found")
    return wanted


def _file_record(url, body, digest, path):
    return {"url": url, "sha256": digest, "bytes": len(body), "raw_file": str(path)}


def _combined_sha256(files):
    """The file's own SHA-256, or a hash over the files' hashes for a multi-file list."""
    if len(files) > 1:
        return hashlib.sha256("".join(f["sha256"] for f in files).encode()).hexdigest()
    return files[0]["sha256"]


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
