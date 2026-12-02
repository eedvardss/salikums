import contextlib
import copy
import io
import json
import os
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from atlas import api, sanctions, sanctions_lists
from atlas.sanctions import (
    SanctionsSnapshotError,
    assess,
    canonical,
    company_subjects,
    entity_key,
    entry_keys,
    evidence,
    person_keys,
    publish_source,
    screen,
    validate,
)
from atlas.sanctions_download import check_url
from atlas.sanctions_entries import iso
from atlas.sanctions_lists import (
    entry,
    fetch_source,
    parse_eu,
    parse_fid,
    parse_ofac,
    parse_uk,
    parse_un,
    parse_ur,
)
from atlas.sanctions_matching import entry_view

# --- Normalisation ------------------------------------------------------------------


@pytest.mark.parametrize(
    "variants",
    [
        ("Dmitrijs", "Dmitriy", "Dmitri", "Dmitrij"),
        ("Sergejs", "Sergey", "Sergei", "Sergej"),
        ("Aleksejs", "Alexey", "Aleksei"),
        ("Mihails", "Mikhail"),
        ("Ivanovs", "Ivanov"),
        ("Jevgēņijs", "Yevgeniy"),
        ("Žukovs", "Zhukov"),
    ],
)
def test_latvian_and_english_transliterations_share_one_spelling(variants):
    from atlas.sanctions import fold_tokens

    assert len({canonical(fold_tokens(v)[0]) for v in variants}) == 1


def test_person_keys_ignore_order_diacritics_and_add_a_patronymic_free_key():
    assert (
        person_keys("Testovs Sergejs")
        == person_keys("Sergey TESTOV")
        == [("name_full", "p:sergej testov")]
    )
    keys = dict(person_keys("Sergey Viktorovich TESTOV"))
    assert keys == {
        "name_full": "p:sergej testov viktorovic",
        "name_core": "p:sergej testov",
    }
    assert person_keys("Madonna") == []  # a single token never matches a person
    assert person_keys("Сергей Иванов") == []  # non-Latin script is not matched


def test_entity_keys_drop_legal_forms_and_refuse_short_names():
    assert (
        entity_key('SIA "Testoptika"')
        == entity_key("TESTOPTIKA SIA")
        == "e:testoptika"
    )
    assert entity_key('Sabiedrība ar ierobežotu atbildību "RTS UG"') is None
    assert entity_key('AS "ABC"') is None


# --- Parsers ------------------------------------------------------------------------

EU_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<export xmlns="http://eu.europa.ec/fpi/fsd/export" generationDate="2026-09-22T20:01:34.799+02:00">
  <sanctionEntity designationDate="2022-02-28" unitedNationId="" euReferenceNumber="EU.1.1" logicalId="1">
    <regulation publicationDate="2022-02-28" numberTitle="2022/336 (OJ L58)" programme="UKR">
      <publicationUrl>https://eur-lex.europa.eu/x</publicationUrl>
    </regulation>
    <subjectType code="person" classificationCode="P"/>
    <nameAlias wholeName="&#1055;&#1105;&#1090;&#1088; &#1058;&#1077;&#1089;&#1090;&#1086;&#1074;" strong="true"/>
    <nameAlias wholeName="Petr Olegovich TESTOV" strong="true"/>
    <nameAlias wholeName="P. A." strong="false"/>
    <citizenship countryDescription="RUSSIAN FEDERATION"/>
    <birthdate birthdate="1957-05-14" year="1955"/>
    <address countryDescription="LATVIA"/>
  </sanctionEntity>
  <sanctionEntity euReferenceNumber="EU.2.2" logicalId="2">
    <regulation publicationDate="2023-01-01" numberTitle="2023/1" programme="BLR"/>
    <subjectType code="enterprise" classificationCode="E"/>
    <nameAlias wholeName="Testmash OAO" strong="true"/>
    <identification identificationTypeCode="regnumber" identificationTypeDescription="Registration Number"
        number="40103900020" countryIso2Code="LV"/>
    <identification identificationTypeCode="passport" number="X1" countryIso2Code="BY"/>
  </sanctionEntity>
</export>"""


@pytest.mark.parametrize(
    "written",
    ['LLC “Testattek”', 'SIA „Testattek”', 'OOO «Testattek»', 'Testattek – SIA', 'TESTATTEK® SIA'],
)
def test_typographic_quotes_dashes_and_symbols_do_not_remove_a_name_from_screening(written):
    # 118 EU entries were published only with such characters and had no match key at all.
    assert entity_key(written) == entity_key('SIA "Testattek"') == "e:testatek"


def test_a_dash_between_surnames_separates_them_and_other_scripts_still_have_no_key():
    assert person_keys("Ivan Testov–Paraugov") == person_keys("Ivan Testov-Paraugov")
    assert person_keys("Іван Тестов") == []


def test_eu_parser_prefers_latin_names_keeps_weak_aliases_apart_and_org_identifiers_only():
    entries, version = parse_eu(EU_XML)
    assert version.startswith("2026-09-22")
    person, company = entries
    assert person["id"] == "eu_fsf:EU.1.1" and person["name"] == "Petr Olegovich TESTOV"
    assert person["weak_aliases"] == ["P. A."] and person["birth_dates"] == [
        "1957-05-14"
    ]
    assert (
        person["listed_on"] == "2022-02-28"
        and person["legal_reference"] == "2022/336 (OJ L58)"
    )
    assert (
        person["details"]["countries"] == ["LATVIA"]
        and person["url"] == "https://eur-lex.europa.eu/x"
    )
    assert company["identifiers"] == [
        {"type": "Registration Number", "number": "40103900020", "country": "LV"}
    ]
    assert ("identifier", "r:40103900020", None) in entry_keys(company)
    assert not any(key == "p:a p" for _, key, _ in entry_keys(person))


UN_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<CONSOLIDATED_LIST dateGenerated="2026-10-08T23:00:06.496Z"><INDIVIDUALS><INDIVIDUAL>
  <DATAID>1</DATAID><FIRST_NAME>ERIK</FIRST_NAME><SECOND_NAME>PARAUGS</SECOND_NAME>
  <UN_LIST_TYPE>DRC</UN_LIST_TYPE><REFERENCE_NUMBER>CDi.901</REFERENCE_NUMBER><LISTED_ON>2012-12-31</LISTED_ON>
  <NATIONALITY><VALUE>Democratic Republic of the Congo</VALUE></NATIONALITY>
  <INDIVIDUAL_ALIAS><QUALITY>Low</QUALITY><ALIAS_NAME>Paraugs</ALIAS_NAME></INDIVIDUAL_ALIAS>
  <INDIVIDUAL_DATE_OF_BIRTH><TYPE_OF_DATE>EXACT</TYPE_OF_DATE><YEAR>1971</YEAR></INDIVIDUAL_DATE_OF_BIRTH>
</INDIVIDUAL></INDIVIDUALS><ENTITIES><ENTITY><DATAID>2</DATAID><FIRST_NAME>PDF</FIRST_NAME>
  <UN_LIST_TYPE>DRC</UN_LIST_TYPE><REFERENCE_NUMBER>CDe.901</REFERENCE_NUMBER>
  <ENTITY_ALIAS><QUALITY>Good</QUALITY><ALIAS_NAME>Paraugu Democratic Forces</ALIAS_NAME></ENTITY_ALIAS>
  <ENTITY_ADDRESS><COUNTRY>Uganda</COUNTRY></ENTITY_ADDRESS>
</ENTITY></ENTITIES></CONSOLIDATED_LIST>"""


def test_un_parser_reads_individuals_and_entities():
    entries, version = parse_un(UN_XML)
    person, organisation = entries
    assert version == "2026-10-08T23:00:06.496Z"
    assert (
        person["id"] == "un_sc:CDi.901"
        and person["name"] == "ERIK PARAUGS"
        and person["weak_aliases"] == ["Paraugs"]
    )
    assert person["birth_dates"] == ["1971"] and person["listed_on"] == "2012-12-31"
    assert organisation["aliases"] == ["Paraugu Democratic Forces"] and organisation[
        "details"
    ]["countries"] == ["Uganda"]


OFAC_XML = b"""<?xml version="1.0" standalone="yes"?>
<sdnList xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/XML">
  <publshInformation><Publish_Date>10/09/2026</Publish_Date></publshInformation>
  <sdnEntry><uid>43</uid><lastName>TESTOPTIKA SIA</lastName><sdnType>Entity</sdnType>
    <programList><program>RUSSIA-EO14024</program></programList>
    <idList><id><idType>Registration Number</idType><idNumber>40103900020</idNumber><idCountry>Latvia</idCountry></id>
      <id><idType>National ID No.</idType><idNumber>010101-12345</idNumber><idCountry>Latvia</idCountry></id></idList>
    <addressList><address><city>Riga</city><country>Latvia</country></address></addressList>
  </sdnEntry>
  <sdnEntry><uid>44</uid><firstName>Andris</firstName><lastName>TESTBERGS</lastName><sdnType>Individual</sdnType>
    <programList><program>GLOMAG</program></programList>
    <akaList><aka><category>weak</category><lastName>TESTBERGS</lastName></aka></akaList>
    <dateOfBirthList><dateOfBirthItem><dateOfBirth>12 Apr 1961</dateOfBirth></dateOfBirthItem></dateOfBirthList>
  </sdnEntry>
</sdnList>"""


def test_ofac_parser_uses_month_first_dates_and_drops_personal_ids():
    entries, version = parse_ofac("ofac_sdn", OFAC_XML)
    company, person = entries
    assert version == "2026-10-09"
    assert company["identifiers"] == [
        {"type": "Registration Number", "number": "40103900020", "country": "Latvia"}
    ]
    assert company["url"].endswith("id=43") and company["details"]["countries"] == [
        "Latvia"
    ]
    assert person["name"] == "Andris TESTBERGS" and person["birth_dates"] == [
        "1961-04-12"
    ]
    assert person["weak_aliases"] == ["TESTBERGS"] and person["aliases"] == []


UK_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<Designations><DateGenerated>08/10/2026</DateGenerated><Designation>
  <DateDesignated>21/11/2024</DateDesignated><UniqueID>GAC0901</UniqueID>
  <Names><Name><Name1>Andris</Name1><Name6>TESTBERGS</Name6><NameType>Primary Name</NameType></Name>
    <Name><Name6>A T</Name6><NameType>Alias</NameType><AliasStrength>Low quality a.k.a</AliasStrength></Name></Names>
  <RegimeName>The Global Anti-Corruption Sanctions Regulations 2021</RegimeName>
  <IndividualEntityShip>Individual</IndividualEntityShip><SanctionsImposed>Asset freeze</SanctionsImposed>
  <Addresses><Address><AddressCountry>Latvia</AddressCountry></Address></Addresses>
  <IndividualDetails><Individual><DOBs><DOB>12/04/1961</DOB></DOBs>
    <Nationalities><Nationality>Latvia</Nationality></Nationalities></Individual></IndividualDetails>
</Designation></Designations>"""


def test_uk_parser_reads_day_first_dates_and_regime():
    (person,), version = parse_uk(UK_XML)
    assert version == "2026-10-08" and person["id"] == "uk_fcdo:GAC0901"
    assert person["name"] == "Andris TESTBERGS" and person["weak_aliases"] == ["A L"]
    assert (
        person["birth_dates"] == ["1961-04-12"] and person["listed_on"] == "2024-11-21"
    )
    assert person["legal_reference"].startswith("The Global Anti-Corruption")


UR_CSV = '''id;registered_on;entity_type;name;birth_date;latvian_identity_number_masked;nationality;legal_form_code;legal_entity_registration_number;legal_entity_name;legal_entity_country;position;position_text_lv;position_text_en;sanctions_subject_legal_form_code;sanctions_subject_registration_number;sanctions_subject_name;list;list_text;program;entry_date;legal_base;legal_base_url
1;2024-12-09;NATURAL_PERSON;Andris Testbergs;1961-04-12;120461-*****;LV;;;;;BENEFICIAL_OWNER;Patiesais labuma guvējs;Beneficial owner;PUBLIC_LIMITED_COMPANY_AS;41203900001;"AS ""T.P.K.""";SDN_OFAC_SANCTIONS;OFAC SDN;GLOMAG;2019-12-09;Executive Order 13818;
2;2024-12-20;LEGAL_ENTITY;;;;;LIMITED_LIABILITY_COMPANY_SIA;40103900020;"SIA ""Testoptika""";LV;;;;;;;SDN_OFAC_SANCTIONS;OFAC SDN;RUSSIA-EO14024;2023-02-01;Executive Order 14024;
'''.encode()


def test_ur_rows_keep_the_link_and_birth_date_but_never_the_masked_code():
    (person, company), _ = parse_ur(UR_CSV)
    assert person["details"]["related_registration_number"] == "41203900001"
    assert person["birth_dates"] == ["1961-04-12"] and "260953" not in json.dumps(
        person
    )
    assert person["details"]["position"] == "Patiesais labuma guvējs" and person[
        "regimes"
    ] == ["GLOMAG"]
    keys = entry_keys(person)
    assert keys == [("register_link", "u:41203900001", None)]  # never matched by name
    assert ("identifier", "r:40103900020", None) in entry_keys(company)


def fid_workbook(rows, updated="09.10.2026."):
    import openpyxl

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(['1. Sankciju subjekts', '2. Nr.', '3. Valsts', '4. Veids', '5. Pamatojums', '6. Persona',
                  '7. Datums', '8. Akts', '9. Pārbaudīts', '10. Publicēts'])  # fmt: skip
    for row in rows:
        sheet.append(row)
    info = book.create_sheet("Informācija par datiem")
    info.append([f"Informācija tabulā pēdējo reizi atjaunota {updated}"])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_fid_subjects_identify_latvian_companies_and_people_by_birth_date():
    body = fid_workbook([
        ['Fonds "Testa Foundation"', 40008900006, 'Latvija', 'Līdzekļi', 'Kontrole', 'Petr Olegovich TESTOV',
         '28.02.2022.', '269/2014', 'Pārbaudīts', '17.04.2024.'],
        ['Petr Olegovich TESTOV', '14.05.1957.', 'Latvija, Krievija', 'Līdzekļi', 'Iekļauts', 'Petr Olegovich TESTOV',
         '28.02.2022.', '269/2014', 'Pārbaudīts', '17.04.2024.'],
        ['TESTRUN OPERATION LIMITED', 'HE 1234', 'Kipra', 'Līdzekļi', 'Kontrole', 'X', None, '269/2014', 'Nē', None],
    ])  # fmt: skip
    (fund, person, cypriot), version = parse_fid("subjects", body)
    assert version == "2026-10-09"
    assert fund["identifiers"] == [
        {"type": "Reģistrācijas numurs", "number": "40008900006", "country": "LV"}
    ]
    assert (
        fund["details"]["listed_name"] == "Petr Olegovich TESTOV"
        and fund["listed_on"] == "2022-02-28"
    )
    assert person["subject_type"] == "person" and person["birth_dates"] == [
        "1957-05-14"
    ]
    assert cypriot["identifiers"] == [] and cypriot["subject_type"] == "entity"
    assert not sanctions.latvian(
        entry_view({**cypriot, "source_key": "lv_fid", "listed_on": None})
    )


def test_fid_schema_change_fails_closed():
    import openpyxl

    book = openpyxl.Workbook()
    book.active.append(["Cits virsraksts"])
    buffer = io.BytesIO()
    book.save(buffer)
    with pytest.raises(ValueError, match="schema changed"):
        parse_fid("subjects", buffer.getvalue())


# --- Fetching -----------------------------------------------------------------------


def test_downloads_only_from_the_lists_own_hosts(tmp_path):
    def read(url, hosts):
        check_url(url, hosts)
        return OFAC_XML, "Fri, 09 Oct 2026 14:01:32 GMT"

    snapshot = fetch_source(
        "ofac_sdn",
        read=read,
        raw_root=tmp_path,
        acquired_at=datetime(2026, 10, 9, tzinfo=UTC),
    )
    assert (
        snapshot["source"]["entry_count"] == 2
        and snapshot["source"]["version"] == "2026-10-09"
    )
    assert snapshot["source"]["licence"].startswith("ASV valdības darbs")
    assert len(list((tmp_path / "ofac_sdn").iterdir())) == 1
    with pytest.raises(ValueError, match="Unexpected sanctions source host"):
        check_url(
            "https://example.com/SDN.XML", sanctions_lists.SOURCES["ofac_sdn"]["hosts"]
        )
    with pytest.raises(ValueError, match="Unexpected sanctions source host"):
        check_url(
            "http://sanctionslistservice.ofac.treas.gov/x",
            ("sanctionslistservice.ofac.treas.gov",),
        )


def test_data_gov_lv_lists_require_publisher_and_cc0(tmp_path):
    package = {
        "organization": {"name": "ur"},
        "license_id": "CC-BY-4.0",
        "resources": [],
    }

    def read(url, hosts):
        return json.dumps({"success": True, "result": package}).encode(), None

    with pytest.raises(ValueError, match="licence changed"):
        fetch_source("lv_ur", read=read, raw_root=tmp_path)
    package.update(license_id="CC0-1.0", organization={"name": "other"})
    with pytest.raises(ValueError, match="unexpected publisher"):
        fetch_source("lv_ur", read=read, raw_root=tmp_path)


# --- Evidence and visibility --------------------------------------------------------


def view(item, **changes):
    return entry_view({**item, "listed_on": None, **changes})


def person_subject(name, masked=None, nationality=None):
    records = {'beneficial_owners': [{'id': '1', 'forename': name.split()[0], 'surname': name.split()[1],
                                      'nationality': nationality}]}  # fmt: skip
    subjects = company_subjects(
        "40000000001", ["SIA X"], [], records, {("beneficial_owners", "1"): masked}
    )
    return subjects[-1]


LIST_PERSON = entry(
    "ofac_sdn", "44", "person", "Andris TESTBERGS", birth_dates=["1961-04-12"]
)


@pytest.mark.parametrize(
    ("masked", "expected", "shown"),
    [
        ("120461-*****", "birth_date_matches", True),
        ("120462-*****", "birth_date_differs", False),
        (
            "321234-*****",
            None,
            False,
        ),  # new-format code: no date, name alone is never shown
        (None, None, False),
    ],
)
def test_person_name_matches_need_a_matching_birth_date(masked, expected, shown):
    subject = person_subject("Andris Testbergs", masked)
    assert (
        subject["birth"] == (masked[:6] if expected else None)
        or masked == "120462-*****"
    )
    proof = evidence(subject, view(LIST_PERSON))
    assert proof == expected
    match = {
        "strength": "full_name",
        "evidence": proof,
        "matched_name": "Andris TESTBERGS",
    }
    assert assess(match, subject)[0] is shown


def test_a_published_birth_month_is_medium_evidence_and_a_patronymic_free_match_needs_the_full_date():
    subject = person_subject("Līga Testberga", "150777-*****")
    month = view(
        entry("uk_fcdo", "X", "person", "Liga TESTBERGA", birth_dates=["dd/07/1977"])
    )
    assert evidence(subject, month) == "birth_month_matches"
    assert assess(
        {"strength": "full_name", "evidence": "birth_month_matches"}, subject
    ) == (True, "medium")
    assert assess(
        {"strength": "partial_name", "evidence": "birth_month_matches"}, subject
    ) == (False, None)
    assert assess(
        {"strength": "partial_name", "evidence": "birth_date_matches"}, subject
    ) == (True, "medium")


def test_organisation_name_matches_need_a_latvian_entry_without_a_conflicting_number():
    company = company_subjects("40000000001", ['SIA "TESTOVIKTORIJA"'], [], {})[0]
    russian = view(
        entry(
            "ofac_sdn",
            "1",
            "entity",
            "OOO TESTOVIKTORIYA",
            details={"countries": ["Russia"]},
        )
    )
    assert evidence(company, russian) is None
    assert (
        assess(
            {
                "strength": "full_name",
                "evidence": None,
                "matched_name": "OOO TESTOVIKTORIYA",
            },
            company,
        )[0]
        is False
    )
    latvian = view(
        entry("lv_fid", "2", "entity", "SIA TESTOVIKTORIJA", nationalities=["Latvija"])
    )
    assert evidence(company, latvian) == "latvian_entry"
    other = view(entry('lv_fid', '3', 'entity', 'SIA TESTOVIKTORIJA', nationalities=['Latvija'],
                       identifiers=[{'type': 'Reģ. nr.', 'number': '40000000002', 'country': 'LV'}]))  # fmt: skip
    assert evidence(company, other) == "identifier_differs"


def test_foreign_role_holders_need_an_identical_name_with_legal_form():
    records = {'members': [{'id': '7', 'name': 'SAMPLE INTELLIGENCE GROUP LIMITED', 'entity_type': 'FOREIGN_ENTITY'},
                           {'id': '8', 'name': 'Iekšlietu ministrija', 'entity_type': 'FOREIGN_ENTITY'}]}  # fmt: skip
    limited, ministry = company_subjects("40000000001", ["SIA X"], [], records)[1:]
    match = {"strength": "full_name", "evidence": None}
    assert assess(
        {**match, "matched_name": "SAMPLE INTELLIGENCE GROUP LIMITED"}, limited
    ) == (True, "weak")
    assert assess({**match, "matched_name": "Sample Intelligence Group"}, limited) == (
        False,
        None,
    )
    assert assess({**match, "matched_name": "Iekšlietu ministrija"}, ministry) == (
        False,
        None,
    )


class Result(list):
    def mappings(self):
        return self


class Connection:
    def __init__(self, rows):
        self.rows, self.params = rows, None

    def execute(self, statement, params=None):
        self.params = params
        return Result(self.rows)


def key_row(item, kind, key, name=None):
    return {**item, "key": key, "kind": kind, "matched_name": name, "listed_on": None}


def test_screen_shows_confirmed_and_corroborated_matches_once_and_counts_the_rest():
    lv_ur = entry('lv_ur', '1', 'person', 'Andris Testbergs', birth_dates=['1961-04-12'],
                  details={'related_registration_number': '40000000001'})  # fmt: skip
    namesake = entry(
        "eu_fsf", "EU.9", "person", "Andris TESTBERGS", birth_dates=["1960-01-01"]
    )
    rows = [
        key_row(lv_ur, "register_link", "u:40000000001"),
        key_row(LIST_PERSON, "name_full", "p:andri testberg", "Andris TESTBERGS"),
        key_row(namesake, "name_full", "p:andri testberg", "Andris TESTBERGS"),
    ]
    subjects = company_subjects(
        '40000000001', ['SIA X'], [], {'officers': [{'id': '1', 'name': 'Testbergs Andris', 'entity_type': 'NATURAL_PERSON'}]},
        {('officers', '1'): '120461-*****'},
    )  # fmt: skip
    conn = Connection(rows)
    shown, hidden = screen(conn, subjects)
    assert (
        "u:40000000001" in conn.params["keys"]
        and "p:andri testberg" in conn.params["keys"]
    )
    assert [(m["strength"], m["level"], m["entry"]["id"]) for m in shown] == [
        ("register_link", "confirmed", "lv_ur:1"),
        ("full_name", "strong", "ofac_sdn:44"),
    ]
    assert hidden == 1
    assert shown[1]['subject'] == {
        'role': 'officers', 'role_label': 'Amatpersona', 'type': 'person', 'name': 'Testbergs Andris',
        'registration_number': None,
    }  # fmt: skip
    assert "260953" not in json.dumps(shown)


def test_company_only_mode_withholds_list_entries_about_natural_persons(monkeypatch):
    # The company's own UR link points at a sanctioned beneficial owner (a natural person).
    lv_ur = entry('lv_ur', '1', 'person', 'Andris Testbergs', birth_dates=['1961-04-12'], nationalities=['LV'],
                  details={'related_registration_number': '40000000001', 'position': 'Patiesais labuma guvējs'})
    firm = entry('ofac_sdn', '7', 'entity', 'SIA X', identifiers=[{'number': '40000000001', 'country': 'Latvia'}])
    rows = [key_row(lv_ur, 'register_link', 'u:40000000001'), key_row(firm, 'identifier', 'r:40000000001')]
    monkeypatch.setattr(sanctions, 'tables_available', lambda conn: True)
    monkeypatch.setattr(sanctions, 'load_inputs', lambda conn, numbers: {'40000000001': (['SIA X'], [], {}, {})})
    monkeypatch.setenv('ATLAS_PUBLIC_MODE', 'true')
    monkeypatch.setenv('ATLAS_PUBLIC_LAUNCH_APPROVED', 'true')
    monkeypatch.delenv('ATLAS_PERSON_PUBLICATION_APPROVED', raising=False)
    result = sanctions.screen_companies(Connection(rows), ['40000000001'])['40000000001']
    assert [m['entry']['id'] for m in result['matches']] == ['ofac_sdn:7']
    assert result['counts']['withheld'] == 1 and result['counts']['register_link'] == 0
    assert 'Testbergs' not in json.dumps(result) and '1953' not in json.dumps(result)
    monkeypatch.setenv('ATLAS_PERSON_PUBLICATION_APPROVED', 'true')
    approved = sanctions.screen_companies(Connection(rows), ['40000000001'])['40000000001']
    assert {m['entry']['id'] for m in approved['matches']} == {'ofac_sdn:7', 'lv_ur:1'}
    assert approved['counts']['withheld'] == 0


# --- Publication and API -------------------------------------------------------------


def snapshot_of(*entries):
    return {
        'source': {
            'source_key': 'ofac_sdn', 'title': 'OFAC SDN saraksts', 'short_title': 'OFAC SDN', 'publisher': 'OFAC',
            'list_url': 'https://ofac.treasury.gov', 'licence': 'Publiskais īpašums', 'licence_url': 'https://x',
            'version': '2026-10-09', 'source_published_at': datetime(2026, 10, 9, tzinfo=UTC),
            'acquired_at': datetime(2026, 10, 9, 20, tzinfo=UTC), 'sha256': 'a' * 64, 'byte_size': 10,
            'entry_count': len(entries), 'files': [],
        },
        'entries': list(entries),
    }  # fmt: skip


def test_validation_refuses_duplicates_foreign_namespaces_and_count_mismatches():
    item = entry("ofac_sdn", "1", "entity", "X")
    validate(snapshot_of(item))
    with pytest.raises(SanctionsSnapshotError, match="Duplicate"):
        validate(snapshot_of(item, item))
    with pytest.raises(SanctionsSnapshotError, match="namespace"):
        validate(snapshot_of(entry("eu_fsf", "1", "entity", "X")))
    broken = snapshot_of(item)
    broken["source"]["entry_count"] = 3
    with pytest.raises(SanctionsSnapshotError, match="count"):
        validate(broken)


def test_import_validates_a_snapshot_once(monkeypatch):
    from atlas import import_sanctions

    snapshot = snapshot_of(entry("ofac_sdn", "1", "entity", "X"))
    calls = []
    monkeypatch.setattr(import_sanctions, "fetch_source", lambda key: snapshot)
    monkeypatch.setattr(import_sanctions, "validate", lambda s: calls.append("validate"))
    monkeypatch.setattr(import_sanctions.psycopg, "connect", lambda url: contextlib.nullcontext())
    monkeypatch.setattr(import_sanctions, "publish_source", lambda conn, s, allow_drop: calls.append("publish"))
    assert import_sanctions.import_list("ofac_sdn", dry_run=True)["status"] == "validated"
    assert calls == ["validate"]
    calls.clear()
    # publish_source is the safety boundary and validates the snapshot itself.
    assert import_sanctions.import_list("ofac_sdn")["status"] == "imported"
    assert calls == ["publish"]


def test_dates_are_read_only_in_the_formats_a_list_states():
    assert iso("03/04/2024", ("%d/%m/%Y",)) == "2024-04-03"
    assert iso("03/04/2024", ("%m/%d/%Y",)) == "2024-03-04"
    assert iso("2024-04-03 00:00:00", ("%Y-%m-%d",)) == "2024-04-03"
    assert iso("03/04/2024", ("%Y-%m-%d",)) is None
    with pytest.raises(ValueError, match="Ambiguous"):
        iso("03/04/2024", ("%d/%m/%Y", "%m/%d/%Y"))
    with pytest.raises(TypeError):
        iso("2024-04-03")  # Every caller states its formats.


def test_ur_csv_without_nationality_fails_closed():
    header, *rows = UR_CSV.decode().splitlines()
    columns = header.split(";")
    index = columns.index("nationality")
    stripped = [";".join(c for i, c in enumerate(line.split(";")) if i != index) for line in (header, *rows)]
    with pytest.raises(ValueError, match="nationality"):
        parse_ur("\n".join(stripped).encode())


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    return TestClient(api.app)


def test_company_endpoint_validates_the_number_and_reports_missing_lists(
    monkeypatch, client
):
    assert client.get("/api/v1/companies/abc/sanctions").status_code == 422

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def execute(self, statement, params=None):
            sql = str(statement)

            class R:
                def first(self):
                    return (1,)

                def scalar(self):
                    return "to_regclass" not in sql

            return R()

    monkeypatch.setattr(
        sanctions, "engine", lambda: type("E", (), {"connect": lambda self: Conn()})()
    )
    body = client.get("/api/v1/companies/40000000001/sanctions").json()
    assert body["available"] is False and body["matches"] == [] and body["notes"]


THROWAWAY = os.environ.get("ATLAS_SANCTIONS_TEST_DATABASE_URL")


@pytest.mark.skipif(
    not THROWAWAY,
    reason="Set ATLAS_SANCTIONS_TEST_DATABASE_URL to a throwaway PostgreSQL",
)
def test_publication_replaces_one_list_atomically_and_keeps_the_last_good_version():
    import psycopg

    company = entry('ofac_sdn', '43', 'entity', 'TESTOPTIKA SIA',
                    identifiers=[{'type': 'Registration Number', 'number': '40103900020', 'country': 'Latvia'}])  # fmt: skip
    others = [
        entry("ofac_sdn", str(i), "entity", f"Company number {i} Ltd")
        for i in range(100, 104)
    ]
    with psycopg.connect(THROWAWAY) as conn:
        conn.execute("DROP SCHEMA IF EXISTS sanctions_test CASCADE")
        conn.execute("CREATE SCHEMA sanctions_test")
        conn.commit()
        try:
            first = publish_source(
                conn, snapshot_of(company, *others), schema="sanctions_test"
            )
            assert first["entries"] == 5 and first["keys"] >= 2
            # Losing over half of the entries keeps the previous version.
            with pytest.raises(SanctionsSnapshotError, match="previously published"):
                publish_source(conn, snapshot_of(company), schema="sanctions_test")
            keys = conn.execute(
                "SELECT count(*) FROM sanctions_test.sanctions_keys WHERE key='r:40103900020'"
            ).fetchone()
            assert keys == (1,)
            smaller = copy.deepcopy(snapshot_of(company))
            publish_source(conn, smaller, allow_drop=True, schema="sanctions_test")
            counts = conn.execute(
                "SELECT (SELECT count(*) FROM sanctions_test.sanctions_entries),"
                " (SELECT count(*) FROM sanctions_test.sanctions_source_snapshots)"
            ).fetchone()
            assert counts == (1, 2)
        finally:
            conn.rollback()
            conn.execute("DROP SCHEMA IF EXISTS sanctions_test CASCADE")
            conn.commit()
