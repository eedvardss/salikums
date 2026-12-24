import os
import unicodedata
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas import services
from atlas.api import app
from atlas.core.db import engine
from atlas.models import PersonDirectoryResult
from atlas.persons import discovery

client = TestClient(app)
integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL snapshot"
)
# Synthetic companies the transaction-only fixtures attach evidence to (inserted, then rolled back).
FIXTURE_COMPANIES = (
    ("40103900008", 'SIA "Paraugfirma"'),
    ("40008900004", 'Biedrība "Testa Spārni"'),
)


def test_empty_short_and_invalid_requests_never_connect(monkeypatch):
    monkeypatch.setattr(
        discovery, "engine", lambda: pytest.fail("Must not query empty/short discovery")
    )
    for q in ("", " ", "ab", "  ab  ", "a a", "a e", ". ."):
        assert services.search_person_directory(q) == {
            "items": [],
            "total": 0,
            "limit": 20,
            "offset": 0,
        }
        assert client.get("/api/v1/person-directory", params={"q": q}).status_code == 200
    for params in (
        {"q": "x" * 201},
        {"limit": 0},
        {"limit": 51},
        {"offset": -1},
        {"offset": 10001},
    ):
        assert client.get("/api/v1/person-directory", params=params).status_code == 422


def test_union_response_model_and_mcp_strip_private_fields(monkeypatch):
    now = datetime.now(UTC)
    ur = {
        "reference": "officers:40103900008:test",
        "name": "Test Person",
        "match_method": "source_record",
        "company_count": 1,
        "role_count": 1,
        "role_kinds": ["officers"],
        "companies": [],
        "masked_code": "PRIVATE",
    }
    pro = {
        "reference": "bis:specialist:test",
        "kind": "construction_specialist",
        "source_id": "test",
        "name": "Test Person",
        "status": None,
        "issued_on": None,
        "ended_on": None,
        "source_url": "https://data.gov.lv/",
        "source_updated_at": now,
        "acquired_at": now,
        "name_keys": ["PRIVATE"],
    }
    response = {"items": [ur, pro], "total": 2, "limit": 20, "offset": 0}
    monkeypatch.setattr(services, "search_person_directory", lambda *args: response)
    api = client.get("/api/v1/person-directory?q=test")
    assert api.status_code == 200 and "PRIVATE" not in api.text
    items = api.json()["items"]
    assert "kind" not in items[0] and items[1]["kind"] == "construction_specialist"
    pytest.importorskip("mcp")
    from atlas.mcp_server import search_person_directory

    assert "PRIVATE" not in search_person_directory("test").model_dump_json()


@pytest.fixture
def directory_records(monkeypatch):
    with engine().execution_options(isolation_level="REPEATABLE READ").connect() as conn:
        transaction = conn.begin()
        try:
            for number, name in FIXTURE_COMPANIES:
                conn.execute(
                    text("""INSERT INTO companies (registration_number,name,search_name,status,data)
                    VALUES (:number,:name,lower(:name),'active','{}'::jsonb) ON CONFLICT DO NOTHING"""),
                    {"number": number, "name": name},
                )
            ur = [
                ("a", "a", "Directorytest Ābele", "officers", "40103900008"),
                ("b", "a", "Directorytest Ābele", "members", "40008900004"),
                ("c", "c", "Directorytest Ābele", "officers", "40103900008"),
                ("d", "d", "Directorytest Ābele Extra", "officers", "40103900008"),
            ]
            for row_id, group, name, kind, company in ur:
                conn.execute(
                    text("""INSERT INTO atlas_private.person_evidence
                    (reference,resolved_ref,display_name,table_name,company_number,source_id,source_name,
                     forename,surname,invalid_evidence,name_keys,match_method,resolution_reason,resolver_version)
                    VALUES (:reference,:group,:name,:kind,:company,:id,:name,'Directorytest','Ābele',false,
                            ARRAY['directorytest ābele'],'source_record','test','test')"""),
                    {
                        "reference": "officers:40103900008:directory-test-" + row_id,
                        "group": "officers:40103900008:directory-test-" + group,
                        "name": name,
                        "kind": kind,
                        "company": company,
                        "id": row_id,
                    },
                )
            now = datetime.now(UTC)
            for suffix, name in [
                ("a", "Directorytest Ābele"),
                ("b", "Directorytest Ābele"),
                ("c", "Directorytest Ābele Other"),
                ("d", "Aaa Directorytest Ābele"),
            ]:
                conn.execute(
                    text("""INSERT INTO professional_profiles
                    (reference,kind,source_id,given_name,surname,name,name_keys,search_key,status,source_url,acquired_at)
                    VALUES (:ref,'construction_specialist',:id,'Directorytest','Ābele',:name,
                            ARRAY['directorytest ābele'],:search,'Aktīvs','https://data.gov.lv/dati/dataset/test',:now)"""),
                    {
                        "ref": "bis:specialist:directory-test-" + suffix,
                        "id": suffix,
                        "name": name,
                        "search": discovery.search_text(name),
                        "now": now,
                    },
                )

            class ExistingConnection:
                def execution_options(self, **options):
                    assert options == {"isolation_level": "REPEATABLE READ"}
                    return self

                @contextmanager
                def connect(self):
                    yield conn

            monkeypatch.setattr(discovery, "engine", lambda: ExistingConnection())
            yield conn
        finally:
            transaction.rollback()


@integration
def test_global_ranking_pagination_preserve_both_sources_and_namesakes(directory_records):
    result = PersonDirectoryResult.model_validate(
        discovery.search_person_directory("Directorytest Abele", 50)
    ).model_dump(mode="json")
    assert result["total"] == 7
    items = result["items"]
    assert [item["name"] for item in items[:4]] == ["Directorytest Ābele"] * 4
    assert (
        items[4]["name"] == "Aaa Directorytest Ābele"
    )  # Alphabetically earlier partial remains below exact names.
    assert sum("kind" in item for item in items) == 4
    assert len({item["reference"] for item in items}) == 7
    pages = [
        discovery.search_person_directory("Directorytest Abele", 2, offset)
        for offset in range(0, 8, 2)
    ]
    assert all(page["total"] == 7 for page in pages)
    assert [i["reference"] for p in pages for i in p["items"]] == [i["reference"] for i in items]
    group = next(
        item
        for item in items
        if item["reference"].endswith("directory-test-a") and "kind" not in item
    )
    assert group["company_count"] == 2 and group["role_count"] == 2
    assert group["role_kinds"] == ["members", "officers"] and len(group["companies"]) == 2
    empty = discovery.search_person_directory("Directorytest Abele", 20, 10000)
    assert empty["items"] == [] and empty["total"] == 7


@integration
def test_accents_token_order_wildcards_and_api(directory_records):
    baseline = client.get("/api/v1/person-directory", params={"q": "Directorytest Abele"}).json()
    for q in (
        "Ābele Directorytest",
        "DIRECTORYTEST ĀBELE",
        unicodedata.normalize("NFD", "Directorytest Ābele"),
    ):
        response = client.get("/api/v1/person-directory", params={"q": q})
        assert response.status_code == 200 and response.json() == baseline
    assert all(
        field not in str(baseline)
        for field in ("name_keys", "masked_code", "birth_month", "resolution_reason", "search_key")
    )
    for q in ("%%%", "___", "%' OR 1=1 --", "\u0301\u0300\u0302"):
        response = client.get("/api/v1/person-directory", params={"q": q})
        assert response.status_code == 200 and response.json()["total"] == 0


@integration
def test_ur_only_directory_when_professional_tables_are_missing(directory_records, monkeypatch):
    # Simulate to_regclass returning null without dropping another task's tables.
    # Also assert that no subsequent SQL attempts to read professional relations.
    monkeypatch.setattr(discovery, "professional_available", lambda conn: False)
    original = directory_records.execute

    def execute(statement, *args, **kwargs):
        assert "professional_profiles" not in str(statement)
        return original(statement, *args, **kwargs)

    monkeypatch.setattr(directory_records, "execute", execute)
    result = discovery.search_person_directory("Directorytest Abele")
    assert result["total"] == 3 and len(result["items"]) == 3
    assert all("kind" not in item for item in result["items"])


@integration
def test_real_directory_groups_a_uniquely_linked_professional_under_its_person():
    # Picked at run time (no real person is named): a professional whose affiliated company and name
    # point to exactly one resolved UR person, whose two-word name no other person carries.
    with engine().connect() as conn:
        pick = (
            conn.execute(
                text("""SELECT p.reference, p.kind, link.ref, n.name FROM professional_profiles p
            CROSS JOIN LATERAL (
                SELECT min(e.resolved_ref) AS ref FROM professional_affiliations a
                JOIN atlas_private.person_evidence e
                  ON e.company_number=a.company_registration_number AND p.name_keys && e.name_keys
                WHERE a.profile_reference=p.reference
                HAVING count(DISTINCT e.resolved_ref)=1 AND NOT bool_or(e.invalid_evidence)) link
            JOIN atlas_private.person_search_names n ON n.resolved_ref=link.ref AND n.search_name=n.sort_name
                 AND n.sort_name ~ '^[a-z]+ [a-z]+$'
            WHERE (SELECT count(DISTINCT resolved_ref) FROM atlas_private.person_search_names o
                   WHERE o.sort_name=n.sort_name)=1
            ORDER BY p.reference LIMIT 1""")
            )
            .mappings()
            .one()
        )
        expected = (
            conn.execute(
                text("""SELECT count(DISTINCT company_number) AS companies, count(*) AS roles
            FROM atlas_private.person_evidence WHERE resolved_ref=:ref"""),
                {"ref": pick["ref"]},
            )
            .mappings()
            .one()
        )
    found = discovery.search_person_directory(pick["name"], 50)
    ur = next(
        item for item in found["items"] if "kind" not in item and item["reference"] == pick["ref"]
    )
    assert ur["company_count"] == expected["companies"] and ur["role_count"] == expected["roles"]
    assert ur["professional_match_count"] >= 1
    assert pick["kind"] in ur["professional_match_kinds"]
    # The grouped professional is shown with its person, not again as a separate result.
    assert pick["reference"] not in {item["reference"] for item in found["items"]}
    # A name shared by many people: the directory holds at least every UR namesake, each once.
    with engine().connect() as conn:
        name = conn.execute(
            text("""SELECT min(name) FROM atlas_private.person_search_names
            WHERE sort_name ~ '^[a-z]+ [a-z]+$' GROUP BY sort_name HAVING count(DISTINCT resolved_ref)>=10
            ORDER BY sort_name LIMIT 1""")
        ).scalar_one()
    result = discovery.search_person_directory(name, 50)
    assert result["total"] >= services.search_people(name)["total"] >= 10
    assert len({item["reference"] for item in result["items"]}) == len(result["items"])


def affiliate(conn, suffix, company, key="1"):
    conn.execute(
        text("""INSERT INTO professional_affiliations
        (id,profile_reference,employer_name,company_registration_number,source_url,acquired_at)
        VALUES (:id,:ref,'Test company',:company,'https://data.gov.lv/',now())"""),
        {
            "id": f"directory-test-{suffix}-{key}",
            "ref": f"bis:specialist:directory-test-{suffix}",
            "company": company,
        },
    )


@integration
def test_unique_name_and_company_grouping_before_pagination(directory_records):
    # Only UR group a has this company. Duplicate affiliations and certificates
    # must not inflate companies, UR roles, or the search result count.
    affiliate(directory_records, "a", "40008900004")
    affiliate(directory_records, "a", "40008900004", "2")
    affiliate(directory_records, "b", "40008900004")
    result = PersonDirectoryResult.model_validate(
        discovery.search_person_directory("Directorytest Abele", 50)
    ).model_dump()
    assert result["total"] == 5
    group = next(
        i for i in result["items"] if i["reference"] == "officers:40103900008:directory-test-a"
    )
    assert group["professional_match_count"] == 2
    assert group["professional_match_kinds"] == ["construction_specialist"]
    assert group["company_count"] == 2 and group["role_count"] == 2
    assert not any(
        i["reference"] in ("bis:specialist:directory-test-a", "bis:specialist:directory-test-b")
        for i in result["items"]
    )
    pages = [
        discovery.search_person_directory("Directorytest Abele", 2, offset)
        for offset in range(0, 7, 2)
    ]
    assert all(p["total"] == 5 for p in pages)
    assert [i["reference"] for p in pages for i in p["items"]] == [
        i["reference"] for i in result["items"]
    ]


@integration
def test_ambiguous_company_links_and_accent_mismatches_stay_separate(directory_records):
    affiliate(directory_records, "a", "40008900004")
    # Another company connects the same professional to multiple UR identities.
    affiliate(directory_records, "a", "40103900008", "2")
    affiliate(directory_records, "b", "40008900004")
    directory_records.execute(
        text(
            "UPDATE professional_profiles SET name_keys=ARRAY['directorytest abele'] WHERE reference='bis:specialist:directory-test-b'"
        )
    )
    result = discovery.search_person_directory("Directorytest Abele", 50)
    assert result["total"] == 7
    assert len([i for i in result["items"] if "kind" in i]) == 4


@integration
def test_group_target_is_found_through_professional_alias_without_hiding_ambiguity(
    directory_records,
):
    affiliate(directory_records, "a", "40008900004")
    directory_records.execute(
        text(
            "UPDATE professional_profiles SET name='Aliasprobe', search_key='aliasprobe' WHERE reference='bis:specialist:directory-test-a'"
        )
    )
    result = discovery.search_person_directory("Aliasprobe")
    assert result["total"] == 1
    assert result["items"][0]["reference"] == "officers:40103900008:directory-test-a"
    assert result["items"][0]["professional_match_count"] == 1
    # Uniqueness must be tested outside the query's matching names as well.
    affiliate(directory_records, "a", "40103900008", "2")
    result = discovery.search_person_directory("Aliasprobe")
    assert result["total"] == 1
    assert result["items"][0]["reference"] == "bis:specialist:directory-test-a"


@integration
def test_invalid_identity_evidence_is_not_grouped(directory_records):
    affiliate(directory_records, "a", "40008900004")
    directory_records.execute(
        text(
            "UPDATE atlas_private.person_evidence SET invalid_evidence=true WHERE reference='officers:40103900008:directory-test-b'"
        )
    )
    assert discovery.search_person_directory("Directorytest Abele")["total"] == 7
