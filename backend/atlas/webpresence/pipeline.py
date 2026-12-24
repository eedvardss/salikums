"""Standalone deterministic discovery. Default: next 100 by turnover, no API key.
--all selects all active companies; --resume skips completed work. Optional
--provider brave uses BRAVE_SEARCH_API_KEY. Never calls a language model.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from html import escape
from pathlib import Path

from . import enrichment as base
from .fetching import SafeFetcher
from .page_evidence import (
    LEGAL,
    Page,
    business_phones,
    host_key,
    normalized,
    origin,
    permitted_candidate,
    tokens,
    verify_page,
)

RULES = 1
# Search-provider responses that end a run (credentials, quota or rate limit).
SEARCH_STOP_REASONS = ("search_http_401", "search_http_402", "search_http_403", "search_http_429")


def domains(company):
    parts = tokens(company["name"])
    if not parts:
        return []
    full = "".join(parts)
    stems = [full, parts[0], "-".join(parts)]
    urls = [f"https://{s}.lv/" for s in dict.fromkeys(stems) if 2 <= len(s) <= 63]
    urls += [f"https://{full}.{tld}/" for tld in ("com", "eu") if len(full) <= 63]
    return list(dict.fromkeys(urls))[:3]


def search(company, provider):
    if provider == "domains":
        return {"provider": provider, "urls": domains(company), "discovered_at": base.now()}
    key = os.environ.get("BRAVE_SEARCH_API_KEY")
    if not key:
        raise RuntimeError("missing_search_key")
    query = f'"{company["registration_number"]}" "{company["name"]}"'
    url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": query, "count": 10}
    )
    request = urllib.request.Request(
        url, headers={"X-Subscription-Token": key, "Accept": "application/json"}
    )

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("search_response_too_large")
    result = json.loads(data)
    return {
        "provider": provider,
        "query": query,
        "discovered_at": base.now(),
        "urls": [
            r["url"]
            for r in result.get("web", {}).get("results", [])
            if isinstance(r.get("url"), str)
        ],
    }


def owner_evidence_allowed(evidence):
    """Address corroboration identifies an entity, not the site's legal owner."""
    text = normalized(evidence.get("excerpt", ""))
    number = evidence.get("registration_number", "")
    before = text.split(number, 1)[0] if number else text
    if re.search(
        r"(?:loterij|konkurs).{0,100}(?:izplatitaj|pardevej|parevej|sponsor|organizetaj)", before
    ):
        return False
    if evidence.get("corroboration") != "registry_address":
        return True
    # Require a site-ownership/contact heading, not just legal details of a named third party.
    return bool(
        re.search(
            r"rekvizit|kontaktinformacija|parzinis"
            r"|(?:vietn|portal|veikal).{0,100}(?:ipasniek|parvaldit|uztur|operator|pieder)"
            r"|(?:ipasniek|operator).{0,100}(?:vietn|portal)",
            before,
        )
    )


def _address_evidence(company, page):
    """Owner evidence from the registry address printed in full on a permitted page, else None.

    Trading brands can differ from the registered name. Require the registry address as
    extra corroboration; a number on an arbitrary page is insufficient."""
    address = set(re.findall(r"[a-z0-9]+", normalized(company.get("address") or "")))
    text = normalized(page.text)
    if (
        not permitted_candidate(page.url)
        or len(address) < 4
        or not any(w.isdigit() for w in address)
        or not address.issubset(set(re.findall(r"[a-z0-9]+", text)))
    ):
        return None
    return {
        "registration_number": company["registration_number"],
        "source_url": page.url,
        "page_sha256": hashlib.sha256(page.text.encode()).hexdigest(),
        "corroboration": "registry_address",
    }


def _names_legal_owner(company, number, before):
    """Whether the text just before an exact identifier names this company as a legal entity."""
    clean = re.sub(
        r"https?://\S+|[\w.+-]+@[\w.-]+|\b[\w-]+\.(?:lv|com|eu)\b", "", normalized(before)
    )
    words = set(re.findall(r"[a-z0-9]+", clean))
    return (
        set(tokens(company["name"])).issubset(words)
        and bool(
            re.search(
                r"\b(?:sia|as|ik|ltd|limited|akciju sabiedriba|kooperativa sabiedriba)\b", clean
            )
        )
        and bool(LEGAL.search(normalized(before[-100:])))
        and not re.search(r"klient|partner|piegadataj|supplier|customer|paraugs|piemers", clean)
        and not any(n != number for n in re.findall(r"(?<!\d)(\d{11})(?!\d)", before))
    )


def strict_verify(company, page, homepage):
    if not tokens(company["name"]):
        return None
    evidence = verify_page(company, page, homepage) or _address_evidence(company, page)
    if not evidence:
        return None
    number = company["registration_number"]
    for match in re.finditer(r"(?<!\d)(?:LV\s*)?" + number + r"(?!\d)", page.text, re.IGNORECASE):
        before = page.text[max(0, match.start() - 220) : match.start()]
        if not _names_legal_owner(company, number, before):
            continue
        evidence["excerpt"] = page.text[max(0, match.start() - 220) : match.end() + 180]
        evidence["rule"] = "named_legal_owner_before_exact_identifier"
        if owner_evidence_allowed(evidence):
            return evidence
    return None


def automatic_fields(result):
    allowed = {}
    for website in result["websites"]:
        e = website["evidence"]
        # Only contacts after the matched identifier and before another entity.
        number = e.get("registration_number", result.get("registration_number", ""))
        excerpt = e["excerpt"]
        start = excerpt.find(number) if number else -1
        block = excerpt[start + len(number) :] if start >= 0 else ""
        block = re.split(r"\b(?:SIA|AS|Ltd|Limited)\b", block, maxsplit=1)[0]
        for p in business_phones(Page("<p>" + escape(block) + "</p>", e["source_url"])):
            allowed[p["number"]] = p
    if result["status"] == "verified":
        hosts = {host_key(w["url"]) for w in result["websites"] if w.get("url")}
        for phone in result.get("contact_page_phones", []):
            if (
                phone.get("rule") == "single_contact_on_verified_site_with_registry_address"
                and host_key(phone.get("source_url", "")) in hosts
            ):
                allowed[phone["number"]] = phone
    result["phones"] = list(allowed.values())
    result["decision"] = "accepted" if result["status"] == "verified" else "abstained"
    result["automatic_rules_version"] = RULES
    return result


class CoordinatedFetcher(SafeFetcher):
    """Share per-host request spacing across the independent timeout workers."""

    def __init__(self, output):
        super().__init__()
        self.throttles = output / "host-throttles"
        self.throttles.mkdir(exist_ok=True)
        self.responses = output / "response-cache"
        self.responses.mkdir(exist_ok=True)

    def raw(self, url, redirects=0, robots_fetch=False):
        cached_path = (
            self.responses / hashlib.sha256((url + str(robots_fetch)).encode()).hexdigest()
        )
        if response := self._cached_response(cached_path, url):
            return response
        host = urllib.parse.urlsplit(url).hostname or ""
        failure = self.throttles / (hashlib.sha256(host.encode()).hexdigest() + ".dns.json")
        self._raise_known_dns_failure(failure, host)
        self._wait_for_host(url)
        try:
            response = super().raw(url, redirects, robots_fetch=robots_fetch)
            status, mime, _, final_url = response
            if final_url == url and status in (200, 404, 410) and (robots_fetch or "html" in mime):
                self._cache_response(cached_path, response)
            return response
        except socket.gaierror as exc:
            # A redirect to another, missing host must not mark this one as missing.
            if exc.errno == socket.EAI_NONAME and getattr(exc, "failed_host", host) == host:
                exc.failed_host = host
                base.save_json(failure, {"expires": time.time() + 3600})
            raise

    def _cached_response(self, path, url):
        try:
            record = json.loads(path.read_text())
            if record["expires"] > time.time():
                return record["status"], record["mime"], base64.b64decode(record["body"]), url
        except (OSError, ValueError, KeyError):
            pass
        return None

    def _cache_response(self, path, response):
        status, mime, body, _ = response
        record = {
            "expires": time.time() + 600,
            "status": status,
            "mime": mime,
            "body": base64.b64encode(body).decode(),
        }
        temporary = path.with_suffix("." + str(os.getpid()) + ".tmp")
        temporary.write_text(json.dumps(record))
        temporary.replace(path)

    def _raise_known_dns_failure(self, failure, host):
        """Repeat a recent name-not-found for ``host`` without asking the resolver again."""
        try:
            cached = json.loads(failure.read_text())
            if cached["expires"] > time.time():
                error = socket.gaierror(socket.EAI_NONAME, "cached DNS name-not-found")
                error.failed_host = host
                raise error
        except (FileNotFoundError, ValueError, KeyError):
            pass

    def _wait_for_host(self, url):
        """Take the host's next request slot; the lock file is shared by all worker processes."""
        import fcntl

        path = self.throttles / hashlib.sha256(host_key(url).encode()).hexdigest()
        with path.open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lock.seek(0)
            try:
                state = json.loads(lock.read())
            except ValueError:
                state = {"last": 0, "delay": 1}
            delay = max(state["delay"], self.delays.get(origin(url), 1))
            time.sleep(max(0, state["last"] + delay - time.time()))
            lock.seek(0)
            lock.truncate()
            json.dump({"last": time.time(), "delay": delay}, lock)
            lock.flush()


def worker(jobfile):
    job = json.loads(Path(jobfile).read_text())
    company, output = job["company"], Path(job["output"])
    try:
        candidates = job.get("candidates") or search(company, job["provider"])
        base.save_json(
            output / "candidates" / (company["registration_number"] + ".json"), candidates
        )
        fetcher = CoordinatedFetcher(output)
        result = automatic_fields(
            base.enrich(company, candidates, fetcher, output, verify=strict_verify)
        )
    except urllib.error.HTTPError as exc:
        result = {
            **company,
            "status": "discovery_error",
            "reason": f"search_http_{exc.code}",
            "websites": [],
            "phones": [],
            "decision": "abstained",
        }
    except Exception as exc:  # noqa: BLE001 - one failing item must not stop the run
        result = {
            **company,
            "status": "error",
            "reason": type(exc).__name__,
            "websites": [],
            "phones": [],
            "decision": "abstained",
        }
    result["checked_at"] = base.now()
    base.save_json(output / "companies" / (company["registration_number"] + ".json"), result)


def execute(company, output, provider, timeout, candidates=None):
    path = output / "companies" / (company["registration_number"] + ".json")
    job = output / "jobs" / (company["registration_number"] + ".json")
    base.save_json(
        job,
        {"company": company, "output": str(output), "provider": provider, "candidates": candidates},
    )
    try:
        subprocess.run(
            [sys.executable, "-m", "atlas.webpresence.pipeline", "--worker", str(job)],
            check=True,
            timeout=timeout,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return json.loads(path.read_text())
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError, ValueError):
        result = {
            **company,
            "status": "timeout_or_worker_failure",
            "websites": [],
            "phones": [],
            "decision": "abstained",
            "checked_at": base.now(),
        }
        base.save_json(path, result)
        return result


def summarize(output, sample):
    results = []
    identifiers = {c["registration_number"] for c in sample["companies"]}
    for path in (output / "companies").glob("*.json"):
        if path.stem in identifiers:
            result = automatic_fields(json.loads(path.read_text()))
            base.save_json(path, result)
            results.append(result)
    summary = {
        "selected": len(sample["companies"]),
        "processed": len(results),
        "statuses": {
            s: sum(r["status"] == s for r in results)
            for s in sorted({r["status"] for r in results})
        },
        "with_phone": sum(bool(r["phones"]) for r in results),
        "with_icon": sum(any(w.get("favicon") for w in r["websites"]) for r in results),
        "updated_at": base.now(),
    }
    base.save_json(output / "summary.json", summary)
    base.save_json(
        output / "accepted.json", [r for r in results if r.get("decision") == "accepted"]
    )
    return summary


def scheduled_results(jobs, workers, function):
    """Bounded rolling window: replace each completed job immediately."""
    jobs = iter(jobs)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        for _ in range(workers):
            job = next(jobs, None)
            if job is not None:
                pending.add(pool.submit(function, job))
        try:
            while pending:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    yield future.result()
                    job = next(jobs, None)
                    if job is not None:
                        pending.add(pool.submit(function, job))
        finally:
            for future in pending:
                future.cancel()


def select_pending(sample, output, queue=None):
    assigned = set(json.loads(queue.read_text())) if queue else None
    return [
        c
        for c in sample["companies"]
        if (assigned is None or c["registration_number"] in assigned)
        and not (output / "companies" / (c["registration_number"] + ".json")).exists()
    ]


def known_candidates(company, directory):
    if directory is None:
        return None
    path = directory / (company["registration_number"] + ".json")
    try:
        record = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    urls = [u for u in record.get("urls", []) if permitted_candidate(u)]
    if not urls:
        return None
    return {
        **record,
        "urls": list(dict.fromkeys(urls + domains(company))),
        "provider": "archive_first",
    }


def select_companies(args, parser):
    """Page through discovery; later pages stay pinned to the first page's year and snapshot."""
    from ..companies.discovery import discover

    selected, offset = [], 0 if args.all else args.offset
    year = snapshot = None
    while True:
        size = 1000 if args.all else min(1000, args.limit - len(selected))
        if size <= 0:
            break
        page = discover(limit=size, offset=offset, year=year)
        if not selected:
            year, snapshot = page["year"], page["snapshot_at"]
        elif page["snapshot_at"] != snapshot:
            parser.error("Registry changed during selection; restart with a new output directory.")
        selected.extend(
            {k: r.get(k) for k in ("registration_number", "name", "address")} for r in page["items"]
        )
        if len(page["items"]) < size or (not args.all and len(selected) >= args.limit):
            break
        offset += size
    selection = {
        "order": "active companies by turnover",
        "year": page["year"],
        "snapshot_at": page["snapshot_at"],
    }
    return {"selection": selection, "companies": selected}


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--queue", type=Path, help="Assigned registration numbers; preserves the full manifest."
    )
    parser.add_argument("--candidate-directory", type=Path)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--offset", type=int, default=100)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--provider", choices=["domains", "brave"], default="domains")
    parser.add_argument("--workers", type=int, choices=range(1, 33), default=16)
    parser.add_argument("--timeout", type=int, default=60)
    return parser


def _check_run_arguments(args, parser):
    if not args.output or args.offset < 0 or args.limit < 1 or not 10 <= args.timeout <= 180:
        parser.error(
            "Provide output, nonnegative offset, positive limit and timeout 10–180 seconds."
        )
    if args.provider == "brave" and not os.environ.get("BRAVE_SEARCH_API_KEY"):
        parser.error(
            "Set BRAVE_SEARCH_API_KEY before choosing brave. No paid search is used by default."
        )


def _lock_output(output, parser):
    """Exclusive run lock on the output directory (keep the returned file open for the run)."""
    import fcntl

    lock = (output / "run.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        parser.error("A run already owns this output directory.")
    return lock


def _run_sample(args, parser, output):
    """The saved sample when resuming with the same configuration, else a newly selected one."""
    manifest = output / "sample.json"
    config = {
        "provider": args.provider,
        "rules": RULES,
        "offset": args.offset,
        "limit": args.limit,
        "all": args.all,
        "timeout": args.timeout,
    }
    if not manifest.exists():
        sample = {"config": config, **select_companies(args, parser)}
        base.save_json(manifest, sample)
        return sample
    if not args.resume:
        parser.error("Output already has a sample; use --resume or a new directory.")
    sample = json.loads(manifest.read_text())
    if sample["config"] != config:
        parser.error("Resume configuration differs from the saved run.")
    return sample


def _order_pending(pending, candidate_directory):
    """Companies with saved archive candidates first, then a stable hash order."""
    pending.sort(
        key=lambda c: (
            not bool(
                candidate_directory
                and (candidate_directory / (c["registration_number"] + ".json")).exists()
            ),
            hashlib.sha256(c["registration_number"].encode()).hexdigest(),
        )
    )


def _record_results(stream, output, sample):
    """Print each result and keep summary.json current; stop on a search-provider stop reason."""
    initial = summarize(output, sample)
    counts = Counter(initial["statuses"])
    phone_count, icon_count, processed = (
        initial["with_phone"],
        initial["with_icon"],
        initial["processed"],
    )
    for r in stream:
        counts[r["status"]] += 1
        processed += 1
        phone_count += bool(r["phones"])
        icon_count += any(w.get("favicon") for w in r["websites"])
        print(
            json.dumps({"company": r["name"], "status": r["status"]}, ensure_ascii=False),
            flush=True,
        )
        base.save_json(
            output / "summary.json",
            {
                "selected": len(sample["companies"]),
                "processed": processed,
                "statuses": dict(counts),
                "with_phone": phone_count,
                "with_icon": icon_count,
                "updated_at": base.now(),
            },
        )
        if r.get("reason") in SEARCH_STOP_REASONS:
            break


def main():
    parser = _parser()
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
        return
    _check_run_arguments(args, parser)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with _lock_output(output, parser):  # The lock is held for the whole run.
        sample = _run_sample(args, parser, output)
        pending = select_pending(sample, output, args.queue)
        _order_pending(pending, args.candidate_directory)
        print(
            json.dumps(
                {
                    "selected": len(sample["companies"]),
                    "pending": len(pending),
                    "provider": args.provider,
                }
            ),
            flush=True,
        )
        workers = 1 if args.provider == "brave" else args.workers
        stream = scheduled_results(
            pending,
            workers,
            lambda c: execute(
                c,
                output,
                args.provider,
                args.timeout,
                candidates=known_candidates(c, args.candidate_directory),
            ),
        )
        try:
            _record_results(stream, output, sample)
        finally:
            stream.close()
        print(json.dumps(summarize(output, sample)), flush=True)


if __name__ == "__main__":
    main()
