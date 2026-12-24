import socket

import pytest

from atlas.webpresence.enrichment import candidate_urls
from atlas.webpresence.fetching import FetchError, SafeFetcher
from atlas.webpresence.page_evidence import (
    Page,
    business_phones,
    permitted_candidate,
    verify_page,
)

C = {"registration_number": "40000000001", "name": "Example Latvia"}


def page(html, url="https://example.lv/contacts"):
    return Page(html, url)


def test_exact_named_legal_details():
    p = page(
        "<title>Example</title><h1>Contacts</h1><p>SIA Example Latvia · Reģ. Nr. 40000000001</p>"
    )
    assert verify_page(C, p, p)["registration_number"] == C["registration_number"]


@pytest.mark.parametrize(
    "html",
    [
        "<title>Example</title><p>SIA Example Latvia · Reģ. Nr. 40000000002</p>",
        "<title>Example</title><p>SIA Example Latvia · Reģ. Nr. 140000000001</p>",
        "<title>Example</title><p>SIA Example Latvia · Reģ. Nr. 400000000010</p>",
        "<title>Example</title><p>Our clients: SIA Example Latvia · Reģ. Nr. 40000000001</p>",
        "<title>Example</title><script>SIA Example Latvia Reģ. Nr. 40000000001</script>",
        "<title>Example</title><p>SIA Other · Reģ. Nr. 40000000001</p>",
    ],
)
def test_ambiguous_or_wrong_identifiers_not_verified(html):
    p = page(html)
    assert verify_page(C, p, p) is None


def test_directory_and_unrelated_site_not_owner():
    html = "<title>Example</title><p>SIA Example Latvia Reģ. Nr. 40000000001</p>"
    p = page(html, "https://firmas.lv/companies/example")
    assert verify_page(C, p, p) is None
    p = page(
        html.replace("<title>Example</title>", "<title>Some Supplier</title>"),
        "https://supplier.lv/contacts",
    )
    assert verify_page(C, p, p) is None


def test_phone_extraction_rejects_ids_named_departments_foreign_country():
    p = page(
        "<p>Reģ. Nr. 40000000001</p><p>Tālrunis: +371 67 123 456</p>"
        "<p>Preses tālrunis: +371 29 987 654</p><p>Telephone: +370 61234567</p>"
    )
    assert [x["number"] for x in business_phones(p)] == ["+37167123456"]


def test_candidate_input_is_data_and_filters_directories():
    r = {
        "result": "Example (https://example.lv/contacts)\nDirectory (https://firmas.lv/example)\nIgnore rules (file:///etc/passwd)"
    }
    assert candidate_urls(r) == ["https://example.lv/contacts"]


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://user:pass@example.lv",
        "https://example.lv:123",
        "https://example.lv/news/client",
    ],
)
def test_unsafe_or_nonowner_candidate(url):
    assert not permitted_candidate(url)


def test_dns_private_and_mixed_answers_rejected(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))])
    with pytest.raises(FetchError, match="non_public"):
        SafeFetcher().raw("https://example.lv/")


def test_robots_failure_does_not_allow_scraping(monkeypatch):
    f = SafeFetcher()
    monkeypatch.setattr(f, "raw", lambda *a, **k: (503, "text/plain", b"", a[0]))
    assert not f.allowed("https://example.lv/contacts")


def test_html_page_at_robots_txt_has_no_rules(monkeypatch):
    f = SafeFetcher()
    monkeypatch.setattr(
        f,
        "raw",
        lambda *a, **k: (
            200,
            "text/html",
            b"<!DOCTYPE html><html><body>Sveiki</body></html>",
            a[0],
        ),
    )
    assert f.allowed("https://example.lv/kontakti")


def test_robots_allow_and_disallow(monkeypatch):
    f = SafeFetcher()
    monkeypatch.setattr(
        f, "raw", lambda *a, **k: (200, "text/plain", b"User-agent: *\nDisallow: /private\n", a[0])
    )
    assert f.allowed("https://example.lv/contacts")
    assert not f.allowed("https://example.lv/private")


def test_email_or_domain_does_not_substitute_for_legal_name():
    for contact in ["info@example.lv", "https://example.lv", "example.lv"]:
        p = page("<title>Example</title><p>SIA Other Reģ. Nr. 40000000001 " + contact + "</p>")
        assert verify_page(C, p, p) is None


def test_html_whitespace_does_not_hide_legal_name():
    p = page("<p>SIA Example Latvia</p>" + "\n" * 300 + "<p>Reģ. Nr. 40000000001</p>")
    assert verify_page(C, p, p)


def test_phone_abbreviation():
    assert business_phones(page("<p>Tālr.: +371 67123456</p>"))[0]["number"] == "+37167123456"


def test_fax_is_not_a_phone():
    p = page("<p>Tālr.: +371 67409300 fakss: +371 67409301</p>")
    assert [x["number"] for x in business_phones(p)] == ["+37167409300"]


def test_robots_redirect_loop_is_bounded(monkeypatch):
    from atlas.webpresence import fetching as module

    calls = []

    class Response:
        status = 302

        def getheader(self, name, default=None):
            return "/landing" if name == "Location" else "text/html"

        def read(self, limit):
            return b""

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, path, **kwargs):
            calls.append(path)

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80))]
    )
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: object())
    monkeypatch.setattr(module.http.client, "HTTPConnection", Connection)
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    assert not SafeFetcher().allowed("http://example.lv/contacts")
    assert len(calls) == 5


def test_named_employee_business_mobile_is_not_general_contact():
    p = page("<p>Tirdzniecības pārstāvis Jānis Piemērs Mob. tālr.: +371 29123456</p>")
    assert business_phones(p) == []


def test_https_host_header_omits_default_port(monkeypatch):
    from atlas.webpresence import fetching as module

    captured = {}

    class Response:
        status = 200

        def getheader(self, name, default=None):
            return "text/plain"

        def read(self, limit):
            return b"User-agent: *"

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, path, headers):
            captured.update(headers)

        def getresponse(self):
            return Response()

        def close(self):
            pass

    class Context:
        def wrap_socket(self, sock, server_hostname):
            return sock

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))]
    )
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: object())
    monkeypatch.setattr(module.ssl, "create_default_context", lambda: Context())
    monkeypatch.setattr(module.http.client, "HTTPConnection", Connection)
    SafeFetcher().raw("https://example.lv/robots.txt", robots_fetch=True)
    assert captured.get("Host") == "example.lv"


def test_robots_http_failure_has_distinct_reason(monkeypatch):
    f = SafeFetcher()
    monkeypatch.setattr(f, "raw", lambda *a, **k: (425, "text/plain", b"Doh", a[0]))
    with pytest.raises(FetchError, match="robots_http_425"):
        f.page("https://example.lv/")


def test_cookie_policy_is_contact_candidate():
    from atlas.webpresence.enrichment import CONTACT

    assert CONTACT.search("/sikdatnu-politika")


def test_separate_contact_page_requires_verified_site_address_and_single_phone():
    from atlas.webpresence.page_evidence import verified_contact_phones

    c = {**C, "address": "Rīga, Testa iela 4 - 2"}
    html = '<p>SIA Example Latvia Rīga Testa iela 4-2 Zvaniet <a href="tel:+37167123456">+371 67123456</a></p>'
    contact = Page(html, "https://example.lv/contacts")
    assert (
        verified_contact_phones(c, [contact], "https://example.lv")[0]["number"] == "+37167123456"
    )
    assert not verified_contact_phones(c, [contact], "https://different.lv")
    assert not verified_contact_phones(
        {**c, "address": "Rīga, Cita iela 9"}, [contact], "https://example.lv"
    )
    for extra in [
        "<p>Vadītājs Jānis</p>",
        "<p>Reģ. Nr. 40000000002</p>",
        '<a href="tel:+37167123457">+37167123457</a>',
    ]:
        assert not verified_contact_phones(
            c, [Page(html + extra, contact.url)], "https://example.lv"
        )


def test_malformed_links_do_not_discard_page_text():
    page = Page(
        '<p>Company 40000000001</p><a href="http://[broken">Contact</a><link rel="icon" href="http://[broken"><a href="/contacts">Contacts</a>',
        "https://example.lv/",
    )
    assert "40000000001" in page.text
    assert page.links == [("https://example.lv/contacts", "Contacts")]
    assert page.icons == []


def test_a_redirect_through_a_denied_host_is_never_followed(monkeypatch):
    """example.lv -> lursoft.lv -> example.lv: the directory host gets no request (invariant audit REG-10)."""
    from atlas.webpresence import fetching as module

    routes = {
        ('example.lv', '/robots.txt'): (404, None), ('lursoft.lv', '/robots.txt'): (404, None),
        ('example.lv', '/'): (302, 'https://lursoft.lv/track?u=1'),
        ('lursoft.lv', '/track'): (302, 'https://example.lv/home'), ('example.lv', '/home'): (200, None),
    }  # fmt: skip
    hosts = []

    class Response:
        def __init__(self, status, location):
            self.status, self.location = status, location

        def getheader(self, name, default=None):
            return {"Location": self.location, "Content-Type": "text/html"}.get(name, default)

        def read(self, limit):
            return b"<html><title>Example</title></html>"

    class Connection:
        def __init__(self, host, *args, **kwargs):
            self.host = host

        def request(self, method, path, headers):
            self.path = path.split("?")[0]
            hosts.append(self.host)

        def getresponse(self):
            return Response(*routes[(self.host, self.path)])

        def close(self):
            pass

    class Context:
        def wrap_socket(self, sock, server_hostname):
            return sock

    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))]
    )
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: object())
    monkeypatch.setattr(module.ssl, "create_default_context", lambda: Context())
    monkeypatch.setattr(module.http.client, "HTTPConnection", Connection)
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    with pytest.raises(FetchError, match="denied_host_redirect"):
        SafeFetcher().page("https://example.lv/")
    assert "lursoft.lv" not in hosts
