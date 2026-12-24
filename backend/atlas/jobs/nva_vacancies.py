"""NVA vacancies (Nodarbinātības valsts aģentūra, CC0 on data.gov.lv): download and parsing.

Dataset ``vakances``: the vacancies currently published for public-sector and
other employers in NVA's CVVP portal, refreshed daily. One row is one vacancy
with the employer's registration number (``Iestades_registracijas_numurs``),
title, NVA's own category (Latvian label, no ISCO code), pay range, workload,
workplace, application deadline and a link to the posting. It has no employer
name, no number of positions per posting and no contact person; the catalogue
describes it as covering the public sector, so it is not the whole labour market.

Derived, and marked as such in the output:

* ``posted_on``: the ``yymmdd`` prefix of the vacancy number (it equals
  ``Aktualizacijas_datums`` for every row that was never edited).
* ``salary_unit``: the file has no unit column and mixes hourly and monthly
  pay. A figure under 100 is far below any monthly wage, so it is an hourly rate.

Employers are kept only under an exact Latvian legal-entity number; a row with
any other identifier is counted in diagnostics and not stored.
"""

import csv
import io
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from ..core import open_data
from ..core.paths import RUNTIME
from ..core.registration_numbers import legal_entity_number_from
from ..registers.ptac_licences import clean

REGISTER = "nva"
SOURCE_KEY = "nva:vacancies"
PUBLISHER = "Nodarbinātības valsts aģentūra"
ORGANIZATION = "nodarbinatibas-valsts-agentura"
PACKAGE = "vakances"
LICENCE = "CC0-1.0"
RAW_ROOT = RUNTIME / "nva-vacancies"
MAX_BYTES = 32 * 1024 * 1024
POSTING_PREFIX = "https://cvvp.nva.gov.lv/"
HOURLY_BELOW = Decimal(100)
COLUMNS = (
    'Vakances_Nr', 'Aktualizacijas_datums', 'Iestades_registracijas_numurs', 'Vakances_nosaukums',
    'Vakances_kategorija', 'Alga_no', 'Alga_lidz', 'Slodzes_tips', 'Darba_laika_veids',
    'Darba_stundas_nedela', 'Pieteiksanas_termins', 'Vieta', 'Vakances_paplasinats_apraksts',
)  # fmt: skip
LABELS = {
    "family": "Vakances",
    "valid_until": "Pieteikšanās termiņš",
    "updated_on": "Atjaunots",
    "posted_on": "Izsludināts",
    "category": "Nozare (NVA)",
    "location": "Darba vieta",
}


def amount(value, column, line):
    value = clean(value)
    if value is None:
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"NVA row {line}: invalid {column}") from None
    if not parsed.is_finite() or parsed < 0:
        raise ValueError(f"NVA row {line}: invalid {column}")
    return parsed or None  # 0 means "not stated"


def day(value, column, line):
    value = clean(value)
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"NVA row {line}: invalid {column}") from None


def posted_on(number):
    """Registration date encoded as the vacancy number's yymmdd prefix, else None."""
    prefix = number.split("-")[0]
    if len(prefix) != 6 or not prefix.isdigit():
        return None
    try:
        return date(2000 + int(prefix[:2]), int(prefix[2:4]), int(prefix[4:]))
    except ValueError:
        return None


def salary_unit(low, high):
    figures = [value for value in (low, high) if value is not None]
    if not figures:
        return None
    return "hour" if max(figures) < HOURLY_BELOW else "month"


def parse(body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = [column for column in COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"NVA vacancies schema changed; missing {missing}")
    records, seen = [], set()
    diagnostics = {"rows": 0, "not_legal_entity": 0, "no_posting_link": 0}
    for line, row in enumerate(reader, start=2):
        diagnostics["rows"] += 1
        number = clean(row["Vakances_Nr"])
        if not number or number in seen:
            raise ValueError(f"NVA row {line}: missing or duplicate vacancy number")
        seen.add(number)
        company = legal_entity_number_from(clean(row["Iestades_registracijas_numurs"]))
        if not company:
            diagnostics["not_legal_entity"] += 1
            continue
        title = clean(row["Vakances_nosaukums"])
        if not title:
            raise ValueError(f"NVA row {line}: vacancy without a title")
        low, high = (
            amount(row["Alga_no"], "Alga_no", line),
            amount(row["Alga_lidz"], "Alga_lidz", line),
        )
        url = clean(row["Vakances_paplasinats_apraksts"])
        if url and not url.startswith(POSTING_PREFIX):
            url = None
        if url is None:
            diagnostics["no_posting_link"] += 1
        hours = amount(row["Darba_stundas_nedela"], "Darba_stundas_nedela", line)
        records.append({
            'id': f'{SOURCE_KEY}:{number}', 'source_key': SOURCE_KEY, 'record_number': number,
            'company_number': company, 'title': title, 'category': clean(row['Vakances_kategorija']),
            'salary_from': low, 'salary_to': high, 'salary_unit': salary_unit(low, high),
            'workload': clean(row['Slodzes_tips']), 'schedule': clean(row['Darba_laika_veids']),
            'hours_per_week': hours, 'location': clean(row['Vieta']),
            'posted_on': posted_on(number), 'updated_on': day(row['Aktualizacijas_datums'], 'Aktualizacijas_datums', line),
            'valid_until': day(row['Pieteiksanas_termins'], 'Pieteiksanas_termins', line), 'url': url,
        })  # fmt: skip
    if not records:
        raise ValueError("Empty NVA vacancies publication")
    return records, diagnostics


def fetch_snapshot(read=open_data.read_url, acquired_at=None, raw_root=RAW_ROOT):
    """The vacancies currently published, with source provenance (raw file archived)."""
    result = open_data.package(PACKAGE, ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result)
    body = read(resource["url"], MAX_BYTES)
    modified = open_data.timestamp(resource.get("last_modified"))
    digest, path = open_data.archive_raw(raw_root, body, modified)
    records, diagnostics = parse(body)
    source = open_data.source_entry(
        SOURCE_KEY, REGISTER, 'vacancies', 'list', result, resource, publisher=PUBLISHER,
        acquired=acquired_at or datetime.now(UTC), digest=digest, size=len(body), rows=len(records), labels=LABELS,
    )  # fmt: skip
    return {
        "sources": [source],
        "vacancies": records,
        "diagnostics": {**diagnostics, "raw_file": str(path)},
    }
