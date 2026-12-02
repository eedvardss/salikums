"""The normalized sanctions-list entry every list parser produces, and its field cleaners.

An entry carries the list's own entry ID, subject type, primary name, matchable
aliases (low-quality/weak aliases are kept but never matched), organisation
identifiers, regimes, legal reference, listing date and an official link.
Personal identity documents and personal codes are never kept; dates of birth
are kept only as published, to let a reader tell namesakes apart.
"""

import unicodedata
from datetime import datetime

from ..core.registration_numbers import legal_entity_numbers_in

SUBJECT_TYPES = ("person", "entity", "vessel", "aircraft")


def clean(value):
    """NFC text with whitespace collapsed; None when empty."""
    value = " ".join(unicodedata.normalize("NFC", str(value or "")).split())
    return value or None


def unique(values):
    """Non-empty values in first-seen order, without repeats."""
    return list(dict.fromkeys(value for value in values if value))


def lv_numbers(text):
    """Latvian legal-entity registration numbers written in an identifier text."""
    return legal_entity_numbers_in(text, joined=True)


# Day-first and month-first slash dates read the same text differently (03/04/2024).
AMBIGUOUS_FORMATS = {"%d/%m/%Y", "%m/%d/%Y"}


def iso(value, formats):
    """ISO date from the first of the caller's ``formats`` that matches; None when none does.

    Each list states its own date formats; one call never accepts both day-first and
    month-first slash dates, so an ambiguous date is never read silently either way."""
    if AMBIGUOUS_FORMATS <= set(formats):
        raise ValueError("Ambiguous date formats: choose day-first or month-first")
    value = clean(value)
    if not value:
        return None
    for pattern in formats:
        try:
            return (
                datetime.strptime(
                    value[:10] if pattern == "%Y-%m-%d" else value, pattern
                )
                .date()
                .isoformat()
            )
        except ValueError:
            continue
    return None


def entry(source, entry_id, subject_type, name, **fields):
    """One list entry in the shape stored in ``sanctions_entries``."""
    if subject_type not in SUBJECT_TYPES:
        subject_type = "entity"
    aliases = [alias for alias in unique(fields.pop("aliases", [])) if alias != name]
    weak = [
        alias
        for alias in unique(fields.pop("weak_aliases", []))
        if alias != name and alias not in aliases
    ]
    return {
        "id": f"{source}:{entry_id}",
        "source_key": source,
        "entry_id": str(entry_id),
        "subject_type": subject_type,
        "name": name,
        "aliases": aliases,
        "weak_aliases": weak,
        "identifiers": fields.pop("identifiers", []),
        "birth_dates": unique(fields.pop("birth_dates", [])),
        "nationalities": unique(fields.pop("nationalities", [])),
        "regimes": unique(fields.pop("regimes", [])),
        "legal_reference": fields.pop("legal_reference", None),
        "listed_on": fields.pop("listed_on", None),
        "url": fields.pop("url", None),
        # Address and registration countries, used to recognise a Latvian connection.
        "details": {
            **fields.pop("details", {}),
            "countries": unique(fields.pop("countries", [])),
        },
    }
