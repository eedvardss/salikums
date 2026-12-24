import os
import unicodedata
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas.api import app
from atlas.core.db import engine
from atlas.persons import professional_service as service
from atlas.persons.professional_models import ProfessionalMatches, ProfessionalOverview

client = TestClient(app)
integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local imported snapshot"
)
# Synthetic companies the transaction-only fixture attaches records to (inserted, then rolled back).
FIXTURE_COMPANIES = (
    ("40103900008", 'SIA "Paraugfirma"'),
    ("40008900004", 'Biedrība "Testa Spārni"'),
)


def test_short_search_and_bounds(monkeypatch):
    monkeypatch.setattr(
        service, "engine", lambda: pytest.fail("Short search must not query database")
    )
    assert client.get("/api/v1/professionals?q=ab").json()["items"] == []
    for q in ("a e", "a a", ". ."):  # three characters but no word that narrows the roster
        assert service.search_professionals(q) == {
            "items": [],
            "total": 0,
            "limit": 20,
            "offset": 0,
        }
    for params in ({"limit": 0}, {"limit": 51}, {"offset": -1}, {"q": "x" * 201}):
        assert client.get("/api/v1/professionals", params=params).status_code == 422
    assert client.get("/api/v1/professionals/not-an-id").status_code == 404


@pytest.fixture
def isolated_professionals(monkeypatch):
    with engine().connect() as conn:
        transaction = conn.begin()
        now = datetime.now(UTC)
        try:
            for number, name in FIXTURE_COMPANIES:
                conn.execute(
                    text("""INSERT INTO companies (registration_number,name,search_name,status,data)
                    VALUES (:number,:name,lower(:name),'active','{}'::jsonb) ON CONFLICT DO NOTHING"""),
                    {"number": number, "name": name},
                )
            for suffix, name, keys, company in (
                (
                    "match",
                    "Testpersona Ābele",
                    ["testpersona ābele", "ābele testpersona"],
                    "40103900008",
                ),
                (
                    "name-only",
                    "Testpersona Ābele",
                    ["testpersona ābele", "ābele testpersona"],
                    "40008900004",
                ),
                ("company-only", "Cita Persona", ["cita persona", "persona cita"], "40103900008"),
                (
                    "folded-only",
                    "Testpersona Abele",
                    ["testpersona abele", "abele testpersona"],
                    "40103900008",
                ),
                ("foreign", "Testpersona Ābele", ["testpersona ābele", "ābele testpersona"], None),
            ):
                ref = "bis:specialist:atlas-test-" + suffix
                conn.execute(
                    text("""INSERT INTO professional_profiles
                    (reference,kind,source_id,given_name,surname,name,name_keys,search_key,source_url,acquired_at)
                    VALUES (:ref,'construction_specialist',:id,'Testpersona','Ābele',:name,:keys,:search,'https://data.gov.lv/dati/dataset/test',:now)"""),
                    {
                        "ref": ref,
                        "id": suffix,
                        "name": name,
                        "keys": keys,
                        "search": service.search_text(name),
                        "now": now,
                    },
                )
                for index in range(2 if suffix == "match" else 1):
                    conn.execute(
                        text("""INSERT INTO professional_affiliations
                        (id,profile_reference,employer_name,employer_country,employer_registration_number,company_registration_number,started_on,source_url,acquired_at)
                        VALUES (:id,:ref,'Test Company',:country,'40103900008',:company,'2020-01-01','https://data.gov.lv/dati/dataset/test',:now)"""),
                        {
                            "id": ref + str(index),
                            "ref": ref,
                            "country": "EE" if suffix == "foreign" else "LV",
                            "company": company,
                            "now": now,
                        },
                    )
            conn.execute(
                text("""INSERT INTO atlas_private.person_evidence
                (reference,company_number,table_name,source_id,source_name,forename,surname,invalid_evidence,resolved_ref,display_name,name_keys,match_method,resolution_reason,resolver_version)
                VALUES ('officers:40103900008:atlas-professional-test','40103900008','officers','atlas-professional-test','Testpersona Ābele','','',false,'atlas-test-group','Testpersona Ābele',ARRAY['testpersona ābele','ābele testpersona'],'source_record','test','test')""")
            )

            class ExistingConnection:
                @contextmanager
                def connect(self):
                    yield conn

            monkeypatch.setattr(service, "engine", lambda: ExistingConnection())
            yield conn
        finally:
            transaction.rollback()


@integration
def test_matching_requires_accent_preserving_name_and_explicit_company(isolated_professionals):
    result = ProfessionalMatches.model_validate(
        service.get_professional_matches("officers:40103900008:atlas-professional-test")
    )
    assert result.total == 1
    match = result.items[0]
    assert match.reference == "bis:specialist:atlas-test-match"
    assert match.match_status == "candidate"
    assert match.evidence == ["exact_name", "shared_company"]
    assert match.shared_company_count == 1 and len(match.companies) == 1
    for field in ("name_keys", "masked_code", "birth_month", "search_key"):
        assert field not in result.model_dump_json()
    assert (
        isolated_professionals.execute(
            text(
                "SELECT count(*) FROM atlas_private.person_evidence WHERE resolved_ref='atlas-test-group'"
            )
        ).scalar_one()
        == 1
    )


@integration
def test_professional_discovery_is_broader_than_identity_matching(isolated_professionals):
    results = [
        service.search_professionals(query)
        for query in (
            "Testpersona Abele",
            "Ābele Testpersona",
            unicodedata.normalize("NFD", "Testpersona Ābele"),
        )
    ]
    assert results[0] == results[1] == results[2]
    assert results[0]["total"] == 4
    assert len({r["reference"] for r in results[0]["items"]}) == 4
    for literal in ("%%%", "___", "%' OR 1=1 --"):
        assert service.search_professionals(literal)["total"] == 0


@integration
def test_detail_pagination_is_complete_and_namespaced(isolated_professionals):
    first = ProfessionalOverview.model_validate(
        service.get_professional("bis:specialist:atlas-test-match", limit=1)
    )
    second = service.get_professional(
        "bis:specialist:atlas-test-match", limit=1, affiliation_offset=1
    )
    assert first.affiliations.total == 2
    assert first.affiliations.items[0].id != second["affiliations"]["items"][0]["id"]
    assert first.affiliations.items[0].company_available
    assert not service.get_professional("bis:specialist:atlas-test-foreign")["affiliations"][
        "items"
    ][0]["company_available"]
    with pytest.raises(service.ProfessionalNotFound):
        service.get_professional("bis:specialist:atlas-test-missing")


@integration
def test_real_feed_contract_and_encoded_reference():
    with engine().connect() as conn:
        kinds = conn.execute(
            text("SELECT kind,count(*) FROM professional_profiles GROUP BY kind")
        ).all()
        assert {"construction_specialist", "construction_inspector", "energy_expert"} <= {
            kind for kind, _ in kinds
        }
        assert all(count > 0 for _, count in kinds)
        reference = conn.execute(
            text(
                "SELECT reference FROM professional_profiles WHERE reference LIKE '%:encoded:%' LIMIT 1"
            )
        ).scalar_one()
    response = client.get("/api/v1/professionals/" + reference)
    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["reference"] == reference
    assert "name_keys" not in response.text and "personal_code" not in response.text
