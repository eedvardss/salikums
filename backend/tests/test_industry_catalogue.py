from atlas.companies.industry_catalogue import catalogue, industry_options


def test_official_catalogue_contains_latvian_names_and_codes():
    rows = catalogue()
    assert len(rows) > 900
    assert rows["6210"]["code"] == "62.10"
    assert "programmē" in rows["6210"]["name"].lower()
    assert all(k.isdigit() and r["name"] and "\n" not in r["name"] for k, r in rows.items())


def test_options_roll_up_available_codes_without_inventing_unknown_names():
    rows = industry_options(
        [
            {"industry": "62.10", "count": 2},
            {"industry": "6210", "count": 3},
            {"industry": "6290", "count": 4},
            {"industry": "9999", "count": 1},
        ]
    )
    by_code = {r["industry"]: r for r in rows}
    assert by_code["62"]["count"] == 9
    assert by_code["6210"]["count"] == 5
    assert by_code["9999"]["name"] is None
    assert "01" not in by_code


def test_identical_single_child_category_is_not_repeated():
    rows = industry_options([{"industry": "6920", "count": 3}])
    assert "6920" in {r["industry"] for r in rows}
    assert "692" not in {r["industry"] for r in rows}


def test_placeholder_nace_codes_are_unknown_not_an_industry():
    # VID publishes "?" for 2 046 companies; it is no code and must not become a picker option.
    from atlas.companies.industry_catalogue import nace_code

    assert [nace_code(v) for v in ["9531  ", "62.01", "2732.", 6201]] == [
        "9531",
        "62.01",
        "2732.",
        "6201",
    ]
    assert [nace_code(v) for v in ["?", "", "  ", None, "1", "A1"]] == [None] * 6
    rows = industry_options([{"industry": "?", "count": 1535}, {"industry": "6210", "count": 3}])
    assert "?" not in {r["industry"] for r in rows}
    assert rows and all(r["industry"].isdigit() for r in rows)
