"""Unified source updater: one registry of every refreshable source, run records and loud failures.

    python -m atlas.refresh list                 # every source, cadence, approval, last result
    python -m atlas.refresh run sanctions ...    # run named sources now (or --all); owner-initiated
    python -m atlas.refresh due                  # scheduled entry point: approved sources that are due
    python -m atlas.refresh status               # exit 1 when an approved source failed or went stale
    python -m atlas.refresh approve NAME ...     # owner approval for scheduled fetching (revoke undoes)

Nothing is fetched on a schedule until the owner approves that source (docs/TODO.md, "Refresh schedule
for owner approval"); ``due`` only ever runs approved sources. Each source still runs its own importer,
which keeps its own validation, drop guard and last-good publication; this module adds the order,
a timeout, a log per run, a before/after size check, an append-only run log and alerts.

A run is *failed* (non-zero exit), *timeout*, *shrunk* (exit 0 but the measured size fell below
``SHRINK`` of the size before the run) or *skipped* (a source it runs after failed in the same run).
Any of these prints a summary to stderr, exits non-zero and, when ``ATLAS_REFRESH_ALERT_URL`` is set,
POSTs ``{"text": ...}`` there (Slack-compatible). State lives in ``.runtime/refresh/``.
"""

import argparse
import fcntl
import glob
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / '.runtime' / 'refresh'
SHRINK = 0.8  # a successful run that leaves under 80% of the measured size is reported as shrunk
CADENCE = {'daily': timedelta(days=1), 'weekly': timedelta(days=7), 'monthly': timedelta(days=30)}
RETRY_AFTER = timedelta(hours=6)  # a failed source is retried by ``due`` at most this often
STALE_FACTOR = 2  # ``status``: no success for twice the cadence is stale
LOG_TAIL = 1500


@dataclass(frozen=True)
class Source:
    name: str
    command: tuple[str, ...]  # arguments after ``python -m``; runs from the repository root
    cadence: str
    publisher: str
    measure: str | None = None  # "SELECT count(*) ..." or "file:<path or glob under the repo root>"
    after: tuple[str, ...] = ()
    timeout: int = 2 * 3600
    note: str = ''


def _licences(register, publisher):
    return Source(
        f'licences-{register}', ('atlas.import_licences', register), 'weekly', publisher,
        f"SELECT count(*) FROM licences WHERE source_key LIKE '{register}:%'",
    )


# In dependency order: a source runs after every source it names in ``after`` (when both run).
SOURCES = (
    Source('ur-snapshot', ('atlas.build_ur_snapshot',), 'daily', 'UR, VID (data.gov.lv)',
           'file:.runtime/ur-source/SQLite/ur_data.db', note='Base company register and VID files'),
    Source('ur-register', ('atlas.importer', '.runtime/ur-source/SQLite/ur_data.db'), 'daily', 'UR, VID',
           'SELECT count(*) FROM companies', ('ur-snapshot',), note='Also rebuilds the discovery index'),
    Source('funding', ('atlas.funding', '.runtime/ur-source'), 'weekly', 'CFLA (data.gov.lv)',
           'SELECT count(*) FROM funding_projects', ('ur-snapshot',)),
    Source('funding-indicators', ('atlas.funding_indicators', '.runtime/funding-evidence', '--download'),
           'weekly', 'CFLA', 'SELECT count(*) FROM funding_indicators'),
    Source('opportunities', ('atlas.opportunities', '--folder', '.runtime/opportunities'), 'weekly',
           'EIS procurement plans', 'SELECT count(*) FROM procurement_opportunities'),
    _licences('ptac', 'PTAC'),
    _licences('vid', 'VID'),
    _licences('zva', 'ZVA'),
    _licences('pvd', 'PVD'),
    _licences('sprk', 'SPRK'),
    Source('register-facts', ('atlas.import_register_facts', 'all'), 'weekly', 'PTAC, VID, UR, IUB',
           'SELECT count(*) FROM register_facts'),
    Source('sanctions', ('atlas.import_sanctions',), 'daily', 'EU, UN, OFAC, UK, FID, UR',
           'SELECT count(*) FROM sanctions_entries'),
    Source('ip-rights', ('atlas.import_ip_rights',), 'weekly', 'Patentu valde', 'SELECT count(*) FROM ip_rights'),
    Source('environment-permits', ('atlas.import_environment', 'permits'), 'weekly', 'VVD',
           'SELECT count(*) FROM env_permits'),
    Source('environment-emissions', ('atlas.import_environment', 'emissions'), 'monthly', 'EC, EEA'),
    Source('vacancies', ('atlas.import_vacancies',), 'daily', 'NVA', note='Open ads; the count may fall'),
    Source('csp-vacancies', ('atlas.import_csp_vacancies',), 'daily', 'CSP'),
    Source('csp-employer-links', ('atlas.import_csp_employer_links',), 'daily', 'CSP', after=('csp-vacancies',)),
    Source('bis-professionals', ('atlas.professional_importer',), 'weekly', 'BIS',
           'SELECT count(*) FROM professional_profiles'),
    Source('professional-lmb', ('atlas.import_professional_sources', 'lmb'), 'weekly', 'LMB'),
    Source('professional-lad', ('atlas.import_professional_sources', 'lad'), 'weekly', 'LAD'),
    Source('procurement-notices', ('atlas.import_procurement_notices',), 'daily', 'EIS, IUB',
           note='Open tenders; the count may fall'),
    Source('procurement-awards', ('atlas.import_procurement_awards',), 'daily', 'IUB',
           'SELECT count(*) FROM procurement_awards'),
    Source('catalogue-orders', ('atlas.import_catalogue_orders',), 'weekly', 'EIS e-catalogue',
           'SELECT count(*) FROM catalogue_order_totals'),
    Source('deminimis', ('atlas.import_deminimis',), 'weekly', 'VID de minimis',
           'SELECT count(*) FROM deminimis_awards', note='Rolling 3 years: drops a year each January'),
    Source('lad-support', ('atlas.import_lad_support',), 'monthly', 'LAD',
           'SELECT count(*) FROM lad_support_payments', note='Replaced each financial year'),
    Source('bis-construction', ('atlas.import_bis_construction',), 'weekly', 'BIS',
           'SELECT count(*) FROM bis_construction_cases'),
    Source('cadastre', ('atlas.import_cadastre_vectors', '--all'), 'monthly', 'VZD (data.gov.lv)',
           'file:.runtime/cadastre.sqlite', timeout=4 * 3600),
    Source('nature-environment', ('atlas.warm_nature_environment', '--refresh'), 'weekly', 'DAP, VVD',
           'file:.runtime/map-environment'),
    Source('nature-vectors', ('atlas.import_nature_vectors',), 'weekly', 'DAP',
           'file:.runtime/map-vectors/nature.sqlite', ('nature-environment',)),
    Source('environment-vectors', ('atlas.map_vector_environment',), 'weekly', 'VVD',
           'file:.runtime/map-vectors/environment.sqlite', ('nature-environment',)),
    Source('noise', ('atlas.import_context_vectors', '--refresh'), 'monthly', 'Rīga, LDz, Rīgas lidosta',
           'file:.runtime/context-vectors/noise.sqlite'),
    Source('noise-partitions', ('atlas.map_vector_noise_partitions',), 'monthly', 'derived', after=('noise',)),
    Source('floods', ('atlas.import_context_floods', '--refresh'), 'monthly', 'LVĢMC',
           'file:.runtime/context-vectors/flood*.sqlite'),
    Source('forest', ('atlas.import_context_forest', '--refresh'), 'monthly', 'VMD',
           'file:.runtime/context-vectors/forest.sqlite', timeout=4 * 3600,
           note='Needs bsdtar (libarchive) for the 7-Zip archives'),
    Source('forest-stands', ('atlas.import_forest_stands',), 'monthly', 'VMD',
           'file:.runtime/forest-stands/stands.sqlite', ('forest',)),
    Source('planning', ('atlas.import_planning_vectors', '--refresh'), 'weekly', 'VARAM TAPIS',
           'file:.runtime/planning-vectors/*.sqlite', note='Host refuses connections from outside Latvia'),
    Source('property-deals', ('atlas.import_property_deals',), 'monthly', 'VZD',
           'file:.runtime/property-deals/deals.sqlite', note="After VZD's 10th-of-month publication"),
    Source('property-index', ('atlas.map_property_index',), 'monthly', 'VZD',
           'file:.runtime/map-property-index/*.sqlite', ('property-deals',)),
    Source('map-prices', ('atlas.map_prices',), 'monthly', 'VZD', after=('property-deals',)),
    Source('map-summaries', ('atlas.map_vector_summaries', 'all'), 'monthly', 'derived',
           after=('cadastre', 'nature-vectors', 'environment-vectors', 'noise', 'floods', 'forest')),
    Source('georiga', ('atlas.import_georiga',), 'weekly', 'GEO RĪGA', 'file:.runtime/map-georiga'),
    Source('georiga-3d-lod2', ('atlas.import_georiga_3d', 'lod2'), 'monthly', 'GEO RĪGA', timeout=6 * 3600),
    Source('georiga-3d-lod1', ('atlas.import_georiga_3d', 'lod1'), 'monthly', 'GEO RĪGA'),
    Source('georiga-3d-dtm', ('atlas.import_georiga_3d', 'dtm'), 'monthly', 'GEO RĪGA', timeout=6 * 3600),
    Source('parcel-lockers', ('atlas.import_parcel_lockers',), 'daily', 'Omniva, Venipak, SmartPosti, LP'),
    Source('map-mobility', ('atlas.import_map_mobility',), 'weekly', 'Rīgas satiksme, OSM'),
    Source('map-departures', ('atlas.import_map_departures',), 'weekly', 'Rīgas satiksme, ATD, Vivi'),
    Source('address-register', ('atlas.import_address_register',), 'monthly', 'VZD address register'),
)
BY_NAME = {s.name: s for s in SOURCES}


def _now():
    return datetime.now(UTC)


def _read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def approved(state_dir=None):
    return set(_read_json((state_dir or STATE_DIR) / 'approved.json', {}).get('sources', []))


def set_approved(names, state_dir=None):
    state_dir = state_dir or STATE_DIR
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / 'approved.json'
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps({'sources': sorted(names), 'updated_at': _now().isoformat()}, indent=2))
    tmp.replace(path)


def runs(state_dir=None):
    """Every recorded run, oldest first (unreadable lines are skipped, never fatal)."""
    path = (state_dir or STATE_DIR) / 'runs.jsonl'
    if not path.exists():
        return []
    result = []
    for line in path.read_text().splitlines():
        try:
            result.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return result


def latest(state_dir=None):
    """{source: {'last': last run, 'last_ok': last successful run}}."""
    out = {}
    for record in runs(state_dir):
        entry = out.setdefault(record['source'], {'last': None, 'last_ok': None})
        entry['last'] = record
        if record['status'] == 'ok':
            entry['last_ok'] = record
    return out


def measure(spec, root=None):
    """The size a source is checked against: a row count or total bytes; None when unknown."""
    if spec is None:
        return None
    root = root or ROOT
    if spec.startswith('file:'):
        paths = [Path(p) for p in glob.glob(str(root / spec[5:]))]
        if not paths:
            return None
        total = 0
        for path in paths:
            if path.is_dir():
                total += sum(f.stat().st_size for f in path.rglob('*') if f.is_file())
            elif path.is_file():
                total += path.stat().st_size
        return total
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError

    from .db import engine

    try:
        with engine().connect() as conn:
            return conn.execute(text(spec)).scalar()
    except SQLAlchemyError:
        return None


def _tail(path):
    data = path.read_bytes()[-LOG_TAIL:].decode('utf-8', 'replace')
    return data.strip()


def run_source(source, state_dir=None, root=None):
    """Run one source's importer; return its run record (also appended to runs.jsonl)."""
    state_dir, root = state_dir or STATE_DIR, root or ROOT
    logs = state_dir / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    started = _now()
    log_path = logs / f"{started.strftime('%Y%m%dT%H%M%SZ')}-{source.name}.log"
    before = measure(source.measure, root)
    env = {**os.environ, 'PYTHONPATH': str(root / 'backend')}
    clock = time.monotonic()
    with open(log_path, 'wb') as log:
        try:
            completed = subprocess.run(
                [sys.executable, '-m', *source.command], cwd=root, env=env, stdout=log,
                stderr=subprocess.STDOUT, timeout=source.timeout, check=False,
            )
            exit_code = completed.returncode
            status = 'ok' if exit_code == 0 else 'failed'
        except subprocess.TimeoutExpired:
            exit_code, status = None, 'timeout'
    after = measure(source.measure, root) if status == 'ok' else None
    if status == 'ok' and before and after is not None and after < before * SHRINK:
        status = 'shrunk'
    record = {
        'source': source.name,
        'status': status,
        'exit_code': exit_code,
        'started_at': started.isoformat(),
        'seconds': round(time.monotonic() - clock, 1),
        'before': before,
        'after': after,
        'log': str(log_path),
        'error': None if status == 'ok' else _tail(log_path),
    }
    _append(record, state_dir)
    return record


def _append(record, state_dir):
    state_dir.mkdir(parents=True, exist_ok=True)
    with open(state_dir / 'runs.jsonl', 'a') as out:
        out.write(json.dumps(record, ensure_ascii=False) + '\n')


def run_many(sources, state_dir=None, root=None, runner=run_source):
    """Run sources in registry order; skip a source whose ``after`` failed in this same run."""
    state_dir = state_dir or STATE_DIR
    order = {s.name: i for i, s in enumerate(SOURCES)}
    results, broken = [], set()
    for source in sorted(sources, key=lambda s: order.get(s.name, len(order))):
        blocked = [name for name in source.after if name in broken]
        if blocked:
            record = {'source': source.name, 'status': 'skipped', 'started_at': _now().isoformat(),
                      'error': f"{', '.join(blocked)} failed in this run"}
            _append(record, state_dir)
        else:
            record = runner(source, state_dir, root)
        if record['status'] != 'ok':
            broken.add(source.name)
        results.append(record)
        print(f"{record['source']}: {record['status']}" + (f" ({record['seconds']}s)" if 'seconds' in record else ''),
              flush=True)
    return results


def due_sources(now=None, state_dir=None):
    """Approved sources whose last success is older than their cadence, not retried within RETRY_AFTER."""
    now = now or _now()
    state, allowed = latest(state_dir), approved(state_dir)
    result = []
    for source in SOURCES:
        if source.name not in allowed:
            continue
        entry = state.get(source.name, {})
        last_ok, last = entry.get('last_ok'), entry.get('last')
        if last_ok and now - datetime.fromisoformat(last_ok['started_at']) < CADENCE[source.cadence]:
            continue
        if last and last['status'] != 'ok' and now - datetime.fromisoformat(last['started_at']) < RETRY_AFTER:
            continue
        result.append(source)
    return result


def problems(now=None, state_dir=None):
    """[(source, reason)] for approved sources whose last run did not succeed or that went stale."""
    now = now or _now()
    state = latest(state_dir)
    found = []
    for source in SOURCES:
        if source.name not in approved(state_dir):
            continue
        entry = state.get(source.name, {})
        last, last_ok = entry.get('last'), entry.get('last_ok')
        if last and last['status'] != 'ok':
            found.append((source.name, f"last run {last['status']} at {last['started_at']}"))
        elif last_ok is None:
            found.append((source.name, 'never refreshed'))
        elif now - datetime.fromisoformat(last_ok['started_at']) > STALE_FACTOR * CADENCE[source.cadence]:
            found.append((source.name, f"stale: last success {last_ok['started_at']} ({source.cadence})"))
    return found


def alert(lines):
    """Print to stderr and, with ATLAS_REFRESH_ALERT_URL, POST a Slack-style message. Never raises."""
    message = 'Salikums source refresh needs attention:\n' + '\n'.join(lines)
    print(message, file=sys.stderr, flush=True)
    url = os.environ.get('ATLAS_REFRESH_ALERT_URL', '').strip()
    if not url:
        return
    try:
        body = json.dumps({'text': message}).encode()
        request = Request(url, body, {'Content-Type': 'application/json'})
        with urlopen(request, timeout=10):
            pass
    except Exception as error:  # noqa: BLE001 - an alert failure must not hide the original failure
        print(f'Alert delivery failed: {error}', file=sys.stderr)


def _failures(results):
    return [
        f"- {r['source']}: {r['status']}"
        + (f" ({r['before']} -> {r['after']})" if r['status'] == 'shrunk' else '')
        + (f": {r['error'].splitlines()[-1][:300]}" if r.get('error') else '')
        for r in results
        if r['status'] != 'ok'
    ]


class _Lock:
    def __init__(self, state_dir):
        state_dir.mkdir(parents=True, exist_ok=True)
        self.handle = open(state_dir / 'lock', 'w')  # noqa: SIM115 - held for the whole run

    def __enter__(self):
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another refresh is already running.') from None
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.handle, fcntl.LOCK_UN)
        self.handle.close()


def _age(record, now):
    if not record:
        return '—'
    hours = (now - datetime.fromisoformat(record['started_at'])).total_seconds() / 3600
    return f'{hours:.0f} h' if hours < 48 else f'{hours / 24:.0f} d'


def _list():
    now, state, allowed = _now(), latest(), approved()
    print(f"{'source':22} {'cadence':8} {'approved':8} {'last':8} {'last ok':>8}  publisher")
    for s in SOURCES:
        entry = state.get(s.name, {})
        last = entry.get('last')
        print(f"{s.name:22} {s.cadence:8} {'yes' if s.name in allowed else 'no':8} "
              f"{last['status'] if last else '—':8} {_age(entry.get('last_ok'), now):>8}  {s.publisher}")


def _names(values):
    unknown = [v for v in values if v not in BY_NAME]
    if unknown:
        raise SystemExit(f"Unknown source(s): {', '.join(unknown)}. See: python -m atlas.refresh list")
    return [BY_NAME[v] for v in values]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('list', help='every source with cadence, approval and last result')
    run = commands.add_parser('run', help='run sources now (owner-initiated, no approval needed)')
    run.add_argument('names', nargs='*')
    run.add_argument('--all', action='store_true')
    commands.add_parser('due', help='scheduled entry point: approved sources that are due')
    commands.add_parser('status', help='exit 1 when an approved source failed or went stale')
    for name in ('approve', 'revoke'):
        commands.add_parser(name).add_argument('names', nargs='+')
    args = parser.parse_args(argv)

    if args.command == 'list':
        _list()
    elif args.command in ('approve', 'revoke'):
        names = {s.name for s in _names(args.names)}
        current = approved()
        set_approved(current | names if args.command == 'approve' else current - names)
        print('Approved for scheduled refresh:', ', '.join(sorted(approved())) or 'none')
    elif args.command == 'status':
        found = problems()
        if found:
            alert([f'- {name}: {reason}' for name, reason in found])
            return 1
        print(f'{len(approved())} approved source(s), all current.')
    else:
        if args.command == 'run':
            if not args.all and not args.names:
                parser.error('name sources to run, or pass --all')
            selected = list(SOURCES) if args.all else _names(args.names)
        else:
            selected = due_sources()
            if not selected:
                print('Nothing is due.')
                return 0
        with _Lock(STATE_DIR):
            results = run_many(selected)
        failed = _failures(results)
        if failed:
            alert(failed)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
