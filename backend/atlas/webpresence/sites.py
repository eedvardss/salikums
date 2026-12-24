"""Site-first company contacts: Latvian websites -> owner registration number -> website, main phone, icon.

The name-guessing pipeline (company_web_pipeline) starts from a company and guesses domains; most
guesses do not exist. This pass starts from sites that do exist (published websites, PVD distance-selling
registrations, Common Crawl's .lv hosts), reads up to four public pages per site and asks which registered
company the site names as its owner. It also re-reads contact pages for the main phone and the largest icon.

A site is attributed only when one registry number qualifies on it: the exact 11-digit number after a
legal label (Reģ. nr., PVN, rekvizīti…), the company's meaningful name tokens in the same passage, and no
client/partner/developer wording. A number that qualifies on more than two sites (web studios, parked
domains) is not attributed by this pass. Phones are published only for legal entities, never next to a
person's role, and only one main number per company.

Sites that never print a registration number get a second, weaker rule (NAME_PROOF_RULE): the domain
is exactly a legal entity's whole name and one page shows that name with the company's UR registered
street address and house number. When several group companies qualify the site is left unattributed,
and published records rank this rule below a printed registration number.

One-off command; no schedule. Robots rules, public-IP pinning and per-site spacing come from SafeFetcher.

    .venv/bin/python -m atlas.webpresence.sites hosts --crawl CC-MAIN-2026-30 ...
    .venv/bin/python -m atlas.webpresence.sites scan --workers 32
    .venv/bin/python -m atlas.webpresence.sites proof-jobs      # second pass, then:
    .venv/bin/python -m atlas.webpresence.sites scan --jobs jobs-proof.json
    .venv/bin/python -m atlas.webpresence.sites consolidate
"""

import argparse
import collections
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .enrichment import save_json
from .site_jobs import build_jobs, proof_jobs
from .site_records import consolidate, publish_all
from .site_scan import Fetcher, scan_site
from .site_store import OUT, load_registry, result_path


def scan(args):
    jobs = json.loads((OUT / (args.jobs or "jobs.json")).read_text())
    done = set()
    if args.jobs:
        # A second pass re-reads sites that already have a result; resume by its pass marker.
        for job in jobs:
            path = result_path(job["host"])
            if path.exists() and json.loads(path.read_text()).get("job", {}).get("pass") == job.get(
                "pass"
            ):
                done.add(job["host"])
    else:
        done = {j["host"] for j in jobs if result_path(j["host"]).exists()}
    pending = [j for j in jobs if j["host"] not in done]
    if args.limit:
        pending = pending[: args.limit]
    (OUT / "sites").mkdir(parents=True, exist_ok=True)
    registry = load_registry()
    fetcher = Fetcher()
    lock = threading.Lock()
    stats = collections.Counter()
    started = time.time()

    def run(job):
        result = scan_site(job, fetcher, registry, OUT)
        save_json(result_path(job["host"]), result)
        return result

    with ThreadPoolExecutor(args.workers) as pool:
        futures = [pool.submit(run, job) for job in pending]
        for i, future in enumerate(as_completed(futures), 1):
            try:
                r = future.result()
                with lock:
                    stats[r["status"]] += 1
                    stats["with_owner"] += bool(r["owners"])
                    stats["with_phone"] += bool(r.get("phone"))
                    stats["with_icon"] += bool(r.get("icon"))
            except Exception as exc:  # noqa: BLE001 - one broken site must not stop the run
                stats["worker_error"] += 1
                print(json.dumps({"error": repr(exc)[:200]}), flush=True)
            if i % 200 == 0 or i == len(futures):
                rate = i / max(1, time.time() - started) * 60
                summary = {
                    "done": i,
                    "pending": len(futures),
                    "per_minute": round(rate, 1),
                    **stats,
                }
                save_json(OUT / "scan-summary.json", summary)
                print(json.dumps(summary), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="command", required=True)
    h = sub.add_parser("hosts", help="build the job list")
    h.add_argument("--crawl", action="append", help="Common Crawl id; .lv hosts are added")
    h.add_argument("--seed", action="append", help="text file of extra hosts")
    s = sub.add_parser("scan", help="scan pending sites")
    s.add_argument("--workers", type=int, default=32)
    s.add_argument("--limit", type=int)
    s.add_argument("--jobs", help="job file in sites-v2 instead of jobs.json (re-scans its hosts)")
    sub.add_parser(
        "proof-jobs", help="second pass: name-domain proof and retryable unreachable sites"
    )
    sub.add_parser("consolidate", help="write publishable records")
    sub.add_parser("publish", help="republish all sources with sites-v2")
    args = p.parse_args(argv)
    if args.command == "hosts":
        print(json.dumps(build_jobs(args)))
    elif args.command == "scan":
        scan(args)
    elif args.command == "proof-jobs":
        print(json.dumps(proof_jobs()))
    elif args.command == "consolidate":
        print(json.dumps(consolidate(args)))
    else:
        print(json.dumps(publish_all()))


if __name__ == "__main__":
    sys.exit(main())
