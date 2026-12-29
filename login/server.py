"""The login service's web server. Only Caddy talks to it, on this computer."""

import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import addresses, pages, sessions
from .passwords import find_password

# A password and a long address fit easily.
LARGEST_FORM = 16 * 1024
# How long a visitor may wait for others whose passwords are being checked.
CHECK_PATIENCE = 10


class LoginServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, address, passwords, designs, limiter):
        super().__init__(address, Handler)
        self.passwords, self.designs, self.limiter = passwords, designs, limiter
        # One check at a time, so guessing can keep only one processor core busy.
        self.checking = threading.Lock()

    def find_password(self, given):
        """The matching entry or None; TimeoutError when too many others are waiting."""
        if not self.checking.acquire(timeout=CHECK_PATIENCE):
            raise TimeoutError
        try:
            return find_password(self.passwords, given)
        finally:
            self.checking.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    # Longer than Caddy keeps an unused connection, so it never sends a request to a closed one.
    timeout = 180
    server: LoginServer

    # What Caddy says about the visitor. It overwrites whatever the visitor sent under these names.

    @property
    def visitor(self):
        return self.headers["X-Forwarded-For"]

    @property
    def host(self):
        return self.headers.get("Host", "")

    @property
    def site(self):
        return f"{self.headers['X-Forwarded-Proto']}://{self.host}"

    @property
    def design(self):
        return self.server.designs[self.headers["X-Design"]]

    def signed_in(self):
        token = sessions.token_from("; ".join(self.headers.get_all("Cookie", [])))
        # Without the port: a browser's cookies do not know about ports either.
        return sessions.signed_in_as(token, self.server.passwords, urlsplit(self.site).hostname)

    # The addresses

    def do_GET(self):
        # A form belongs to a POST. Closing keeps an unread one from being taken for a request.
        if self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding"):
            self.close_connection = True
        path, _, query = self.path.partition("?")
        if path == "/check":
            self.check()
        elif path == "/login":
            self.show_login(parse_qs(query).get("next", ["/"])[0])
        elif path.startswith("/login/"):
            self.send_file(path.removeprefix("/login/"))
        else:
            self.answer(HTTPStatus.NOT_FOUND)

    do_HEAD = do_GET

    def do_POST(self):
        form = self.read_form()
        if form is None:
            self.answer(HTTPStatus.BAD_REQUEST)
        elif self.path == "/login":
            self.log_in(form)
        elif self.path == "/logout":
            self.log_out()
        else:
            self.answer(HTTPStatus.NOT_FOUND)

    def check(self):
        """Caddy asks this before every request to the websites; only a 2xx lets it through."""
        wanted = self.headers.get("X-Forwarded-Uri", "/")
        if self.signed_in():
            self.answer(HTTPStatus.NO_CONTENT)
        elif addresses.opens_a_page(wanted, self.headers):
            self.redirect(addresses.login_address(wanted))
        else:
            self.answer(HTTPStatus.UNAUTHORIZED)

    def show_login(self, wanted):
        page = addresses.page_on_this_site(wanted)
        if self.signed_in():
            self.redirect(page)
        else:
            self.send_page(HTTPStatus.OK, page)

    def log_in(self, form):
        page = addresses.page_on_this_site(form.get("next", ["/"])[0])
        given = form.get("password", [""])[0]
        if not self.sent_from_this_site():
            self.send_page(HTTPStatus.FORBIDDEN, page, pages.FAILED)
        elif not given:
            self.send_page(HTTPStatus.UNPROCESSABLE_ENTITY, page, pages.EMPTY)
        elif self.server.limiter.take(self.visitor):
            self.refuse(HTTPStatus.TOO_MANY_REQUESTS, page, pages.TOO_MANY)
        else:
            self.check_password(given, page)

    def check_password(self, given, page):
        try:
            password = self.server.find_password(given)
        except TimeoutError:
            self.send_page(HTTPStatus.TOO_MANY_REQUESTS, page, pages.TOO_MANY)
            return
        if not password:
            self.refuse(HTTPStatus.UNAUTHORIZED, page, pages.WRONG)
            return
        self.server.limiter.give_back(self.visitor)
        print(f"Signed in with the password '{password.name}'", flush=True)
        token = sessions.new_token(password, urlsplit(self.site).hostname)
        self.redirect(page, {"Set-Cookie": sessions.set_cookie(token)})

    def refuse(self, status, page, message):
        # fail2ban counts these lines.
        print(f"Refused a login from {self.visitor}", flush=True)
        self.send_page(status, page, message)

    def log_out(self):
        if not self.sent_from_this_site():
            self.answer(HTTPStatus.FORBIDDEN)
            return
        # The next person at this computer should not find the pages in the browser's memory.
        headers = {"Set-Cookie": sessions.clear_cookie(), "Clear-Site-Data": '"cache"'}
        self.redirect("/login", headers)

    def sent_from_this_site(self):
        """Browsers name the page a form was sent from; other sites cannot change that."""
        return self.headers.get("Origin", "").lower() == self.site.lower()

    # Reading and answering

    def read_form(self):
        length = self.headers.get("Content-Length", "")
        if not (length.isascii() and length.isdigit()) or int(length) > LARGEST_FORM:
            self.close_connection = True
            return None
        try:
            return parse_qs(self.rfile.read(int(length)).decode(), max_num_fields=10)
        except ValueError:
            return None

    def send_page(self, status, next_page, message=None):
        body = self.design.page(self.site, next_page, message).encode()
        self.answer(status, body, {"Content-Type": "text/html; charset=utf-8"})

    def send_file(self, name):
        if name not in self.design.files:
            self.answer(HTTPStatus.NOT_FOUND)
            return
        body, kind = self.design.files[name]
        headers = {"Content-Type": kind, "Cache-Control": "public, max-age=3600"}
        self.answer(HTTPStatus.OK, body, headers)

    def redirect(self, address, headers=None):
        self.answer(HTTPStatus.SEE_OTHER, headers={"Location": address, **(headers or {})})

    def answer(self, status, body=b"", headers=None):
        self.send_response_only(status)
        for name, value in {"Cache-Control": "no-store", **(headers or {})}.items():
            self.send_header(name, value)
        if status != HTTPStatus.NO_CONTENT:
            self.send_header("Content-Length", str(len(body)))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, *_args):
        """No request log: addresses can contain search text. Caddy keeps the visits."""
