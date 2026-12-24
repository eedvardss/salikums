"""PTAC consumer-protection records from the official CC0 data.gov.lv feeds.

Three Patērētāju tiesību aizsardzības centrs datasets: the blacklist of traders
that have not complied with a Consumer Dispute Resolution Committee decision
("Melnais saraksts"), PTAC administrative decisions in collective consumer
interest cases (with any fine) and written commitments. Only rows with a Latvian
legal-entity registration number are kept; natural persons ("Fiziska persona",
blank or personal-code numbers) and foreign traders are counted and dropped.
Published addresses are not imported (the company page has the register address).
"""

import csv
import io
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from ..companies.publish_register_facts import FactSnapshotError
from ..core import open_data
from ..core.paths import RUNTIME
from ..core.registration_numbers import legal_entity_number_from
from .ptac_licences import clean

REGISTER = "ptac"
PUBLISHER = "Patērētāju tiesību aizsardzības centrs"
ORGANIZATION = "ptac"
LICENCE = "CC0-1.0"
RAW_ROOT = RUNTIME / "register-facts" / REGISTER
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 20000

NAME = "Komersanta nosaukums"
IDENTIFIER = "Komersanta reģistrācijas numurs"
FEEDS = {
    "blacklist": {
        "package": "melnais-saraksts",
        "family_label": "PTAC melnais saraksts",
        "columns": (
            NAME,
            IDENTIFIER,
            "Komersanta veids",
            "Notikuma apraksts",
            "Lēmuma numurs",
            "Lēmuma datums",
            "Lēmuma statuss",
        ),
        "date": "Lēmuma datums",
        "number": "Lēmuma numurs",
        "status": "Lēmuma statuss",
    },
    "decisions": {
        "package": "ptac-lemumi",
        "family_label": "PTAC lēmumi",
        "columns": (
            NAME,
            IDENTIFIER,
            "Notikuma apraksts",
            "Lēmuma numurs",
            "Lēmuma datums",
            "Lēmuma statuss",
            "Joma",
            "Soda nauda",
        ),
        "date": "Lēmuma datums",
        "number": "Lēmuma numurs",
        "status": "Lēmuma statuss",
    },
    "commitments": {
        "package": "rakstveida-apnemsanas",
        "family_label": "PTAC rakstveida apņemšanās",
        "columns": (
            NAME,
            IDENTIFIER,
            "Notikuma datums",
            "DVS dokumenta reģistrācijas numurs",
            "Apņemšanās veids",
        ),
        "date": "Notikuma datums",
        "number": "DVS dokumenta reģistrācijas numurs",
        "status": None,
    },
}
# Area names shortened for display; unknown areas are kept as published.
AREAS = {
    "Lēmums par patērētāju tiesību pārkāpumiem": "Patērētāju tiesību pārkāpumi",
    "PTAC lēmumi par preču un pakalpojumu drošumu (pd)": "Preču un pakalpojumu drošums",
    "PTAC lēmumi par preču un pakalpojumu atbilstību normatīvo aktu prasībām (pap)": "Preču un pakalpojumu atbilstība",
}
MAX_TEXT = 4000


def text_value(value, limit=MAX_TEXT):
    """Published free text with whitespace collapsed (line breaks kept), bounded."""
    value = (value or "").replace("\r\n", "\n").strip()
    value = "\n".join(" ".join(line.split()) for line in value.split("\n") if line.strip())
    return value[:limit] or None


def iso_date(value, column):
    value = clean(value)
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Invalid PTAC date in {column!r}")
    return date.fromisoformat(value)


def fine(value):
    value = clean(value)
    if value is None:
        return None
    try:
        amount = Decimal(value.replace(" ", "").replace(",", "."))
    except InvalidOperation:
        raise ValueError("Invalid PTAC fine amount") from None
    if amount < 0:
        raise ValueError("Negative PTAC fine amount")
    return amount


def _feed_reader(feed, body):
    """A dict reader over one feed's CSV, after checking every expected column is present."""
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = [
        column for column in FEEDS[feed]["columns"] if column not in (reader.fieldnames or [])
    ]
    if missing:
        raise ValueError(f"PTAC {feed} schema changed; missing {missing}")
    return reader


def _row_has_values(feed, row, line):
    """False for a blank row; malformed rows (too many or too few cells) are rejected."""
    if None in row or any(value is None for value in row.values()):
        raise ValueError(f"Malformed PTAC {feed} row {line}")
    return any((value or "").strip() for value in row.values())


def _company_number(row, diagnostics):
    """The trader's Latvian legal-entity number; other traders are counted and give None."""
    identifier = clean(row[IDENTIFIER])
    if row.get("Komersanta veids") == "Fiziska persona" or not identifier or identifier == "-":
        diagnostics["natural_person_or_unnumbered"] += 1
        return None
    identifier = legal_entity_number_from(identifier)
    if not identifier:
        diagnostics["foreign_or_other_identifier"] += 1
    return identifier


def _title_and_amount(feed, row):
    """(title, fine): a decision's area and fine, a commitment's type; blacklist rows have neither."""
    if feed == "decisions":
        area = clean(row["Joma"])
        return AREAS.get(area, area), fine(row["Soda nauda"])
    if feed == "commitments":
        return clean(row["Apņemšanās veids"]), None
    return None, None


def _fact(feed, number, identifier, name, on, status, title, amount, details):
    source_key = f"{REGISTER}:{feed}"
    return {
        "id": f"{source_key}:{number}",
        "source_key": source_key,
        "register": REGISTER,
        "family": feed,
        "record_number": number,
        "company_number": identifier,
        "subject_name": name,
        "role": None,
        "event_on": on,
        "start_on": None,
        "end_on": None,
        "status": None,
        "status_label": status,
        "title": title,
        "amount": amount,
        "currency": "EUR" if amount is not None else None,
        "url": None,
        "details": {key: value for key, value in details.items() if value},
    }


def _row_fact(feed, row, line, numbers, diagnostics):
    """One company fact, or None for a dropped trader or an exact repeat of an earlier row."""
    config = FEEDS[feed]
    identifier = _company_number(row, diagnostics)
    if not identifier:
        return None
    name = clean(row[NAME])
    if not name:
        raise ValueError(f"PTAC {feed} row {line} has no name")
    on = iso_date(row[config["date"]], config["date"])
    reference = clean(row[config["number"]])
    status = clean(row[config["status"]]) if config["status"] else None
    details = {"reference": reference, "description": text_value(row.get("Notikuma apraksts"))}
    title, amount = _title_and_amount(feed, row)
    number = ":".join(filter(None, (on.isoformat() if on else None, reference, identifier)))
    signature = (name, status, title, amount, details["description"])
    if number in numbers:
        if numbers[number] == signature:
            diagnostics["duplicates"] += 1
            return None
        # Same date, reference and company but different content: keep both rows apart.
        number = f"{number}:{line}"
    numbers[number] = signature
    return _fact(feed, number, identifier, name, on, status, title, amount, details)


def parse_feed(feed, body):
    """Facts for one feed's CSV bytes, plus diagnostics."""
    reader = _feed_reader(feed, body)
    facts, numbers = [], {}
    diagnostics = {
        "natural_person_or_unnumbered": 0,
        "foreign_or_other_identifier": 0,
        "duplicates": 0,
    }
    rows = 0
    for line, row in enumerate(reader, start=2):
        if not _row_has_values(feed, row, line):
            continue
        rows += 1  # data rows, like the other register parsers; header and blank lines don't count
        if rows > MAX_ROWS:
            raise ValueError(f"PTAC {feed} exceeds row bound")
        fact = _row_fact(feed, row, line, numbers, diagnostics)
        if fact is not None:
            facts.append(fact)
    return facts, diagnostics


def fetch_snapshot(read=open_data.read_url, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate every PTAC feed before any publication."""
    sources, facts, diagnostics = [], [], {}
    for feed, config in FEEDS.items():
        result = open_data.package(config["package"], ORGANIZATION, LICENCE, read)
        resource = open_data.newest_resource(result)
        body = read(resource["url"], MAX_BYTES)
        modified = open_data.timestamp(resource.get("last_modified"))
        digest, path = open_data.archive_raw(raw_root / feed, body, modified)
        records, feed_diagnostics = parse_feed(feed, body)
        if feed != "commitments" and not records:
            raise FactSnapshotError(f"Empty PTAC {feed} publication")
        facts += records
        diagnostics[feed] = {**feed_diagnostics, "raw_file": str(path)}
        file = open_data.SourceFile(
            result, resource, PUBLISHER, acquired_at or datetime.now(UTC), digest, len(body)
        )
        sources.append(
            open_data.source_entry(
                file,
                REGISTER,
                feed,
                "list",
                rows=len(records),
                labels={
                    "family": config["family_label"],
                    "date": config["date"],
                    "reference": config["number"],
                },
            )
        )
    return {"sources": sources, "facts": facts, "diagnostics": diagnostics}
