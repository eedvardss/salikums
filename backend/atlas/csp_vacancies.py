"""CSP "Human Capital" vacancy statistics (Centrālā statistikas pārvalde, CC BY 4.0): client, parsing, storage.

The Central Statistical Bureau publishes a read-only SQL database of job ads that it collects every day
from nva.gov.lv, cv.lv, visidarbi.lv and ss.lv (collection began in August 2025). It is served as an MCP
server (https://mcp-hc.stat.gov.lv/mcp, Streamable HTTP, no key, 100 requests per 15 minutes per IP) and the
site states "Data is provided under CC BY 4.0 license". The ads' text belongs to the portals; this module
selects only structured fields by name and never reads the ad body, contact persons, e-mails or phones.

Employer link: ``vacancies_breg`` stores the registration number (``nmk``) of every link together with the
method CSP used. Method 1 is an exact registration-number match, method 2 an exact match of the registered
name. Both are kept, the method is stored, and a vacancy whose best method points at two different
numbers is dropped. A ss.lv ad that states a different registration number than the link, or that is posted
by a natural person, is dropped too. Only Latvian legal-entity numbers are kept.

Storage is additive (``CREATE ... IF NOT EXISTS``): ``csp_vacancies`` (stable ID ``csp:vacancies:<CSP id>``,
first/last seen, ``in_latest``), ``csp_vacancy_portals`` (newest observation day per portal),
``csp_vacancy_state`` (resume cursor), ``csp_vacancy_sources`` (provenance), the append-only
``csp_vacancy_snapshots`` and ``csp_vacancy_company_counts`` (one row per completed run).
"""

import json
import re
import time
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from psycopg import sql
from psycopg.types.json import Jsonb

from . import open_data
from .crawler import USER_AGENT
from .registration_numbers import legal_entity_number_from

SOURCE_KEY = 'csp:vacancies'
PUBLISHER = 'Centrālā statistikas pārvalde'
TITLE = 'Vakances (CSP Human Capital)'
DATASET_URL = 'https://mcp-hc.stat.gov.lv/?lang=lv'
ENDPOINT = 'https://mcp-hc.stat.gov.lv/mcp'
LICENCE_ID = 'CC-BY-4.0'
LICENCE_URL = 'https://creativecommons.org/licenses/by/4.0/'
ATTRIBUTION = 'Centrālā statistikas pārvalde, CC BY 4.0'
RUNTIME_DIR = open_data.RUNTIME / 'csp-vacancies'
RIGA = ZoneInfo('Europe/Riga')
LOCK = 621931
# Portal numbers of vacancies_raw_all.src.
PORTALS = {1: 'nva.gov.lv', 2: 'cv.lv', 3: 'visidarbi.lv', 4: 'ss.lv'}
LINK_METHODS = (1, 2)
# Links made here, not by CSP (atlas.csp_employer_links): 3 = alias or brand name, 4 = ad text confirmed by a model.
# ``via_agency``/``via_label``: the staffing agency that posted an ad now counted for its client; ``intermediated``:
# an agency ad whose client is unknown, kept on the agency's page and left out of every hiring count.
ADDED_COLUMNS = {
    'link_confidence': 'real',
    'via_agency': 'text',
    'via_label': 'text',
    'intermediated': 'boolean NOT NULL DEFAULT false',
}

WINDOW = 15 * 60
REQUEST_BUDGET = 90  # of the 100 requests per window the server allows, as headroom for other callers
MIN_INTERVAL = 10  # seconds between two requests: a gentle pace, well under the limit even for a first pull
PAGE_SIZE = 1000
OVERLAP_DAYS = 1
MAX_ATTEMPTS = 6
EARLIEST = date(2000, 1, 1)

TABLE_DEFINITIONS = {
    'csp_vacancy_sources': """source_key text PRIMARY KEY, title text NOT NULL, publisher text NOT NULL,
        dataset_url text NOT NULL, endpoint_url text NOT NULL, licence_id text NOT NULL, licence_url text NOT NULL,
        attribution text NOT NULL, acquired_at timestamptz NOT NULL, as_of date NOT NULL,
        row_count integer NOT NULL, labels jsonb NOT NULL""",
    # Newest observation day per portal: a vacancy is open when it was seen on that day.
    'csp_vacancy_portals': 'portal text PRIMARY KEY, as_of date NOT NULL, updated_at timestamptz NOT NULL',
    'csp_vacancy_state': 'key text PRIMARY KEY, value jsonb NOT NULL, updated_at timestamptz NOT NULL',
    # Append-only: one row per completed run.
    'csp_vacancy_snapshots': """id bigserial PRIMARY KEY, source_key text NOT NULL, snapshot_on date NOT NULL,
        acquired_at timestamptz NOT NULL, as_of date NOT NULL, mode text NOT NULL, requests integer NOT NULL,
        pulled_rows integer NOT NULL, stored_rows integer NOT NULL, open_count integer NOT NULL,
        employer_count integer NOT NULL, diagnostics jsonb NOT NULL""",
    'csp_vacancies': """id text PRIMARY KEY, source_key text NOT NULL, record_number text NOT NULL,
        portal text NOT NULL, portal_ad_id text, nva_number text, company_number text NOT NULL,
        link_method smallint NOT NULL, title text NOT NULL, isco_code text,
        salary_from numeric, salary_to numeric, salary_unit text CHECK (salary_unit IN ('month', 'hour')),
        salary_basis text CHECK (salary_basis IN ('gross', 'net')), workload text, schedule text, remote text,
        location text, posted_on date, valid_until date, url text, first_seen_on date NOT NULL,
        last_seen_on date NOT NULL, in_latest boolean NOT NULL, fetched_at timestamptz NOT NULL,
        link_confidence real, via_agency text, via_label text, intermediated boolean NOT NULL DEFAULT false,
        UNIQUE (source_key, record_number)""",
    'csp_vacancy_company_counts': """snapshot_id bigint NOT NULL REFERENCES csp_vacancy_snapshots (id),
        company_number text NOT NULL, open_count integer NOT NULL, PRIMARY KEY (snapshot_id, company_number)""",
}
INDEXES = (
    ('csp_vacancies_open_idx', 'csp_vacancies', '(company_number) WHERE in_latest'),
    ('csp_vacancies_company_idx', 'csp_vacancies', '(company_number, first_seen_on)'),
    (
        'csp_vacancies_nva_idx',
        'csp_vacancies',
        '(nva_number) WHERE nva_number IS NOT NULL',
    ),
    ('csp_vacancies_seen_idx', 'csp_vacancies', '(portal, last_seen_on)'),
    ('csp_vacancies_intermediated_idx', 'csp_vacancies', '(company_number) WHERE intermediated'),
)
VACANCY_COLUMNS = (
    'id', 'source_key', 'record_number', 'portal', 'portal_ad_id', 'nva_number', 'company_number', 'link_method',
    'title', 'isco_code', 'salary_from', 'salary_to', 'salary_unit', 'salary_basis', 'workload',
    'schedule', 'remote', 'location', 'posted_on', 'valid_until', 'url', 'first_seen_on', 'last_seen_on',
    'in_latest',
)  # fmt: skip


def ensure_schema(conn, schema='public'):
    for table, definition in TABLE_DEFINITIONS.items():
        definition = definition.replace(
            'REFERENCES csp_vacancy_snapshots',
            f'REFERENCES {schema}.csp_vacancy_snapshots',
        )
        conn.execute(
            sql.SQL('CREATE TABLE IF NOT EXISTS {} ({})').format(sql.Identifier(schema, table), sql.SQL(definition))
        )
    for column, definition in ADDED_COLUMNS.items():  # tables created before these columns existed
        conn.execute(
            sql.SQL('ALTER TABLE {} ADD COLUMN IF NOT EXISTS {} {}').format(
                sql.Identifier(schema, 'csp_vacancies'), sql.Identifier(column), sql.SQL(definition)
            )
        )
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL('CREATE INDEX IF NOT EXISTS {} ON {} {}').format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


# --- MCP client ----------------------------------------------------------------


class CspError(RuntimeError):
    """The CSP endpoint is unavailable, refused a query or answered with something unexpected."""


class RateLimiter:
    """At most ``limit`` requests per sliding ``window`` and ``min_interval`` seconds apart; the log survives restarts."""

    def __init__(
        self,
        limit=REQUEST_BUDGET,
        window=WINDOW,
        path=None,
        clock=time.time,
        sleep=time.sleep,
        min_interval=0,
    ):
        self.limit, self.window, self.path, self.min_interval = limit, window, path, min_interval
        self.clock, self.sleep = clock, sleep
        self.sent = []

    def _load(self):
        if self.path is not None and self.path.exists():
            try:
                self.sent = [float(t) for t in json.loads(self.path.read_text())]
            except (ValueError, OSError):
                self.sent = []

    def _save(self):
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.sent))

    def wait(self):
        """Block until a request fits in the window, then record it."""
        self._load()
        while True:
            now = self.clock()
            self.sent = [t for t in self.sent if now - t < self.window]
            if len(self.sent) < self.limit:
                break
            self.sleep(max(self.sent[0] + self.window - now, 0) + 1)
        pause = (self.sent[-1] + self.min_interval - self.clock()) if self.sent else 0
        if pause > 0:
            self.sleep(pause)
        self.sent.append(self.clock())
        self._save()

    def penalise(self):
        """The server refused a request: treat the window as full until it has fully passed."""
        self._load()
        now = self.clock()
        self.sent = [now] * self.limit
        self._save()


class HumanCapitalClient:
    """Minimal MCP JSON-RPC client over Streamable HTTP: initialize, tools/call execute_sql."""

    def __init__(self, limiter=None, opener=urlopen, sleep=time.sleep, endpoint=ENDPOINT):
        self.limiter = limiter or RateLimiter(path=RUNTIME_DIR / 'requests.json', min_interval=MIN_INTERVAL)
        self.opener, self.sleep, self.endpoint = opener, sleep, endpoint
        self.session = None
        self.counter = 0
        self.requests = 0

    def _post(self, body, notification=False):
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json, text/event-stream',
            'User-Agent': USER_AGENT,
        }
        if self.session:
            headers['Mcp-Session-Id'] = self.session
        data = json.dumps(body).encode()
        delay = 5
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self.limiter.wait()
            self.requests += 1
            try:
                with self.opener(Request(self.endpoint, data=data, headers=headers), timeout=180) as response:
                    self.session = response.headers.get('Mcp-Session-Id') or self.session
                    text = response.read().decode('utf-8')
                    kind = response.headers.get('Content-Type', '')
                break
            except HTTPError as error:
                if error.code == 429:
                    retry = error.headers.get('Retry-After') if error.headers else None
                    if retry and retry.isdigit():
                        self.sleep(int(retry))
                    else:
                        self.limiter.penalise()  # unknown reset: wait out a whole window
                elif error.code >= 500 or error.code in (408, 425):
                    self.sleep(delay)
                    delay = min(delay * 2, 300)
                else:
                    raise CspError(f'CSP endpoint answered HTTP {error.code}') from None
            except (URLError, TimeoutError, OSError):
                self.sleep(delay)
                delay = min(delay * 2, 300)
        else:
            raise CspError('CSP endpoint did not answer after retries')
        if notification or not text.strip():
            return None
        if 'event-stream' in kind:
            messages = [json.loads(line[5:]) for line in text.splitlines() if line.startswith('data:')]
            if not messages:
                raise CspError('Empty event stream from CSP')
            return messages[-1]
        return json.loads(text)

    def _rpc(self, method, params=None):
        self.counter += 1
        body = {'jsonrpc': '2.0', 'id': self.counter, 'method': method}
        if params is not None:
            body['params'] = params
        reply = self._post(body)
        if not isinstance(reply, dict) or 'error' in reply:
            raise CspError(f'CSP {method} failed')
        return reply.get('result')

    def initialize(self):
        self._rpc(
            'initialize',
            {
                'protocolVersion': '2025-03-26',
                'capabilities': {},
                'clientInfo': {'name': 'salikums-atlas', 'version': '1.0'},
            },
        )
        self._post({'jsonrpc': '2.0', 'method': 'notifications/initialized'}, notification=True)

    def sql(self, query):
        """Rows (dicts) of one read-only query."""
        result = self._rpc('tools/call', {'name': 'execute_sql', 'arguments': {'sql': query}})
        text = ''.join(part.get('text', '') for part in result.get('content', []))
        if result.get('isError'):
            raise CspError(f'CSP rejected the query: {text[:200]}')
        try:
            payload = json.loads(text)
        except ValueError:
            raise CspError('CSP returned a result that is not JSON') from None
        rows = payload.get('data') if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise CspError('CSP result has no data rows')
        return rows


# --- Queries ---------------------------------------------------------------------

# Structured fields only, selected by name. Never the ad body (darba_apraksts, description,
# positionContent, papildus_prasibas, offer) and never the contact person, e-mail or phone.
PAGE_FIELDS = (
    "a.src, a.ad->>'id' AS nva_id, a.ad->>'vakances_nr' AS nva_nr, a.ad->>'profesija' AS nva_title, "
    "a.ad->>'alga_no_lidz' AS nva_salary, a.ad->>'algas_izm_veids' AS nva_pay_kind, a.ad->>'slodze' AS nva_load, "
    "a.ad->>'darba_rezims' AS nva_schedule, a.ad->>'adrese' AS nva_address, "
    "a.ad->>'publicesanas_datums' AS nva_posted, a.ad->>'aktuala_lidz' AS nva_until, "
    "a.ad->>'ir_attalinati_veicams_darbs' AS nva_remote, a.ad->>'ir_daleji_attalinati_veicams_darbs' AS nva_hybrid, "
    "a.ad->>'positionTitle' AS cv_title, a.ad->>'salaryFrom' AS cv_from, a.ad->>'salaryTo' AS cv_to, "
    "a.ad->>'hourlySalary' AS cv_hourly, a.ad->>'townId' AS cv_town, a.ad->>'countryId' AS cv_country, "
    "a.ad->>'workTimes' AS cv_times, a.ad->>'remoteWorkType' AS cv_remote, a.ad->>'publishDate' AS cv_posted, "
    "a.ad->>'expirationDate' AS cv_until, "
    "a.ad->>'title' AS vd_title, a.ad->>'salary' AS vd_salary, a.ad->>'time' AS vd_time, "
    "a.ad->>'location' AS vd_location, a.ad->>'link' AS vd_link, a.ad->>'duedate' AS vd_until, "
    "a.ad->'details'->>'profession' AS ss_title, a.ad->'details'->>'location' AS ss_location, "
    "a.ad->'details'->>'work_days' AS ss_days, a.ad->>'url' AS ss_url, a.ad->>'date' AS ss_posted, "
    "a.ad->'details'->>'employer_status' AS ss_status, a.ad->'details'->>'registration_number' AS ss_reg, "
    "l.isco_code, "
    "l.llm_output::jsonb->>'address_city_municipality_region' AS llm_city, "
    "l.llm_output::jsonb->>'contract_salary_from' AS llm_from, l.llm_output::jsonb->>'contract_salary_to' AS llm_to, "
    "l.llm_output::jsonb->>'contract_salary_currency' AS llm_currency, "
    "l.llm_output::jsonb->>'contract_salary_per_hour' AS llm_hourly"
)  # fmt: skip
PORTAL_QUERY = (
    'SELECT a.src, max(vru.last_seen)::text AS as_of FROM hc.vacancies_raw_unique vru '
    'JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id '
    "WHERE vru.last_seen >= CURRENT_DATE - INTERVAL '30 days' GROUP BY a.src ORDER BY a.src"
)


def page_query(cursor, since, size=PAGE_SIZE):
    """One keyset page of vacancies by CSP id; unlinked ones come back as bare ids so the page can end."""
    cursor, size = int(cursor), int(size)
    methods = ', '.join(str(m) for m in LINK_METHODS)
    return (
        'SELECT vru.id, vru.ad_id, vru.first_seen::text AS first_seen, vru.last_seen::text AS last_seen, '
        f'lk.method AS link_method, lk.nmk, lk.k AS link_count, {PAGE_FIELDS} '
        'FROM (SELECT id, raw_id, ad_id, first_seen, last_seen FROM hc.vacancies_raw_unique '
        f"WHERE id > {cursor} AND last_seen >= DATE '{since.isoformat()}' ORDER BY id LIMIT {size}) vru "
        'LEFT JOIN LATERAL (SELECT b.linking_method AS method, min(b.nmk)::text AS nmk, count(DISTINCT b.nmk) AS k '
        f'FROM hc.vacancies_breg b WHERE b.id = vru.id AND b.linking_method IN ({methods}) AND b.nmk IS NOT NULL '
        'GROUP BY b.linking_method ORDER BY b.linking_method LIMIT 1) lk ON true '
        'LEFT JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id AND lk.nmk IS NOT NULL '
        'LEFT JOIN hc.vacancies_llm_res l ON l.id = vru.id AND l.llm_id = 5 AND lk.nmk IS NOT NULL '
        'ORDER BY vru.id'
    )


# --- Parsing ---------------------------------------------------------------------

_SPACED_DIGITS = re.compile(r'(?<=\d)[\s\xa0](?=\d{3}(?!\d))')
_NUMBER = re.compile(r'\d+(?:[.,]\d+)?')
_REG = re.compile(r'(?<![0-9])([0-9]{11})(?![0-9])')
_ALLCAPS_KEEP = {
    'IT',
    'IKT',
    'HR',
    'BIM',
    'CNC',
    'PR',
    'SEO',
    'CAD',
    'ERP',
    'CRM',
    'SQL',
    'VAS',
    'LV',
    'ES',
}
_PORTAL_URLS = {
    'nva.gov.lv': 'https://cvvp.nva.gov.lv/',
    'visidarbi.lv': 'https://www.visidarbi.lv/',
    'ss.lv': 'https://www.ss.lv/',
}
_REMOTE = {'FULLY_REMOTE': 'remote', 'REMOTE': 'remote', 'HYBRID': 'hybrid'}
MONTHLY = (Decimal(100), Decimal(50000))
HOURLY = (Decimal(1), Decimal(500))


def text(value, limit=200):
    if value is None:
        return None
    value = ' '.join(str(value).split())
    return value[:limit] or None


def day(value):
    """The ISO date at the start of a string, else None."""
    value = text(value, 40)
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def day_dmy(value):
    match = re.match(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', text(value, 40) or '')
    if not match:
        return None
    try:
        return date(int(match[3]), int(match[2]), int(match[1]))
    except ValueError:
        return None


def deadline_without_year(value, first_seen):
    """visidarbi.lv writes the deadline as «Termiņš 23.10»; the year is the first one that is not in the past."""
    match = re.search(r'(\d{1,2})\.(\d{1,2})', text(value, 40) or '')
    if not match:
        return None
    for year in (first_seen.year, first_seen.year + 1):
        try:
            candidate = date(year, int(match[2]), int(match[1]))
        except ValueError:
            return None
        if candidate >= first_seen - timedelta(days=31):
            return candidate
    return None


def decimal(value):
    """A plain non-negative number from a text field, else None."""
    value = str(value or '').strip()
    return Decimal(value) if re.fullmatch(r'\d+(\.\d+)?', value) else None


def amounts(value):
    value = _SPACED_DIGITS.sub('', str(value or ''))
    found = []
    for number in _NUMBER.findall(value):
        try:
            found.append(Decimal(number.replace(',', '.')))
        except InvalidOperation:
            continue
    return found[:2]


def salary(low, high, unit, basis=None):
    """(from, to, unit, basis); a missing bound stays None. All None when the figures are implausible."""
    low = low if low is not None and low > 0 else None
    high = high if high is not None and high > 0 else None
    figures = [value for value in (low, high) if value is not None]
    if not figures:
        return None, None, None, None
    if unit is None:
        unit = 'hour' if max(figures) < 100 else 'month'
    bounds = HOURLY if unit == 'hour' else MONTHLY
    if min(figures) < bounds[0] or max(figures) > bounds[1]:
        return None, None, None, None
    if low is not None and high is not None and low > high:
        low, high = high, low
    return low, high, unit, basis


def sentence_case(title):
    """NVA writes professions in capitals; other titles are left as published."""
    if not title or title != title.upper() or not any(c.isalpha() for c in title):
        return title
    words = [w if w in _ALLCAPS_KEEP else w.lower() for w in title.split(' ')]
    first = words[0]
    words[0] = first if first in _ALLCAPS_KEEP else first[:1].upper() + first[1:]
    return ' '.join(words)


def nva_location(address):
    address = text(address, 300)
    if address and address.upper().startswith('LATVIJA, '):
        address = address[len('LATVIJA, ') :]
    return address


def cv_workload(value):
    try:
        values = json.loads(value or '[]')
    except ValueError:
        return text(value)
    return text(', '.join(str(v) for v in values if v)) if isinstance(values, list) else None


def link_url(portal, value):
    """The portal's own link, only when it stays on that portal's host."""
    value = text(value, 400)
    prefix = _PORTAL_URLS.get(portal)
    return value if value and prefix and value.startswith(prefix) else None


def normalise(row, as_of):
    """(record, None) for a vacancy to store, or (None, reason). ``as_of`` maps portal -> newest observation day."""
    number = legal_entity_number_from(row.get('nmk'))
    if not number:
        return None, 'not_linked'
    if str(row.get('link_count')) != '1':
        return None, 'ambiguous_link'
    portal = PORTALS.get(int(row['src'])) if row.get('src') not in (None, '') else None
    if portal is None:
        return None, 'unknown_portal'
    first_seen, last_seen = day(row['first_seen']), day(row['last_seen'])
    if first_seen is None or last_seen is None or last_seen < first_seen:
        return None, 'bad_dates'
    title = posted = until = location = workload = schedule = remote = url = nva_number = None
    low = high = unit = basis = None
    if portal == 'nva.gov.lv':
        title, location = text(row['nva_title']), nva_location(row['nva_address'])
        nva_number = text(row['nva_nr'], 30)
        workload, schedule = text(row['nva_load']), text(row['nva_schedule'])
        posted, until = day(row['nva_posted']), day(row['nva_until'])
        kind = {'Stundas tarifa likme': 'hour', 'Laika darba alga': 'month'}.get(row['nva_pay_kind'])
        figures = amounts(row['nva_salary'])
        if figures:
            low, high, unit, basis = salary(figures[0], figures[-1], kind)  # one figure: from = to
        if str(row['nva_remote']).lower() == 'true':
            remote = 'remote'
        elif str(row['nva_hybrid']).lower() == 'true':
            remote = 'hybrid'
        if re.fullmatch(r'\d{6,12}', row.get('nva_id') or ''):
            url = f'{_PORTAL_URLS[portal]}#/pub/vakances/{row["nva_id"]}'
    elif portal == 'cv.lv':
        title, workload = text(row['cv_title']), cv_workload(row['cv_times'])
        town, country = text(row['cv_town']), text(row['cv_country'])
        location = f'{town}, {country}' if town and country and country not in ('Latvia', 'LV') else town
        posted, until = day(row['cv_posted']), day(row['cv_until'])
        kind = 'hour' if str(row['cv_hourly']).lower() == 'true' else 'month'
        low, high, unit, basis = salary(decimal(row['cv_from']), decimal(row['cv_to']), kind)
        remote = _REMOTE.get(str(row['cv_remote']))
    elif portal == 'visidarbi.lv':
        title, location, workload = (
            text(row['vd_title']),
            text(row['vd_location']),
            text(row['vd_time']),
        )
        until = deadline_without_year(row['vd_until'], first_seen)
        raw = str(row['vd_salary'] or '')
        figures = amounts(raw)
        if figures:
            kind = 'hour' if re.search(r'/\s*st', raw, re.IGNORECASE) else None
            basis = (
                'net'
                if re.search(r'neto', raw, re.IGNORECASE)
                else 'gross'
                if re.search(r'bruto', raw, re.IGNORECASE)
                else None
            )
            low, high, unit, basis = salary(figures[0], figures[-1], kind, basis)
        url = link_url(portal, row['vd_link'])
    else:
        if text(row['ss_status']) and 'fiziska' in row['ss_status'].lower():
            return None, 'natural_person'
        stated = _REG.search(row['ss_reg'] or '')
        if stated and stated[1] != number:
            return None, 'registration_conflict'
        title, location, schedule = (
            text(row['ss_title']),
            text(row['ss_location']),
            text(row['ss_days']),
        )
        posted = day_dmy(row['ss_posted'])
        url = link_url(portal, row['ss_url'])
    # The portal states no pay: fall back to the figure CSP's own extraction found, if it is plausible.
    llm_pay = low is None and high is None and row['llm_from'] and portal in ('visidarbi.lv', 'ss.lv')
    if llm_pay and (row['llm_currency'] or 'EUR').strip().upper() == 'EUR':
        kind = 'hour' if str(row['llm_hourly'] or '').strip().lower() == 'true' else 'month'
        low, high, unit, basis = salary(decimal(row['llm_from']), decimal(row['llm_to']), kind)
    location = location or text(row.get('llm_city'))
    record_number = str(row['id'])
    return {
        'id': f'{SOURCE_KEY}:{record_number}',
        'source_key': SOURCE_KEY,
        'record_number': record_number,
        'portal': portal,
        'portal_ad_id': text(row['ad_id'], 300),
        'nva_number': nva_number,
        'company_number': number,
        'link_method': int(row['link_method']),
        'title': sentence_case(title) or 'Vakance',
        'isco_code': text(row.get('isco_code'), 10),
        'salary_from': low,
        'salary_to': high,
        'salary_unit': unit,
        'salary_basis': basis,
        'workload': workload,
        'schedule': schedule,
        'remote': remote,
        'location': location,
        'posted_on': posted,
        'valid_until': until,
        'url': url,
        'first_seen_on': first_seen,
        'last_seen_on': last_seen,
        'in_latest': last_seen >= as_of.get(portal, date.max),
    }, None


# --- State and storage -------------------------------------------------------------


def get_state(conn, key, default):
    row = conn.execute('SELECT value FROM csp_vacancy_state WHERE key=%s', (key,)).fetchone()
    return row[0] if row else default


def set_state(conn, key, value):
    conn.execute(
        """INSERT INTO csp_vacancy_state (key, value, updated_at) VALUES (%s, %s, now())
        ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=EXCLUDED.updated_at""",
        (key, Jsonb(value)),
    )


def upsert(conn, records, fetched_at):
    names = sql.SQL(',').join(map(sql.Identifier, VACANCY_COLUMNS))
    # An ad whose employer was found from its text keeps that attribution; CSP's own link stands for every other ad.
    attributed = 'csp_vacancies.via_agency IS NOT NULL OR csp_vacancies.intermediated'

    def assignment(column):
        value = sql.SQL('EXCLUDED.{0}').format(sql.Identifier(column))
        if column in ('company_number', 'link_method'):
            value = sql.SQL('CASE WHEN {a} THEN csp_vacancies.{c} ELSE {v} END').format(
                a=sql.SQL(attributed), c=sql.Identifier(column), v=value
            )
        return sql.SQL('{}={}').format(sql.Identifier(column), value)

    changes = sql.SQL(',').join(assignment(c) for c in VACANCY_COLUMNS[1:])
    with conn.cursor() as cursor:
        cursor.executemany(
            sql.SQL(
                'INSERT INTO csp_vacancies ({n}, fetched_at) VALUES ({p}, %s) ON CONFLICT (id) DO UPDATE SET {c}, '
                'fetched_at=EXCLUDED.fetched_at'
            ).format(
                n=names,
                p=sql.SQL(',').join(sql.Placeholder() * len(VACANCY_COLUMNS)),
                c=changes,
            ),
            [(*(r[c] for c in VACANCY_COLUMNS), fetched_at) for r in records],
        )


def store_portals(conn, as_of):
    for portal, newest in as_of.items():
        conn.execute(
            """INSERT INTO csp_vacancy_portals (portal, as_of, updated_at) VALUES (%s, %s, now())
            ON CONFLICT (portal) DO UPDATE SET as_of=EXCLUDED.as_of, updated_at=EXCLUDED.updated_at""",
            (portal, newest),
        )
    return conn.execute(
        """UPDATE csp_vacancies v SET in_latest = (v.last_seen_on >= p.as_of) FROM csp_vacancy_portals p
        WHERE v.portal = p.portal AND v.in_latest IS DISTINCT FROM (v.last_seen_on >= p.as_of)"""
    ).rowcount


def parse_portals(rows):
    as_of = {}
    for row in rows:
        portal, newest = PORTALS.get(int(row['src'])), day(row['as_of'])
        if portal and newest:
            as_of[portal] = newest
    if not as_of:
        raise CspError('CSP reports no recent observation day for any portal')
    return as_of


def finish(conn, *, mode, as_of, requests, pulled, stored, diagnostics, acquired_at):
    """Source row, snapshot log row and per-employer open counts of a completed run."""
    snapshot_on = acquired_at.astimezone(RIGA).date()
    newest = max(as_of.values())
    totals = conn.execute(
        'SELECT count(*), count(*) FILTER (WHERE in_latest AND NOT intermediated), '
        'count(DISTINCT company_number) FILTER (WHERE in_latest AND NOT intermediated) FROM csp_vacancies'
    ).fetchone()
    labels = {
        'family': 'Vakances',
        'portals': sorted(PORTALS.values()),
        'portal_as_of': {portal: value.isoformat() for portal, value in as_of.items()},
        'link': 'Reģistrācijas numurs vai precīzs reģistrētais nosaukums (CSP piesaiste)',
    }
    conn.execute(
        '''INSERT INTO csp_vacancy_sources (source_key, title, publisher, dataset_url, endpoint_url, licence_id,
            licence_url, attribution, acquired_at, as_of, row_count, labels)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (source_key) DO UPDATE SET
            title=EXCLUDED.title, publisher=EXCLUDED.publisher, dataset_url=EXCLUDED.dataset_url,
            endpoint_url=EXCLUDED.endpoint_url, licence_id=EXCLUDED.licence_id, licence_url=EXCLUDED.licence_url,
            attribution=EXCLUDED.attribution, acquired_at=EXCLUDED.acquired_at, as_of=EXCLUDED.as_of,
            row_count=EXCLUDED.row_count, labels=EXCLUDED.labels''',
        (SOURCE_KEY, TITLE, PUBLISHER, DATASET_URL, ENDPOINT, LICENCE_ID, LICENCE_URL, ATTRIBUTION, acquired_at,
         newest, totals[0], Jsonb(labels)),
    )  # fmt: skip
    snapshot_id = conn.execute(
        '''INSERT INTO csp_vacancy_snapshots (source_key, snapshot_on, acquired_at, as_of, mode, requests, pulled_rows,
            stored_rows, open_count, employer_count, diagnostics) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
        (SOURCE_KEY, snapshot_on, acquired_at, newest, mode, requests, pulled, stored, totals[1], totals[2],
         Jsonb(diagnostics)),
    ).fetchone()[0]  # fmt: skip
    conn.execute(
        """INSERT INTO csp_vacancy_company_counts (snapshot_id, company_number, open_count)
        SELECT %s, company_number, count(*) FROM csp_vacancies WHERE in_latest AND NOT intermediated
        GROUP BY company_number""",
        (snapshot_id,),
    )
    return {
        'snapshot_id': snapshot_id,
        'snapshot_on': snapshot_on.isoformat(),
        'stored': totals[0],
        'open': totals[1],
        'employers': totals[2],
    }


# --- Run ---------------------------------------------------------------------------


def run(client, conn, *, size=PAGE_SIZE, max_requests=None, full=False, now=None, progress=None, schema='public'):
    """Pull the next stretch of vacancies. Resumable: a first pull walks CSP ids upwards and stores its cursor.

    After the first complete pull a run only fetches vacancies first or last seen since the previous run (one day back).
    ``max_requests`` stops cleanly after that many requests (the next run continues).
    """
    from . import (
        vacancies,  # creates the NVA tables beside the CSP ones, so that either import suffices
    )

    acquired_at = now or datetime.now(UTC)
    client.initialize()
    as_of = parse_portals(client.sql(PORTAL_QUERY))
    newest = max(as_of.values())
    with conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
        vacancies.ensure_schema(conn, schema)  # creates the CSP tables too
        state = get_state(conn, 'pull', {})
        if full or not state:
            state = {'complete': False, 'cursor': 0, 'started': newest.isoformat()}
        if state.get('as_of') and day(state['as_of']) > newest:
            raise CspError('CSP data is older than the stored copy; nothing changed')
    backfill = not state.get('complete')
    # A first pull can span days, so its ids are re-read from the day it started; later runs overlap by a few days.
    since = EARLIEST if backfill else day(state['as_of']) - timedelta(days=OVERLAP_DAYS)
    cursor = int(state.get('cursor', 0)) if backfill else 0
    pulled = stored = 0
    reasons = Counter()
    complete = False
    while max_requests is None or client.requests < max_requests:
        rows = client.sql(page_query(cursor, since, size))
        ids = {int(row['id']) for row in rows}
        records = {}
        try:
            for row in rows:
                record, reason = normalise(row, as_of)
                if record:
                    records.setdefault(record['id'], record)
                else:
                    reasons[reason] += 1
        except KeyError as error:
            raise CspError(f'CSP result lacks the field {error}') from None
        pulled += len(ids)
        stored += len(records)
        cursor = max(ids, default=cursor)
        with conn.transaction():
            conn.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
            if records:
                upsert(conn, list(records.values()), acquired_at)
            if backfill:
                set_state(conn, 'pull', {**state, 'cursor': cursor})
        if progress:
            progress({'requests': client.requests, 'cursor': cursor, 'pulled': pulled, 'stored': stored})
        if len(ids) < size:
            complete = True
            break
    result = {
        'mode': 'backfill' if backfill else 'incremental',
        'status': 'complete' if complete else 'partial',
        'requests': client.requests,
        'pulled': pulled,
        'stored': stored,
        'cursor': cursor,
        'skipped': dict(reasons),
        'portal_as_of': {portal: value.isoformat() for portal, value in as_of.items()},
    }
    if complete:
        with conn.transaction():
            conn.execute('SELECT pg_advisory_xact_lock(%s)', (LOCK,))
            result['closed'] = store_portals(conn, as_of)
            result['snapshot'] = finish(
                conn,
                mode=result['mode'],
                as_of=as_of,
                requests=client.requests,
                pulled=pulled,
                stored=stored,
                diagnostics=dict(reasons),
                acquired_at=acquired_at,
            )
            resume = state['started'] if backfill else newest.isoformat()
            set_state(
                conn,
                'pull',
                {
                    'complete': True,
                    'cursor': cursor if backfill else 0,
                    'as_of': resume,
                },
            )
    return result


def forbidden_fields(query):
    """Names of body or contact fields a query mentions (a guard used by the tests)."""
    return sorted(
        name
        for name in (
            'darba_apraksts', 'papildus_prasibas', 'positionContent', 'description', 'kontaktpers', 'contacts',
            'epasts', 'talrunis', 'offer', 'img_txt',
        )
        if name in query
    )  # fmt: skip
