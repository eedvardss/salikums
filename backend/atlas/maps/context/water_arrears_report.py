"""Completeness accounting for one Rīgas ūdens report: every data-looking line is parsed or explained.

The publication parser (``utilities.parse_debts``) silently skips lines it cannot
read, which is right for a live panel but not for an import. Here every line that
looks like a data row (text, then an amount with cents) gets one category:

- ``parsed``: one attributable Rīga building with a positive amount;
- ``duplicate``: its building appears on more than one row, so all are excluded;
- ``non_positive``: zero or negative amount, dropped exactly as the parser drops it;
- ``outside_riga``: an address of another place (with its own postcode);
- ``unparsed``: anything else; an import refuses to publish while any remain.
"""

import re
from collections import Counter, namedtuple
from datetime import date, timedelta
from urllib.parse import urlsplit

from .building_identity import is_riga
from .utilities import read_debt_line

PROVIDER_CODE = "ru"
# Deliberately looser than the parser: a letter somewhere, then a signed amount with cents.
_CANDIDATE = re.compile(
    r"\s*(?P<text>.*[^\W\d_].*?)\s+(?P<sign>[-−]\s*)?(?P<amount>\d[\d   .,]*[.,]\d{2})(?:\s+[^\W\d_]+)?\s*"
)
_FILENAME_DATE = re.compile(r"(\d{2})\.(\d{2})\.(20\d{2})(?:_MP)?\.pdf$", re.IGNORECASE)
# Reports are named by publication day and state the previous working day's balances.
MAX_FILENAME_LAG = timedelta(days=7)
Row = namedtuple("Row", "number line category address key amount delayed")


def _categorise(reading, negative=False):
    if reading.key is None:
        other_place = not is_riga(reading.address) and re.search(
            r",\s*LV-\d{4}\s*$", reading.address
        )
        return "outside_riga" if other_place else "unparsed"
    return "non_positive" if negative or reading.amount <= 0 else "parsed"


def _without_sign(line, candidate):
    return (
        line[: candidate.start("sign")]
        + " " * len(candidate["sign"])
        + line[candidate.end("sign") :]
    )


def classify_line(line, kind):
    """(category, reading) for a data-looking line, or None for headings and blank lines."""
    candidate = _CANDIDATE.fullmatch(line)
    reading = read_debt_line(line, PROVIDER_CODE, kind)
    if reading is not None:
        return _categorise(reading), reading
    if candidate is None:
        return None
    if candidate["sign"]:
        unsigned = read_debt_line(_without_sign(line, candidate), PROVIDER_CODE, kind)
        if unsigned is not None:
            return _categorise(unsigned, negative=True), unsigned
    return "unparsed", None


def account(text, kind):
    """Every data-looking row of a report, each with exactly one category."""
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        classified = classify_line(line, kind)
        if classified is None:
            continue
        category, reading = classified
        fields = (
            (reading.address, reading.key, reading.amount, reading.delayed)
            if reading
            else (None,) * 4
        )
        rows.append(Row(number, line.strip(), category, *fields))
    seen = Counter(row.key for row in rows if row.category == "parsed")
    # An ambiguous duplicate is never summed or resolved by picking one row.
    return [
        row._replace(category="duplicate")
        if row.category == "parsed" and seen[row.key] > 1
        else row
        for row in rows
    ]


def buildings(rows):
    return {row.key: row for row in rows if row.category == "parsed"}


def parser_disagreement(rows, parsed):
    """A message when this accounting and ``parse_debts`` disagree on any building, else None."""
    records = parsed["records"]
    accepted = {key: float(row.amount) for key, row in buildings(rows).items()}
    published = {key: record["amount"] for key, record in records.items() if record}
    duplicates = {row.key for row in rows if row.category == "duplicate"}
    if accepted != published or duplicates != {
        key for key, record in records.items() if record is None
    }:
        return "Accounting disagrees with the publication parser"
    return None


def filename_date(source_url):
    match = _FILENAME_DATE.search(urlsplit(source_url).path)
    return date(int(match[3]), int(match[2]), int(match[1])) if match else None


def date_problem(as_of, source_url):
    """Why the in-report date is implausible for the file name, or None when it fits."""
    stamped = filename_date(source_url)
    if stamped is None:
        return (
            f"Source URL has no DD.MM.YYYY.pdf file name to check the report date {as_of} against"
        )
    if not timedelta(0) <= stamped - as_of <= MAX_FILENAME_LAG:
        return f"Report states balances as of {as_of}, but its file name is dated {stamped}"
    return None


def page_problems(pages):
    return [
        f"Page {number} has no extractable text"
        for number, text in enumerate(pages, 1)
        if not text.strip()
    ]


def unparsed_problems(rows):
    return [
        f"Line {row.number} looks like a data row but was not parsed: {row.line}"
        for row in rows
        if row.category == "unparsed"
    ]
