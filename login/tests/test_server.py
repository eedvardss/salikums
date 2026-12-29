"""The service as Caddy sees it, over real connections."""

import http.client
import threading
from urllib.parse import urlencode

import pytest
from login import hashes, limits, sessions
from login.limits import Allowance, Limiter
from login.pages import load_designs
from login.passwords import with_new_key
from login.server import LARGEST_FORM, LoginServer

HOST = "atlas.example.com"
SITE = f"https://{HOST}"
OWNER = "the owner's password"
FROM_CADDY = {
    "Host": HOST,
    "X-Forwarded-Proto": "https",
    "X-Forwarded-For": "192.0.2.1",
    "X-Design": "original",
}


class Client:
    def __init__(self, server):
        self.server, self.port = server, server.server_address[1]

    def send(self, method, path, body=None, **headers):
        headers = FROM_CADDY | {name.replace("_", "-"): v for name, v in headers.items()}
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        response.text = response.read().decode("utf-8", "replace")
        connection.close()
        return response

    def check(self, wanted, **headers):
        return self.send("GET", "/check", X_Forwarded_Uri=wanted, **headers)

    def log_in(self, password=OWNER, page="/", **headers):
        form = urlencode({"password": password, "next": page})
        return self.send("POST", "/login", form, **{"Origin": SITE, **headers})


@pytest.fixture
def client(monkeypatch):
    names = {"owner": OWNER, "cv": "the password in the cv"}
    passwords = {n: with_new_key(n, hashes.new_hash(p)) for n, p in names.items()}
    monkeypatch.setattr(limits, "PER_ADDRESS", Allowance(4, 60))
    server = LoginServer(("127.0.0.1", 0), passwords, load_designs(), Limiter())
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield Client(server)
    server.shutdown()
    server.server_close()


def cookie_of(response):
    return response.headers["Set-Cookie"].split(";")[0]


def test_nothing_is_let_through_without_a_session(client):
    for path in ("/api/v1/companies", "/_next/static/x.js", "/brand/salikums.svg"):
        assert client.check(path).status == 401, path
    page = client.check("/company/123?tab=a")
    assert (page.status, page.headers["Location"]) == (303, "/login?next=/company/123%3Ftab%3Da")


def test_log_in_opens_the_page_asked_for(client):
    answer = client.log_in(page="/company/123?tab=a#top")
    assert (answer.status, answer.headers["Location"]) == (303, "/company/123?tab=a#top")
    cookie = cookie_of(answer)
    assert client.check("/api/v1/companies", Cookie=f"a=1; {cookie}").status == 204
    assert client.check("/", Cookie=cookie, Host="other.example.com").status == 303
    assert client.send("GET", "/login?next=/top", Cookie=cookie).headers["Location"] == "/top"


@pytest.mark.parametrize("page", ["https://evil.example/", "//evil.example", "/\\evil.example"])
def test_no_open_redirect(client, page):
    assert client.log_in(page=page).headers["Location"] == "/"
    form = client.send("GET", f"/login?{urlencode({'next': page})}").text
    assert "evil" not in form


def test_a_wrong_password_says_so_and_gives_no_session(client, capsys):
    answer = client.log_in("wrong", page='/top?q="><script>')
    assert answer.status == 401
    assert "Set-Cookie" not in answer.headers
    assert "Parole nav pareiza" in answer.text
    assert 'aria-invalid="true"' in answer.text
    assert "<script>" not in answer.text
    log = capsys.readouterr()
    assert "Refused a login from 192.0.2.1\n" in log.out
    assert "wrong" not in log.out + log.err


def test_too_many_tries_are_refused_even_with_the_right_password(client):
    assert [client.log_in("wrong").status for _ in range(5)] == [401] * 4 + [429]
    assert client.log_in().status == 429
    assert client.log_in(X_Forwarded_For="192.0.2.2").status == 303


def test_a_changed_or_removed_password_ends_its_sessions(client):
    cookies = {p: cookie_of(client.log_in(p)) for p in (OWNER, "the password in the cv")}
    del client.server.passwords["cv"]
    assert client.check("/", Cookie=cookies[OWNER]).status == 204
    assert client.check("/", Cookie=cookies["the password in the cv"]).status == 303
    client.server.passwords["owner"] = with_new_key("owner", hashes.new_hash(OWNER))
    assert client.check("/", Cookie=cookies[OWNER]).status == 303


def test_a_tampered_cookie_is_no_session(client):
    cookie = cookie_of(client.log_in("the password in the cv"))
    assert client.check("/", Cookie=cookie.replace("cv.", "owner.")).status == 303
    assert client.check("/", Cookie=cookie[:-1]).status == 303


@pytest.mark.parametrize(
    "origin", ["", "null", "https://evil.example", "https://other.example.com", f"http://{HOST}"]
)
def test_forms_from_other_sites_are_refused(client, origin):
    assert client.log_in(Origin=origin).status == 403
    assert client.send("POST", "/logout", "", Origin=origin).status == 403


def test_log_out_removes_the_cookie(client):
    answer = client.send("POST", "/logout", "", Origin=SITE)
    assert (answer.status, answer.headers["Location"]) == (303, "/login")
    assert answer.headers["Set-Cookie"].startswith(f"{sessions.COOKIE}=; Max-Age=0")
    assert client.send("GET", "/logout").status == 404


def test_a_planted_cookie_does_not_hide_the_real_one(client):
    cookie = cookie_of(client.log_in())
    assert client.check("/", Cookie=f"{sessions.COOKIE}=bad; {cookie}").status == 204


def test_waiting_too_long_costs_no_try(client):
    client.server.find_password = lambda _given: (_ for _ in ()).throw(TimeoutError)
    assert [client.log_in().status for _ in range(9)] == [429] * 9
    del client.server.find_password
    assert client.log_in().status == 303


def test_an_odd_address_is_just_closed(client):
    assert client.check("//[").status == 303
    assert client.check("//a[b/x.png").status == 401


def test_each_design_has_its_own_page(client):
    pages = {d: client.send("GET", "/login", X_Design=d).text for d in ("original", "darbgalds")}
    assert "latvia.svg" in pages["original"]
    assert "riga.svg" in pages["darbgalds"]
    for page in pages.values():
        assert "{{" not in page
        assert f'content="{SITE}/login/share.png"' in page
        assert 'name="robots" content="noindex' in page


def test_too_large_or_shapeless_forms_are_refused(client):
    # Only announced: the answer comes before any of it is read.
    too_large = client.send("POST", "/login", Origin=SITE, Content_Length=str(LARGEST_FORM + 1))
    assert too_large.status == 400
    assert client.send("POST", "/login", b"password=%ff\xff", Origin=SITE).status in (400, 401)
    assert client.send("POST", "/login", iter([b"password=x"]), Origin=SITE).status == 400


def test_a_body_nobody_asked_for_is_not_taken_for_another_request(client):
    answer = client.send("GET", "/check", "GET /check HTTP/1.1\r\n\r\n", X_Forwarded_Uri="/api/x")
    assert (answer.status, answer.headers["Connection"]) == (401, "close")
