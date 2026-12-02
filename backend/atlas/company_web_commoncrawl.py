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

from . import company_web_enrichment as base
from . import company_web_pipeline as pipeline

DATA = 'https://data.commoncrawl.org/'
MAX_RECORD = 8_000_000
_ARCHIVE_RESUME = 0.0
_ARCHIVE_LOCK = threading.Lock()


class _NoRedirect(HTTPRedirectHandler):
    """A redirect would leave the fixed archive host; it fails as an HTTP error instead."""

    def redirect_request(self, *args, **kwargs):
        return None


_ARCHIVE = build_opener(_NoRedirect)


def urlopen(request, timeout):
    """Open an archive request without following redirects."""
    return _ARCHIVE.open(request, timeout=timeout)


def download(path, destination, offset=None, length=None):
    """Only fetch fixed archive host, with exact bounded byte ranges."""
    if destination.exists():
        return destination.read_bytes()
    if not re.fullmatch(r'[a-zA-Z0-9/_.=-]+', path) or '..' in path:
        raise ValueError('invalid_archive_path')
    headers = {'User-Agent': base.USER_AGENT}
    if offset is not None:
        if offset < 0 or not 0 < length <= 16_000_000:
            raise ValueError('invalid_range')
        headers['Range'] = f'bytes={offset}-{offset + length - 1}'
    global _ARCHIVE_RESUME
    attempt = 0
    while True:
        while time.time() < _ARCHIVE_RESUME:
            time.sleep(min(30, max(0, _ARCHIVE_RESUME - time.time())))
        try:
            with urlopen(Request(DATA + path, headers=headers), timeout=45) as response:
                if offset is not None and (
                    response.status != 206
                    or not response.headers.get('Content-Range', '').startswith(
                        f'bytes {offset}-{offset + length - 1}/'
                    )
                ):
                    raise ValueError('range_not_honored')
                data = response.read((length if offset is not None else 180_000_000) + 1)
                if offset is not None and len(data) != length:
                    raise ValueError('range_size_mismatch')
                if len(data) > 180_000_000:
                    raise ValueError('directory_too_large')
            destination.parent.mkdir(parents=True, exist_ok=True)
            tmp = destination.with_suffix('.tmp')
            tmp.write_bytes(data)
            tmp.replace(destination)
            return data
        except HTTPError as exc:
            if exc.code in (403, 429, 503):
                # Shared cooldown, not an alternate endpoint/IP or a discarded page.
                with _ARCHIVE_LOCK:
                    _ARCHIVE_RESUME = max(_ARCHIVE_RESUME, time.time() + 60)
                print(
                    json.dumps(
                        {'stage': 'archive_backoff', 'http_status': exc.code, 'resume_after': _ARCHIVE_RESUME}
                    ),
                    flush=True,
                )
                continue
            raise
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)
            attempt += 1


def lv_blocks(directory):
    rows = [line.split('\t') for line in directory.splitlines()]
    # Include predecessor because a block can straddle the .lv lower bound.
    return [
        r
        for i, r in enumerate(rows)
        if r[0].startswith('lv,')
        or (i + 1 < len(rows) and rows[i + 1][0].startswith('lv,') and not r[0].startswith('lv,'))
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
    if re.search(r'kontakt|contact|rekviz|legal|privat|privacy|cookie|sikdat|noteikum|terms', path):
        return 0
    if path in ('', '/', '/lv', '/lv/', '/en', '/en/'):
        return 1
    if re.search(r'about|par-mums', path):
        return 2
    return 9


def select_records(directory, crawl, out):
    path = out / 'selected.json'
    if path.exists():
        return json.loads(path.read_text())
    selected = {}
    batches = groups(lv_blocks(directory))
    prefix = f'cc-index/collections/{crawl}/indexes/'
    for index, (file, offset, length) in enumerate(batches):
        data = download(prefix + file, out / 'index-blocks' / f'{file}-{offset}.gz', offset, length)
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            for raw in stream:
                key, stamp, payload = raw.decode().split(' ', 2)
                if not key.startswith('lv,'):
                    continue
                row = json.loads(payload)
                url = row['url']
                if (
                    row.get('status') != '200'
                    or row.get('mime') != 'text/html'
                    or rank(url) > 2
                    or not base.permitted_candidate(url)
                ):
                    continue
                if int(row['length']) > MAX_RECORD:
                    continue
                row['timestamp'] = stamp
                host = base.host_key(url)
                entries = selected.setdefault(host, {})
                # Keep latest capture for a URL, five useful pages per host.
                if url not in entries or stamp > entries[url]['timestamp']:
                    entries[url] = row
                selected[host] = dict(
                    sorted(entries.items(), key=lambda x: (rank(x[0]), len(x[0]), x[0]))[:5]
                )
        print(
            json.dumps(
                {'stage': 'index', 'blocks': index + 1, 'total_blocks': len(batches), 'hosts': len(selected)}
            ),
            flush=True,
        )
    # Round-robin hosts prevents one large domain consuming the page budget.
    hosts = sorted(selected, key=lambda h: hashlib.sha256(h.encode()).hexdigest())
    records = [list(selected[h].values())[n] for n in range(5) for h in hosts if len(selected[h]) > n]
    base.save_json(path, records)
    return records


def archive_page(data, expected_url):
    for record in ArchiveIterator(io.BytesIO(data)):
        if record.rec_type != 'response':
            continue
        if record.rec_headers.get_header('WARC-Target-URI') != expected_url:
            raise ValueError('archive_url_mismatch')
        if record.http_headers.get_statuscode() != '200':
            raise ValueError('archive_http_status')
        body = record.content_stream().read(MAX_RECORD + 1)
        if len(body) > MAX_RECORD:
            raise ValueError('archive_page_too_large')
        mime = record.http_headers.get_header('Content-Type') or ''
        charset = re.search(r'charset=([\w-]+)', mime, re.IGNORECASE)
        try:
            html = body.decode(charset.group(1) if charset else 'utf-8', 'replace')
        except LookupError:
            html = body.decode('utf-8', 'replace')
        return base.Page(html, expected_url)
    raise ValueError('no_response_record')


def scan(row, registry, out):
    key = hashlib.sha256((row['filename'] + row['offset']).encode()).hexdigest()
    resultfile = out / 'scanned' / (key + '.json')
    if resultfile.exists():
        saved = json.loads(resultfile.read_text())
        if saved['status'] != 'error' or not any(
            code in saved.get('reason', '') for code in ('403', '429', '503')
        ):
            return saved
    try:
        data = download(row['filename'], out / 'warc' / (key + '.gz'), int(row['offset']), int(row['length']))
        page = archive_page(data, row['url'])
        matches = sorted(set(re.findall(r'(?<!\d)(?:LV\s*)?(\d{11})(?!\d)', page.text)) & registry.keys())
        result = {
            'url': row['url'],
            'captured_at': row['timestamp'],
            'registrations': matches,
            'status': 'scanned',
            'archive': {k: row[k] for k in ('filename', 'offset', 'length')},
        }
    except (OSError, ValueError, EOFError, ArchiveLoadFailed) as exc:
        result = {'url': row['url'], 'status': 'error', 'reason': str(exc)[:200], 'registrations': []}
    # Archive evidence is a candidate only; never becomes published contact data.
    base.save_json(resultfile, result)
    return result


def run_stream(
    records, scan_one, verify_one, verify_limit, scan_workers=16, verify_workers=16, progress=lambda _: None
):
    """Bounded independent pools; new evidence can retry an unsuccessful company."""
    candidates = {}
    results = {}
    ready = deque()
    queued = set()
    active = set()
    eligible = set()
    scans = {}
    checks = {}
    iterator = iter(records)
    exhausted = False
    done = errors = attempts = 0

    def enqueue(reg):
        if reg not in eligible:
            if len(eligible) >= verify_limit:
                return
            eligible.add(reg)
        if reg not in queued and reg not in active and results.get(reg, {}).get('status') != 'verified':
            ready.append(reg)
            queued.add(reg)

    with (
        ThreadPoolExecutor(max_workers=scan_workers) as readers,
        ThreadPoolExecutor(max_workers=verify_workers) as verifiers,
    ):
        while True:
            while not exhausted and len(scans) < scan_workers:
                row = next(iterator, None)
                if row is None:
                    exhausted = True
                    break
                scans[readers.submit(scan_one, row)] = row
            while ready and len(checks) < verify_workers:
                reg = ready.popleft()
                queued.remove(reg)
                active.add(reg)
                evidence = list(candidates[reg])
                urls = {r['url'] for r in evidence}
                checks[verifiers.submit(verify_one, reg, evidence)] = (reg, urls)
            pending = set(scans) | set(checks)
            if not pending:
                break
            completed, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in completed:
                if future in scans:
                    scans.pop(future)
                    r = future.result()
                    done += 1
                    errors += r['status'] == 'error'
                    for reg in r['registrations']:
                        evidence = candidates.setdefault(reg, [])
                        if not any(e['url'] == r['url'] for e in evidence):
                            evidence.append(r)
                            enqueue(reg)
                else:
                    reg, urls = checks.pop(future)
                    active.remove(reg)
                    results[reg] = future.result()
                    attempts += 1
                    if {r['url'] for r in candidates[reg]} - urls:
                        enqueue(reg)
            progress(
                {
                    'stage': 'scan_and_verify' if scans or not exhausted else 'verify',
                    'pages': done,
                    'errors': errors,
                    'companies_with_candidates': len(candidates),
                    'live_attempted': len(results),
                    'verification_attempts': attempts,
                    'verified': sum(r['status'] == 'verified' for r in results.values()),
                    'scan_in_flight': len(scans),
                    'verify_in_flight': len(checks),
                    'verify_queued': len(ready),
                    'updated_at': base.now(),
                }
            )
    return candidates, results, done, errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--crawl', default='CC-MAIN-2026-39')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--registry', type=Path, required=True, help='existing registry sample.json')
    p.add_argument('--page-limit', type=int, default=1000)
    p.add_argument('--verify-limit', type=int, default=100)
    p.add_argument('--cluster-file', type=Path)
    p.add_argument('--scan-workers', type=int, choices=range(1, 33), default=4)
    p.add_argument('--verify-workers', type=int, choices=range(1, 33), default=16)
    args = p.parse_args()
    if not re.fullmatch(r'CC-MAIN-\d{4}-\d{2}', args.crawl) or args.page_limit < 1 or args.verify_limit < 0:
        p.error('invalid limits/crawl')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    import fcntl

    lock = (out / 'run.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = {
        'crawl': args.crawl,
        'registry_sha256': hashlib.sha256(args.registry.read_bytes()).hexdigest(),
    }
    if (out / 'manifest.json').exists() and json.loads((out / 'manifest.json').read_text()) != manifest:
        raise ValueError('resume_inputs_changed')
    base.save_json(out / 'manifest.json', manifest)
    registry = {c['registration_number']: c for c in json.loads(args.registry.read_text())['companies']}
    directory = out / 'cluster.idx'
    if args.cluster_file and not directory.exists():
        shutil.copyfile(args.cluster_file, directory)
    records = select_records(
        download(f'cc-index/collections/{args.crawl}/indexes/cluster.idx', directory).decode(),
        args.crawl,
        out,
    )
    verification = out / 'verified'
    verification.mkdir(exist_ok=True)

    def verify(reg, evidence):
        file = verification / 'companies' / (reg + '.json')
        saved = verification / 'candidates' / (reg + '.json')
        urls = list(dict.fromkeys(r['url'] for r in evidence))[:10]
        if file.exists():
            previous = json.loads(file.read_text())
            old_urls = json.loads(saved.read_text()).get('urls', []) if saved.exists() else []
            if previous['status'] == 'verified' or set(urls).issubset(old_urls):
                return previous
        candidate = {'provider': 'commoncrawl', 'crawl': args.crawl, 'urls': urls, 'evidence': evidence}
        return pipeline.execute(registry[reg], verification, 'commoncrawl', 60, candidates=candidate)

    last = [0]

    def report(progress):
        if time.monotonic() - last[0] >= 2:
            base.save_json(out / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
            last[0] = time.monotonic()

    successful = {
        p.stem
        for p in (out / 'scanned').glob('*.json')
        if json.loads(p.read_text()).get('status') == 'scanned'
    }
    selected = sorted(
        records[: args.page_limit],
        key=lambda r: hashlib.sha256((r['filename'] + r['offset']).encode()).hexdigest() not in successful,
    )
    candidates, results, done, errors = run_stream(
        selected,
        lambda row: scan(row, registry, out),
        verify,
        args.verify_limit,
        args.scan_workers,
        args.verify_workers,
        report,
    )
    base.save_json(out / 'candidates.json', candidates)
    accepted = [reg for reg, r in results.items() if r['status'] == 'verified']
    summary = {
        'crawl': args.crawl,
        'available_pages': len(records),
        'scanned': done,
        'errors': errors,
        'candidate_companies': len(candidates),
        'live_attempted': len(results),
        'verified': len(accepted),
        'accepted': accepted,
        'updated_at': base.now(),
    }
    base.save_json(out / 'summary.json', summary)
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()
