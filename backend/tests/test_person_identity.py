from atlas.persons.identity import extract_evidence, resolve_records


def evidence(
    id,
    name="Anna Testiņa",
    mask="010190-*****",
    birth=None,
    table="officers",
    company="40000000001",
    **extra,
):
    return extract_evidence(
        table,
        company,
        {
            "id": id,
            "name": name,
            "entity_type": "NATURAL_PERSON",
            "latvian_identity_number_masked": mask,
            "birth_date": birth,
            **extra,
        },
    )


def test_same_name_and_mask_links_roles_across_companies_but_not_other_people():
    a = evidence(1)
    b = evidence(2, company="40000000002", table="members")
    c = evidence(3, mask="020290-*****")
    d = evidence(4, mask=None)
    r = resolve_records([a, b, c, d])
    assert r[a.reference]["resolved_ref"] == r[b.reference]["resolved_ref"]
    assert r[c.reference]["resolved_ref"] != r[a.reference]["resolved_ref"]
    assert r[d.reference]["resolved_ref"] == d.reference
    assert r[d.reference]["match_method"] == "source_record"


def test_mask_alone_and_birth_country_alone_do_not_merge():
    rows = [
        evidence(1),
        evidence(2, name="Ilze Testiņa"),
        evidence(3, mask=None, birth="1990-01", nationality="LV"),
        evidence(4, mask=None, birth="1990-01", nationality="LV"),
    ]
    assert len({v["resolved_ref"] for v in resolve_records(rows).values()}) == 4


def test_conflicting_birth_evidence_splits_entire_mask_bucket_without_bridges():
    rows = [
        evidence(1, birth="1990-01"),
        evidence(2, birth="1991-01"),
        evidence(3),
        evidence(4, mask=None),
    ]
    result = resolve_records(rows)
    assert len({v["resolved_ref"] for v in result.values()}) == 4
    assert result[rows[2].reference]["resolution_reason"] == "conflicting_birth_month"


def test_structured_identity_aliases_are_evidence_scoped_but_display_order_is_shared():
    a = evidence(1, name="Testiņa Anna Marija")
    b = evidence(
        2,
        name="Anna Marija Testiņa",
        table="beneficial_owners",
        forename="Anna Marija",
        surname="Testiņa",
    )
    c = evidence(3, name="Testiņa Anna Marija", mask="020290-*****")
    result = resolve_records([a, b, c])
    assert result[a.reference]["resolved_ref"] == b.reference
    assert result[a.reference]["display_name"] == "Anna Marija Testiņa"
    assert result[c.reference]["display_name"] == "Anna Marija Testiņa"
    assert result[c.reference]["resolved_ref"] == c.reference
    assert "anna marija testiņa" not in result[c.reference]["name_keys"]


def test_ambiguous_structured_order_and_diacritics_never_collapse():
    rows = [
        evidence(1, name="Jan Adam"),
        evidence(2, name="Jan Adam", forename="Jan", surname="Adam", table="beneficial_owners"),
        evidence(3, name="Adam Jan", forename="Adam", surname="Jan", table="beneficial_owners"),
        evidence(4, name="Anna Paraudziņa"),
        evidence(5, name="Anna Paraudzina"),
    ]
    result = resolve_records(rows)
    assert len({v["resolved_ref"] for v in result.values()}) == 5
    assert result[rows[0].reference]["resolution_reason"] == "ambiguous_name_order"
    assert result[rows[0].reference]["display_name"] == "Jan Adam"


def test_display_only_aliases_do_not_merge_namesakes_or_reverse_unknown_names():
    rows = [
        evidence(1, name="Testiņa Anna", mask=None),
        evidence(
            2, name="Anna Testiņa", table="beneficial_owners", forename="Anna", surname="Testiņa"
        ),
        evidence(3, name="Testiņa Anna", mask="020290-*****"),
        evidence(4, name="Unknown Name", mask=None),
    ]
    result = resolve_records(rows)
    assert len({r["resolved_ref"] for r in result.values()}) == 4
    assert result[rows[0].reference]["display_name"] == "Anna Testiņa"
    assert result[rows[2].reference]["display_name"] == "Anna Testiņa"
    assert result[rows[3].reference]["display_name"] == "Unknown Name"
    assert result[rows[0].reference]["match_method"] == "source_record"
    assert result[rows[0].reference]["name_keys"] == ["testiņa anna"]
    assert resolve_records(list(reversed(rows))) == result


def test_separations_are_repeatable_and_reversible_without_losing_provenance():
    rows = [evidence(1), evidence(2)]
    separate = resolve_records(rows, [rows[0].reference])
    assert len({v["resolved_ref"] for v in separate.values()}) == 2
    assert separate[rows[0].reference]["resolution_reason"] == "manual_separation"
    merged = resolve_records(list(reversed(rows)))
    assert len({v["resolved_ref"] for v in merged.values()}) == 1
    assert merged == resolve_records(rows)


def test_only_valid_partial_evidence_is_used_never_full_personal_codes_or_row_ids():
    rows = [
        evidence(1, mask="010190-12345"),
        evidence(2, mask="010190-12345"),
        evidence(3, birth="1990-99"),
        evidence(4, birth="1990-99"),
    ]
    assert all(r.invalid_evidence for r in rows)
    assert len({v["resolved_ref"] for v in resolve_records(rows).values()}) == 4
    assert "010190" not in str(resolve_records(rows))
    assert (
        extract_evidence(
            "members", "40000000001", {"id": 1, "name": "ABC", "entity_type": "LEGAL_ENTITY"}
        )
        is None
    )
