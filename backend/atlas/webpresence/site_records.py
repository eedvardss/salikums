"""Publishable company records from the scanned sites, one best site per company."""

import collections
import json
from contextlib import suppress
from urllib.parse import urlsplit

from .enrichment import save_json
from .page_evidence import origin
from .site_rules import placeholder, site_rank
from .site_store import OUT, ROOT, load_registry

RULES_VERSION = 2


def _site_owner(r, owner_sites, published, stats):
    """The registration number a site result is attributed to, or None (counted in ``stats``)."""
    owners = r.get("owners", {})
    expected = r["job"].get("expected")
    if expected and expected in owners:
        return expected
    if expected and r["job"].get("source") == "published":
        return expected  # already verified by the strict pipeline; refresh contacts only
    if len(owners) == 1:
        number = next(iter(owners))
        if owner_sites[number] > 2 and number not in published:
            stats["multi_site_owner_dropped"] += 1
            return None
        return number
    if owners:  # several owners named; a site naming none is not counted
        stats["ambiguous_owners"] += 1
    return None


def _choose_sites(results, registry, published, stats):
    """Best-ranked site result per registered company: {number: (rank, result)}."""
    # How many sites name each number as owner (web studios and parked domains name many).
    owner_sites = collections.Counter(n for r in results for n in r.get("owners", {}))
    chosen = {}
    for r in results:
        number = _site_owner(r, owner_sites, published, stats)
        if number is None or number not in registry:
            continue
        previous = chosen.get(number)
        current = urlsplit(published.get(number, {}).get("website") or "").hostname or ""
        rank = site_rank(r, number, registry[number]["name"], current.lower().removeprefix("www."))
        if previous and previous[0] >= rank:
            continue
        chosen[number] = (rank, r)
    return chosen


def _company_phones(r, company, phone_owners, stats):
    """The site's main phone as the company's phone list; none for shared, template or personal numbers."""
    phone = r.get("phone")
    if phone and (phone_owners[phone["number"]] > 2 or placeholder(phone["number"][4:])):
        stats["shared_or_template_phone_dropped"] += 1
        phone = None
    if not phone or company["natural_person"]:
        return []
    return [{"number": phone["number"], "source_url": phone["source_url"], "rule": phone["rule"]}]


def _company_website(r, number, evidence, published):
    website = {
        "url": r.get("final_origin") or origin("https://" + r["host"]),
        "evidence": evidence,
    }
    if r.get("icon"):
        website["favicon"] = r["icon"]
    elif number in published:
        website["favicon"] = _published_icon(number)
    return website


def consolidate(args):
    """Turn site results into publishable company records under sites-v2/companies."""
    registry = load_registry()
    published = json.loads((ROOT / "published/companies.json").read_text())
    results = [json.loads(p.read_text()) for p in (OUT / "sites").glob("*.json")]
    stats = collections.Counter()
    chosen = _choose_sites(results, registry, published, stats)
    # A number on more than two companies' sites is a web studio's, a group switchboard or a template.
    phone_owners = collections.Counter(
        r["phone"]["number"] for _, r in chosen.values() if r.get("phone")
    )
    companies = OUT / "companies"
    companies.mkdir(parents=True, exist_ok=True)
    for number, (_, r) in chosen.items():
        company = registry[number]
        evidence = r["owners"].get(number)
        if evidence is None:
            evidence = _published_evidence(number)
        if evidence is None:
            continue
        phones = _company_phones(r, company, phone_owners, stats)
        website = _company_website(r, number, evidence, published)
        save_json(
            companies / (number + ".json"),
            {
                "registration_number": number,
                "name": company["name"],
                "checked_at": r["checked_at"],
                "status": "verified",
                "decision": "accepted",
                "automatic_rules_version": RULES_VERSION,
                "websites": [website],
                "phones": phones,
            },
        )
        stats["companies"] += 1
        stats["new"] += number not in published
        stats["with_phone"] += bool(phones)
        stats["with_icon"] += bool(website.get("favicon"))
    save_json(OUT / "consolidate-summary.json", dict(stats))
    return dict(stats)


_STRICT_SOURCES = None


def _source_records(number):
    """Strict-pipeline records for a published company (all source directories)."""
    global _STRICT_SOURCES
    if _STRICT_SOURCES is None:
        _STRICT_SOURCES = [p for p in ROOT.glob("*/companies") if p.parent.name != "sites-v2"]
        _STRICT_SOURCES += [p for p in ROOT.glob("*/verified/companies")]
    for directory in _STRICT_SOURCES:
        path = directory / (number + ".json")
        if path.exists():
            with suppress(ValueError, OSError):
                record = json.loads(path.read_text())
                if record.get("decision") == "accepted" and record.get("websites"):
                    yield directory.parent, record


def _published_evidence(number):
    for _, record in _source_records(number):
        evidence = record["websites"][0].get("evidence")
        if evidence and evidence.get("registration_number") == number:
            return evidence
    return None


def _published_icon(number):
    """Carry an existing cached icon into this output directory."""
    for source, record in _source_records(number):
        icon = record["websites"][0].get("favicon")
        if icon and (source / icon["path"]).is_file():
            target = OUT / icon["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((source / icon["path"]).read_bytes())
            return icon
    return None


# Strict-pipeline outputs published before this pass; sites-v2 goes last so its fresher records win.
PRIOR_SOURCES = (
    "autonomous-next100",
    "autonomous-all",
    "retry-audit-v3",
    "commoncrawl-2026-39/verified",
    "remote-bulk",
    "timeout-retry-mac",
    "timeout-retry-remote",
)


def publish_all():
    """Republish every source plus sites-v2; never a phone for a natural person's business."""
    from .publication import ROOT as PUBLISHED
    from .publication import publish

    sources = [ROOT / s for s in PRIOR_SOURCES if (ROOT / s / "companies").is_dir()] + [OUT]
    result = publish(sources)
    registry = load_registry()
    path = PUBLISHED / "companies.json"
    rows = json.loads(path.read_text())
    stripped = 0
    for number, row in rows.items():
        if row.get("phones") and registry.get(number, {}).get("natural_person"):
            row["phones"] = []
            stripped += 1
    save_json(path, rows)
    return {
        **result,
        "with_phone": sum(bool(r["phones"]) for r in rows.values()),
        "natural_person_phones_removed": stripped,
    }
