"""Polite, safe HTTP for unknown company sites: public addresses only, robots rules, spacing."""

import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from ..core.crawler import USER_AGENT
from .page_evidence import Page, denied_host, origin

MAX_BYTES = 2_000_000


class FetchError(Exception):
    pass


FETCH_ERRORS = (OSError, ValueError, FetchError, http.client.HTTPException)
_CHALLENGE = re.compile(r"verify you are human|captcha|access denied|just a moment", re.IGNORECASE)


def _checked_url(url):
    """(split URL, port) of a plain web URL; anything else is refused."""
    parts = urlsplit(url)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.port not in (None, 80, 443)
    ):
        raise FetchError("unsafe_url")
    return parts, parts.port or (443 if parts.scheme == "https" else 80)


def _public_address(hostname, port):
    """One resolved address to connect to, IPv4 first; refused if any of them is not public."""
    addresses = list(
        dict.fromkeys(
            info[4][0] for info in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        )
    )
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise FetchError("non_public_address")
    addresses.sort(key=lambda a: ipaddress.ip_address(a).version)
    return addresses[0]


def _host_header(parts, port):
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    default_port = 443 if parts.scheme == "https" else 80
    return host if port == default_port else f"{host}:{port}"


def _get(parts, port, address):
    """(status, content type, redirect location, body) of one bounded GET to ``address``."""
    conn = http.client.HTTPConnection(parts.hostname, port, timeout=8)
    try:
        # Connect to the checked address, not to whatever the name resolves to next.
        sock = socket.create_connection((address, port), timeout=8)
        if parts.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
        conn.sock = sock
        conn.request(
            "GET",
            urlunsplit(("", "", parts.path or "/", parts.query, "")),
            headers={
                "Host": _host_header(parts, port),
                "User-Agent": USER_AGENT,
                "Accept": "text/html,image/*;q=0.8,*/*;q=0.1",
                "Accept-Encoding": "identity",
            },
        )
        response = conn.getresponse()
        status, mime = response.status, response.getheader("Content-Type", "")
        location = response.getheader("Location")
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise FetchError("response_too_large")
        return status, mime, location, data
    finally:
        conn.close()


def _decoded_html(data, mime):
    charset = re.search(r"charset=([\w-]+)", mime, re.IGNORECASE)
    try:
        return data.decode(charset.group(1) if charset else "utf-8", "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


class SafeFetcher:
    """Public-IP-pinned HTTP, bounded reads, robots checks and per-origin throttling."""

    page_class = Page

    def __init__(self):
        self.robots = {}
        self.robots_errors = {}
        self.locks = {}
        self.guard = threading.Lock()
        self.last = {}
        self.delays = {}

    def raw(self, url, redirects=0, robots_fetch=False):
        """(status, content type, body, final URL) of one GET, following permitted redirects."""
        parts, port = _checked_url(url)
        address = _public_address(parts.hostname, port)
        key = origin(url)
        with self.guard:
            lock = self.locks.setdefault(key, threading.Lock())
        with lock:
            time.sleep(max(0, self.delays.get(key, 1) - (time.monotonic() - self.last.get(key, 0))))
            self.last[key] = time.monotonic()
            status, mime, location, data = _get(parts, port, address)
        if status in (301, 302, 303, 307, 308) and location:
            target = urljoin(url, location)
            self._check_redirect(target, redirects, robots_fetch)
            return self.raw(target, redirects + 1, robots_fetch=robots_fetch)
        return status, mime, data, url

    def _check_redirect(self, target, redirects, robots_fetch):
        if redirects >= 4:
            raise FetchError("redirect_limit")
        if denied_host(target):
            raise FetchError("denied_host_redirect")
        # Re-check permission at every redirected target, including a different host.
        if not robots_fetch and not self.allowed(target):
            raise FetchError(
                self.robots_errors.get(origin(target), "robots_disallowed") + "_redirect"
            )

    def allowed(self, url):
        key = origin(url)
        with self.guard:
            rules = self.robots.get(key)
        if rules is None:
            try:
                rules = self._robots_rules(key)
            except FETCH_ERRORS as exc:
                rules = False
                self.robots_errors[key] = (
                    "robots_fetch_" + type(exc).__name__ + ": " + str(exc)[:100]
                )
            with self.guard:
                self.robots[key] = rules
        return rules if isinstance(rules, bool) else rules.can_fetch(USER_AGENT, url)

    def _robots_rules(self, key):
        """Parsed robots rules of an origin, or True/False when all of it is open/closed."""
        status, _, data, _ = self.raw(key + "/robots.txt", robots_fetch=True)
        if status in (404, 410):
            return True
        if status != 200:
            self.robots_errors[key] = f"robots_http_{status}"
            return False
        if data.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            # The site answers /robots.txt with an ordinary page (often its home page):
            # RFC 9309 ignores lines that are not rules, so there are none to obey.
            # Default per-site spacing still applies.
            return True
        rules = RobotFileParser()
        rules.parse(data.decode("utf-8", "replace").splitlines())
        delay = rules.crawl_delay(USER_AGENT) or 1
        rate = rules.request_rate(USER_AGENT)
        if rate and rate.requests:
            delay = max(delay, rate.seconds / rate.requests)
        if delay > 10:
            self.robots_errors[key] = "robots_crawl_delay_exceeds_budget"
            return False
        self.delays[key] = max(1, delay)
        return rules

    def page(self, url):
        if not self.allowed(url):
            raise FetchError(self.robots_errors.get(origin(url), "robots_disallowed"))
        status, mime, data, final = self.raw(url)
        if status != 200:
            raise FetchError(f"http_{status}")
        if "html" not in mime.lower():
            raise FetchError("not_html")
        html = _decoded_html(data, mime)
        if len(html) < 50000 and _CHALLENGE.search(html[:15000]):
            raise FetchError("challenge_or_denied")
        return self.page_class(html, final)
