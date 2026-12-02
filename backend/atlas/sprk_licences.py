"""SPRK regulated public-service providers (energy, water, waste, post, electronic communications).

The Sabiedrisko pakalpojumu regulēšanas komisija publishes the list of providers it
regulates (CC0 on data.gov.lv, XLSX): company, registration number, sector, licence or
register number and registration date. It is a current list, so no status beyond
"listed" is known and removals appear only through the snapshot log.

* Sectors with licence numbers (electricity, heat, gas, water, waste, aggregators,
  deposit system) are ``sprk:utilities`` licences; electronic communications and
  post are separate registrations because they have no licence numbers.
* A company in several sectors has one record per sector. Providers without a
  Latvian legal-entity number (foreign companies) are counted but not stored.
"""

import io
import re
from datetime import UTC, date, datetime

from openpyxl import load_workbook

from . import open_data
from .ptac_licences import clean
from .registration_numbers import legal_entity_number_from

REGISTER = 'sprk'
PUBLISHER = 'Sabiedrisko pakalpojumu regulēšanas komisija'
ORGANIZATION = 'sprk'
LICENCE = 'CC0-1.0'
PACKAGE = 'pakalpojumu-sniedzeji'
RAW_ROOT = open_data.RUNTIME / 'licence-sources' / REGISTER
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20000
COLUMNS = ('Komersants', 'Reģistrācijas numurs', 'Nozare', 'Licence/Reģistra numurs', 'Reģistrācijas datums')

FAMILIES = {
    'utilities': {
        'kind': 'licence',
        'label': 'Regulēto komunālo un enerģijas pakalpojumu licence',
        'record_number': 'Licences numurs',
    },
    'electronic_communications': {
        'kind': 'registration',
        'label': 'Elektronisko sakaru pakalpojumu sniedzējs',
        'record_number': 'Reģistrācijas numurs',
    },
    'post': {'kind': 'registration', 'label': 'Pasta pakalpojumu sniedzējs', 'record_number': 'Reģistrācijas numurs'},
}
UNNUMBERED = {'Elektroniskie sakari': 'electronic_communications', 'Pasts': 'post'}
LABEL = 'Reģistrēts'


def parse_register(body):
    """Validated records for the three families, plus diagnostics."""
    book = load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    rows = book.worksheets[0].iter_rows(values_only=True)
    header = [clean(str(v)) if v is not None else '' for v in next(rows, ())]
    missing = [column for column in COLUMNS if column not in header]
    if missing:
        raise ValueError(f'SPRK register schema changed; missing {missing}')
    index = {column: header.index(column) for column in COLUMNS}
    records, seen = [], set()
    diagnostics = {'rows': 0, 'foreign_or_other_identifier': 0}
    for line, row in enumerate(rows, start=2):
        if not any(row):
            continue
        diagnostics['rows'] += 1
        if diagnostics['rows'] > MAX_ROWS:
            raise ValueError('SPRK register exceeds row bound')
        cell = {column: row[i] if i < len(row) else None for column, i in index.items()}
        name, sector = (clean(str(cell['Komersants'] or '')), clean(str(cell['Nozare'] or '')))
        identifier = legal_entity_number_from(cell['Reģistrācijas numurs'])
        if not name or not sector:
            raise ValueError(f'SPRK row {line} has no provider name or sector')
        number = clean(str(cell['Licence/Reģistra numurs'] or ''))
        family = 'utilities' if number else UNNUMBERED.get(sector)
        if family is None:
            raise ValueError(f'SPRK sector {sector!r} has no licence number on row {line}; review required')
        if not identifier:
            diagnostics['foreign_or_other_identifier'] += 1
            continue
        registered = cell['Reģistrācijas datums']
        if isinstance(registered, datetime):
            registered = registered.date()
        elif isinstance(registered, str):
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', registered):
                raise ValueError(f'Invalid SPRK date on row {line}')
            registered = date.fromisoformat(registered)
        elif registered is not None:
            raise ValueError(f'Invalid SPRK date on row {line}')
        record_number = number or identifier
        source_key = f'{REGISTER}:{family}'
        if (source_key, record_number) in seen:
            raise ValueError(f'Duplicate SPRK record number {record_number}')
        seen.add((source_key, record_number))
        records.append(
            {
                'id': f'{source_key}:{record_number}',
                'source_key': source_key,
                'register': REGISTER,
                'family': family,
                'kind': FAMILIES[family]['kind'],
                'record_number': record_number,
                'source_row': line,
                'holder_name': name,
                'holder_identifier': identifier,
                'holder_country': 'LV',
                'holder_address': None,
                'premises_address': None,
                'status': 'registered',
                'status_label': LABEL,
                'granted_on': registered,
                'valid_until': None,
                'suspended_on': None,
                'cancelled_on': None,
                'restored_on': None,
                'removed_on': None,
                'scope': sector,
                'details': [],
            }
        )
    if not records:
        raise ValueError('Empty SPRK register publication')
    return records, diagnostics


def fetch_snapshot(read=open_data.read_url, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate the list before any publication."""
    result = open_data.package(PACKAGE, ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result, fmt='XLSX')
    body = read(resource['url'], MAX_BYTES)
    modified = open_data.timestamp(resource.get('last_modified'))
    digest, path = open_data.archive_raw(raw_root, body, modified, suffix='.xlsx')
    records, diagnostics = parse_register(body)
    acquired = acquired_at or datetime.now(UTC)
    sources = []
    for family, config in FAMILIES.items():
        rows = [r for r in records if r['family'] == family]
        sources.append(
            open_data.source_entry(
                f'{REGISTER}:{family}',
                REGISTER,
                family,
                config['kind'],
                result,
                resource,
                publisher=PUBLISHER,
                acquired=acquired,
                digest=digest,
                size=len(body),
                rows=len(rows),
                labels={
                    'family': config['label'],
                    'record_number': config['record_number'],
                    'granted_on': 'Reģistrācijas datums',
                    'scope': 'Nozare',
                },
            )
        )
    return {
        'sources': sources,
        'licences': records,
        'diagnostics': {'register': {**diagnostics, 'raw_file': str(path)}},
    }
