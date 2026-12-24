"""Search text stays out of logs, and every outgoing fetcher identifies itself the same way."""

import importlib
import logging
import re
from pathlib import Path

import atlas.api  # noqa: F401  (installs the access-log filter)
from atlas.core import crawler, log_privacy

ACCESS_LINE = '%s - "%s %s HTTP/%s" %d'


def test_access_log_lines_lose_their_query_string(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.access")
    logger = logging.getLogger("uvicorn.access")
    logger.info(
        ACCESS_LINE,
        "127.0.0.1:5000",
        "GET",
        "/api/v1/people?q=Anna%20Testi%C5%86a&limit=20",
        "1.1",
        200,
    )
    logger.info(ACCESS_LINE, "127.0.0.1:5000", "GET", "/api/v1/health", "1.1", 200)
    messages = [record.getMessage() for record in caplog.records if record.name == "uvicorn.access"]
    assert messages == [
        '127.0.0.1:5000 - "GET /api/v1/people HTTP/1.1" 200',
        '127.0.0.1:5000 - "GET /api/v1/health HTTP/1.1" 200',
    ]
    assert "Testi" not in caplog.text


def test_filter_is_installed_once_and_ignores_other_records():
    log_privacy.install()
    log_privacy.install()
    filters = [
        f
        for f in logging.getLogger("uvicorn.access").filters
        if isinstance(f, log_privacy.StripQueryString)
    ]
    assert len(filters) == 1
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "plain %s", ("a?b",), None)
    assert log_privacy.StripQueryString().filter(record) and record.getMessage() == "plain a?b"


def test_user_agent_is_plain_until_a_contact_page_exists(monkeypatch):
    try:
        monkeypatch.delenv("ATLAS_CONTACT_URL", raising=False)
        assert importlib.reload(crawler).USER_AGENT == "Salikums/1.0"
        monkeypatch.setenv("ATLAS_CONTACT_URL", "https://example.test/about ")
        assert importlib.reload(crawler).USER_AGENT == "Salikums/1.0 (+https://example.test/about)"
    finally:
        monkeypatch.undo()
        importlib.reload(crawler)


def test_robots_rules_are_matched_on_the_product_token():
    from urllib.robotparser import RobotFileParser

    robots = RobotFileParser()
    robots.parse(["User-agent: Salikums", "Disallow: /private", "User-agent: *", "Allow: /"])
    assert not robots.can_fetch(crawler.USER_AGENT, "https://example.test/private/a")
    assert robots.can_fetch(crawler.USER_AGENT, "https://example.test/public")


def test_no_fetcher_sets_its_own_user_agent_string():
    literal = re.compile(r"""['"]User-Agent['"]\s*:\s*['"]""")
    offenders = [
        path.name
        for path in Path(crawler.__file__).parents[1].rglob("*.py")
        if literal.search(path.read_text())
    ]
    assert offenders == []
