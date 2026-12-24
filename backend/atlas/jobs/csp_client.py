"""Client for the CSP "Human Capital" MCP server: request pacing, retries and read-only SQL queries.

The server allows 100 requests per 15 minutes per IP (see ``csp_vacancies`` for the source itself).
"""

import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..core.crawler import USER_AGENT
from ..core.paths import RUNTIME

ENDPOINT = "https://mcp-hc.stat.gov.lv/mcp"
RUNTIME_DIR = RUNTIME / "csp-vacancies"

WINDOW = 15 * 60
REQUEST_BUDGET = (
    90  # of the 100 requests per window the server allows, as headroom for other callers
)
MIN_INTERVAL = (
    10  # seconds between two requests: a gentle pace, well under the limit even for a first pull
)
MAX_ATTEMPTS = 6


class CspError(RuntimeError):
    """The CSP endpoint is unavailable, refused a query or answered with something unexpected."""


class RateLimiter:
    """At most ``limit`` requests per sliding ``window`` and ``min_interval`` seconds apart; the log survives restarts."""

    def __init__(
        self,
        limit=REQUEST_BUDGET,
        window=WINDOW,
        path=None,
        clock=time.time,
        sleep=time.sleep,
        min_interval=0,
    ):
        self.limit, self.window, self.path, self.min_interval = limit, window, path, min_interval
        self.clock, self.sleep = clock, sleep
        self.sent = []

    def _load(self):
        if self.path is not None and self.path.exists():
            try:
                self.sent = [float(t) for t in json.loads(self.path.read_text())]
            except (ValueError, OSError):
                self.sent = []

    def _save(self):
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.sent))

    def wait(self):
        """Block until a request fits in the window, then record it."""
        self._load()
        while True:
            now = self.clock()
            self.sent = [t for t in self.sent if now - t < self.window]
            if len(self.sent) < self.limit:
                break
            self.sleep(max(self.sent[0] + self.window - now, 0) + 1)
        pause = (self.sent[-1] + self.min_interval - self.clock()) if self.sent else 0
        if pause > 0:
            self.sleep(pause)
        self.sent.append(self.clock())
        self._save()

    def penalise(self):
        """The server refused a request: treat the window as full until it has fully passed."""
        self._load()
        now = self.clock()
        self.sent = [now] * self.limit
        self._save()


def _reply_message(text, kind):
    """The JSON-RPC message of a reply: plain JSON, or the last message of an event stream."""
    if "event-stream" in kind:
        messages = [json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:")]
        if not messages:
            raise CspError("Empty event stream from CSP")
        return messages[-1]
    return json.loads(text)


class HumanCapitalClient:
    """Minimal MCP JSON-RPC client over Streamable HTTP: initialize, tools/call execute_sql."""

    def __init__(self, limiter=None, opener=urlopen, sleep=time.sleep, endpoint=ENDPOINT):
        self.limiter = limiter or RateLimiter(
            path=RUNTIME_DIR / "requests.json", min_interval=MIN_INTERVAL
        )
        self.opener, self.sleep, self.endpoint = opener, sleep, endpoint
        self.session = None
        self.counter = 0
        self.requests = 0

    def _headers(self):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": USER_AGENT,
        }
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        return headers

    def _exchange(self, data, headers):
        """One request: (reply text, content type); keeps the session the server assigns."""
        with self.opener(
            Request(self.endpoint, data=data, headers=headers), timeout=180
        ) as response:
            self.session = response.headers.get("Mcp-Session-Id") or self.session
            return response.read().decode("utf-8"), response.headers.get("Content-Type", "")

    def _back_off(self, delay):
        """Sleep for ``delay`` seconds; the next delay doubles, up to five minutes."""
        self.sleep(delay)
        return min(delay * 2, 300)

    def _after_http_error(self, error, delay):
        """Wait as the refusal asks and return the next back-off delay; other errors are final."""
        if error.code == 429:
            retry = error.headers.get("Retry-After") if error.headers else None
            if retry and retry.isdigit():
                self.sleep(int(retry))
            else:
                self.limiter.penalise()  # unknown reset: wait out a whole window
            return delay
        if error.code >= 500 or error.code in (408, 425):
            return self._back_off(delay)
        raise CspError(f"CSP endpoint answered HTTP {error.code}") from None

    def _send(self, data):
        """(reply text, content type), retrying rate limits, server errors and network failures."""
        delay = 5
        for _ in range(MAX_ATTEMPTS):
            self.limiter.wait()
            self.requests += 1
            try:
                # Built per attempt so a retry carries the session the server assigned most recently.
                return self._exchange(data, self._headers())
            except HTTPError as error:
                delay = self._after_http_error(error, delay)
            except (URLError, TimeoutError, OSError):
                delay = self._back_off(delay)
        raise CspError("CSP endpoint did not answer after retries")

    def _post(self, body, notification=False):
        text, kind = self._send(json.dumps(body).encode())
        if notification or not text.strip():
            return None
        return _reply_message(text, kind)

    def _rpc(self, method, params=None):
        self.counter += 1
        body = {"jsonrpc": "2.0", "id": self.counter, "method": method}
        if params is not None:
            body["params"] = params
        reply = self._post(body)
        if not isinstance(reply, dict) or "error" in reply:
            raise CspError(f"CSP {method} failed")
        return reply.get("result")

    def initialize(self):
        self._rpc(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "salikums-atlas", "version": "1.0"},
            },
        )
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, notification=True)

    def sql(self, query):
        """Rows (dicts) of one read-only query."""
        result = self._rpc("tools/call", {"name": "execute_sql", "arguments": {"sql": query}})
        text = "".join(part.get("text", "") for part in result.get("content", []))
        if result.get("isError"):
            raise CspError(f"CSP rejected the query: {text[:200]}")
        try:
            payload = json.loads(text)
        except ValueError:
            raise CspError("CSP returned a result that is not JSON") from None
        rows = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise CspError("CSP result has no data rows")
        return rows
