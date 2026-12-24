"""One registration-number reader for every adapter, search and route (invariant audit REG-2/7/12)."""

import pytest

from atlas.core.registration_numbers import (
    company_number_from,
    legal_entity_number,
    legal_entity_number_from,
    legal_entity_numbers_in,
)
from atlas.registers.licences import lv_identifier


@pytest.mark.parametrize(
    "number", ["40003900008", "50003900001", "90000010008", "62402900001", "69203900001"]
)
def test_every_legal_entity_prefix_in_the_register_is_accepted(number):
    # The register also has 6-prefixed legal-entity numbers (624…, 692…), not only 4-, 5- and 9-prefixed ones.
    assert legal_entity_number(number) == number
    assert lv_identifier(number) == number


@pytest.mark.parametrize(
    "value",
    ["01017012345", "31129912345", "32123456789", "010170-12345", "4000390000", "400039000080", ""],
)
def test_personal_codes_and_wrong_lengths_are_never_companies(value):
    assert legal_entity_number_from(value) is None
    assert lv_identifier(value) is None


@pytest.mark.parametrize(
    'value',
    ["'40003900008'", '40003900008,', ' LV40003900008 ', 'lv 4000 390 0008', '4000-390-0008', '4000.390.0008',
     '４０００３９００００８', 40003900008],
)  # fmt: skip
def test_formatting_is_removed_but_no_digit_is_guessed(value):
    assert legal_entity_number_from(value) == "40003900008"


def test_exact_reader_rejects_formatting_and_non_text():
    for value in (
        " 40003900008",
        "LV40003900008",
        "40003900008\n",
        40003900008,
        None,
        "٤٠٠٠٣٩٠٠٠٠٨",
    ):
        assert lv_identifier(value) is None


def test_company_lookup_numbers_include_older_nine_digit_entries():
    assert company_number_from("LV 000 900 046") == "000900046"
    assert company_number_from("4000390000") is None


def test_numbers_in_text_are_ascii_and_not_parts_of_longer_runs():
    text = "Reg. Nr. 4000 390 0008; PVN LV62402900001; tel. 67012345678901"
    assert legal_entity_numbers_in(text, joined=True) == ["40003900008", "62402900001"]
    assert legal_entity_numbers_in("4٠٠٠٣٩٠٠٠٠٨") == []


def test_nothing_personal_code_shaped_is_ever_a_company_number():
    """Cross-check with the identity helper: a value shaped like a personal code is never read as a company."""
    people = pytest.importorskip("atlas.persons.presentation")
    shaped = getattr(people, "personal_code_shaped", None)
    if shaped is None:
        pytest.skip("personal_code_shaped is not available")
    hypothesis = pytest.importorskip("hypothesis")
    strategies = hypothesis.strategies

    @hypothesis.given(strategies.from_regex(r"(LV)?[0-9]{6}-?[0-9]{5}", fullmatch=True))
    @hypothesis.settings(max_examples=2000, deadline=None)
    def check(value):
        if shaped(value):
            assert legal_entity_number_from(value) is None

    check()


@pytest.mark.parametrize("value", ["62402900001", "LV 6240 290 0001", "'62402900001',"])
def test_every_adapter_and_matcher_reads_the_same_number(value):
    """VID, VVD, PVD, sanctions, employer and installation matching share one reader (REG-2/7)."""
    from atlas.jobs import employer_names
    from atlas.persons import professional_importer
    from atlas.registers import environment_match, vid_registers
    from atlas.registers.vvd_permit_parsing import Parse
    from atlas.sanctions import lists

    assert lv_identifier(vid_registers.vid_code(value)) == "62402900001"
    assert Parse("c").operator('SIA "TESTTRANSPORTS"', value)[1] == "62402900001"
    assert environment_match.registration_number(value) == "62402900001"
    assert lists.lv_numbers(value) == ["62402900001"]
    assert (
        employer_names.stated_registration_number("SIA TESTTRANSPORTS, reģ. nr. 62402900001")
        == "62402900001"
    )
    row = {
        "Iestades_registracijas_numurs": "62402900001",
        "Iestades_nosaukums": 'SIA "TESTTRANSPORTS"',
    }
    record = professional_importer._affiliation(row, "inspector", "bis:inspector:1", {})
    assert record["company_registration_number"] == "62402900001"
