import json

import pytest

from atlas.persons.professional_importer import COLUMNS
from atlas.persons.regulated_professional_sources import (
    HEADERS,
    HumanVerificationRequired,
    SourceUnavailable,
    VIDCompanyLookup,
    corporate_number,
    medical_register_access,
    parse_vid_company,
)

NUMBER = "40103900008"
FORM = '<form action="/LAGR/Data"></form><script>var JPVIDPDBPageName = "LAGRJP";</script>'


def company_html(name="ANNA MARĪJA PARAUGLIEPA", number=NUMBER, licence="AGL0000013"):
    row = (name, licence, "Spēkā", "12.07.2021", "13.07.2021", "12.07.2031", "ignored reason")
    return (
        "<table><tr><td>Nosaukums</td><td>Testa sabiedrība</td></tr>"
        f"<tr><td>Reģistrācijas kods</td><td>{number}</td></tr></table><table>"
        "<tr>"
        + "".join(f"<th>{h}</th>" for h in HEADERS)
        + "</tr><tr>"
        + "".join(f"<td>{v}</td>" for v in row)
        + "</tr></table>"
        "<table><tr><td>Polises Nr.</td><td>PRIVATE_POLICY</td></tr></table>"
        "<p>Informācija atjaunota: 23.09.2026 01:01:18</p>"
    )


def test_normalizes_role_but_not_licence_as_person_credential():
    result = parse_vid_company(company_html(), NUMBER)
    assert result["status"] == "found"
    snapshot = result["snapshot"]
    assert set(snapshot) == set(COLUMNS)
    (profile,) = snapshot["professional_profiles"]
    assert profile["name"] == "Anna Marīja Paraugliepa"
    assert profile["given_name"] == profile["surname"] == ""  # no guessed boundary
    assert profile["reference"].startswith("vid:accountant:40103900008:")
    assert profile["issued_on"] is profile["ended_on"] is profile["status"] is None
    assert snapshot["professional_credentials"] == []
    (affiliation,) = snapshot["professional_affiliations"]
    assert affiliation["company_registration_number"] == NUMBER
    assert affiliation["started_on"] is affiliation["ended_on"] is None
    assert snapshot["professional_sources"][0]["source_slug"] == "vid_40103900008_accountants"
    assert result["provider_licenses"][0]["licence_number"] == "AGL0000013"
    assert result["provider_licenses"][0]["expires_on"].isoformat() == "2031-07-12"
    output = json.dumps(result, default=str)
    assert "PRIVATE_POLICY" not in output and "ignored reason" not in output


def test_identity_scoped_to_company_and_name_not_provider_licence():
    first = parse_vid_company(company_html("ANNA PARAUGLIEPA"), NUMBER)
    replacement = parse_vid_company(company_html("ILZE TESTIŅA"), NUMBER)
    same_person_new_licence = parse_vid_company(
        company_html("ANNA PARAUGLIEPA", licence="AGL9999"), NUMBER
    )
    other_company = parse_vid_company(
        company_html("ANNA PARAUGLIEPA", "40000000001"), "40000000001"
    )
    ref = lambda r: r["snapshot"]["professional_profiles"][0]["reference"]
    assert ref(first) != ref(replacement)
    assert ref(first) == ref(same_person_new_licence)
    assert ref(first) != ref(other_company)


@pytest.mark.parametrize(
    "number",
    ["01010112345", "32010112345", "010101-12345", "LV40103900008", "40103900008 OR 1=1", None],
)
def test_refuses_noncorporate_queries(number):
    with pytest.raises(ValueError):
        corporate_number(number)


def test_wrong_company_unknown_schema_and_private_identifier_fail_closed():
    for html in (
        company_html(number="40000000001"),
        "<p>server error</p>",
        company_html("01010112345"),
        company_html().replace("Vārds, uzvārds", "Changed header"),
    ):
        with pytest.raises(SourceUnavailable):
            parse_vid_company(html, NUMBER)
    with pytest.raises(HumanVerificationRequired):
        parse_vid_company("check_code|Lūdzu ievadiet kodu", NUMBER)


def test_not_found_is_distinct_from_unknown_or_unavailable():
    message = (
        "<p>Ārpakalpojuma grāmatvedim nav izsniegta licence ārpakalpojuma grāmatveža darbībai</p>"
    )
    assert parse_vid_company(message, NUMBER)["status"] == "not_found"
    with pytest.raises(SourceUnavailable):
        parse_vid_company("<p>Nav savienojuma</p>", NUMBER)


def test_human_verification_stops_before_post_and_is_cached():
    calls = []

    def transport(path, fields):
        calls.append((path, fields))
        return FORM if path == "LAGR" else "true"

    lookup = VIDCompanyLookup(transport=transport)
    result = lookup.lookup(NUMBER)
    assert result["status"] == "human_verification_required"
    assert result["snapshot"] is None
    assert lookup.lookup(NUMBER) == result
    assert len(calls) == 2


def test_company_lookup_success_cache_throttle_and_no_private_search_fields():
    calls = []

    def transport(path, fields):
        calls.append((path, fields))
        if path == "LAGR":
            return FORM
        if path.startswith("ReqCode"):
            return "false"
        assert fields["IsPhysicalPerson"] == "false"
        assert fields["Name"] == fields["Surname"] == ""
        return company_html()

    lookup = VIDCompanyLookup(transport=transport, clock=lambda: 1)
    assert lookup.lookup(NUMBER)["status"] == "found"
    assert lookup.lookup(NUMBER)["status"] == "found"
    assert len(calls) == 3
    assert lookup.lookup("40000000001")["status"] == "rate_limited"


def test_unknown_challenge_response_does_not_trigger_search():
    calls = []

    def transport(path, fields):
        calls.append(path)
        return FORM if path == "LAGR" else "<html>error</html>"

    result = VIDCompanyLookup(transport=transport).lookup(NUMBER)
    assert result["status"] == "unavailable"
    assert result["snapshot"] is None
    assert len(calls) == 2


def test_vi_is_manual_capability_not_empty_dataset():
    result = medical_register_access()
    assert result["status"] == "manual_lookup_required"
    assert result["snapshot"] is None
    assert result["source_url"] == "https://registri.vi.gov.lv/apd"
