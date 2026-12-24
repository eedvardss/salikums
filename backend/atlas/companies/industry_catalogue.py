"""Official CSP code-name lookups for NACE 2 and NACE 2.1.

VID publishes a company's NACE code without its revision. ``industry_name`` names a code only where the
revision is clear: the code exists in one revision only, both revisions give it the same name, or the tax
year settles it (tax year 2023: no company has a NACE-2.1-only code, so NACE 2; from 2024 VID uses NACE 2.1,
47,360 companies have 2.1-only codes against 5,206 with NACE-2-only ones).
"""

import csv
import re
from functools import lru_cache
from importlib.resources import files

from ..core.domain import search_text

SOURCE_URL = "https://data.gov.lv/dati/dataset/nace21"
CLASSIFICATION = "NACE 2.1"
PREVIOUS = "NACE 2"
FIRST_NACE21_YEAR = 2024
# VID writes "?" where a company has no NACE code. Only a numeric code (dots allowed,
# e.g. "62.01" or "2732.") is an industry; anything else is unknown, never a class.
NACE_CODE_PATTERN = "^[0-9]{2}[.0-9]*$"


def nace_code(value):
    """The VID NACE code as published (trimmed), or None when it is not a numeric code."""
    value = (value if isinstance(value, str) else str(value) if value is not None else "").strip()
    return value if re.fullmatch(NACE_CODE_PATTERN.strip("^$"), value) else None


def _load(name):
    with files("atlas").joinpath(f"data/{name}").open(encoding="utf-8-sig", newline="") as f:
        return {
            r["Code"].replace(".", ""): {"code": r["Code"], "name": " ".join(r["Name"].split())}
            for r in csv.DictReader(f)
            if r["Code"].replace(".", "").isdigit()
        }


@lru_cache
def catalogue():
    return _load("nace21.csv")


@lru_cache
def previous_catalogue():
    return _load("nace2.csv")


def _same(a, b):
    fold = lambda value: "".join(ch for ch in search_text(value) if ch.isalnum())
    return fold(a) == fold(b)


_FILLER = {"un", "vai", "ar", "citur", "pakalpojumi", "darbibas", "darbiba"}


def _reworded(a, b, threshold=0.4):
    """Both names describe the same activity in other words (shared word stems), not a changed class.

    Some codes changed meaning between the revisions (25.40 weapons became metal forging, 47.91 mail-order
    retail became retail intermediation); those score near zero and are not named.
    """
    stems = lambda value: (
        {w[:5] for w in re.findall(r"[a-z0-9]+", search_text(value)) if len(w) > 2} - _FILLER
    )
    x, y = stems(a), stems(b)
    return bool(x | y) and len(x & y) / len(x | y) >= threshold


def _name_in_both(new, old, year):
    """(name, revision) for a code present in both revisions: same or reworded names, told apart by year."""
    if _same(new, old):
        return new, CLASSIFICATION
    if not _reworded(new, old):
        return None, None
    try:
        year = int(str(year)[:4])
    except (TypeError, ValueError):
        return None, None
    return (new, CLASSIFICATION) if year >= FIRST_NACE21_YEAR else (old, PREVIOUS)


def industry_name(code, year=None):
    """(name, revision) for a VID NACE code, or (None, None) where the revision cannot be told."""
    code = (code or "").replace(".", "").strip()
    new, old = catalogue().get(code), previous_catalogue().get(code)
    if new and old:
        return _name_in_both(new["name"], old["name"], year)
    if new:
        return new["name"], CLASSIFICATION
    if old:
        return old["name"], PREVIOUS
    return None, None


@lru_cache
def search_entries():
    """(code, name, accent-folded name) for every catalogue entry, folded once."""
    return tuple(
        (code, item["name"], search_text(item["name"])) for code, item in catalogue().items()
    )


def industry_options(counts):
    """Include available leaf codes and broader divisions/groups for prefix search."""
    known = catalogue()
    totals = {}
    for row in counts:
        if not nace_code(row["industry"]):
            continue
        code = row["industry"].replace(".", "")
        totals[code] = totals.get(code, 0) + row["count"]
    options = []
    for code in sorted(set(known) | set(totals)):
        count = sum(n for c, n in totals.items() if c.startswith(code))
        if count:
            options.append(
                {
                    "industry": code,
                    "code": known.get(code, {}).get("code", code),
                    "name": known.get(code, {}).get("name"),
                    "count": count,
                }
            )
    # A single-child group with the identical title adds no useful choice.
    return [
        o
        for o in options
        if not any(
            other["industry"] != o["industry"]
            and other["industry"].startswith(o["industry"])
            and o["name"]
            and other["name"] == o["name"]
            and other["count"] == o["count"]
            for other in options
        )
    ]
