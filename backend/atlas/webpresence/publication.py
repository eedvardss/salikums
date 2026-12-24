"""Explicit publication of accepted crawler records; never reads live jobs in requests."""

import argparse
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..core.paths import RUNTIME
from ..core.publication import require_publication
from .enrichment import save_json

ROOT = RUNTIME / "company-web/published"
router = APIRouter()


def safe_url(value):
    if not isinstance(value, str):
        return False
    try:
        u = urlsplit(value)
        return (
            u.scheme in ("http", "https")
            and bool(u.hostname)
            and not u.username
            and not u.password
            and u.port in (None, 80, 443)
        )
    except ValueError:
        return False


def _accepted(record):
    return (
        re.fullmatch(r"\d{11}", record.get("registration_number", ""))
        and record.get("decision") == "accepted"
        and record.get("status") == "verified"
        and record.get("automatic_rules_version") in (1, 2)
    )


def _owner_evidence(website, reg):
    from .pipeline import owner_evidence_allowed

    e = website.get("evidence", {})
    return (
        safe_url(website.get("url"))
        and safe_url(e.get("source_url"))
        and e.get("registration_number") == reg
        and e.get("rule")
        in (
            "named_legal_owner_before_exact_identifier",
            "registry_owner_on_site",
            "name_domain_with_address",
        )
        and owner_evidence_allowed(e)
    )


def _publish_icon(source, icon, destination):
    """Copy a verified, hash-matching PNG favicon (<=128px); return its public URL."""
    from PIL import Image

    relative = icon.get("path", "")
    if not re.fullmatch(r"icons/[a-f0-9]{64}\.png", relative):
        return None
    file = source / relative
    if not file.is_file() or file.stat().st_size > 1_000_000:
        return None
    data = file.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != icon.get("sha256"):
        return None
    try:
        with Image.open(file) as image:
            valid = image.format == "PNG" and image.width <= 128 and image.height <= 128
            image.verify()
    except (OSError, ValueError, SyntaxError):
        valid = False
    if not valid:
        return None
    icons = destination / "icons"
    icons.mkdir(exist_ok=True)
    (icons / (digest + ".png")).write_bytes(data)
    return "/api/v1/company-web/icons/" + digest + ".png"


def publish(sources, destination=ROOT):
    destination.mkdir(parents=True, exist_ok=True)
    rows = {}
    strengths = {}
    for source in sources:
        for path in sorted((source / "companies").glob("*.json")):
            r = json.loads(path.read_text())
            if not _accepted(r):
                continue
            reg = r["registration_number"]
            for w in r.get("websites", [])[:1]:
                if not _owner_evidence(w, reg):
                    continue
                e = w["evidence"]
                # Registry-address corroboration and a name domain with the registered
                # address both rank below a site that prints the registration number.
                weaker = (
                    e.get("corroboration") == "registry_address"
                    or e.get("rule") == "name_domain_with_address"
                )
                strength = 0 if weaker else 1
                record = {
                    "website": w["url"],
                    "source_url": e["source_url"],
                    "checked_at": r.get("checked_at"),
                    "icon_url": _publish_icon(source, w.get("favicon") or {}, destination),
                    "phones": [
                        {"number": phone["number"], "source_url": phone["source_url"]}
                        for phone in r.get("phones", [])
                        if re.fullmatch(r"\+371[2689]\d{7}", phone.get("number", ""))
                        and safe_url(phone.get("source_url"))
                    ],
                }
                previous = rows.get(reg)
                if not previous or (strength, record["checked_at"] or "") > (
                    strengths[reg],
                    previous["checked_at"] or "",
                ):
                    rows[reg] = record
                    strengths[reg] = strength
    save_json(destination / "companies.json", rows)
    return {
        "companies": len(rows),
        "icons": sum(bool(r["icon_url"]) for r in rows.values()),
        "with_phone": sum(bool(r["phones"]) for r in rows.values()),
    }


@lru_cache(maxsize=2)
def _read(path, modified):
    return json.loads(Path(path).read_text())


def clear_lookup_cache():
    """Drop the cached parsed companies.json."""
    _read.cache_clear()


def lookup(registration_number):
    file = ROOT / "companies.json"
    try:
        return _read(str(file), file.stat().st_mtime_ns).get(registration_number)
    except (OSError, ValueError):
        return None


@router.get("/api/v1/company-web/icons/{filename}")
def company_icon(filename: str):
    require_publication()
    if not re.fullmatch(r"[a-f0-9]{64}\.png", filename):
        raise HTTPException(404)
    path = ROOT / "icons" / filename
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", nargs="+", type=Path)
    args = p.parse_args()
    print(json.dumps(publish(args.sources)))
