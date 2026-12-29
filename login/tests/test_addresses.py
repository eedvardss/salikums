import pytest
from login.addresses import login_address, opens_a_page, page_on_this_site


@pytest.mark.parametrize(
    "address",
    ["/", "/company/123?tab=a&x=%C4%81#people", "/map?z=1.5&c=[1,2]", "/top?q=a+b", "/loginas"],
)
def test_own_pages_stay_as_they_are(address):
    assert page_on_this_site(address) == address


@pytest.mark.parametrize(
    "address",
    [
        "",
        "company",
        "https://evil.example",
        "//evil.example",
        "///evil.example",
        "/\\evil.example",
        "\\\\evil.example",
        "/\t/evil.example",
        "/a\r\nSet-Cookie: x=1",
        " //evil.example",
        "javascript:alert(1)",
        "/login",
        "/LOGIN/?next=/x",
        "/logout",
        "/" + "a" * 5000,
    ],
)
def test_anything_else_becomes_the_home_page(address):
    assert page_on_this_site(address) == "/"


def test_the_login_page_remembers_where_to_go():
    assert login_address("/") == "/login"
    assert login_address("/top?q=a&b=c") == "/login?next=/top%3Fq%3Da%26b%3Dc"
    assert login_address("//evil.example") == "/login"


@pytest.mark.parametrize(
    ("path", "headers", "page"),
    [
        ("/company/123", {}, True),
        ("/company/123?q=a.b", {}, True),
        ("/anything.png", {"Sec-Fetch-Dest": "document"}, True),
        ("/company/123", {"Sec-Fetch-Dest": "empty"}, False),
        ("/brand/salikums.svg", {}, False),
        ("/api/v1/health", {}, False),
        ("/_next/data/x", {}, False),
    ],
)
def test_only_people_opening_pages_are_sent_to_the_login(path, headers, page):
    assert opens_a_page(path, headers) is page
