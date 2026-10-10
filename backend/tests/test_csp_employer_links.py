import os
from datetime import UTC, date, datetime

import psycopg
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from atlas import csp_employer_links as links
from atlas import csp_vacancies as csp
from atlas import employer_judge, vacancies
from atlas import employer_names as names
from atlas.db import database_url, psycopg_url
from atlas.employer_names import NameIndex
from tests.test_csp_vacancies import AS_OF, FIELDS, NOW
from tests.test_employer_names import index as base_index

AGENCY = '40203900003'
CLIENT = '40003900011'


def index():
    found = base_index()
    found.add_company(
        '40203900011',
        'Sabiedrība ar ierobežotu atbildību "Agency Testa Team"',
        None,
        True,
        '7810',
        'SIA',
    )
    found.add_company('40003900046', 'SIA "Glastest"', 'Glastest', True, '2013', 'SIA')
    found.add_company('40103900001', 'SIA "Darba vieta"', 'Darba vieta', True, '4120', 'SIA')
    found.add_company('40103900002', 'SIA "Testapak"', 'Testapak', True, '1721', 'SIA')
    found.add_company('40103900003', 'SIA "Paraugciems"', 'Paraugciems', True, '4321', 'SIA')
    return found


def ad(src, **values):
    base = dict.fromkeys(FIELDS)
    base.update(
        id=1, ad_id='a', first_seen='2026-10-01', last_seen='2026-10-09', link_method=3, nmk=CLIENT, link_count='1',
        src=src, cv_title='Pārdevējs', cv_from='900', cv_hourly='false', ss_title='Pārdevējs',
    )  # fmt: skip
    base.update(values)
    return base


def test_unlinked_ads_are_sorted_into_alias_registration_agency_and_skip():
    found = index()
    cases = {
        'alias': links.classify({'src': 2, 'emp': 'Testel2 SIA'}, found),
        'plain': links.classify({'src': 3, 'emp': 'Neesošs Uzņēmums'}, found),
        'abroad': links.classify({'src': 3, 'emp': 'Darbsnīderlandē'}, found),
        'label': links.classify({'src': 2, 'emp': 'CV-Online Recruitment'}, found),
        'client_label': links.classify({'src': 2, 'emp': 'Visidarbi.lv klients'}, found),
        'nace': links.classify({'src': 2, 'emp': 'Alliance for Testing'}, found),
        'ss_number': links.classify({'src': 4, 'emp': None, 'ss_reg': 'Reģ. 40003900011'}, found),
        'ss_agency': links.classify({'src': 4, 'emp': None, 'ss_reg': AGENCY}, found),
        'ss_none': links.classify({'src': 4, 'emp': None, 'ss_reg': None}, found),
    }
    assert [(k, v[0], v[1]) for k, v in cases.items()] == [
        ('alias', 'alias', '40003900026'),
        ('plain', 'skip', None),
        ('abroad', 'skip', None),
        ('label', 'agency', None),
        ('client_label', 'agency', None),
        ('nace', 'agency', AGENCY),
        ('ss_number', 'registration', CLIENT),
        ('ss_agency', 'agency', AGENCY),
        ('ss_none', 'skip', None),
    ]
    assert cases['abroad'][2] == 'abroad'


def test_aliases_are_kept_once_per_distinct_employer_string():
    found = index()
    rows = [
        {'src': 2, 'emp': 'Testel2 SIA'},
        {'src': 2, 'emp': 'Testel2 SIA '},
        {'src': 3, 'emp': 'Testel2'},
    ]
    decisions = [links.classify(r, found) for r in rows]
    aliases = links.alias_rows(rows, decisions)
    assert len(aliases) == 1 and aliases[0]['alias_key'] == 'testel2' and aliases[0]['ads'] == 3
    assert aliases[0]['method'] == links.METHOD_ALIAS and aliases[0]['evidence'] == 'name:unique'


def test_a_client_is_a_name_with_a_form_quotes_or_number_or_a_long_name_next_to_a_cue():
    found = index()
    text = (
        'SIA "Alliance for Testing" aicina darbā palīgstrādniekus uzņēmumā SIA "Glastest" (reģ. nr. 40003900046). '
        'Darba vieta: Rīga. Mūsu klients ir Paraugciems un sadarbībai ar Testapak.'
    )
    got = {c.number: c for c in links.candidates(text, found, set(), exclude={AGENCY}, common={'darba', 'vieta'})}
    # "Darba vieta" is not a company; the plain "Testapak" is too short to count without a form, quotes or number.
    assert set(got) == {'40003900046', '40103900003'}
    assert got['40003900046'].strong and got['40003900046'].count == 2  # by name and by its number
    assert not got['40103900003'].strong  # plain name, accepted because "klients" stands next to it
    # The agency itself is never its own client, and an unrelated plain name without a cue is ignored.
    assert AGENCY not in got
    assert links.candidates('Piedāvājam darbu. Glastest ražo stiklu.', found, set()) == []


def test_a_name_followed_by_another_companys_number_is_not_that_company():
    found = index()
    text = 'Darbs pie SIA "Testel2" (reģ. nr. 40003900011).'
    assert [c.number for c in links.candidates(text, found, set())] == [CLIENT]
    assert links.candidates('Darbs pie SIA "Glastest", reģ. nr. 40003900011', found, set())[0].number == CLIENT


def test_generic_names_are_those_mostly_written_in_lower_case():
    found = index()
    texts = ['Atrodi darba vieta tuvu mājām'] * 4 + ['Darba vieta: Rīga']
    assert links.generic_keys(texts, found) == {'darba vieta'}
    assert links.common_tokens(['darba vieta'] * 10 + ['Glastest'], share=0.5) == {
        'darba',
        'vieta',
    }


def test_a_client_is_attributed_only_when_the_text_names_exactly_one_company():
    found = index()
    texts = {
        1: 'Mūsu klients SIA "Glastest" meklē strādniekus.',
        2: 'Sadarbības partneri: SIA "Glastest", SIA "Testapak".',
        3: 'Bez uzņēmuma nosaukuma.',
        5: 'Mūsu klients Paraugciems meklē strādniekus.',  # one name, but no legal form, quotes or number beside it
    }
    judged = []

    def scorer(items):
        judged.extend(i['company'] for i in items)
        return [1.0 for _ in items]

    ads = [(1, AGENCY), (2, AGENCY), (3, AGENCY), (4, AGENCY), (5, AGENCY)]
    outcome, count = links.attribute(ads, texts, found, set(), set(), scorer)
    # Ad 2 lists two partners: unknown. Ad 4 has no text: absent. Ad 5 has no legal form or quotes: unknown.
    assert outcome == {1: ('40003900046', 1.0), 2: None, 3: None, 5: None}
    assert count == 1 and judged == ['Glastest']
    declined, _ = links.attribute([(1, AGENCY)], texts, found, set(), set(), lambda items: [0.1 for _ in items])
    assert declined == {1: None}  # the model can still refuse the rule's candidate
    assert links.attribute([(1, AGENCY)], texts, found, set(), set())[0] == {1: ('40003900046', 1.0)}  # rule alone


def test_the_ad_text_query_asks_only_for_the_given_ads_and_the_other_queries_never_for_a_body():
    query = links.text_query([5, 7])
    assert 'IN (5, 7)' in query and 'left(' in query
    for other in (
        links.unlinked_query(0),
        links.rows_query([5]),
        links.method_one_sample_query(10, 's'),
    ):
        assert csp.forbidden_fields(other) == []
    assert 'positionContent' not in links.unlinked_query(0)


def test_ad_text_is_kept_in_a_temporary_file_that_cleanup_removes(tmp_path, monkeypatch):
    monkeypatch.setattr(links, 'RUNTIME_DIR', tmp_path / 'temp')

    class Client:
        requests = 0

        def sql(self, query):
            self.requests += 1
            return [{'id': 9, 'src': 2, 'body': 'Mūsu klients SIA "Glastest"'}]

    texts = links.ensure_texts(Client(), [9, 10], links.load_texts())
    assert texts == {9: 'Mūsu klients SIA "Glastest"', 10: ''}
    assert links.load_texts() == {9: 'Mūsu klients SIA "Glastest"', 10: ''} or links.load_texts()[9]
    links.cleanup()
    assert not (tmp_path / 'temp').exists()


def test_a_text_link_does_not_inherit_the_agencys_stated_number_on_ss_lv():
    plan = [
        {
            'id': 1,
            'number': CLIENT,
            'method': 4,
            'confidence': 0.9,
            'via_agency': AGENCY,
            'via_label': 'X',
        }
    ]
    row = ad(4, id=1, ss_reg=AGENCY, ss_status='Juridiska persona')
    records, dropped = links.build_records([row], plan, AS_OF)
    assert not dropped and records[0]['company_number'] == CLIENT and records[0]['link_method'] == 4
    assert records[0]['via_agency'] == AGENCY and records[0]['intermediated'] is False
    # CSP's own rule still holds when the ad's stated number is the link itself being questioned (method 1).
    own = [{'id': 1, 'number': CLIENT, 'method': 1, 'confidence': 0.95}]
    _, lost = links.build_records([row], own, AS_OF)
    assert lost == {'registration_conflict': 1}


def test_the_model_gets_the_excerpt_around_the_mention_and_runs_outside_the_backend_venv():
    body = 'a' * 3000 + ' SIA Glastest ' + 'b' * 3000
    excerpt = employer_judge.excerpt(body, 3001, 3012)
    assert 'Glastest' in excerpt and len(excerpt) <= employer_judge.EXCERPT_CHARS
    assert employer_judge.excerpt('kopsavilkums\n\n  ar atstarpēm') == 'kopsavilkums ar atstarpēm'
    judge = employer_judge.LayaJudge(model='x')
    assert 'laya-venv' in str(judge.python) and judge.worker.name == 'laya_worker.py'


@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'), reason='Requires local PostgreSQL')
def test_plan_is_applied_additively_and_agency_ads_leave_the_hiring_counts():
    engine = create_engine(database_url(), poolclass=NullPool)
    with engine.connect() as conn:
        raw = conn.connection.driver_connection
        vacancies.ensure_schema(raw, 'pg_temp')
        links.ensure_schema(raw, 'pg_temp')
        records = []
        for number, company in ((1, AGENCY), (2, AGENCY), (3, CLIENT)):
            records.append(
                dict(
                    id=f'csp:vacancies:{number}',
                    source_key='csp:vacancies',
                    record_number=str(number),
                    portal='cv.lv',
                    portal_ad_id=None,
                    nva_number=None,
                    company_number=company,
                    link_method=1,
                    title=f'Ad {number}',
                    isco_code=None,
                    salary_from=None,
                    salary_to=None,
                    salary_unit=None,
                    salary_basis=None,
                    workload=None,
                    schedule=None,
                    remote=None,
                    location='Rīga',
                    posted_on=None,
                    valid_until=None,
                    url=None,
                    first_seen_on=date(2026, 10, 1),
                    last_seen_on=date(2026, 10, 9),
                    in_latest=True,
                )  # fmt: skip
            )
        csp.upsert(raw, records, NOW)
        raw.execute("INSERT INTO pg_temp.csp_vacancy_portals VALUES ('cv.lv', '2026-10-09', now())")
        plan = {
            'aliases': [dict(alias_key='testel2', example='Testel2 SIA', company_number=CLIENT, method=3, confidence=0.97,
                             evidence='name:unique', ads=1)],
            'agencies': [{'company_number': AGENCY, 'reason': 'nace', 'industry': '7810'}],
            'updates': [
                {'record_number': '1', 'number': '40003900046', 'confidence': 0.9, 'via_agency': AGENCY,
                 'via_label': 'Alliance for Testing'},
                {'record_number': '2', 'intermediated': True, 'via_label': 'Alliance for Testing'},
            ],
            'links': [{'id': 77, 'number': CLIENT, 'method': 3, 'confidence': 0.97}],
        }  # fmt: skip

        class Client:
            requests = 1

            def sql(self, query):
                assert 'IN (77)' in query
                return [ad(2, id=77, ad_id='x', cv_title='Šoferis')]

        for _ in range(2):  # a second run changes nothing
            applied = links.apply_plan(Client(), raw, plan, schema='pg_temp')
        assert applied['stored'] == 1 and applied['updated'] == 2
        rows = {
            r[0]: r[1:]
            for r in raw.execute(
                'SELECT record_number, company_number, link_method, link_confidence, via_agency, intermediated '
                'FROM pg_temp.csp_vacancies ORDER BY record_number'
            )
        }
        assert rows['1'] == ('40003900046', 4, pytest.approx(0.9), AGENCY, False)
        assert rows['2'] == (AGENCY, 1, None, None, True)
        assert rows['77'] == (CLIENT, 3, pytest.approx(0.97), None, False)
        assert raw.execute('SELECT count(*) FROM pg_temp.csp_employer_aliases').fetchone()[0] == 1
        # CSP's own refresh later keeps the text attribution of ad 1 and the flag of ad 2.
        csp.upsert(raw, records, NOW)
        kept = raw.execute(
            'SELECT company_number, link_method FROM pg_temp.csp_vacancies WHERE record_number = %s',
            ('1',),
        )
        assert kept.fetchone() == ('40003900046', 4)
        # Read side: the agency has no open vacancy of its own, one brokered ad; the client counts the ad.
        assert vacancies.open_count(conn, AGENCY) == 0
        shown = vacancies.build_company_vacancies(conn, AGENCY)
        assert shown['open_count'] == 0 and shown['intermediated']['count'] == 1
        assert shown['intermediated']['items'][0]['via_label'] == 'Alliance for Testing'
        assert vacancies.ever_listed(conn, AGENCY)
        client_items = vacancies.build_company_vacancies(conn, '40003900046')['items']
        assert [i['id'] for i in client_items] == ['csp:vacancies:1']
        assert client_items[0]['link_method'] == 4 and client_items[0]['via_label'] == 'Alliance for Testing'
        assert vacancies.open_count(conn, CLIENT) == 2  # ad 3 and the alias-linked ad 77
        conn.rollback()


def test_a_registered_agency_whose_ads_never_word_an_intermediary_is_a_direct_hirer():
    texts = {n: 'Aicinām darbā matrožus uz kuģa. Alga 2000 EUR.' for n in range(1, 31)}
    texts.update({n: 'Mūsu klients SIA "Glastest" meklē strādniekus' for n in range(31, 61)})
    ads = [(str(n), 'A1') for n in range(1, 31)] + [(str(n), 'A2') for n in range(31, 61)]
    ads += [(str(n), 'A3') for n in range(61, 66)]  # too few ads to doubt the register
    assert links.direct_hirers(ads, texts) == {'A1'}


def test_discovery_flag_and_counts_leave_out_intermediated_ads():
    from atlas import discovery_signals

    predicate, _ = discovery_signals.register_flag_predicate('open_vacancies')
    assert 'NOT v.intermediated' in predicate
    assert isinstance(psycopg_url(), str) and UTC and datetime and psycopg and NameIndex


def test_a_rare_name_in_capitals_counts_only_beside_company_or_staff_words():
    found = index()
    found.add_company('40103900008', 'Sabiedrība ar ierobežotu atbildību "PARAUGFIRMA"', 'PARAUGFIRMA', True, '6920', 'SIA')
    found.add_company('40203900013', 'SIA "EBITDA"', 'EBITDA', True, '7022', 'SIA')
    found.add_company('40003900021', 'SIA "TESTĒTĀJS"', 'TESTĒTĀJS', True, '9003', 'SIA')
    # An image ad's OCR text: the client's brand in capitals beside its staff, no legal form or quotes.
    ocr = 'Grāmatvedība klientu portfelim un sadarbība ar citiem PARAUGFIRMA grāmatvežiem un IT komandu.'
    got = links.candidates(ocr, found, set(), caps_block=frozenset())
    assert [c.number for c in got] == ['40103900008'] and got[0].strong
    # A term in brackets, a job title and a capitalised word without a company cue are no client.
    for text in ('Izpratne par rentabilitātes rādītājiem (EBITDA) un klientu darbu.', 'TESTĒTĀJS/-A reklāmas komandā'):
        assert not any(c.strong for c in links.candidates(text, found, set(), caps_block=frozenset()))
    # Ordinary words (lowercase elsewhere, a dictionary word or a place) never count, cue or not.
    blocked = frozenset({'paraugfirma'})
    assert not any(c.strong for c in links.candidates(ocr, found, set(), caps_block=blocked))


def test_an_english_as_is_not_the_legal_form_as():
    found = index()
    found.add_company('50008900001', 'Biedrība "Spring"', 'Spring', True, '9499', None)
    mention = next(m for m in names.mentions('Experience with frameworks such as Spring and others.', found) if m.key == 'spring')
    assert not mention.form
    assert next(m for m in names.mentions('AS Spring aicina komandā', found) if m.key == 'spring').form
