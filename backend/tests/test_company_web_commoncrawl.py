import io
from urllib.error import HTTPError

import pytest

pytest.importorskip("warcio", reason="Optional company-web dependency is not installed")

from warcio.statusandheaders import StatusAndHeaders
from warcio.warcwriter import WARCWriter

from atlas.webpresence import commoncrawl as cc


def warc(url, html):
    buffer = io.BytesIO()
    writer = WARCWriter(buffer, gzip=True)
    record = writer.create_warc_record(
        url,
        "response",
        payload=io.BytesIO(html.encode()),
        http_headers=StatusAndHeaders(
            "200 OK", [("Content-Type", "text/html; charset=UTF-8")], protocol="HTTP/1.1"
        ),
    )
    writer.write_record(record)
    return buffer.getvalue()


def test_lv_blocks_includes_lower_boundary_not_unrelated_blocks():
    data = "lt,z)/ 1\tf.gz\t0\t10\t1\nlux,z)/ 1\tf.gz\t10\t10\t2\nlv,a)/ 1\tf.gz\t20\t10\t3\nlv,z)/ 1\tf.gz\t30\t10\t4\nly,a)/ 1\tf.gz\t40\t10\t5"
    assert [r[2] for r in cc.lv_blocks(data)] == ["10", "20", "30"]
    assert cc.groups(cc.lv_blocks(data)) == [["f.gz", 10, 30]]


def test_archive_page_checks_target_and_ignores_scripts():
    data = warc("https://example.lv/", "<p>Reg. 40000000001</p><script>40000000002</script>")
    assert cc.archive_page(data, "https://example.lv/").text == "Reg. 40000000001"
    with pytest.raises(ValueError, match="archive_url_mismatch"):
        cc.archive_page(data, "https://other.lv/")


def test_scan_matches_registry_ids_only_and_keeps_capture_provenance(tmp_path, monkeypatch):
    data = warc("https://example.lv/", "<p>LV40000000001 40000000002 140000000001 400000000010</p>")
    monkeypatch.setattr(cc, "download", lambda *a, **k: data)
    row = {
        "filename": "crawl-data/test.warc.gz",
        "offset": "0",
        "length": str(len(data)),
        "url": "https://example.lv/",
        "timestamp": "20260901000000",
    }
    r = cc.scan(row, {"40000000001": {}}, tmp_path)
    assert r["registrations"] == ["40000000001"]
    assert r["captured_at"] == "20260901000000"
    assert "websites" not in r
    monkeypatch.setattr(cc, "download", lambda *a, **k: pytest.fail("resume must use cache"))
    assert cc.scan(row, {"40000000001": {}}, tmp_path) == r


def test_archive_host_path_validation(tmp_path):
    with pytest.raises(ValueError, match="invalid_archive_path"):
        cc.download("../secrets", tmp_path / "x")
    with pytest.raises(ValueError, match="invalid_range"):
        cc.download("crawl-data/x", tmp_path / "x", 0, 100_000_000)


def test_rank_prefers_contacts_over_articles():
    assert (
        cc.rank("https://example.lv/kontakti")
        < cc.rank("https://example.lv/")
        < cc.rank("https://example.lv/news")
    )


def test_bad_archive_is_recorded_without_false_candidate(tmp_path, monkeypatch):
    monkeypatch.setattr(cc, "download", lambda *a, **k: b"not an archive")
    row = {
        "filename": "crawl-data/x",
        "offset": "0",
        "length": "14",
        "url": "https://example.lv/",
        "timestamp": "20260901000000",
    }
    r = cc.scan(row, {"40000000001": {}}, tmp_path)
    assert r["status"] == "error" and r["registrations"] == []


def test_archive_candidates_do_not_trigger_guessed_or_paid_search(tmp_path, monkeypatch):
    candidate = {
        "provider": "commoncrawl",
        "urls": ["https://brand.lv/legal"],
        "evidence": [{"captured_at": "20260901000000"}],
    }
    job = tmp_path / "job.json"
    cc.base.save_json(
        job,
        {
            "company": {"name": "Example", "registration_number": "40000000001"},
            "output": str(tmp_path),
            "provider": "commoncrawl",
            "candidates": candidate,
        },
    )
    monkeypatch.setattr(
        cc.pipeline, "search", lambda *a: pytest.fail("No search provider should run")
    )
    monkeypatch.setattr(
        cc.base,
        "enrich",
        lambda c, found, f, o, **kwargs: {
            "registration_number": c["registration_number"],
            "status": "unverified",
            "websites": [],
            "phones": [],
        },
    )
    cc.pipeline.worker(job)
    import json

    assert json.loads((tmp_path / "candidates/40000000001.json").read_text()) == candidate
    assert (
        json.loads((tmp_path / "companies/40000000001.json").read_text())["decision"] == "abstained"
    )


def test_verification_starts_before_slow_archive_finishes():
    import threading

    verified = threading.Event()

    def scan(n):
        if n == 0:
            assert verified.wait(2), "verification was delayed until scan completion"
        return {
            "url": f"https://example{n}.lv",
            "status": "scanned",
            "registrations": ["40000000001"] if n == 1 else [],
        }

    def verify(reg, evidence):
        verified.set()
        return {"status": "verified"}

    _, results, done, errors = cc.run_stream([0, 1], scan, verify, 10, 2, 1)
    assert done == 2 and errors == 0 and results["40000000001"]["status"] == "verified"


def test_new_archive_evidence_retries_failed_company():
    import threading

    first = threading.Event()
    calls = []

    def scan(n):
        if n:
            assert first.wait(2)
        return {
            "url": f"https://brand.lv/{n}",
            "status": "scanned",
            "registrations": ["40000000001"],
        }

    def verify(reg, evidence):
        calls.append(len(evidence))
        first.set()
        return {"status": "verified" if len(evidence) == 2 else "unverified"}

    _, results, _, _ = cc.run_stream([0, 1], scan, verify, 1, 2, 1)
    assert calls == [1, 2] and results["40000000001"]["status"] == "verified"


def test_archive_throttle_waits_then_retries_without_caching_failure(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(cc, "_ARCHIVE_RESUME", 0.0)
    monkeypatch.setattr(cc.time, "time", lambda: clock[0])
    monkeypatch.setattr(cc.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    calls = []

    class Response:
        status = 206
        headers = {"Content-Range": "bytes 0-2/3"}  # noqa: RUF012 - read-only test stub

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, n):
            return b"abc"

    def fetch(*args, **kwargs):
        calls.append(clock[0])
        if len(calls) == 1:
            raise cc.HTTPError("https://data.commoncrawl.org/test", 429, "slow down", {}, None)
        return Response()

    monkeypatch.setattr(cc, "urlopen", fetch)
    assert cc.download("test", tmp_path / "record", 0, 3) == b"abc"
    assert calls == [100.0, 160.0]


def test_a_host_that_keeps_refusing_fails_after_the_cooldown_limit(tmp_path, monkeypatch):
    calls = []

    def refuse(*args):
        calls.append(args)
        raise HTTPError("https://data.commoncrawl.org/x", 503, "Slow Down", {}, None)

    monkeypatch.setattr(cc, "_fetch", refuse)
    monkeypatch.setattr(cc, "_wait_for_cooldown", lambda: None)
    monkeypatch.setattr(cc, "_back_off", lambda status: None)
    with pytest.raises(HTTPError):
        cc.download("crawl-data/x.gz", tmp_path / "x.gz")
    assert len(calls) == cc.MAX_THROTTLED + 1
    assert not (tmp_path / "x.gz").exists()
