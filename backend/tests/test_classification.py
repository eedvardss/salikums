from atlas.companies.industry_catalogue import industry_name


def test_a_code_in_both_revisions_is_named_after_the_tax_year():
    name, revision = industry_name("69.20", "2024")
    assert revision == "NACE 2.1" and "grāmatvedības" in name
    name, revision = industry_name("6920", "2023")
    assert revision == "NACE 2" and "audita" in name


def test_without_a_year_a_reworded_code_stays_unnamed():
    assert industry_name("6920") == (None, None)


def test_a_code_whose_meaning_changed_is_never_named():
    # 47.91: mail-order or internet retail in NACE 2, retail intermediation in NACE 2.1.
    assert industry_name("4791", "2024") == (None, None)
    # 25.40: weapons and ammunition in NACE 2, metal forging in NACE 2.1.
    assert industry_name("2540", "2023") == (None, None)


def test_a_code_in_one_revision_only_uses_that_revision():
    name, revision = industry_name("4711", "2023")
    assert name and revision in ("NACE 2", "NACE 2.1")
    assert industry_name("9999", "2024") == (None, None)
