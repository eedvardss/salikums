"""Conservative, rebuildable person resolution. All evidence stays backend-only.

No transitive name joins: only a complete name plus the same masked code can
form an automatic group. Birth-month/country matches remain suggestions.
"""

import re
from collections import defaultdict
from dataclasses import dataclass

from ..core.domain import clean
from .presentation import PERSON_TABLES, name_aliases, name_key

VERSION = "name-mask-v1"


@dataclass(slots=True)
class Evidence:
    reference: str
    company_number: str
    table_name: str
    source_id: str
    source_name: str
    forename: str
    surname: str
    masked_code: str | None
    birth_month: str | None
    nationality: str | None
    residence: str | None
    invalid_evidence: bool = False


def extract_evidence(table, company, row):
    if table not in PERSON_TABLES or (
        table != "beneficial_owners" and row.get("entity_type") != "NATURAL_PERSON"
    ):
        return None
    if row.get("id") is None:
        return None
    first, last = clean(row.get("forename")) or "", clean(row.get("surname")) or ""
    name = clean(row.get("name")) or " ".join(filter(None, (first, last)))
    if not name:
        return None
    mask, birth = clean(row.get("latvian_identity_number_masked")), clean(row.get("birth_date"))
    valid_mask = mask if mask and re.fullmatch(r"[0-9]{6}-\*{5}", mask) else None
    valid_birth = birth if birth and re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", birth) else None

    def country(key):
        value = (clean(row.get(key)) or "").upper()
        return value if re.fullmatch("[A-Z]{2}", value) else None

    return Evidence(
        f"{table}:{company}:{row['id']}",
        company,
        table,
        str(row["id"]),
        name,
        first,
        last,
        valid_mask,
        valid_birth,
        country("nationality"),
        country("residence"),
        bool((mask and not valid_mask) or (birth and not valid_birth)),
    )


def _structured_aliases(records, separated):
    """masked code -> name spelling (forward or reversed) -> canonical structured names under that code."""
    aliases = defaultdict(lambda: defaultdict(set))
    for row in records:
        if (
            row.masked_code
            and row.forename
            and row.surname
            and not row.invalid_evidence
            and row.reference not in separated
        ):
            canonical = name_key(f"{row.forename} {row.surname}")
            for spelling in (canonical, name_key(f"{row.surname} {row.forename}")):
                aliases[row.masked_code][spelling].add(canonical)
    return aliases


def _canonical_name(row, aliases):
    """(canonical name key, ambiguous): an unstructured label takes the one structured order under its code."""
    if row.forename and row.surname:
        return name_key(f"{row.forename} {row.surname}"), False
    canonical = name_key(row.source_name)
    possible = aliases.get(row.masked_code, {}).get(canonical, set())
    if len(possible) == 1:
        return next(iter(possible)), False
    return canonical, len(possible) > 1


def _name_keys(row, canonical):
    keys = {name_key(row.source_name), canonical}
    if row.forename and row.surname:
        keys.add(name_key(f"{row.surname} {row.forename}"))
    return sorted(keys - {""})


def _resolution_reason(row, separated, ambiguous):
    if row.reference in separated:
        return "manual_separation"
    if row.invalid_evidence:
        return "invalid_evidence"
    if ambiguous:
        return "ambiguous_name_order"
    if not row.masked_code:
        return "missing_discriminator"
    return "corroborated"


def _merge_bucket(rows, resolved):
    """Resolve one name-and-code bucket to its anchor occurrence, unless birth months conflict."""
    if len({row.birth_month for row in rows if row.birth_month}) > 1:
        for row in rows:
            resolved[row.reference]["resolution_reason"] = "conflicting_birth_month"
        return
    anchor = min(rows, key=lambda r: (r.table_name != "beneficial_owners", r.reference))
    structured_rows = sorted(
        (r for r in rows if r.forename and r.surname), key=lambda r: r.reference
    )
    display = (
        f"{structured_rows[0].forename} {structured_rows[0].surname}"
        if structured_rows
        else anchor.source_name
    )
    keys = sorted({key for row in rows for key in resolved[row.reference]["name_keys"]})
    for row in rows:
        resolved[row.reference].update(
            resolved_ref=anchor.reference,
            display_name=" ".join(display.split()),
            name_keys=keys,
            match_method="name_mask",
        )


def resolve_records(records, separated=()):
    """Return public-safe resolution metadata, keyed by immutable source occurrence.

    Structured-name aliases are scoped to the SAME masked code, never inferred
    by sorting tokens. Conflicting structured names or birth months split a bucket
    into source occurrences. Missing evidence cannot bridge two buckets.
    """
    separated = set(separated)
    aliases = _structured_aliases(records, separated)
    resolved, buckets = {}, defaultdict(list)
    for row in records:
        canonical, ambiguous = _canonical_name(row, aliases)
        reason = _resolution_reason(row, separated, ambiguous)
        resolved[row.reference] = {
            "resolved_ref": row.reference,
            "display_name": " ".join(row.source_name.split()),
            "name_keys": _name_keys(row, canonical),
            "match_method": "source_record",
            "resolution_reason": reason,
            "resolver_version": VERSION,
        }
        if reason == "corroborated" and len(canonical.split()) >= 2:
            buckets[(canonical, row.masked_code)].append(row)
    for rows in buckets.values():
        _merge_bucket(rows, resolved)
    normalize_display_labels(records, resolved)
    return resolved


def normalize_display_labels(records, resolved):
    """Format names only; never change identity references, keys or evidence.

    A unique published structured spelling can tell us the order of a label,
    without asserting that the two source records describe the same person.
    Ambiguous forward/reverse aliases remain as published.
    """
    aliases = name_aliases(
        [
            {"forename": row.forename, "surname": row.surname}
            for row in sorted(records, key=lambda row: row.reference)
        ]
    )
    for row in records:
        result = resolved[row.reference]
        current = result["display_name"]
        if row.forename and row.surname and result["match_method"] == "source_record":
            # Own structured fields remain authoritative even when names can be
            # reversed into another person's valid given-name/surname pair.
            result["display_name"] = " ".join(f"{row.forename} {row.surname}".split())
        else:
            result["display_name"] = aliases.get(name_key(current), current)
