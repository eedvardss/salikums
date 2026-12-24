from copy import deepcopy

from atlas.persons.identity import extract_evidence, resolve_records
from atlas.persons.presentation import display_name, name_aliases
from atlas.persons.presentation import present_people as _present_people


def present_people(people):
    evidence = []
    for kind, rows in people.items():
        for row in rows:
            item = extract_evidence(kind, "40000000001", row["raw"])
            if item:
                evidence.append(item)
    return _present_people(people, resolve_records(evidence))


def role(id, name, **raw):
    return {
        "id": id,
        "name": name,
        "raw": {
            "id": id,
            "name": name,
            "entity_type": "NATURAL_PERSON",
            "latvian_identity_number_masked": "010190-*****",
            "at_legal_entity_registration_number": "40000000001",
            **raw,
        },
    }


def test_roles_group_locally_and_names_use_structured_order_without_changing_source():
    people = {
        "officers": [role("o", "Testiņš Pēteris")],
        "members": [role("m", "Testiņš Pēteris", number_of_shares=100)],
        "beneficial_owners": [role("b", "Pēteris Testiņš", forename="Pēteris", surname="Testiņš")],
    }
    original = deepcopy(people)
    groups = present_people(people)
    assert len(groups) == 1
    assert groups[0]["name"] == "Pēteris Testiņš"
    assert [r["source_kind"] for r in groups[0]["roles"]] == [
        "officers",
        "members",
        "beneficial_owners",
    ]
    for kind in original:
        assert people[kind][0]["raw"] == original[kind][0]["raw"]


def test_duplicate_name_without_evidence_is_not_merged_with_another_role():
    people = {
        "officers": [
            role("1", "Anna Testiņa", latvian_identity_number_masked=None),
            role("2", "Anna Testiņa", latvian_identity_number_masked=None),
        ],
        "members": [role("3", "Anna Testiņa", latvian_identity_number_masked=None)],
        "beneficial_owners": [],
    }
    assert len(present_people(people)) == 3


def test_company_names_are_not_reversed_or_merged_with_people():
    corporate = role("c", "Testiņš Pēteris", entity_type="LEGAL_ENTITY")
    corporate["registration_number"] = "12345678901"
    people = {
        "officers": [role("o", "Testiņš Pēteris")],
        "members": [corporate],
        "beneficial_owners": [role("b", "Pēteris Testiņš", forename="Pēteris", surname="Testiņš")],
    }
    groups = present_people(people)
    assert len(groups) == 2
    assert groups[1]["name"] == "Testiņš Pēteris"
    assert groups[1]["registration_number"] == "12345678901"


def test_multi_part_names_and_ambiguous_order():
    aliases = name_aliases([{"forename": "Anna Marija", "surname": "Testiņa-Paraudziņa"}])
    assert (
        display_name(
            {"name": "Testiņa-Paraudziņa Anna Marija", "entity_type": "NATURAL_PERSON"}, aliases
        )
        == "Anna Marija Testiņa-Paraudziņa"
    )
    aliases = name_aliases(
        [{"forename": "Jan", "surname": "Adam"}, {"forename": "Adam", "surname": "Jan"}]
    )
    assert not aliases
    assert (
        display_name({"name": "Jan Adam", "entity_type": "NATURAL_PERSON"}, aliases) == "Jan Adam"
    )


def test_unknown_names_and_accent_differences_stay_separate():
    people = {
        "officers": [role("1", ""), role("2", "Anna Paraudzina")],
        "members": [role("3", ""), role("4", "Anna Paraudziņa")],
        "beneficial_owners": [],
    }
    assert len(present_people(people)) == 4


def test_partial_structured_name_is_preserved():
    assert display_name({"forename": "Anna", "surname": None}, {}) == "Anna"
    assert display_name({"forename": None, "surname": "Testiņa"}, {}) == "Testiņa"


def test_personal_code_shapes_are_recognised_and_registration_numbers_are_not():
    from atlas.persons.presentation import personal_code_shaped, without_personal_codes

    for code in (
        "010190-12345",
        "01019012345",
        "LV01019012345",
        " 310199-12345 ",
        "321234-56789",
        "lv32123456789",
    ):
        assert personal_code_shaped(code), code
    for number in (
        "40003900001",
        "90000012345",
        "000799990",
        "LV40003900001",
        "",
        None,
        "0101901234",
        "131390-12345",
    ):
        assert not personal_code_shaped(number), number
    row = {
        "Uzvaretaja_registracijas_numurs": "LV01019012345",
        "Pasutitaja_registracijas_numurs": "90000012345",
        "x": "010190-12345",
    }
    assert without_personal_codes(row) == {
        "Pasutitaja_registracijas_numurs": "90000012345",
        "x": "010190-12345",
    }
