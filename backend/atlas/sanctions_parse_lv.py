"""Parsers for the Latvian data.gov.lv sanctions datasets: FID frozen assets and UR risks.

``parse_fid`` reads one FID XLSX table (sanctions subjects, or UR shares frozen
under sanctions); ``parse_ur`` reads the UR "Informācija par sankciju riskiem"
CSV. Both return ``(entries, version)`` and fail closed with ``ValueError`` when
the published columns change.
"""

import csv
import hashlib
import io
import re

from .sanctions_entries import clean, entry, iso, lv_numbers
from .sanctions_sources import SOURCES

# --- FID frozen assets ----------------------------------------------------------

FID_COLUMNS = {
    'subjects': ('subject', 'number', 'country', 'assets', 'basis', 'listed_name', 'listed_on', 'act', 'checked', 'first_published'),
    'shares': ('subject', 'number', 'country', 'assets', 'basis', 'listed_name', 'listed_birth', 'listed_on', 'act', 'checked', 'first_published'),
}  # fmt: skip
# Both FID tables (subjects and frozen UR shares) start their header row with this cell.
FID_HEADER = "1. Sankciju subjekts"
# FID cells: Excel dates (read as "YYYY-MM-DD hh:mm:ss") or Latvian "DD.MM.YYYY." text.
FID_DATES = ("%Y-%m-%d", "%d.%m.%Y.", "%d.%m.%Y")
FID_VERSION_DATE = ("%d.%m.%Y",)
PERSON_NAME = re.compile(r"[A-ZĀ-Ž][a-zā-ž]+(?: \S+)* [A-ZĀ-Ž]{2,}")
ORGANISATION_WORD = re.compile(r"\b(?:PJSC|O?JSC|LLC|LTD|PLC|AG|N?V|BV|INC|OOO|AO|SIA|AS)\b")


def parse_fid(sheet, body):
    """FID XLSX rows: header row starts with '1. Sankciju subjekts'."""
    import openpyxl

    book = openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    rows = list(book.worksheets[0].iter_rows(values_only=True))
    version = _fid_version(book)
    header = _fid_header(sheet, rows)
    columns = FID_COLUMNS[sheet]
    entries = []
    for row in rows[header + 1 :]:
        values = dict(zip(columns, (clean(cell) for cell in row)))
        if values.get("subject"):
            entries.append(_fid_entry(sheet, values))
    if not entries:
        raise ValueError(f"Empty FID {sheet} table")
    return entries, version


def _fid_version(book):
    """The 'atjaunota DD.MM.YYYY' date from the workbook's second sheet, if present."""
    if len(book.worksheets) > 1:
        for cell, *_rest in book.worksheets[1].iter_rows(values_only=True):
            match = re.search(r"atjaunota (\d{2}\.\d{2}\.\d{4})", str(cell or ""))
            if match:
                return iso(match.group(1), FID_VERSION_DATE)
    return None


def _fid_header(sheet, rows):
    """Index of the header row; ValueError when it or its column count changed."""
    header = next(
        (
            i
            for i, row in enumerate(rows)
            if str(row[0] or "").startswith(FID_HEADER)
        ),
        None,
    )
    if header is None:
        raise ValueError(f"FID {sheet} schema changed")
    if sum(1 for cell in rows[header] if clean(cell)) != len(FID_COLUMNS[sheet]):
        raise ValueError(f"FID {sheet} column count changed")
    return header


def _fid_is_person(name, number, registration):
    """Column 2 holds a date of birth for people and a registration number otherwise;
    without either, a "Given SURNAME" name is a person."""
    return not registration and bool(
        iso(number, FID_DATES)
        or re.search(r"\d{4}\. gada", number)
        or (
            not re.search(r"\d", number)
            and PERSON_NAME.fullmatch(name)
            and not ORGANISATION_WORD.search(name)
        )
    )


def _fid_entry(sheet, values):
    name = values.get("subject")
    number = values.get("number") or ""
    registration = (
        lv_numbers(number) if "Latvija" in (values.get("country") or "") else []
    )
    person = _fid_is_person(name, number, registration)
    digest = hashlib.sha256(
        f"{name}|{number}|{values.get('listed_name')}".encode()
    ).hexdigest()[:16]
    return entry(
        "lv_fid",
        f"{sheet}:{digest}",
        "person" if person else "entity",
        name,
        identifiers=[
            {"type": "Reģistrācijas numurs", "number": n, "country": "LV"}
            for n in registration
        ],
        birth_dates=[iso(number, FID_DATES) or number]
        if person and re.search(r"\d{4}", number)
        else [],
        nationalities=[c.strip() for c in (values.get("country") or "").split(",")],
        regimes=[values.get("act")],
        legal_reference=values.get("act"),
        listed_on=iso(values.get("listed_on"), FID_DATES),
        url=SOURCES["lv_fid"]["list_url"],
        details={
            "table": sheet,
            "assets": values.get("assets"),
            "basis": values.get("basis"),
            "listed_name": values.get("listed_name"),
            "checked": values.get("checked"),
            "first_published": iso(values.get("first_published"), FID_DATES),
        },
    )


# --- UR sanctions risks -----------------------------------------------------------

UR_DATES = ("%Y-%m-%d",)
UR_COLUMNS = (
    'id', 'registered_on', 'entity_type', 'name', 'birth_date', 'nationality', 'legal_entity_registration_number',
    'legal_entity_name', 'position', 'position_text_lv', 'sanctions_subject_registration_number',
    'sanctions_subject_name', 'list', 'list_text', 'program', 'entry_date', 'legal_base', 'legal_base_url',
)  # fmt: skip


def parse_ur(body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), delimiter=";")
    missing = [c for c in UR_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"UR sanctions schema changed; missing {missing}")
    entries = [
        item
        for row in reader
        if (item := _ur_entry({key: clean(value) for key, value in row.items() if key}))
        is not None
    ]
    return entries, None


def _ur_entry(row):
    """One CSV row as an entry; None without an ID or a name."""
    person = row["entity_type"] == "NATURAL_PERSON"
    name = row["name"] if person else row["legal_entity_name"] or row["name"]
    if not row["id"] or not name:
        return None
    related = lv_numbers(row["sanctions_subject_registration_number"])
    return entry(
        "lv_ur",
        row["id"],
        "person" if person else "entity",
        name,
        identifiers=[
            {"type": "Reģistrācijas numurs", "number": n, "country": "LV"}
            for n in lv_numbers(row["legal_entity_registration_number"])
        ],
        # UR publishes the date of birth with the record; the masked personal code is not kept.
        birth_dates=[row["birth_date"]] if person else [],
        nationalities=[row["nationality"]] if person else [],
        regimes=[row["program"]],
        legal_reference=row["legal_base"],
        listed_on=iso(row["entry_date"], UR_DATES),
        url=row["legal_base_url"] or SOURCES["lv_ur"]["list_url"],
        details={
            "list": row["list_text"] or row["list"],
            "position": row["position_text_lv"],
            "related_registration_number": related[0] if related else None,
            "related_name": row["sanctions_subject_name"],
            "registered_on": iso(row["registered_on"], UR_DATES),
        },
    )
