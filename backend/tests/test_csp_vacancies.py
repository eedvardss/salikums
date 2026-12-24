import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.error import HTTPError

import psycopg
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from atlas.companies import discovery_signals
from atlas.core.db import database_url, psycopg_url
from atlas.jobs import csp_client, csp_vacancy_parsing, vacancies
from atlas.jobs import csp_vacancies as csp

AS_OF = {
    "nva.gov.lv": date(2026, 10, 9),
    "cv.lv": date(2026, 10, 9),
    "visidarbi.lv": date(2026, 10, 9),
    "ss.lv": date(2026, 10, 9),
}
FIELDS = [
    part.split(" AS ")[-1].strip() for part in csp.PAGE_FIELDS.split(", ") if " AS " in part
] + [
    "src",
    "isco_code",
]
NOW = datetime(2026, 10, 10, 8, tzinfo=UTC)


def row(src, **values):
    base = dict.fromkeys(FIELDS)
    base.update(
        id=101, ad_id='ad-1', first_seen='2026-10-01', last_seen='2026-10-09', link_method=1, nmk='40003900011',
        link_count='1', src=src,
    )  # fmt: skip
    base.update(values)
    return base


def nva(**values):
    ad = {
        'nva_id': '464932308', 'nva_nr': '260928-1', 'nva_title': 'APRŪPĒTĀJS', 'nva_salary': '784-808',
        'nva_pay_kind': 'Laika darba alga', 'nva_load': 'Viena vesela slodze', 'nva_schedule': 'Summētais darba laiks',
        'nva_address': 'LATVIJA, Paraugkrasti, Ropaži, Ropažu pag., Ropažu nov.', 'nva_posted': '2026-09-28',
        'nva_until': '2026-10-11',
    }  # fmt: skip
    return row(values.pop("src", 1), **{**ad, **values})


def cv(**values):
    ad = {
        'cv_title': 'Business Support Specialist', 'cv_from': '1700.0', 'cv_to': None, 'cv_hourly': 'false', 'cv_town': 'Rīga',
        'cv_country': 'Latvia', 'cv_times': '["Pilna slodze"]', 'cv_remote': 'HYBRID', 'cv_posted': '2026-10-09T06:10:46.330+00:00',
        'cv_until': '2026-11-09T23:59:59.999+00:00',
    }  # fmt: skip
    return row(2, **{**ad, **values})


def test_nva_ad_keeps_pay_kind_dates_link_and_a_capitalised_title():
    record, reason = csp_vacancy_parsing.normalise(nva(), AS_OF)
    assert reason is None
    assert record["id"] == "csp:vacancies:101" and record["source_key"] == "csp:vacancies"
    assert record["portal"] == "nva.gov.lv" and record["nva_number"] == "260928-1"
    assert record["title"] == "Aprūpētājs" and record["company_number"] == "40003900011"
    assert (record["salary_from"], record["salary_to"], record["salary_unit"]) == (
        784,
        808,
        "month",
    )
    assert record["location"] == "Paraugkrasti, Ropaži, Ropažu pag., Ropažu nov."
    assert record["url"] == "https://cvvp.nva.gov.lv/#/pub/vakances/464932308"
    assert (record["posted_on"], record["valid_until"]) == (date(2026, 9, 28), date(2026, 10, 11))
    assert (record['first_seen_on'], record['last_seen_on'], record['in_latest']) == (
        date(2026, 10, 1), date(2026, 10, 9), True,
    )  # fmt: skip


def test_nva_pay_unit_follows_the_pay_kind_then_the_hundred_euro_rule():
    hourly = csp_vacancy_parsing.normalise(
        nva(nva_pay_kind="Stundas tarifa likme", nva_salary="5.2-5.6"), AS_OF
    )[0]
    assert (hourly["salary_from"], hourly["salary_to"], hourly["salary_unit"]) == (
        Decimal("5.2"),
        Decimal("5.6"),
        "hour",
    )
    unstated = csp_vacancy_parsing.normalise(nva(nva_pay_kind=None, nva_salary="10"), AS_OF)[0]
    assert (unstated["salary_from"], unstated["salary_to"], unstated["salary_unit"]) == (
        10,
        10,
        "hour",
    )
    monthly = csp_vacancy_parsing.normalise(nva(nva_pay_kind=None, nva_salary="1000-2000"), AS_OF)[
        0
    ]
    assert monthly["salary_unit"] == "month"
    absurd = csp_vacancy_parsing.normalise(
        nva(nva_pay_kind="Laika darba alga", nva_salary="12"), AS_OF
    )[0]
    assert absurd["salary_unit"] is None and absurd["salary_from"] is None


def test_cv_ad_with_a_lower_bound_only_and_remote_work():
    record = csp_vacancy_parsing.normalise(cv(), AS_OF)[0]
    assert (record["salary_from"], record["salary_to"], record["salary_unit"]) == (
        1700,
        None,
        "month",
    )
    assert (
        record["workload"] == "Pilna slodze"
        and record["remote"] == "hybrid"
        and record["location"] == "Rīga"
    )
    assert record["valid_until"] == date(2026, 11, 9) and record["posted_on"] == date(2026, 10, 9)
    assert record["title"] == "Business Support Specialist"
    assert record["url"] is None  # cv.lv gives no link and none is guessed
    abroad = csp_vacancy_parsing.normalise(
        cv(cv_town="Berlin", cv_country="Germany", cv_hourly="true", cv_from="12", cv_to="14"),
        AS_OF,
    )[0]
    assert abroad["location"] == "Berlin, Germany" and abroad["salary_unit"] == "hour"


def test_visidarbi_pay_text_year_less_deadline_and_link_host():
    link = "https://www.visidarbi.lv/darba-sludinajums/x/6ac88d2c52867"
    record = csp_vacancy_parsing.normalise(
        row(3, vd_title='Preču grupas pārdošanas speciālists', vd_salary='8.1 - 8.1 / st. (bruto)', vd_time='Pilna slodze',
            vd_location='Rīga', vd_until='Termiņš 23.10', vd_link=link),
        AS_OF,
    )[0]  # fmt: skip
    assert (record["salary_from"], record["salary_unit"], record["salary_basis"]) == (
        Decimal("8.1"),
        "hour",
        "gross",
    )
    assert record["valid_until"] == date(2026, 10, 23) and record["url"] == link
    net = csp_vacancy_parsing.normalise(
        row(3, vd_title="X", vd_salary="2 700 - 3 400 (neto)", vd_link="https://evil.example/x"),
        AS_OF,
    )[0]
    assert (net["salary_from"], net["salary_to"], net["salary_basis"], net["url"]) == (
        2700,
        3400,
        "net",
        None,
    )
    rollover = csp_vacancy_parsing.normalise(
        row(
            3,
            vd_title="X",
            first_seen="2026-12-20",
            last_seen="2026-12-21",
            vd_until="Termiņš 05.01",
        ),
        AS_OF,
    )[0]
    assert rollover["valid_until"] == date(2027, 1, 5)


def test_ss_ad_uses_the_extracted_pay_only_when_the_portal_states_none():
    ad = {'ss_title': 'Pārdevējs', 'ss_location': 'Rīga, Vecrīga', 'ss_days': 'Maiņās', 'ss_posted': '09.10.2026 12:26',
              'ss_url': 'https://www.ss.lv/msg/lv/work/are-required/seller/blxdfi.html', 'ss_reg': 'Lv40003900011'}  # fmt: skip
    record = csp_vacancy_parsing.normalise(
        row(4, **ad, llm_from="850", llm_to="1350", llm_currency="EUR", llm_hourly="FALSE"), AS_OF
    )[0]
    assert (record["salary_from"], record["salary_to"], record["salary_unit"]) == (
        850,
        1350,
        "month",
    )
    assert record["posted_on"] == date(2026, 10, 9) and record["schedule"] == "Maiņās"
    assert record["url"].startswith("https://www.ss.lv/")
    dollars = csp_vacancy_parsing.normalise(
        row(4, **ad, llm_from="850", llm_currency="USD"), AS_OF
    )[0]
    assert dollars["salary_from"] is None
    cv_ad = csp_vacancy_parsing.normalise(
        cv(llm_from="5000", llm_to="6000", llm_currency="EUR"), AS_OF
    )[0]
    assert (
        cv_ad["salary_from"] == 1700
    )  # the portal's own figure wins, and the fallback is ss.lv and visidarbi only


def test_ads_that_cannot_be_trusted_to_an_employer_are_not_stored():
    cases = {
        "not_linked": nva(nmk=None, link_method=None, link_count=None),
        "ambiguous_link": nva(link_count="2"),
        "bad_dates": nva(last_seen="2026-09-01"),
        "natural_person": row(4, ss_title="Pārdevējs", ss_status="Fiziska persona", ss_reg=None),
        "registration_conflict": row(
            4, ss_title="Pārdevējs", ss_status="Juridiska persona", ss_reg="40103900015"
        ),
        "unknown_portal": nva(src=9),
    }
    for reason, bad in cases.items():
        assert csp_vacancy_parsing.normalise(bad, AS_OF) == (None, reason), reason
    # A personal-code shaped or foreign number is not a Latvian legal entity.
    assert csp_vacancy_parsing.normalise(nva(nmk="29019012345"), AS_OF)[1] == "not_linked"
    assert csp_vacancy_parsing.normalise(nva(nmk="4000390001"), AS_OF)[1] == "not_linked"


def test_a_numeric_link_number_is_read_like_text():
    # The query casts nmk to text; a number that still arrives as JSON integer must not crash the run (U-1).
    assert "min(b.nmk)::text AS nmk" in csp.page_query(0, date(2026, 10, 6))
    record, reason = csp_vacancy_parsing.normalise(nva(nmk=40003900011), AS_OF)
    assert reason is None and record["company_number"] == "40003900011"
    assert (
        csp_vacancy_parsing.normalise(nva(nmk=62402900001), AS_OF)[0]["company_number"]
        == "62402900001"
    )


def test_open_means_seen_on_the_portals_newest_day():
    old = csp_vacancy_parsing.normalise(nva(last_seen="2026-10-08"), AS_OF)[0]
    assert old["in_latest"] is False


def test_queries_select_named_structured_fields_and_never_ad_text_or_contacts():
    query = csp.page_query(5000, date(2026, 10, 6), 500)
    assert csp.forbidden_fields(query) == []
    assert "id > 5000" in query and "DATE '2026-10-06'" in query and "LIMIT 500" in query
    assert "linking_method IN (1, 2)" in query and "SELECT *" not in query
    assert csp.forbidden_fields("SELECT ad->>'kontaktpersonas_epasts' FROM x") == [
        "epasts",
        "kontaktpers",
    ]


def test_rate_limiter_waits_for_the_window_and_remembers_requests(tmp_path):
    clock = {"now": 1000.0}
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        clock["now"] += seconds

    path = tmp_path / "log.json"
    limiter = csp_client.RateLimiter(
        limit=3, window=900, path=path, clock=lambda: clock["now"], sleep=sleep
    )
    for _ in range(3):
        limiter.wait()
    assert slept == []
    # A new process (new limiter object) sees the same log and must wait for the oldest request to age out.
    again = csp_client.RateLimiter(
        limit=3, window=900, path=path, clock=lambda: clock["now"], sleep=sleep
    )
    again.wait()
    assert slept == [901]


class Response:
    def __init__(self, body, headers=None):
        self.body, self.headers = body, headers or {"Content-Type": "application/json"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.body.encode()


def reply(result, rpc_id=1):
    return Response(json.dumps({"jsonrpc": "2.0", "id": rpc_id, "result": result}))


def sql_reply(rows):
    return reply(
        {"content": [{"type": "text", "text": json.dumps({"result": "ok", "data": rows})}]}
    )


def test_client_retries_rate_limits_and_server_errors_then_reads_rows():
    answers = [
        HTTPError("u", 429, "Too Many Requests", {"Retry-After": "7"}, None),
        HTTPError("u", 503, "Unavailable", {}, None),
        sql_reply([{"id": 1}]),
    ]
    sent, slept = [], []

    def opener(request, timeout):
        sent.append(json.loads(request.data))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    limiter = csp_client.RateLimiter(limit=90, clock=lambda: 0.0, sleep=slept.append)
    client = csp_client.HumanCapitalClient(limiter, opener=opener, sleep=slept.append)
    assert client.sql("SELECT 1") == [{"id": 1}]
    assert client.requests == 3 and slept == [
        7,
        5,
    ]  # Retry-After, then the first server-error backoff
    assert sent[-1]["method"] == "tools/call" and sent[-1]["params"]["name"] == "execute_sql"


def test_requests_are_spaced_at_least_the_minimum_interval_apart():
    clock = {"now": 1000.0}
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        clock["now"] += seconds

    limiter = csp_client.RateLimiter(
        limit=90, min_interval=10, clock=lambda: clock["now"], sleep=sleep
    )
    for _ in range(3):
        limiter.wait()
    assert slept == [10, 10]
    assert csp_client.HumanCapitalClient().limiter.min_interval == csp_client.MIN_INTERVAL >= 10


def test_a_rate_limit_without_retry_after_waits_out_the_whole_window():
    clock = {"now": 0.0}

    def sleep(seconds):
        clock["now"] += seconds

    answers = [HTTPError("u", 429, "Too Many Requests", {}, None), sql_reply([])]

    def opener(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    limiter = csp_client.RateLimiter(limit=3, window=900, clock=lambda: clock["now"], sleep=sleep)
    client = csp_client.HumanCapitalClient(limiter, opener=opener, sleep=sleep)
    assert client.sql("SELECT 1") == []
    assert clock["now"] >= 900


def test_client_refuses_errors_and_unexpected_replies():
    def failing(request, timeout):
        return reply(
            {"isError": True, "content": [{"type": "text", "text": "SQL execution error: nope"}]}
        )

    client = csp_client.HumanCapitalClient(
        csp_client.RateLimiter(clock=lambda: 0.0, sleep=lambda s: None), opener=failing
    )
    with pytest.raises(csp_client.CspError, match="rejected"):
        client.sql("SELECT 1")

    def forbidden(request, timeout):
        raise HTTPError("u", 403, "Forbidden", {}, None)

    client = csp_client.HumanCapitalClient(
        csp_client.RateLimiter(clock=lambda: 0.0, sleep=lambda s: None), opener=forbidden
    )
    with pytest.raises(csp_client.CspError, match="HTTP 403"):
        client.sql("SELECT 1")


def test_event_stream_replies_are_understood():
    body = (
        "event: message\ndata: "
        + json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})
        + "\n\n"
    )

    def opener(request, timeout):
        return Response(body, {"Content-Type": "text/event-stream"})

    client = csp_client.HumanCapitalClient(
        csp_client.RateLimiter(clock=lambda: 0.0, sleep=lambda s: None), opener=opener
    )
    assert client._rpc("ping") == {"ok": True}


def test_portal_days_must_exist_and_the_discovery_flag_reads_both_sources():
    assert csp.parse_portals([{"src": 1, "as_of": "2026-10-09"}]) == {
        "nva.gov.lv": date(2026, 10, 9)
    }
    with pytest.raises(csp_client.CspError):
        csp.parse_portals([])
    predicate, table = discovery_signals.register_flag_predicate("open_vacancies")
    assert (
        table == "csp_vacancies"
        and "FROM vacancies v" in predicate
        and "FROM csp_vacancies v" in predicate
    )


class FakeClient:
    """Serves a few pages from memory and counts requests like the real client."""

    def __init__(self, pages, portals=None):
        self.pages = list(pages)
        self.portals = portals or [{"src": n, "as_of": "2026-10-09"} for n in (1, 2, 3, 4)]
        self.requests = 0
        self.queries = []

    def initialize(self):
        self.requests += 2

    def sql(self, query):
        self.requests += 1
        self.queries.append(query)
        return self.portals if query.startswith("SELECT a.src, max") else self.pages.pop(0)


def page(*ids, company="40003900011", last_seen="2026-10-09"):
    return [
        nva(id=i, nva_nr=f"261001-{i}", nva_id=str(465000000 + i), nmk=company, last_seen=last_seen)
        for i in ids
    ]


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_pull_resumes_then_refreshes_incrementally_and_logs_snapshots():
    with psycopg.connect(psycopg_url()) as conn:
        client = FakeClient([page(1, 2), page(3, 4)])
        partial = csp.run(client, conn, size=2, max_requests=4, now=NOW, schema="pg_temp")
        assert (
            partial["status"] == "partial" and partial["cursor"] == 2 and "snapshot" not in partial
        )
        assert conn.execute("SELECT count(*) FROM pg_temp.csp_vacancy_snapshots").fetchone()[0] == 0
        # The next run starts at the stored cursor and finishes the first pull.
        client = FakeClient([page(3, 4), []])
        done = csp.run(client, conn, size=2, now=NOW, schema="pg_temp")
        assert done["status"] == "complete" and done["mode"] == "backfill" and done["cursor"] == 4
        assert "id > 2 " in client.queries[1]
        assert (
            done["snapshot"]["stored"] == 4
            and done["snapshot"]["open"] == 4
            and done["snapshot"]["employers"] == 1
        )
        # Later runs read only vacancies seen since one day before the stored day.
        client = FakeClient(
            [page(4, 5, last_seen="2026-10-10")],
            [{"src": n, "as_of": "2026-10-10"} for n in (1, 2, 3, 4)],
        )
        later = csp.run(client, conn, size=5, now=NOW, schema="pg_temp")
        assert (
            later["mode"] == "incremental"
            and "DATE '2026-10-08'" in client.queries[1]
            and "id > 0 " in client.queries[1]
        )
        states = dict(
            conn.execute("SELECT record_number, in_latest FROM pg_temp.csp_vacancies").fetchall()
        )
        # Vacancies 1-3 were last seen on the 9th, the portals' newest day is now the 10th: closed.
        assert states == {"1": False, "2": False, "3": False, "4": True, "5": True}
        assert later["closed"] == 3
        counts = conn.execute(
            "SELECT s.mode, c.open_count FROM pg_temp.csp_vacancy_snapshots s "
            "JOIN pg_temp.csp_vacancy_company_counts c ON c.snapshot_id = s.id ORDER BY s.id"
        ).fetchall()
        assert counts == [("backfill", 4), ("incremental", 2)]
        # An older copy than the stored one is refused.
        stale = FakeClient([], [{"src": 1, "as_of": "2026-10-01"}])
        with pytest.raises(csp_client.CspError, match="older"):
            csp.run(stale, conn, size=2, now=NOW, schema="pg_temp")
        conn.rollback()


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_company_read_side_merges_nva_open_data_with_csp_and_builds_history():
    engine = create_engine(
        database_url(), poolclass=NullPool
    )  # temp tables die with the connection
    with engine.connect() as conn:
        raw = conn.connection.driver_connection
        vacancies.ensure_schema(raw, "pg_temp")
        reg = "40003900011"
        raw.execute(
            "INSERT INTO pg_temp.vacancy_sources (source_key, register, family, kind, title, publisher, dataset_url, "
            "package_name, resource_id, resource_url, licence_id, acquired_at, published_at, sha256, byte_size, "
            "row_count, labels) VALUES ('nva:vacancies','nva','vacancies','list','Vakances','NVA','https://x','p','r',"
            "'https://x','CC0-1.0',now(),now(),'0',1,1,'{}')"
        )
        raw.execute(
            "INSERT INTO pg_temp.vacancies (id, source_key, record_number, company_number, title, posted_on, "
            "first_seen_on, last_seen_on, in_latest, url) VALUES "
            f"('nva:vacancies:261001-1','nva:vacancies','261001-1','{reg}','PASTNIEKS','2026-10-01',"
            "'2026-10-10','2026-10-10',true,'https://cvvp.nva.gov.lv/#/pub/vakances/1')"
        )
        records = []
        for number, portal, nva_number, first, last, until in (
            (
                1,
                "nva.gov.lv",
                "261001-1",
                "2026-10-01",
                "2026-10-09",
                None,
            ),  # also in the open data file: shown once
            (
                2,
                "nva.gov.lv",
                "261001-2",
                "2026-10-02",
                "2026-10-09",
                None,
            ),  # private-sector NVA ad: CSP only
            (3, "cv.lv", None, "2025-08-10", "2025-09-20", None),  # closed ad: history only
            (
                4,
                "ss.lv",
                None,
                "2026-09-20",
                "2026-10-09",
                "2026-10-08",
            ),  # open on the portal, deadline passed
            (5, "cv.lv", None, "2026-10-05", "2026-10-09", "2099-01-01"),
        ):
            record = {
                'id': f'csp:vacancies:{number}', 'source_key': 'csp:vacancies', 'record_number': str(number), 'portal': portal,
                'portal_ad_id': None, 'nva_number': nva_number, 'company_number': reg, 'link_method': 1, 'title': f'Ads {number}',
                'isco_code': None, 'salary_from': None, 'salary_to': None, 'salary_unit': None, 'salary_basis': None, 'workload': None,
                'schedule': None, 'remote': None, 'location': 'Rīga', 'posted_on': None, 'valid_until': until and date.fromisoformat(until),
                'url': None, 'first_seen_on': date.fromisoformat(first), 'last_seen_on': date.fromisoformat(last),
                'in_latest': last == '2026-10-09',
            }  # fmt: skip
            records.append(record)
        csp.upsert(raw, records, NOW)
        raw.execute(
            "INSERT INTO pg_temp.csp_vacancy_sources VALUES ('csp:vacancies', 'CSP', 'Centrālā statistikas pārvalde', "
            "'https://mcp-hc.stat.gov.lv/?lang=lv', 'https://mcp-hc.stat.gov.lv/mcp', 'CC-BY-4.0', "
            "'https://creativecommons.org/licenses/by/4.0/', 'Centrālā statistikas pārvalde, CC BY 4.0', now(), "
            "'2026-10-09', 5, '{}')"
        )
        result = vacancies.build_company_vacancies(conn, reg)
        ids = sorted(item["id"] for item in result["items"])
        # Open: the open-data row, the CSP-only NVA ad and the cv.lv ad. The duplicate NVA row and the ad past its
        # deadline are left out; the closed ad is not open.
        assert (
            ids == ["csp:vacancies:2", "csp:vacancies:5", "nva:vacancies:261001-1"]
            and result["open_count"] == 3
        )
        by_id = {item["id"]: item for item in result["items"]}
        assert (
            by_id["nva:vacancies:261001-1"]["portal"] == "nva.gov.lv"
            and by_id["csp:vacancies:5"]["portal"] == "cv.lv"
        )
        assert (
            by_id["csp:vacancies:5"]["source"] == "csp:vacancies"
            and "company_number" not in by_id["csp:vacancies:5"]
        )
        assert (
            vacancies.open_count(conn, reg) == 3 and vacancies.open_count(conn, "40000000000") == 0
        )
        assert vacancies.ever_listed(conn, reg) and not vacancies.ever_listed(conn, "40000000000")
        assert [s["key"] for s in result["sources"]] == ["nva:vacancies", "csp:vacancies"]
        assert result["sources"][1]["attribution"] == "Centrālā statistikas pārvalde, CC BY 4.0"
        assert result["as_of"] == "2026-10-09"
        months = {point["month"]: point["open_vacancies"] for point in result["history"]}
        assert next(iter(months)) == "2025-08" and list(months)[-1] == "2026-10"
        assert (
            months["2025-08"] == 1 and months["2025-09"] == 0 and months["2026-09"] == 1
        )  # ad 4 only
        assert months["2026-10"] == 4  # ads 1, 2, 4 and 5 were still visible on 9 October
        assert result["history"][-1]["snapshot_on"] == "2026-10-09"
        assert vacancies.build_company_vacancies(conn, "40000000000")["history"] == []
        conn.rollback()
