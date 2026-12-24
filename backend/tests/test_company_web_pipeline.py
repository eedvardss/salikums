import json
import subprocess

import pytest

from atlas.webpresence import pipeline as p
from atlas.webpresence.enrichment import Page

C = {"name": "Example Latvia", "registration_number": "40000000001"}


def test_domains_are_only_candidates():
    assert p.domains(C) == ["https://example.lv/", "https://example.com/", "https://example.eu/"]
    assert p.domains({"name": "SIA AS"}) == []


@pytest.mark.parametrize(
    "text",
    [
        "SIA Example Latvia Reģ. Nr. 40000000001",
        "Example Latvia AS Reģ. Nr. LV40000000001",
    ],
)
def test_named_owner_accepted(text):
    page = Page(text, "https://example.lv/kontakti")
    assert p.strict_verify(C, page, page)


@pytest.mark.parametrize(
    "text",
    [
        "SIA Other Reģ. Nr. 40000000001 Example Latvia",
        "SIA Other Reģ. Nr. 40000000001 info@example.lv",
        "Our customer SIA Example Latvia Reģ. Nr. 40000000001",
        "SIA Example Latvia Reģ. Nr. 40000000002 SIA Other Reģ. Nr. 40000000001",
        "Example Latvia Reģ. Nr. 40000000001",
    ],
)
def test_ambiguous_identity_abstains(text):
    page = Page("<title>Example</title>" + text, "https://example.lv/kontakti")
    assert p.strict_verify(C, page, page) is None


def test_phone_must_be_inside_accepted_legal_details():
    result = {
        "registration_number": "40000000001",
        "status": "verified",
        "websites": [
            {
                "evidence": {
                    "excerpt": "SIA Example Reģ. Nr. 40000000001 Tālr.: +371 67123456",
                    "source_url": "https://example.lv",
                }
            }
        ],
        "phones": [{"number": "+37129123456"}],
    }
    actual = p.automatic_fields(result)
    assert [r["number"] for r in actual["phones"]] == ["+37167123456"]
    assert actual["decision"] == "accepted"


def test_worker_timeout_is_saved_as_abstention(tmp_path, monkeypatch):
    def timeout(*a, **k):
        raise subprocess.TimeoutExpired(a[0], 1)

    monkeypatch.setattr(subprocess, "run", timeout)
    r = p.execute(C, tmp_path, "domains", 1)
    assert r["decision"] == "abstained" and r["websites"] == []
    assert json.loads((tmp_path / "companies/40000000001.json").read_text()) == r


def test_search_key_required_before_request(monkeypatch):
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="missing_search_key"):
        p.search(C, "brave")


def test_domain_mode_makes_no_search_request(monkeypatch):
    monkeypatch.setattr(
        p.urllib.request, "build_opener", lambda *a: pytest.fail("No search needed")
    )
    assert p.search(C, "domains")["urls"]


def test_other_company_phone_in_same_excerpt_is_excluded():
    result = {
        "registration_number": "40000000001",
        "status": "verified",
        "websites": [
            {
                "evidence": {
                    "excerpt": "SIA Example Reģ. Nr. 40000000001 SIA Other Tālrunis: +371 67123456",
                    "source_url": "https://example.lv",
                }
            }
        ],
        "phones": [],
    }
    assert p.automatic_fields(result)["phones"] == []


def test_cross_process_host_spacing(tmp_path, monkeypatch):
    sleeps = []
    monkeypatch.setattr(p.time, "time", lambda: 100.0)
    monkeypatch.setattr(p.time, "sleep", lambda duration: sleeps.append(duration))
    monkeypatch.setattr(p.base.SafeFetcher, "raw", lambda *a, **k: (200, "text/html", b"", a[1]))
    p.CoordinatedFetcher(tmp_path).raw("https://example.lv/")
    p.CoordinatedFetcher(tmp_path).raw("https://www.example.lv/contact")
    assert sleeps == [0, 1.0]


def test_summary_keeps_uncertain_records_out_of_accepted(tmp_path):
    sample = {"companies": [C]}
    p.base.save_json(
        tmp_path / "companies/40000000001.json",
        {**C, "status": "unverified", "websites": [], "phones": []},
    )
    summary = p.summarize(tmp_path, sample)
    assert summary["processed"] == 1
    assert json.loads((tmp_path / "accepted.json").read_text()) == []


def test_slow_site_does_not_block_replacement_job():
    import threading

    replacement_started = threading.Event()

    def job(index):
        if index == 0:
            return replacement_started.wait(0.2)
        if index == 2:
            replacement_started.set()
        return True

    assert all(p.scheduled_results(list(range(4)), 2, job))


def test_rolling_scheduler_is_bounded_and_processes_each_job_once():
    import threading
    import time

    lock = threading.Lock()
    active = 0
    peak = 0

    def job(index):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.003)
        with lock:
            active -= 1
        return index

    assert sorted(p.scheduled_results(list(range(50)), 4, job)) == list(range(50))
    assert peak <= 4


def test_trading_brand_needs_registry_address_and_named_legal_owner():
    c = {**C, "address": "Rīga, Testa iela 12"}
    page = Page(
        "<h1>Unrelated Brand</h1><p>Rekvizīti SIA Example Latvia Reģ. Nr. 40000000001 Rīga, Testa iela 12</p>",
        "https://brand.lv/contacts",
    )
    assert p.strict_verify(c, page, page)["corroboration"] == "registry_address"
    assert p.strict_verify({**c, "address": "Rīga, Cita iela 15"}, page, page) is None
    client = Page(
        "<p>Mūsu klienti SIA Example Latvia Reģ. Nr. 40000000001 Rīga Testa iela 12</p>", page.url
    )
    assert p.strict_verify(c, client, client) is None
    sample = Page(
        "<p>Uzņēmuma piemērs SIA Example Latvia Reģ. Nr. 40000000001 Rīga Testa iela 12</p>",
        page.url,
    )
    assert p.strict_verify(c, sample, sample) is None


def test_individual_merchant_legal_form():
    page = Page("<p>IK Example Latvia Reģ. Nr. 40000000001</p>", "https://example.lv/contacts")
    assert p.strict_verify(C, page, page)


def test_empty_meaningful_name_does_not_match_by_address():
    c = {**C, "name": "A & S", "address": "Rīga Testa iela 12"}
    page = Page(
        "<p>SIA Other Reģ. Nr. 40000000001 Rīga Testa iela 12</p>", "https://brand.lv/contacts"
    )
    assert p.strict_verify(c, page, page) is None


def test_queue_assignment_and_resume(tmp_path):
    other = {**C, "registration_number": "40000000002"}
    queue = tmp_path / "queue.json"
    queue.write_text(json.dumps([C["registration_number"]]))
    sample = {"companies": [C, other]}
    assert p.select_pending(sample, tmp_path, queue) == [C]
    p.base.save_json(tmp_path / "companies" / (C["registration_number"] + ".json"), {})
    assert p.select_pending(sample, tmp_path, queue) == []


def test_archive_candidates_before_guesses(tmp_path):
    p.base.save_json(
        tmp_path / (C["registration_number"] + ".json"),
        {"urls": ["https://different-brand.lv/contacts"]},
    )
    assert p.known_candidates(C, tmp_path)["urls"][0] == "https://different-brand.lv/contacts"
    assert "https://example.lv/" in p.known_candidates(C, tmp_path)["urls"]


def test_only_definitive_dns_failure_cached(tmp_path, monkeypatch):
    calls = []

    def fail(*a, **k):
        calls.append(1)
        raise p.socket.gaierror(p.socket.EAI_NONAME, "not found")

    monkeypatch.setattr(p.base.SafeFetcher, "raw", fail)
    for _ in range(2):
        with pytest.raises(p.socket.gaierror):
            p.CoordinatedFetcher(tmp_path).raw("https://absent.lv/")
    assert len(calls) == 1


def test_shared_response_cache_reuses_fetched_page(tmp_path, monkeypatch):
    calls = []

    def raw(self, url, *args, **kwargs):
        calls.append(url)
        return 200, "text/html", b"<p>Company</p>", url

    monkeypatch.setattr(p.base.SafeFetcher, "raw", raw)
    first = p.CoordinatedFetcher(tmp_path).raw("https://example.lv/")
    assert p.CoordinatedFetcher(tmp_path).raw("https://example.lv/") == first
    assert len(calls) == 1


def test_redirect_and_block_are_not_response_cached(tmp_path, monkeypatch):
    calls = []

    def raw(self, url, *args, **kwargs):
        calls.append(url)
        return 403, "text/html", b"blocked", url

    monkeypatch.setattr(p.base.SafeFetcher, "raw", raw)
    monkeypatch.setattr(p.time, "sleep", lambda _: None)
    for _ in range(2):
        p.CoordinatedFetcher(tmp_path).raw("https://example.lv/")
    assert len(calls) == 2


def test_lottery_distributor_is_not_site_owner():
    evidence = {
        "corroboration": "registry_address",
        "registration_number": "40000000001",
        "excerpt": "Loterijas preču izplatītājs: SIA Example, reģ. nr. 40000000001 Rīga Testa iela 12",
    }
    assert not p.owner_evidence_allowed(evidence)
    assert not p.owner_evidence_allowed(
        {**evidence, "excerpt": "SIA Example reģ. nr. 40000000001 Rīga Testa iela 12"}
    )
    assert p.owner_evidence_allowed(
        {**evidence, "excerpt": "Kontaktinformācija Rekvizīti SIA Example reģ. nr. 40000000001"}
    )
