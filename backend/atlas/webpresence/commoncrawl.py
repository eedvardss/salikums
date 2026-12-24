"""Free .lv archive discovery, resumable and bounded; live verification is separate."""

import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from warcio.archiveiterator import ArchiveIterator
from warcio.exceptions import ArchiveLoadFailed

from ..core.crawler import USER_AGENT
from . import enrichment as base
from . import pipeline
from .page_evidence import Page, host_key, permitted_candidate

DATA = "https://data.commoncrawl.org/"
MAX_RECORD = 8_000_000
_ARCHIVE_RESUME = 0.0
_ARCHIVE_LOCK = threading.Lock()


class _NoRedirect(HTTPRedirectHandler):
    """A redirect would leave the fixed archive host; it fails as an HTTP error instead."""

    def redirect_request(self, *args, **kwargs):
        return None


_ARCHIVE = build_opener(_NoRedirect)

MAX_THROTTLED = 10  # one-minute cooldowns per file before the refusal is raised


def urlopen(request, timeout):
    """Open an archive request without following redirects."""
    return _ARCHIVE.open(request, timeout=timeout)


def _range_headers(path, offset, length):
    """Request headers for a validated archive path and optional bounded byte range."""
    if not re.fullmatch(r"[a-zA-Z0-9/_.=-]+", path) or ".." in path:
        raise ValueError("invalid_archive_path")
    headers = {"User-Agent": USER_AGENT}
    if offset is not None:
        if offset < 0 or not 0 < length <= 16_000_000:
            raise ValueError("invalid_range")
        headers["Range"] = f"bytes={offset}-{offset + length - 1}"
    return headers


def _wait_for_cooldown():
    """Sleep until the shared archive backoff window has passed."""
    while time.time() < _ARCHIVE_RESUME:
        time.sleep(min(30, max(0, _ARCHIVE_RESUME - time.time())))


def _fetch(path, headers, offset, length):
    """Read one archive response, checking the range was honoured and the size is bounded."""
    with urlopen(Request(DATA + path, headers=headers), timeout=45) as response:
        if offset is not None and (
            response.status != 206
            or not response.headers.get("Content-Range", "").startswith(
                f"bytes {offset}-{offset + length - 1}/"
            )
        ):
            raise ValueError("range_not_honored")
        data = response.read((length if offset is not None else 180_000_000) + 1)
    if offset is not None and len(data) != length:
        raise ValueError("range_size_mismatch")
    if len(data) > 180_000_000:
        raise ValueError("directory_too_large")
    return data


def _store(destination, data):
    """Write ``data`` atomically to ``destination``."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(destination)


def _back_off(status):
    """Start (or extend) the shared cooldown after the archive throttled us."""
    global _ARCHIVE_RESUME
    # Shared cooldown, not an alternate endpoint/IP or a discarded page.
    with _ARCHIVE_LOCK:
        _ARCHIVE_RESUME = max(_ARCHIVE_RESUME, time.time() + 60)
    print(
        json.dumps(
            {"stage": "archive_backoff", "http_status": status, "resume_after": _ARCHIVE_RESUME}
        ),
        flush=True,
    )


def download(path, destination, offset=None, length=None):
    """Only fetch fixed archive host, with exact bounded byte ranges."""
    if destination.exists():
        return destination.read_bytes()
    headers = _range_headers(path, offset, length)
    attempt = throttled = 0
    while True:
        _wait_for_cooldown()
        try:
            data = _fetch(path, headers, offset, length)
            _store(destination, data)
            return data
        except HTTPError as exc:
            # A host that keeps refusing must fail the run, not hold it in cooldown forever.
            if exc.code not in (403, 429, 503) or throttled == MAX_THROTTLED:
                raise
            throttled += 1
            _back_off(exc.code)
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
            attempt += 1


def lv_blocks(directory):
    rows = [line.split("\t") for line in directory.splitlines()]
    # Include predecessor because a block can straddle the .lv lower bound.
    return [
        r
        for i, r in enumerate(rows)
        if r[0].startswith("lv,")
        or (i + 1 < len(rows) and rows[i + 1][0].startswith("lv,") and not r[0].startswith("lv,"))
    ]


def groups(blocks):
    result = []
    for r in blocks:
        file, offset, length = r[1], int(r[2]), int(r[3])
        if (
            result
            and result[-1][0] == file
            and result[-1][1] + result[-1][2] == offset
            and result[-1][2] + length <= 8_000_000
        ):
            result[-1][2] += length
        else:
            result.append([file, offset, length])
    return result


def rank(url):
    path = urlsplit(url).path.lower()
    if re.search(r"kontakt|contact|rekviz|legal|privat|privacy|cookie|sikdat|noteikum|terms", path):
        return 0
    if path in ("", "/", "/lv", "/lv/", "/en", "/en/"):
        return 1
    if re.search(r"about|par-mums", path):
        return 2
    return 9


def select_records(directory, crawl, out):
    path = out / "selected.json"
    if path.exists():
        return json.loads(path.read_text())
    selected = {}
    batches = groups(lv_blocks(directory))
    prefix = f"cc-index/collections/{crawl}/indexes/"
    for index, (file, offset, length) in enumerate(batches):
        data = download(prefix + file, out / "index-blocks" / f"{file}-{offset}.gz", offset, length)
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            for raw in stream:
                key, stamp, payload = raw.decode().split(" ", 2)
                if not key.startswith("lv,"):
                    continue
                row = json.loads(payload)
                url = row["url"]
                if (
                    row.get("status") != "200"
                    or row.get("mime") != "text/html"
                    or rank(url) > 2
                    or not permitted_candidate(url)
                ):
                    continue
                if int(row["length"]) > MAX_RECORD:
                    continue
                row["timestamp"] = stamp
                host = host_key(url)
                entries = selected.setdefault(host, {})
                # Keep latest capture for a URL, five useful pages per host.
                if url not in entries or stamp > entries[url]["timestamp"]:
                    entries[url] = row
                selected[host] = dict(
                    sorted(entries.items(), key=lambda x: (rank(x[0]), len(x[0]), x[0]))[:5]
                )
        print(
            json.dumps(
                {
                    "stage": "index",
                    "blocks": index + 1,
                    "total_blocks": len(batches),
                    "hosts": len(selected),
                }
            ),
            flush=True,
        )
    # Round-robin hosts prevents one large domain consuming the page budget.
    hosts = sorted(selected, key=lambda h: hashlib.sha256(h.encode()).hexdigest())
    records = [
        list(selected[h].values())[n] for n in range(5) for h in hosts if len(selected[h]) > n
    ]
    base.save_json(path, records)
    return records


def archive_page(data, expected_url):
    for record in ArchiveIterator(io.BytesIO(data)):
        if record.rec_type != "response":
            continue
        if record.rec_headers.get_header("WARC-Target-URI") != expected_url:
            raise ValueError("archive_url_mismatch")
        if record.http_headers.get_statuscode() != "200":
            raise ValueError("archive_http_status")
        body = record.content_stream().read(MAX_RECORD + 1)
        if len(body) > MAX_RECORD:
            raise ValueError("archive_page_too_large")
        mime = record.http_headers.get_header("Content-Type") or ""
        charset = re.search(r"charset=([\w-]+)", mime, re.IGNORECASE)
        try:
            html = body.decode(charset.group(1) if charset else "utf-8", "replace")
        except LookupError:
            html = body.decode("utf-8", "replace")
        return Page(html, expected_url)
    raise ValueError("no_response_record")


def scan(row, registry, out):
    key = hashlib.sha256((row["filename"] + row["offset"]).encode()).hexdigest()
    resultfile = out / "scanned" / (key + ".json")
    if resultfile.exists():
        saved = json.loads(resultfile.read_text())
        if saved["status"] != "error" or not any(
            code in saved.get("reason", "") for code in ("403", "429", "503")
        ):
            return saved
    try:
        data = download(
            row["filename"], out / "warc" / (key + ".gz"), int(row["offset"]), int(row["length"])
        )
        page = archive_page(data, row["url"])
        matches = sorted(
            set(re.findall(r"(?<!\d)(?:LV\s*)?(\d{11})(?!\d)", page.text)) & registry.keys()
        )
        result = {
            "url": row["url"],
            "captured_at": row["timestamp"],
            "registrations": matches,
            "status": "scanned",
            "archive": {k: row[k] for k in ("filename", "offset", "length")},
        }
    except (OSError, ValueError, EOFError, ArchiveLoadFailed) as exc:
        result = {
            "url": row["url"],
            "status": "error",
            "reason": str(exc)[:200],
            "registrations": [],
        }
    # Archive evidence is a candidate only; never becomes published contact data.
    base.save_json(resultfile, result)
    return result


class _StreamState:
    """Bookkeeping for run_stream: archive evidence per company, the verify queue and counters."""

    def __init__(self, verify_limit):
        self.verify_limit = verify_limit
        self.candidates = {}
        self.results = {}
        self.ready = deque()
        self.queued = set()
        self.active = set()
        self.eligible = set()
        self.done = self.errors = self.attempts = 0

    def enqueue(self, reg):
        """Queue a company for verification unless over the limit, already queued, running or verified."""
        if reg not in self.eligible:
            if len(self.eligible) >= self.verify_limit:
                return
            self.eligible.add(reg)
        if (
            reg not in self.queued
            and reg not in self.active
            and self.results.get(reg, {}).get("status") != "verified"
        ):
            self.ready.append(reg)
            self.queued.add(reg)

    def take(self):
        """Next queued company, marked active, with a snapshot of its evidence and evidence URLs."""
        reg = self.ready.popleft()
        self.queued.remove(reg)
        self.active.add(reg)
        evidence = list(self.candidates[reg])
        return reg, evidence, {r["url"] for r in evidence}

    def scanned(self, result):
        """Record one archive page scan and queue every company it newly evidences."""
        self.done += 1
        self.errors += result["status"] == "error"
        for reg in result["registrations"]:
            evidence = self.candidates.setdefault(reg, [])
            if not any(e["url"] == result["url"] for e in evidence):
                evidence.append(result)
                self.enqueue(reg)

    def verified(self, reg, urls, result):
        """Record one verification; re-queue the company if evidence arrived meanwhile."""
        self.active.remove(reg)
        self.results[reg] = result
        self.attempts += 1
        if {r["url"] for r in self.candidates[reg]} - urls:
            self.enqueue(reg)

    def progress(self, stage, scans_in_flight, checks_in_flight):
        return {
            "stage": stage,
            "pages": self.done,
            "errors": self.errors,
            "companies_with_candidates": len(self.candidates),
            "live_attempted": len(self.results),
            "verification_attempts": self.attempts,
            "verified": sum(r["status"] == "verified" for r in self.results.values()),
            "scan_in_flight": scans_in_flight,
            "verify_in_flight": checks_in_flight,
            "verify_queued": len(self.ready),
            "updated_at": base.now(),
        }


def _submit_scans(pool, scan_one, iterator, scans, limit):
    """Fill the scan pool from ``iterator``; True once the records are exhausted."""
    while len(scans) < limit:
        row = next(iterator, None)
        if row is None:
            return True
        scans[pool.submit(scan_one, row)] = row
    return False


def _submit_checks(pool, verify_one, state, checks, limit):
    """Fill the verify pool from the state's ready queue."""
    while state.ready and len(checks) < limit:
        reg, evidence, urls = state.take()
        checks[pool.submit(verify_one, reg, evidence)] = (reg, urls)


def _collect(completed, scans, checks, state):
    """Fold finished scan and verify futures into the state."""
    for future in completed:
        if future in scans:
            scans.pop(future)
            state.scanned(future.result())
        else:
            reg, urls = checks.pop(future)
            state.verified(reg, urls, future.result())


def run_stream(
    records,
    scan_one,
    verify_one,
    verify_limit,
    scan_workers=16,
    verify_workers=16,
    progress=lambda _: None,
):
    """Bounded independent pools; new evidence can retry an unsuccessful company."""
    state = _StreamState(verify_limit)
    scans = {}
    checks = {}
    iterator = iter(records)
    exhausted = False
    with (
        ThreadPoolExecutor(max_workers=scan_workers) as readers,
        ThreadPoolExecutor(max_workers=verify_workers) as verifiers,
    ):
        while True:
            if not exhausted:
                exhausted = _submit_scans(readers, scan_one, iterator, scans, scan_workers)
            _submit_checks(verifiers, verify_one, state, checks, verify_workers)
            pending = set(scans) | set(checks)
            if not pending:
                break
            completed, _ = wait(pending, return_when=FIRST_COMPLETED)
            _collect(completed, scans, checks, state)
            stage = "scan_and_verify" if scans or not exhausted else "verify"
            progress(state.progress(stage, len(scans), len(checks)))
    return state.candidates, state.results, state.done, state.errors


def _arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--crawl", default="CC-MAIN-2026-39")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--registry", type=Path, required=True, help="existing registry sample.json")
    p.add_argument("--page-limit", type=int, default=1000)
    p.add_argument("--verify-limit", type=int, default=100)
    p.add_argument("--cluster-file", type=Path)
    p.add_argument("--scan-workers", type=int, choices=range(1, 33), default=4)
    p.add_argument("--verify-workers", type=int, choices=range(1, 33), default=16)
    args = p.parse_args()
    if (
        not re.fullmatch(r"CC-MAIN-\d{4}-\d{2}", args.crawl)
        or args.page_limit < 1
        or args.verify_limit < 0
    ):
        p.error("invalid limits/crawl")
    return args


def _lock_output(out):
    """Create the output directory and hold an exclusive run lock (keep the returned file open)."""
    import fcntl

    out.mkdir(parents=True, exist_ok=True)
    lock = (out / "run.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return lock


def _check_manifest(out, args):
    """Refuse to resume a run whose crawl or registry changed; record the inputs otherwise."""
    manifest = {
        "crawl": args.crawl,
        "registry_sha256": hashlib.sha256(args.registry.read_bytes()).hexdigest(),
    }
    if (out / "manifest.json").exists() and json.loads(
        (out / "manifest.json").read_text()
    ) != manifest:
        raise ValueError("resume_inputs_changed")
    base.save_json(out / "manifest.json", manifest)


def _crawl_records(args, out):
    """Selected .lv archive records from the crawl's cluster index (optionally a local copy)."""
    directory = out / "cluster.idx"
    if args.cluster_file and not directory.exists():
        shutil.copyfile(args.cluster_file, directory)
    return select_records(
        download(f"cc-index/collections/{args.crawl}/indexes/cluster.idx", directory).decode(),
        args.crawl,
        out,
    )


def _verifier(crawl, registry, verification):
    """Live verification of one company from its archive evidence, reusing a sufficient saved result."""

    def verify(reg, evidence):
        file = verification / "companies" / (reg + ".json")
        saved = verification / "candidates" / (reg + ".json")
        urls = list(dict.fromkeys(r["url"] for r in evidence))[:10]
        if file.exists():
            previous = json.loads(file.read_text())
            old_urls = json.loads(saved.read_text()).get("urls", []) if saved.exists() else []
            if previous["status"] == "verified" or set(urls).issubset(old_urls):
                return previous
        candidate = {"provider": "commoncrawl", "crawl": crawl, "urls": urls, "evidence": evidence}
        return pipeline.execute(
            registry[reg], verification, "commoncrawl", 60, candidates=candidate
        )

    return verify


def _reporter(out):
    """Progress callback that saves and prints at most every two seconds."""
    last = [0]

    def report(progress):
        if time.monotonic() - last[0] >= 2:
            base.save_json(out / "progress.json", progress)
            print(json.dumps(progress), flush=True)
            last[0] = time.monotonic()

    return report


def _scan_order(records, page_limit, out):
    """The first ``page_limit`` records, already-scanned pages first."""
    successful = {
        p.stem
        for p in (out / "scanned").glob("*.json")
        if json.loads(p.read_text()).get("status") == "scanned"
    }
    return sorted(
        records[:page_limit],
        key=lambda r: (
            hashlib.sha256((r["filename"] + r["offset"]).encode()).hexdigest() not in successful
        ),
    )


def main():
    args = _arguments()
    out = args.output.resolve()
    with _lock_output(out):  # The lock is held for the whole run.
        _check_manifest(out, args)
        registry = {
            c["registration_number"]: c for c in json.loads(args.registry.read_text())["companies"]
        }
        records = _crawl_records(args, out)
        verification = out / "verified"
        verification.mkdir(exist_ok=True)
        candidates, results, done, errors = run_stream(
            _scan_order(records, args.page_limit, out),
            lambda row: scan(row, registry, out),
            _verifier(args.crawl, registry, verification),
            args.verify_limit,
            args.scan_workers,
            args.verify_workers,
            _reporter(out),
        )
        base.save_json(out / "candidates.json", candidates)
        accepted = [reg for reg, r in results.items() if r["status"] == "verified"]
        summary = {
            "crawl": args.crawl,
            "available_pages": len(records),
            "scanned": done,
            "errors": errors,
            "candidate_companies": len(candidates),
            "live_attempted": len(results),
            "verified": len(accepted),
            "accepted": accepted,
            "updated_at": base.now(),
        }
        base.save_json(out / "summary.json", summary)
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
