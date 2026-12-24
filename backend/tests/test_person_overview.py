import os

import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.persons.presentation import PersonNotFound, parse_reference, person_reference
from atlas.persons.service import public_role

client = TestClient(app)
integration = pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires imported local PostgreSQL snapshot"
)

# Real companies and people are picked from the snapshot at run time; the tests name none of them.
# A company whose sole person (every role row resolves to one group with no other company) is its only
# member, and which absorbed another company in a reorganization and has former names.
REORGANIZED_ONE_PERSON_COMPANY = """
WITH reorg AS (
    SELECT DISTINCT company_number, data->>'source_entity_regcode' AS predecessor FROM source_records
    WHERE table_name='reorganizations' AND data->>'final_entity_regcode'=company_number
      AND coalesce(data->>'source_entity_regcode','') NOT IN ('', company_number)),
ev AS (
    SELECT company_number, min(resolved_ref) AS ref, count(*) AS roles FROM atlas_private.person_evidence
    WHERE company_number IN (SELECT company_number FROM reorg)
    GROUP BY company_number HAVING count(DISTINCT resolved_ref)=1)
SELECT ev.company_number, ev.ref, ev.roles, min(reorg.predecessor) AS predecessor FROM ev JOIN reorg USING (company_number)
WHERE (SELECT count(DISTINCT company_number) FROM atlas_private.person_evidence p WHERE p.resolved_ref=ev.ref)=1
  AND (SELECT count(*) FROM source_records s WHERE s.company_number=ev.company_number
       AND s.table_name IN ('officers','members','stockholders','beneficial_owners'))=ev.roles
  AND (SELECT count(*) FROM source_records s WHERE s.company_number=ev.company_number AND s.table_name='members')=1
  AND EXISTS (SELECT 1 FROM source_records s WHERE s.company_number=ev.company_number AND s.table_name='register_name_history')
GROUP BY ev.company_number, ev.ref, ev.roles ORDER BY ev.company_number LIMIT 200"""
# A company whose every role row (at least two, one a beneficial owner) resolves to ONE name-mask
# person who also holds roles in other companies.
NAME_MASK_PERSON_COMPANY = """
WITH ev AS (
    SELECT company_number, min(resolved_ref) AS ref, count(*) AS roles FROM atlas_private.person_evidence
    GROUP BY company_number
    HAVING count(DISTINCT resolved_ref)=1 AND count(*)>=2 AND bool_and(match_method='name_mask')
       AND bool_or(table_name='beneficial_owners') AND NOT bool_or(invalid_evidence))
SELECT ev.company_number, ev.ref, ev.roles FROM ev
JOIN companies c ON c.registration_number=ev.company_number AND c.status='active'
WHERE (SELECT count(*) FROM source_records s WHERE s.company_number=ev.company_number
       AND s.table_name IN ('officers','members','stockholders','beneficial_owners'))=ev.roles
  AND (SELECT count(DISTINCT company_number) FROM atlas_private.person_evidence p WHERE p.resolved_ref=ev.ref)>=2
ORDER BY ev.company_number LIMIT 1"""


def query(sql, **params):
    from sqlalchemy import text

    from atlas.core.db import engine

    with engine().connect() as conn:
        return conn.execute(text(sql), params).mappings().all()


def group_totals(ref):
    """Roles and distinct companies of one resolved group, counted straight from the evidence."""
    return query(
        """SELECT count(*) AS role_count,count(DISTINCT e.company_number) AS company_count
        FROM atlas_private.person_evidence e JOIN source_records s ON s.company_number=e.company_number
        AND s.table_name=e.table_name AND s.source_id=e.source_id
        JOIN companies c ON c.registration_number=e.company_number WHERE e.resolved_ref=:ref""",
        ref=ref,
    )[0]


@integration
def test_source_enrichment_keeps_company_history_separate_from_person_relationships():
    from atlas.persons.enrichment import ownership_percentages

    # The sole member whose holding reconciles with the registered capital owns 100 %.
    for row in query(REORGANIZED_ONE_PERSON_COMPANY):
        records = {}
        for record in query(
            """SELECT table_name,data FROM source_records WHERE company_number=:reg
                AND table_name IN ('members','members_joint_owners','stockholders','equity_capitals')""",
            reg=row["company_number"],
        ):
            records.setdefault(record["table_name"], []).append(record["data"])
        if list(ownership_percentages(records).values()) == [100.0]:
            break
    else:
        pytest.skip("no reorganized single-owner company with reconciling capital in this snapshot")
    reg, predecessor = row["company_number"], row["predecessor"]
    company = client.get(f"/api/v1/companies/{reg}").json()
    assert len(company["people"]["groups"]) == 1
    reference = company["people"]["groups"][0]["person_ref"]
    response = client.get(f"/api/v1/people/{reference}")
    assert response.status_code == 200
    person = response.json()
    assert person["company_count"] == 1 and person["role_count"] == row["roles"]
    association = person["associations"][0]
    member = next(r for r in association["roles"] if r["source_kind"] == "members")
    assert member["ownership_percent"] == 100
    company_member = next(
        r for r in company["people"]["groups"][0]["roles"] if r["source_kind"] == "members"
    )
    assert company_member["ownership_percent"] == member["ownership_percent"]
    assert company_member["effective_from"] == member["effective_from"]
    assert company_member["registered_on"] == member["registered_on"]
    names = {
        (r["data"].get("date_to") or "", r["data"]["name"])
        for r in query(
            "SELECT data FROM source_records WHERE company_number=:reg AND table_name='register_name_history'",
            reg=reg,
        )
        if (r["data"].get("name") or "").strip()
    }
    assert association["history"]["former_name_count"] == len(names) >= 1
    assert association["history"]["reorganization_count"] >= 1
    assert predecessor in {
        r["source_company_number"] for r in association["history"]["reorganizations"]
    }
    assert all(
        r["target_company_number"] == reg
        for r in association["history"]["reorganizations"]
        if r["source_company_number"] == predecessor
    )
    # Corporate predecessors must not become additional personal affiliations.
    assert [a["company"]["registration_number"] for a in person["associations"]] == [reg]


def test_reference_is_a_source_anchor_and_rejects_non_people():
    assert (
        person_reference(
            "officers",
            "40103900008",
            {"id": 1, "name": "Pēteris Testiņš", "entity_type": "NATURAL_PERSON"},
        )
        == "officers:40103900008:1"
    )
    for entity_type in ["LEGAL_ENTITY", "FOREIGN_ENTITY", "JOINT_OWNERS", "DEPOSITORY", None]:
        assert (
            person_reference(
                "members",
                "40103900008",
                {"id": 1, "name": "Pēteris Testiņš", "entity_type": entity_type},
            )
            is None
        )
    assert (
        person_reference(
            "officers", "40103900008", {"id": 1, "name": "", "entity_type": "NATURAL_PERSON"}
        )
        is None
    )
    assert parse_reference("beneficial_owners:40103900008:123") == (
        "beneficial_owners",
        "40103900008",
        "123",
    )
    for ref in [
        "anything",
        "officers:wrong:1",
        "members:40103900008:1 OR 1=1",
        "companies:40103900008:1",
    ]:
        with pytest.raises(PersonNotFound):
            parse_reference(ref)


def test_only_public_business_fields_are_exposed_and_zero_is_kept():
    role = public_role(
        "members",
        {
            "id": 1,
            "name": "Pēteris Testiņš",
            "entity_type": "NATURAL_PERSON",
            "number_of_shares": 0,
            "share_nominal_value": 0,
            "birth_date": "PRIVATE",
            "latvian_identity_number_masked": "PRIVATE",
            "email": "PRIVATE",
            "phone": "PRIVATE",
        },
        {},
    )
    assert role["shares"] == 0 and role["nominal_value"] == 0
    assert "PRIVATE" not in str(role)


def test_bad_reference_and_pagination_are_rejected_without_database():
    assert client.get("/api/v1/people/invalid").status_code == 404
    assert client.get("/api/v1/people/officers:40103900008:1?limit=1000").status_code == 422
    assert client.get("/api/v1/people/officers:40103900008:1?offset=-1").status_code == 422


@integration
def test_real_person_overview_evidence_matches_pagination_and_graph_links():
    pick = query(NAME_MASK_PERSON_COMPANY)[0]
    reg = pick["company_number"]
    expected = group_totals(pick["ref"])
    display = query(
        "SELECT min(display_name) AS name FROM atlas_private.person_evidence WHERE resolved_ref=:ref",
        ref=pick["ref"],
    )[0]["name"]
    company = client.get(f"/api/v1/companies/{reg}").json()
    reference = company["people"]["groups"][0]["person_ref"]
    assert reference.startswith(
        f"beneficial_owners:{reg}:"
    )  # the structured-name role is the profile origin
    response = client.get(f"/api/v1/people/{reference}?limit=1")
    assert response.status_code == 200, response.text
    person = response.json()
    assert person["name"] == display and person["match_method"] == "name_mask"
    assert person["origin_company"]["registration_number"] == reg
    assert person["associations"][0]["is_origin"]
    assert len(person["associations"][0]["roles"]) == pick["roles"]
    assert person["company_count"] == expected["company_count"] >= 2
    assert person["role_count"] == expected["role_count"]
    assert pick["ref"] not in {c["reference"] for c in person["candidates"]["items"]}
    assert person["sources"] and person["snapshot_at"]
    assert all(
        key not in response.text for key in ["birth_date", "identity_number", "personal_code"]
    )
    page = client.get(f"/api/v1/people/{reference}?limit=1&offset=1").json()
    assert page["associations"][0]["company"]["registration_number"] != reg
    assert page["company_count"] == person["company_count"]
    graph = client.get(f"/api/v1/companies/{reg}/relationships").json()
    assert all(node["person_ref"] for node in graph["nodes"] if node["type"] == "person")
    assert client.get(f"/api/v1/people/officers:{reg}:nonexistent").status_code == 404


@integration
def test_common_name_does_not_collect_every_namesake_and_candidates_are_separate():
    # The name shared by the most masked personal codes that also has unmasked namesake records.
    key = query("""WITH k AS (SELECT name_keys[1] AS key,count(DISTINCT masked_code) AS masks
            FROM atlas_private.person_evidence WHERE match_method='name_mask' GROUP BY 1
            HAVING count(DISTINCT masked_code)>=10)
        SELECT key FROM k WHERE EXISTS (SELECT 1 FROM atlas_private.person_evidence u
            WHERE u.name_keys && ARRAY[k.key] AND u.masked_code IS NULL AND u.birth_month IS NULL)
        ORDER BY masks DESC, key LIMIT 1""")[0]["key"]
    stats = query(
        """SELECT count(*) AS roles,count(DISTINCT company_number) AS companies,
        count(DISTINCT masked_code) AS discriminators,count(DISTINCT resolved_ref) AS groups
        FROM atlas_private.person_evidence WHERE name_keys && ARRAY[:key]""",
        key=key,
    )[0]
    ref = query(
        """SELECT resolved_ref FROM atlas_private.person_evidence
        WHERE name_keys && ARRAY[:key] AND match_method='name_mask'
        GROUP BY resolved_ref ORDER BY count(DISTINCT company_number) DESC,resolved_ref LIMIT 1""",
        key=key,
    )[0]["resolved_ref"]
    # Different masked codes are never merged into one person.
    assert stats["groups"] >= stats["discriminators"] >= 10
    response = client.get(f"/api/v1/people/{ref}")
    assert response.status_code == 200
    result = response.json()
    assert result["match_method"] == "name_mask"
    assert 1 <= result["company_count"] < stats["companies"]
    assert result["role_count"] < stats["roles"]
    # Unmasked namesakes are suggested separately; differently masked ones are not suggested at all.
    assert 1 <= result["candidates"]["total"] < stats["groups"]
    for candidate in result["candidates"]["items"]:
        other = client.get(f"/api/v1/people/{candidate['reference']}").json()
        assert other["match_method"] == "source_record"
        assert other["role_count"] == 1 and other["company_count"] == 1
    all_company_ids = {a["company"]["registration_number"] for a in result["associations"]}
    assert len(all_company_ids) <= result["company_count"]
    assert not any(
        field in response.text
        for field in ("birth_date", "birth_month", "masked_code", "identity_number", "name_keys")
    )


@integration
def test_company_graph_groups_use_the_same_resolution_and_keep_every_role():
    pick = query(NAME_MASK_PERSON_COMPANY)[0]
    reg = pick["company_number"]
    data = client.get(f"/api/v1/companies/{reg}").json()
    graph = client.get(f"/api/v1/companies/{reg}/relationships").json()
    people = [node for node in graph["nodes"] if node["type"] == "person"]
    assert len(people) == len(data["people"]["groups"]) == 1
    # One edge per role, all from the one person to this company (the company's own holdings elsewhere
    # are company-to-company edges).
    person_edges = [
        edge for edge in graph["edges"] if people[0]["id"] in (edge["source"], edge["target"])
    ]
    assert len(person_edges) == pick["roles"]
    assert {(edge["source"], edge["target"]) for edge in person_edges} == {
        (people[0]["id"], f"company:{reg}")
    }
    linked = client.get("/api/v1/people/" + people[0]["person_ref"]).json()
    expected = group_totals(pick["ref"])
    assert (
        linked["company_count"] == expected["company_count"]
        and linked["role_count"] == expected["role_count"]
    )
