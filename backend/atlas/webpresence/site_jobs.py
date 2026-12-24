"""Job lists of the site-first pass: which hosts to read, and which to read again."""

import collections
import json
import re
import zlib
from pathlib import Path

from ..core.db import psycopg_url
from .enrichment import save_json
from .page_evidence import tokens
from .site_rules import registrable_label, site_key
from .site_store import OUT, ROOT, load_registry


def lv_hosts_from_crawl(crawl, cache):
    """Registrable .lv domains in one Common Crawl index, from the .lv index blocks only."""
    from . import commoncrawl as cc

    directory = cache / crawl / "cluster.idx"
    rows = cc.lv_blocks(
        cc.download(f"cc-index/collections/{crawl}/indexes/cluster.idx", directory).decode()
    )
    hosts = set()
    for file, offset, length in cc.groups(rows):
        block = cache / crawl / "blocks" / f"{Path(file).name}-{offset}.gz"
        data = cc.download(f"cc-index/collections/{crawl}/indexes/{file}", block, offset, length)
        while data:
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out = d.decompress(data)
            data = d.unused_data
            for line in out.split(b"\n"):
                if line.startswith(b"lv,"):
                    surt = line.split(b")", 1)[0].decode("ascii", "replace")
                    host = ".".join(reversed(surt.split(",")))
                    hosts.add(".".join(site_key(host).split(".")[-2:]))
    return hosts


def pvd_jobs():
    """PVD food-business registrations that name a distance-selling website."""
    import psycopg

    jobs = []
    with psycopg.connect(psycopg_url()) as db:
        rows = db.execute(
            "select holder_identifier, details::text from licences where register = 'pvd' "
            "and holder_identifier ~ '^[0-9]{11}$' and details::text ~* 'www\\.|https?://'"
        )
        for number, details in rows:
            for domain in re.findall(
                r"(?:https?://)?(?:www\.)?([a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,})",
                details,
                re.IGNORECASE,
            ):
                if re.search(r"\.(?:lv|com|eu|net|org|shop|store)$", domain, re.IGNORECASE):
                    jobs.append({"host": site_key(domain), "expected": number, "source": "pvd"})
    return jobs


def published_jobs():
    path = ROOT / "published/companies.json"
    rows = json.loads(path.read_text()) if path.exists() else {}
    return [
        {"host": site_key(r["website"]), "expected": number, "source": "published"}
        for number, r in rows.items()
        if r.get("website")
    ]


def build_jobs(args):
    jobs = {}

    def add(job):
        if not job["host"] or "." not in job["host"]:
            return
        current = jobs.get(job["host"])
        if current is None or (job.get("expected") and not current.get("expected")):
            jobs[job["host"]] = job

    for job in published_jobs():
        add(job)
    for job in pvd_jobs():
        add(job)
    for path in args.seed or []:
        for host in Path(path).read_text().split():
            add({"host": site_key(host), "source": Path(path).name})
    for crawl in args.crawl or []:
        for host in sorted(lv_hosts_from_crawl(crawl, OUT / "commoncrawl")):
            add({"host": host, "source": crawl})
    OUT.mkdir(parents=True, exist_ok=True)
    save_json(
        OUT / "jobs.json", sorted(jobs.values(), key=lambda j: (not j.get("expected"), j["host"]))
    )
    counts = collections.Counter(j["source"] for j in jobs.values())
    return {"jobs": len(jobs), "by_source": dict(counts)}


# Unreachable sites worth one more try: an HTML page at /robots.txt (now read as no rules),
# timeouts, refused connections and server errors. Dead domains, certificate failures,
# bot challenges and 403s are not retried.
RETRYABLE = re.compile(
    r"robots_invalid_html|timed out|Timeout|refused|http_5\d\d|robots_http_5\d\d|Connection reset"
)
NOT_RETRYABLE = re.compile(
    r"gaierror|nodename|SSL|CERTIFICATE|challenge_or_denied|http_403|robots_http_4"
)


def name_index(registry):
    """Whole normalized company names -> registration numbers, for legal entities only."""
    index = collections.defaultdict(list)
    for number, company in registry.items():
        if company["natural_person"]:
            continue
        whole = "".join(t for t in tokens(company["name"]) if len(t) >= 2)
        if len(whole) >= 4:
            index[whole].append(number)
    return index


def proof_jobs(registry=None):
    """One-off second pass: sites without an owner whose domain is a company's whole name
    (re-read for name + address), and retryable unreachable sites."""
    registry = registry or load_registry()
    index = name_index(registry)
    published = json.loads((ROOT / "published/companies.json").read_text())
    jobs, stats = [], collections.Counter()
    for path in sorted((OUT / "sites").glob("*.json")):
        r = json.loads(path.read_text())
        if r.get("owners"):
            continue
        host = r["host"].lower().removeprefix("www.")
        candidates = (
            []
            if host.count(".") > 1
            else [n for n in index.get(registrable_label(host), []) if n not in published]
        )
        # Each scheme's attempt is judged on its own: a broken https certificate does not
        # stop a retry over http that only failed on an HTML robots.txt.
        retry = r.get("status") == "unreachable" and any(
            RETRYABLE.search(e) and not NOT_RETRYABLE.search(e) for e in r.get("errors", [])
        )
        if r.get("status") == "scanned" and candidates:
            stats["name_candidates"] += 1
        elif retry:
            stats["retry_unreachable"] += 1
        else:
            continue
        job = {**r["job"], "host": r["host"], "pass": "proof-2026-10-12"}
        if candidates:
            job["candidates"] = candidates
        jobs.append(job)
    save_json(OUT / "jobs-proof.json", jobs)
    return dict(stats, jobs=len(jobs))
