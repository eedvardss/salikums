"""Written company names and numbers, and their conservative resolution against the register."""

import re

import pytest

from atlas.companies import written_names
from atlas.companies.name_resolver import full_name_variants, resolve_names
from atlas.companies.written_names import name_key, parse_entry


@pytest.mark.parametrize(
    ("raw", "number"),
    [
        ("40003900008", "40003900008"),
        ("LV40003900008", "40003900008"),
        ("lv 4000 390 0008", "40003900008"),
        ("4000-390-0008", "40003900008"),
        ("000900229", "000900229"),
        ("Paraugenergo 40003900008", "40003900008"),
    ],
)
def test_registration_numbers_are_normalised(raw, number):
    entry = parse_entry(raw)
    assert entry["kind"] == "number" and entry["number"] == number


@pytest.mark.parametrize(('raw', 'reason'), [('12345', 'registration_number'), ('LV400039000081', 'registration_number'),
                                              ('AB', 'short_name'), ('SIA "X1"', 'short_name'), ('x' * 201, 'too_long')])  # fmt: skip
def test_unusable_entries_are_invalid_with_a_reason(raw, reason):
    assert parse_entry(raw)["kind"] == "invalid" and parse_entry(raw)["reason"] == reason


def test_blank_entries_are_skipped():
    assert parse_entry("   ") is None and parse_entry(" ") is None


def test_names_fold_accents_quotes_and_written_legal_forms():
    assert name_key("„Rīgas  Ūdens”, SIA") == "rigas udens sia"
    full = parse_entry('Akciju sabiedrība "Paraugenergo"')
    assert (full["core"], full["types"]) == ("paraugenergo", ("AS",))
    suffix = parse_entry("Paraugenergo AS")
    assert (suffix["core"], suffix["full"], suffix["types"]) == (
        "paraugenergo",
        "paraugenergo as",
        ("AS",),
    )
    plain = parse_entry("Paraugveikals")
    assert (plain["core"], plain["types"]) == ("paraugveikals", ())
    nested = parse_entry('VAS "Testa lidosta "Rīga""')
    assert nested["core"] == "testa lidosta riga"
    assert parse_entry("Z/S Paraugstrūkas")["types"] == ("ZEM",)


def test_written_forms_reach_unquoted_register_names():
    variants = full_name_variants(parse_entry("Testa Avio Corporation"))
    assert "testa avio corporation as" in variants and "sia testa avio corporation" in variants
    narrowed = full_name_variants(parse_entry("SIA Paraugfirma"))
    assert "paraugfirma sia" in narrowed and "paraugfirma as" not in narrowed


def test_separator_class_is_a_plain_literal_list():
    # Shared with PostgreSQL: no ranges or shorthand escapes, hyphen last.
    assert written_names.SEPARATOR_PATTERN.endswith("-]+")
    assert re.fullmatch(written_names.SEPARATOR_PATTERN, ' "–—|&_-')
    assert not re.search(written_names.SEPARATOR_PATTERN, "aā0")


def candidate(number, name, status="active"):
    return {
        "registration_number": number,
        "name": name,
        "legal_name": f'SIA "{name}"',
        "legal_form": "SIA",
        "status": status,
        "address": None,
        "registered_on": None,
    }


class Rows(list):
    def mappings(self):
        return self


# What the register holds, by folded core name.
MATCHES = {
    "unique": [candidate("40000000001", "Unique")],
    "twins": [
        candidate("40000000002", "Twins"),
        candidate("40000000003", "Twins", "inactive"),
    ],
    "old": [candidate("40000000010", "Old", "inactive")],
    # Ordered as MATCHES_SQL orders them: the whole-name match first.
    "paraugkalni": [
        candidate("42401900001", "PARAUGKALNI", "inactive"),
        candidate("40008900007", "PARAUGKALNI"),
        candidate("44103900001", "PARAUGKALNI"),
    ],
}


class Register:
    """Answers the resolver's two statements from fixed rows and records what was asked."""

    def __init__(self, similar):
        self.similar = similar
        self.statements = []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        if "form_total" not in sql:
            return Rows([{**self.similar, "position": 1}])
        rows = []
        for position, core in enumerate(params["cores"], start=1):
            matches = MATCHES.get(core, [])
            totals = {
                "position": position,
                "total": len(matches),
                "form_total": len(matches),
                "full_total": 1 if core == "paraugkalni" else 0,
            }
            rows += [{**match, **totals} for match in matches]
        return Rows(rows)


def resolve(name, similar=None):
    register = Register(similar or candidate("40000000009", "Similar"))
    entry = {**parse_entry(name), "input": name}
    resolve_names(register, [entry])
    return entry, register


def test_a_unique_name_resolves_and_a_shared_name_keeps_its_candidates():
    unique, _ = resolve("SIA Unique")
    assert (unique["resolution"], unique["number"]) == ("name", "40000000001")
    twins, _ = resolve("Twins")
    assert twins["resolution"] == "ambiguous"
    assert [c["registration_number"] for c in twins["candidates"]] == ["40000000002", "40000000003"]


def test_a_lone_inactive_exact_match_asks_when_active_namesakes_exist():
    entry, _ = resolve("Old")
    assert entry["resolution"] == "ambiguous" and entry["inactive_exact"] is True
    assert [c["registration_number"] for c in entry["candidates"]] == ["40000000010", "40000000009"]


def test_a_unique_whole_register_name_is_the_exact_match_although_its_quoted_core_is_shared():
    # Many farms share one quoted name; only one has this whole register name (invariant audit REG-9).
    entry, register = resolve('Paraugu rajona Testa pagasta zemnieku saimniecība "PARAUGKALNI"')
    assert entry["inactive_exact"] is True
    assert entry["candidates"][0]["registration_number"] == "42401900001"
    assert (
        entry["candidate_total"] == 2
    )  # the exact (inactive) company plus the active similar name
    assert "ORDER BY full_match DESC" in register.statements[0]


def test_a_lone_inactive_exact_match_resolves_without_active_alternatives():
    entry, _ = resolve("Old", similar=candidate("40000000011", "Old Two", "inactive"))
    assert entry["resolution"] == "name" and not entry.get("inactive_exact")


def test_only_ascii_digits_make_a_registration_number():
    """Full-width digits fold to ASCII; other scripts' digits never become a lookup number (REG-12)."""
    assert parse_entry("４０００３９００００８")["number"] == "40003900008"
    assert parse_entry("Paraugenergo ４０００３９００００８")["number"] == "40003900008"
    assert parse_entry("٤" * 11)["kind"] != "number"
