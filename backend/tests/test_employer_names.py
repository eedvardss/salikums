import json

from atlas.jobs import employer_names as names


def index():
    found = names.NameIndex()
    companies = [
        (
            "40003900040",
            'Rīgas pašvaldības sabiedrība ar ierobežotu atbildību "Testa satiksme"',
            "Testa satiksme",
            True,
            "4931",
            "SIA",
        ),
        (
            "40003900026",
            'Sabiedrība ar ierobežotu atbildību "Testel2"',
            "Testel2",
            True,
            "6110",
            "SIA",
        ),
        (
            "40003900009",
            '"PARAUGDROŠA" apdrošināšanas akciju sabiedrība',
            "PARAUGDROŠA",
            True,
            "6512",
            "AS",
        ),
        (
            "40103900019",
            'Sabiedrība ar ierobežotu atbildību "PARAUGDROŠA"',
            "PARAUGDROŠA",
            True,
            "4100",
            "SIA",
        ),
        ("40103900017", 'AS "Testa banka"', "Testa banka", True, "6419", "AS"),
        ("41111111111", 'IK "TSTB"', "TSTB", True, "4711", "IK"),
        ("40203900001", "Paraugbank AS Latvijas filiāle", None, True, "6419", "FIL"),
        ("40100000001", 'SIA "TESTKOLONNA"', "TESTKOLONNA", True, "4120", "SIA"),
        ("40100000002", 'SIA "TESTKOLONNA"', "TESTKOLONNA", False, "4120", "SIA"),
        ("40100000003", 'SIA "ILGI NEAKTĪVS"', "ILGI NEAKTĪVS", False, "4120", "SIA"),
        (
            "40203900003",
            'SIA "Alliance for Testing"',
            "Alliance for Testing",
            True,
            "7810",
            "SIA",
        ),
        ("40203900012", "Testa Staffing Solutions SIA", None, True, None, "SIA"),
        (
            "40003900011",
            'Valsts akciju sabiedrība "Paraugpasts"',
            "Paraugpasts",
            True,
            "5310",
            "AS",
        ),
    ]
    for number, name, quoted, active, industry, form in companies:
        found.add_company(number, name, quoted, active, industry, form)
    found.add("testa satiksmes parvalde", "40003900040", "former")
    found.add("tstb", "40103900017", "web")
    return found


def test_names_are_folded_and_stripped_of_legal_forms_quotes_and_abbreviations():
    assert names.normalise_name("Testel2 SIA") == "testel2"
    assert (
        names.normalise_name('"Testa satiksme", Rīgas pašvaldības SIA')
        == "testa satiksme rigas pasvaldibas"
    )
    assert names.normalise_name("Testa Universitāte (TU)") == "testa universitate"
    assert names.normalise_name("Testa P&C Insurance AS Latvijas filiāle") == "testa p c insurance"
    assert names.normalise_name("Testa dzelzceļš, VAS") == "testa dzelzcels"
    assert (
        names.normalise_name("SIA") == "" and names.normalise_name("AS 1") == ""
    )  # nothing distinctive is left


def test_a_unique_match_is_accepted_with_the_name_it_matched():
    found = index().resolve("Testel2 SIA")
    assert (found.number, found.kind, found.reason) == ("40003900026", "name", "unique")
    assert found.confidence == 0.97
    full = index().resolve('Rīgas pašvaldības sabiedrība ar ierobežotu atbildību "Testa satiksme"')
    assert full.number == "40003900040"
    assert index().resolve("Paraugbank AS Latvijas filiāle").number == "40203900001"
    # A bare group name is weak evidence for the Latvian branch of that group.
    found = index()
    found.add_company("40003900038", "Testenture Latvijas filiāle", None, True, "7022", "FIL")
    assert (
        found.resolve("Testenture").confidence < 0.85
        and found.resolve("Testenture Latvijas filiāle").confidence == 0.97
    )


def test_two_candidates_resolve_to_the_active_company_and_inactive_only_names_are_refused():
    assert index().resolve("TESTKOLONNA").number == "40100000001"
    assert index().resolve("TESTKOLONNA").reason == "active_preferred"
    inactive = index().resolve("Ilgi neaktīvs SIA")
    assert (
        inactive.number is None and inactive.reason == "inactive"
    )  # an open ad is not posted by a dead company
    assert index().resolve("Neesošs nosaukums").reason == "unknown"


def test_a_legal_form_in_the_string_never_picks_the_company_of_another_form():
    found = index()
    assert found.resolve("PARAUGDROŠA AAS").number == "40003900009"
    assert found.resolve("PARAUGDROŠA SIA").number == "40103900019"
    # Without a form the SIA's registered name is the strongest match; strict resolution sees the other PARAUGDROŠA too.
    assert found.resolve("PARAUGDROŠA").number == "40103900019"
    assert found.resolve("PARAUGDROŠA", strict=True).reason == "ambiguous"


def test_a_sole_trader_is_never_a_brand_and_a_website_name_stands_in_for_a_short_name():
    found = index()
    # IK "TSTB" has the quoted name TSTB, but the bank's website tstb.lv is the brand.
    resolved = found.resolve("TSTB")
    assert resolved.number == "40103900017" and resolved.kind == "web"
    assert found.resolve('IK "TSTB"').number == "41111111111"  # its own registered name still works


def test_a_foreign_legal_form_never_picks_the_latvian_company_of_the_same_name():
    found = index()
    found.add_company(
        "40103900010", 'SIA "TSW Engineering"', "TSW Engineering", True, "7112", "SIA"
    )
    found.add_company(
        "40103900024",
        'Sabiedrība ar ierobežotu atbildību "TPP Latvia ltd"',
        "TPP Latvia ltd",
        True,
        "4771",
        "SIA",
    )
    assert found.resolve("TSW ENGINEERING UAB").number is None
    assert found.resolve("TSW Engineering SIA").number == "40103900010"
    assert (
        found.resolve("TPP Latvia ltd").number == "40103900024"
    )  # the registered name itself says ltd


def test_strict_resolution_refuses_a_name_shared_by_two_active_companies():
    found = index()
    assert found.resolve("TESTKOLONNA", strict=True).number == "40100000001"  # the twin is inactive
    assert found.resolve("PARAUGDROŠA", strict=True).reason == "ambiguous"


def test_agencies_are_found_by_nace_or_by_a_recruitment_name_without_another_business_line():
    found = index()
    assert found.agency_reason("40203900003") == "nace"
    assert found.agency_reason("40203900012") == "name"  # new registration, no code yet
    assert found.agency_reason("40003900011") is None


def test_legal_form_of_a_string_is_read_only_for_companies():
    assert names.stated_form("PARAUGDROŠA AAS") == "AS"
    assert names.stated_form("Testel2 SIA") == "SIA"
    assert names.stated_form("Paraugbank AS Latvijas filiāle") is None
    assert names.stated_form("Testel2") is None


def test_registration_numbers_are_read_from_text_once_each():
    text = (
        'SIA "X" (reģ. Nr. 40003900011), partneris LV40003900040 un 40003900011; tālrunis 26773833'
    )
    assert [n.number for n in names.registration_numbers(text)] == [
        "40003900011",
        "40003900040",
    ]
    assert names.stated_registration_number("Pvn lv 40003164") is None
    assert names.stated_registration_number("Reģ. 40003900011") == "40003900011"
    assert names.stated_registration_number("40003900011 un 40003900040") is None


def test_website_names_come_from_the_registrable_domain():
    assert names.web_label("https://www.tstb.lv/lv") == "tstb"
    assert (
        names.web_label("https://shop.paraugveikals.com.lv") is None
        or names.web_label("https://paraugveikals.lv") == "paraugveikals"
    )
    assert names.web_label("not a url") is None


def test_mentions_find_the_longest_names_with_their_evidence():
    found = index()
    text = 'Mūsu klients SIA "Testel2" meklē. Strādāsi Paraugpasts vai testel2 nodaļā. Testa banka piedāvā.'
    hits = names.mentions(text, found)
    keys = [(m.key, m.quoted, m.form, m.capitalised) for m in hits]
    assert ("testel2", True, True, True) in keys
    assert any(m.key == "paraugpasts" and m.capitalised and not m.quoted for m in hits)
    lower = [m for m in hits if m.start > text.index("testel2 nodaļā") - 1 and m.key == "testel2"]
    assert lower and not lower[0].capitalised  # written in lower case: not a name here
    assert json.dumps([m.key for m in hits])  # plain data


def test_a_reviewed_brand_alias_wins_and_needs_an_active_company():
    found = index()
    found.add_company(
        "40103900016", 'Akciju sabiedrība "Paraugu banka"', "Paraugu banka", True, "6419", "AS"
    )
    found.add_company("40103000001", 'SIA "Gone"', "Gone", False, "6419", "SIA")
    found.reviewed = {
        names.normalise_name("Paraugu Grupa"): "40103900016",
        names.normalise_name("Gone brand"): "40103000001",
    }
    assert found.resolve("Paraugu Grupa") == names.Resolution("40103900016", "reviewed", 1.0)
    assert found.resolve("Gone brand").number is None  # an inactive company is never the answer


def test_the_reviewed_alias_file_names_only_eleven_digit_numbers():

    data = json.loads(names.REVIEWED_ALIASES.read_text())
    assert data["aliases"] and all(
        len(a["number"]) == 11 and a["number"].isdigit() and a["name"] for a in data["aliases"]
    )
