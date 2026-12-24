import os
import unicodedata
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas import services
from atlas.api import app
from atlas.core.db import engine
from atlas.persons import search

client = TestClient(app)
integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires imported local PostgreSQL snapshot"
)
PRIVATE_FIELDS = {
    "masked_code",
    "birth_month",
    "birth_date",
    "name_keys",
    "resolution_reason",
    "resolver_version",
    "source_name",
}
ITEM_FIELDS = {
    "reference",
    "name",
    "match_method",
    "company_count",
    "role_count",
    "role_kinds",
    "companies",
}


# Synthetic companies the transaction-only fixtures attach evidence to (inserted, then rolled back).
FIXTURE_COMPANIES = (
    ("40103900008", 'SIA "Paraugfirma"'),
    ("40008900004", 'Biedrība "Testa Spārni"'),
)


def add_fixture_companies(conn):
    for number, name in FIXTURE_COMPANIES:
        conn.execute(
            text("""INSERT INTO companies (registration_number,name,search_name,status,data)
            VALUES (:number,:name,lower(:name),'active','{}'::jsonb) ON CONFLICT DO NOTHING"""),
            {"number": number, "name": name},
        )


def test_empty_and_short_queries_do_not_connect(monkeypatch):
    def no_database():
        pytest.fail("Short person searches must not query PostgreSQL")

    monkeypatch.setattr(search, "engine", no_database)
    # 'a a', 'a e', '. .': three characters, yet no word that narrows the roster.
    for query in ("", " ", "a", "ab", "  ab  ", "a a", "a e", ". .", "ab c", "\u0301\u0301\u0301"):
        assert services.search_people(query) == {"items": [], "total": 0, "limit": 20, "offset": 0}
        response = client.get("/api/v1/people", params={"q": query})
        assert response.status_code == 200 and response.json()["items"] == []


@pytest.mark.parametrize(
    "params", [{"q": "a" * 201}, {"limit": 0}, {"limit": 51}, {"offset": -1}, {"offset": 10001}]
)
def test_invalid_search_parameters_are_rejected(params):
    assert client.get("/api/v1/people", params=params).status_code == 422


def test_rest_and_mcp_response_models_drop_private_fields(monkeypatch):
    item = {
        "reference": "officers:40103900008:1",
        "name": "Example Person",
        "match_method": "source_record",
        "company_count": 1,
        "role_count": 1,
        "role_kinds": ["officers"],
        "companies": [
            {"registration_number": "40103900008", "name": "PARAUGFIRMA", "masked_code": "PRIVATE"}
        ],
        **{field: "PRIVATE" for field in PRIVATE_FIELDS},
    }
    monkeypatch.setattr(
        services,
        "search_people",
        lambda *args: {"items": [item], "total": 1, "limit": 20, "offset": 0, "private": "PRIVATE"},
    )
    response = client.get("/api/v1/people?q=example")
    assert response.status_code == 200 and "PRIVATE" not in response.text
    assert set(response.json()["items"][0]) == ITEM_FIELDS
    pytest.importorskip("mcp")
    from atlas.mcp_server import search_people

    assert "PRIVATE" not in search_people("example").model_dump_json()


def rows(sql, **params):
    with engine().connect() as conn:
        return conn.execute(text(sql), params).mappings().all()


# People are picked from the snapshot at run time; the tests name no real person.
# A name-mask person in at least four companies whose two-word name no other group carries.
UNIQUE_NAMED_PERSON = """
WITH unique_names AS (SELECT sort_name FROM atlas_private.person_search_names
                      GROUP BY sort_name HAVING count(DISTINCT resolved_ref)=1),
groups AS (SELECT resolved_ref FROM atlas_private.person_evidence GROUP BY resolved_ref
           HAVING count(DISTINCT company_number)>=4 AND bool_and(match_method='name_mask')
              AND count(DISTINCT table_name)>=2)
SELECT n.resolved_ref, n.name FROM atlas_private.person_search_names n JOIN groups USING (resolved_ref)
WHERE n.sort_name IN (SELECT sort_name FROM unique_names) AND n.sort_name ~ '^[a-z]+ [a-z]+$'
  AND n.search_name=n.sort_name
ORDER BY n.resolved_ref LIMIT 1"""
# A two-word name shared by 10-40 people that also occurs, reversed, inside a longer three-word name.
COMMON_NAME = """
WITH common AS (SELECT sort_name, count(DISTINCT resolved_ref) AS people FROM atlas_private.person_search_names
                WHERE sort_name ~ '^[a-z]+ [a-z]+$' GROUP BY sort_name
                HAVING count(DISTINCT resolved_ref) BETWEEN 10 AND 40),
longer AS (SELECT DISTINCT split_part(sort_name,' ',2)||' '||split_part(sort_name,' ',1) AS reversed_head,
                  name AS longer_name
           FROM atlas_private.person_search_names WHERE sort_name ~ '^[a-z]+ [a-z]+ [a-z]+$')
SELECT c.sort_name, c.people, min(l.longer_name) AS longer_name,
       (SELECT min(n.name) FROM atlas_private.person_search_names n WHERE n.sort_name=c.sort_name) AS name
FROM common c JOIN longer l ON l.reversed_head=c.sort_name
GROUP BY c.sort_name, c.people ORDER BY c.people DESC, c.sort_name LIMIT 1"""


@integration
def test_real_person_discovery_counts_all_roles_and_opens_same_profile():
    pick = rows(UNIQUE_NAMED_PERSON)[0]
    first, last = pick["name"].split()
    expected = rows(
        """SELECT count(DISTINCT company_number) AS company_count, count(*) AS role_count,
        array_agg(DISTINCT table_name ORDER BY table_name) AS role_kinds
        FROM atlas_private.person_evidence WHERE resolved_ref=:ref""",
        ref=pick["resolved_ref"],
    )[0]
    results = [
        client.get("/api/v1/people", params={"q": query}).json()
        for query in (pick["name"], f"{last.lower()} {first.upper()}", f"  {first}   {last}  ")
    ]
    assert results[0] == results[1] == results[2]
    assert results[0]["total"] >= 1
    item = results[0]["items"][0]  # the only group with this exact name ranks first
    assert item["reference"] == pick["resolved_ref"]
    assert item["name"] == pick["name"] and item["match_method"] == "name_mask"
    assert item["company_count"] == expected["company_count"] >= 4
    assert item["role_count"] == expected["role_count"]
    assert item["role_kinds"] == expected["role_kinds"]
    assert len(item["companies"]) == 3  # a bounded sample of the person's companies
    assert len({c["registration_number"] for c in item["companies"]}) == 3
    assert set(item) == ITEM_FIELDS
    assert all(set(c) == {"registration_number", "name"} for c in item["companies"])
    overview = client.get("/api/v1/people/" + item["reference"]).json()
    assert overview["company_count"] == item["company_count"]
    assert overview["role_count"] == item["role_count"]


@integration
def test_namesakes_accents_token_order_and_pagination():
    pick = rows(COMMON_NAME)[0]
    name, folded = pick["name"], pick["sort_name"]
    first = client.get("/api/v1/people", params={"q": name, "limit": 50}).json()
    assert first["total"] >= pick["people"] >= 10
    reversed_upper = " ".join(reversed(folded.split())).upper()
    for query in (folded, reversed_upper, unicodedata.normalize("NFD", name)):
        assert client.get("/api/v1/people", params={"q": query, "limit": 50}).json() == first
    pages = [first] + [
        client.get("/api/v1/people", params={"q": folded, "limit": 50, "offset": offset}).json()
        for offset in range(50, first["total"], 50)
    ]
    assert all(page["total"] == first["total"] for page in pages)
    items = [item for page in pages for item in page["items"]]
    refs = [item["reference"] for item in items]
    assert len(refs) == len(set(refs)) == first["total"]
    # No group collects every namesake's companies or roles.
    totals = rows(
        """SELECT count(DISTINCT company_number) AS companies, count(*) AS roles
        FROM atlas_private.person_evidence e JOIN atlas_private.person_search_names n USING (resolved_ref)
        WHERE n.sort_name=:name""",
        name=folded,
    )[0]
    exact = [item for item in items if unicodedata.normalize("NFC", item["name"]) == name]
    assert len(exact) >= 2
    assert all(item["role_count"] < totals["roles"] for item in exact)
    # Exact full names must precede longer containing variants, without filtering those variants
    # out or merging the many distinct namesake records.
    names = [item["name"] for item in items]
    assert names[0] == name
    assert pick["longer_name"] in names
    assert max(i for i, n in enumerate(names) if n == name) < names.index(pick["longer_name"])
    empty = client.get("/api/v1/people", params={"q": folded, "offset": 10000}).json()
    assert empty["total"] == first["total"] and empty["items"] == []


@integration
@pytest.mark.parametrize("query", ["%%%", "___", "%' OR 1=1 --", "\\\\\\"])
def test_search_metacharacters_are_literal(query):
    response = client.get("/api/v1/people", params={"q": query})
    assert response.status_code == 200
    assert response.json()["total"] == 0


@integration
def test_matched_spelling_does_not_filter_other_evidence_in_group(monkeypatch):
    # Transaction-only evidence fixture, always rolled back. Two spellings belong
    # to one existing resolver group; another identical name is a separate group.
    with engine().connect() as conn:
        transaction = conn.begin()
        try:
            add_fixture_companies(conn)
            records = [
                (
                    "test-person-search-a",
                    "test-person-search-a",
                    "Testa Ābele",
                    "officers",
                    "40103900008",
                ),
                (
                    "test-person-search-b",
                    "test-person-search-a",
                    "Testa Othername",
                    "members",
                    "40008900004",
                ),
                (
                    "test-person-search-c",
                    "test-person-search-c",
                    "Testa Ābele",
                    "beneficial_owners",
                    "40103900008",
                ),
            ]
            for reference, group, name, kind, company in records:
                conn.execute(
                    text("""INSERT INTO atlas_private.person_evidence
                    (reference,resolved_ref,display_name,table_name,company_number,source_id,source_name,
                     forename,surname,invalid_evidence,name_keys,match_method,resolution_reason,resolver_version)
                    VALUES (:reference,:group,:name,:kind,:company,'test','test','test','test',false,
                            ARRAY['test'],'source_record','test','test')"""),
                    {
                        "reference": reference,
                        "group": group,
                        "name": name,
                        "kind": kind,
                        "company": company,
                    },
                )

            class ExistingConnection:
                @contextmanager
                def connect(self):
                    yield conn

            monkeypatch.setattr(search, "engine", lambda: ExistingConnection())
            result = services.search_people("Testa Abele")
            assert result["total"] == 2
            groups = {item["reference"]: item for item in result["items"]}
            merged = groups["test-person-search-a"]
            assert merged["company_count"] == 2 and merged["role_count"] == 2
            assert merged["role_kinds"] == ["members", "officers"]
            assert len(merged["companies"]) == 2
            assert groups["test-person-search-c"]["role_count"] == 1
        finally:
            transaction.rollback()


@integration
def test_search_names_match_a_full_rebuild_from_published_evidence():
    # Built with person_evidence and kept in step by triggers: never stale.
    rebuilt = search.search_names_sql("atlas_private.person_evidence")
    with engine().connect() as conn:
        for left, right in (
            (search.SEARCH_NAMES, f"({rebuilt}) rebuilt"),
            (f"({rebuilt}) rebuilt", search.SEARCH_NAMES),
        ):
            assert (
                conn.execute(
                    text(f"""SELECT count(*) FROM (
                SELECT resolved_ref,search_name,name,sort_name FROM {left}
                EXCEPT ALL SELECT resolved_ref,search_name,name,sort_name FROM {right}) diff""")
                ).scalar_one()
                == 0
            )


@integration
def test_evidence_edits_refresh_search_names_in_the_same_transaction(monkeypatch):
    # Rights-request deletions and label backfills edit published evidence in place.
    with engine().connect() as conn:
        transaction = conn.begin()
        try:
            add_fixture_companies(conn)
            for reference, name in (
                ("test-search-names-a", "Triggertest Ābele"),
                ("test-search-names-b", "Triggertest Zzz"),
            ):
                conn.execute(
                    text("""INSERT INTO atlas_private.person_evidence
                    (reference,resolved_ref,display_name,table_name,company_number,source_id,source_name,
                     forename,surname,invalid_evidence,name_keys,match_method,resolution_reason,resolver_version)
                    VALUES (:reference,'test-search-names-a',:name,'officers','40103900008','test','test','test',
                            'test',false,ARRAY['test'],'source_record','test','test')"""),
                    {"reference": reference, "name": name},
                )

            class ExistingConnection:
                @contextmanager
                def connect(self):
                    yield conn

            monkeypatch.setattr(search, "engine", lambda: ExistingConnection())
            # Either spelling finds the group, which shows its whole-group name.
            for query in ("Triggertest Abele", "triggertest zzz"):
                result = services.search_people(query)
                assert result["total"] == 1 and result["items"][0]["name"] == "Triggertest Zzz"
                assert result["items"][0]["role_count"] == 2
            conn.execute(
                text(
                    "UPDATE atlas_private.person_evidence SET display_name='Triggertest Renamed' WHERE reference='test-search-names-b'"
                )
            )
            assert services.search_people("Triggertest Zzz")["total"] == 0
            assert (
                services.search_people("Triggertest")["items"][0]["name"] == "Triggertest Renamed"
            )
            conn.execute(
                text(
                    "DELETE FROM atlas_private.person_evidence WHERE reference LIKE 'test-search-names-%'"
                )
            )
            assert services.search_people("Triggertest")["total"] == 0
            assert (
                conn.execute(
                    text(
                        "SELECT count(*) FROM atlas_private.person_search_names WHERE resolved_ref='test-search-names-a'"
                    )
                ).scalar_one()
                == 0
            )
        finally:
            transaction.rollback()
