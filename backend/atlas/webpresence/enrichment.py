"""Manual company-web pilot. Search supplies URLs; deterministic rules decide matches.

select exports the default company's-list sample. run consumes saved search results;
there is no scheduler, LLM matching, registry mutation or public API publication.
"""

import argparse
import hashlib
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from .fetching import FETCH_ERRORS, FetchError, SafeFetcher
from .page_evidence import (
    Page,
    business_phones,
    host_key,
    origin,
    permitted_candidate,
    verified_contact_phones,
    verify_page,
)
from .pilot_report import report_html

VERSION = 3
CONTACT = re.compile(
    r"kontakt|contact|rekviz|privat|privacy|legal|noteikum|terms|cookies?|s[iī]kdat|about|par-mums",
    re.IGNORECASE,
)


def now():
    return datetime.now(UTC).isoformat()


def candidate_urls(record):
    # Provider text is data only. No model picks websites or interprets evidence.
    raw = record.get("result", "")
    found = re.findall(r"^.*?\((https?://[^\s)]+)\)\s*$", raw, re.MULTILINE)
    if "urls" in record:
        found.extend(record["urls"])
    return list(dict.fromkeys(u for u in found if permitted_candidate(u)))


def favicon(fetcher, pages, output):
    from PIL import Image

    urls = list(dict.fromkeys(u for page in pages for u in page.icons))
    if pages:
        urls.append(origin(pages[0].url) + "/favicon.ico")
    for url in urls[:3]:
        try:
            if not fetcher.allowed(url):
                continue
            status, _, data, final = fetcher.raw(url)
            if status != 200 or len(data) > 1_000_000:
                continue
            with Image.open(io.BytesIO(data)) as im:
                if im.width * im.height > 1_000_000:
                    continue
                im.load()
                im = im.convert("RGBA")
                im.thumbnail((128, 128))
                buf = io.BytesIO()
                im.save(buf, format="PNG")
            digest = hashlib.sha256(buf.getvalue()).hexdigest()
            path = output / "icons" / (digest + ".png")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(buf.getvalue())
            return {"source_url": final, "path": "icons/" + path.name, "sha256": digest}
        except FETCH_ERRORS:
            pass
    return None


SITES_PER_COMPANY = 3
PAGES_PER_SITE = 5


def _host_groups(candidates):
    """Candidate URLs grouped by host, in first-seen order."""
    groups = {}
    for url in candidates:
        groups.setdefault(host_key(url), []).append(url)
    return groups


def _link_priority(url):
    """Prefer explicit legal/contact pages over repeated About navigation."""
    path = urlsplit(url).path
    if re.search(r"kontakt|contact|rekviz", path, re.IGNORECASE):
        return 0
    if re.search(r"privat|privacy|cookie|sikdat|legal|noteikum|terms", path, re.IGNORECASE):
        return 1
    return 2


def _contact_links(page, host):
    """Same-host links whose label or path looks like a contact/legal page."""
    return [
        u
        for u, label in page.links
        if host_key(u) == host and CONTACT.search(label + " " + urlsplit(u).path)
    ]


def _host_page(fetcher, url, host):
    """Fetch ``url``; a redirect off the host (or to a non-permitted URL) is a failure."""
    page = fetcher.page(url)
    if host_key(page.url) != host or not permitted_candidate(page.url):
        raise FetchError("different_domain_redirect")
    return page


def _crawl_host(company, host, seeds, fetcher, verify, attempts):
    """Read up to PAGES_PER_SITE pages of one host, contacts first, until owner evidence and a second page."""
    pages, queue, visited = [], [origin(seeds[0]) + "/", *seeds[:3]], set()
    evidence = None
    while queue and len(visited) < PAGES_PER_SITE:
        url = queue.pop(0).split("#")[0]
        if url in visited or host_key(url) != host or not permitted_candidate(url):
            continue
        visited.add(url)
        try:
            page = _host_page(fetcher, url, host)
            pages.append(page)
            attempts.append({"url": url, "final_url": page.url, "status": "fetched"})
            if evidence is None:
                evidence = verify(company, page, pages[0])
            queue = sorted(
                dict.fromkeys([*queue, *_contact_links(page, host)[:16]]), key=_link_priority
            )
        except FETCH_ERRORS as exc:
            attempts.append({"url": url, "status": "blocked_or_failed", "reason": str(exc)[:160]})
            continue
        if evidence and len(pages) >= 2:
            break
    return pages, evidence


def _accept_site(result, company, pages, evidence, fetcher, output):
    """Record the verified website, its business phones and contact-page phones."""
    result["websites"].append(
        {
            "url": origin(pages[0].url),
            "evidence": evidence,
            "favicon": favicon(fetcher, pages, output),
        }
    )
    phones = {p["number"]: p for page in pages for p in business_phones(page)}
    result["phones"].extend(phones.values())
    result["contact_page_phones"] = verified_contact_phones(company, pages, pages[0].url)
    result["status"] = "verified"


def _final_status(result):
    """No candidates, or every fetch blocked, overrides the verification status."""
    if not result["candidates"]:
        return "no_candidate"
    if result["attempts"] and all(a["status"] != "fetched" for a in result["attempts"]):
        return "blocked"
    return result["status"]


def enrich(company, record, fetcher, output, verify=None):
    """Fetch candidate sites; ``verify`` (default verify_page) decides owner evidence."""
    verify = verify or verify_page
    result = {
        **company,
        "checked_at": now(),
        "rules_version": VERSION,
        "status": "unverified",
        "websites": [],
        "phones": [],
        "attempts": [],
        "candidates": candidate_urls(record),
    }
    for host, seeds in list(_host_groups(result["candidates"]).items())[:SITES_PER_COMPANY]:
        pages, evidence = _crawl_host(company, host, seeds, fetcher, verify, result["attempts"])
        if evidence:
            _accept_site(result, company, pages, evidence, fetcher, output)
            break
    result["status"] = _final_status(result)
    return result


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    tmp.replace(path)


def select_sample(output, limit):
    """Export the default discovery page and its search queries for a manual run."""
    from ..companies.discovery import discover

    result = discover(limit=max(1, min(limit, 100)))
    sample = {
        "selection": {
            "order": "active companies, turnover descending, registration number tie-break",
            "year": result["year"],
            "snapshot_at": result["snapshot_at"],
        },
        "companies": [
            {k: row.get(k) for k in ("registration_number", "name", "address")}
            for row in result["items"]
        ],
    }
    save_json(output, sample)
    queries = [
        {
            "registration_number": c["registration_number"],
            "query": f'"{c["registration_number"]}" OR "{c["name"]}" kontakti',
        }
        for c in sample["companies"]
    ]
    save_json(output.with_name("search-queries.json"), queries)


def _result_path(output, company):
    return output / "companies" / (company["registration_number"] + ".json")


def enrich_all(companies, records, output, workers, results):
    """Enrich pending companies concurrently, saving each result as it completes."""
    fetcher, total = SafeFetcher(), len(results) + len(companies)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(enrich, c, records.get(c["registration_number"], {}), fetcher, output): c
            for c in companies
        }
        for future in as_completed(futures):
            c = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001 - one broken company must not stop the batch
                result = {
                    **c,
                    "status": "error",
                    "reason": type(exc).__name__,
                    "websites": [],
                    "phones": [],
                }
                result["checked_at"] = now()
            results.append(result)
            save_json(_result_path(output, c), result)
            progress = {
                "done": len(results),
                "total": total,
                "company": c["name"],
                "status": result["status"],
            }
            print(json.dumps(progress, ensure_ascii=False), flush=True)


def current_phones(result):
    """Reapply the current extractor to retained phone evidence."""
    return [
        phone
        for phone in result.get("phones", [])
        if any(
            p["number"] == phone["number"]
            for p in business_phones(
                Page("<p>" + escape(phone["evidence"]) + "</p>", phone["source_url"])
            )
        )
    ]


def _arguments(parser):
    sub = parser.add_subparsers(dest="command", required=True)
    select = sub.add_parser("select")
    select.add_argument("--output", type=Path, required=True)
    select.add_argument("--limit", type=int, default=100)
    run = sub.add_parser("run")
    run.add_argument("--sample", type=Path, required=True)
    run.add_argument("--search-results", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    run.add_argument("--resume", action="store_true")
    return parser.parse_args()


def _start_run(args, selection, parser):
    """Write the manifest; a resumed run must have the same inputs and matching rules."""
    fingerprint = hashlib.sha256(
        args.sample.read_bytes() + args.search_results.read_bytes() + str(VERSION).encode()
    ).hexdigest()
    path = args.output / "manifest.json"
    if args.resume and path.exists() and json.loads(path.read_text())["fingerprint"] != fingerprint:
        parser.error("Resume inputs or matching rules differ; choose a new output directory.")
    save_json(
        path,
        {
            "fingerprint": fingerprint,
            "rules_version": VERSION,
            "selection": selection,
            "started_at": now(),
        },
    )


def _split_finished(companies, args, parser):
    """(results already saved by the resumed run, companies still to enrich)."""
    results, pending = [], []
    for company in companies:
        if not re.fullmatch(r"\d{11}", company["registration_number"]):
            parser.error("Pilot requires 11-digit company registration numbers.")
        path = _result_path(args.output, company)
        if args.resume and path.exists():
            results.append(json.loads(path.read_text()))
        else:
            pending.append(company)
    return results, pending


def _summary(results):
    return {
        "companies": len(results),
        "statuses": {
            status: sum(r["status"] == status for r in results)
            for status in sorted({r["status"] for r in results})
        },
        "with_phone": sum(bool(r.get("phones")) for r in results),
        "with_icon": sum(any(w.get("favicon") for w in r.get("websites", [])) for r in results),
        "finished_at": now(),
    }


def run_pilot(args, parser):
    sample = json.loads(args.sample.read_text())
    records = {
        r["registration_number"]: r for r in json.loads(args.search_results.read_text())["records"]
    }
    args.output.mkdir(parents=True, exist_ok=True)
    _start_run(args, sample["selection"], parser)
    results, pending = _split_finished(sample["companies"], args, parser)
    enrich_all(pending, records, args.output, args.workers, results)
    # Reapply extraction to retained evidence on resume as well as fresh results.
    # This keeps exported phone fields consistent with the current extractor.
    for result in results:
        result["phones"] = current_phones(result)
        save_json(_result_path(args.output, result), result)
    ordering = {c["registration_number"]: i for i, c in enumerate(sample["companies"])}
    results.sort(key=lambda c: ordering[c["registration_number"]])
    summary = _summary(results)
    save_json(args.output / "results.json", {"summary": summary, "results": results})
    save_json(args.output / "verified.json", [r for r in results if r["status"] == "verified"])
    (args.output / "report.html").write_text(report_html(summary, results))
    print(json.dumps(summary, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    args = _arguments(parser)
    if args.command == "select":
        select_sample(args.output, args.limit)
    else:
        run_pilot(args, parser)


if __name__ == "__main__":
    main()
