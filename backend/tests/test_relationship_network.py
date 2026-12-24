import os

import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.companies.relationship_network import expand_network, relation


def node(id, label=None):
    return {"id": id, "label": label or id, "type": "company", "registration_number": id}


def graph_fixture():
    a, b, c, d = [node(i) for i in "abcd"]
    facts = [
        ([a, b], {"id": "ab", "source": "a", "target": "b"}),
        ([b, c], {"id": "bc", "source": "b", "target": "c"}),
        ([c, a], {"id": "ca", "source": "c", "target": "a"}),
        ([c, d], {"id": "cd", "source": "c", "target": "d"}),
        ([a, b], {"id": "ab-role2", "source": "a", "target": "b"}),
    ]

    def neighbors(frontier):
        ids = {n["id"] for n in frontier}
        return [item for item in facts if any(n["id"] in ids for n in item[0])], False

    return a, neighbors


def test_depth_expands_one_connected_graph_and_keeps_each_source_role_once():
    root, neighbors = graph_fixture()
    one = expand_network(root, neighbors, 1)
    two = expand_network(root, neighbors, 2)
    assert {n["id"] for n in one["nodes"]} == {"a", "b", "c"}
    assert one["can_expand"]
    assert {n["id"] for n in two["nodes"]} == {"a", "b", "c", "d"}
    assert len(two["edges"]) == 5 and not two["can_expand"]
    assert len({e["id"] for e in two["edges"]}) == 5
    assert expand_network(root, neighbors, 1) == one  # collapse restores same layer


def test_bounds_never_leave_orphan_edges_or_claim_complete_coverage():
    root, neighbors = graph_fixture()
    result = expand_network(root, neighbors, 4, max_nodes=2, max_edges=2)
    assert result["truncated"] and not result["can_expand"]
    assert len(result["nodes"]) <= 2 and len(result["edges"]) <= 2
    ids = {n["id"] for n in result["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in result["edges"])


def test_shared_person_requires_resolution_and_role_id_is_direction_independent():
    def row(reg, id, resolved=None):
        return {
            "company_number": reg,
            "company_name": reg,
            "table_name": "officers",
            "data": {"id": id, "name": "Same Name", "entity_type": "NATURAL_PERSON"},
            "resolved_ref": resolved,
            "display_name": None,
        }

    first = relation(row("111", 1))
    second = relation(row("222", 2))
    assert first[0][1]["id"] != second[0][1]["id"]
    first = relation(row("111", 1, "officers:111:1"))
    second = relation(row("222", 2, "officers:111:1"))
    assert first[0][1]["id"] == second[0][1]["id"]
    assert first[1]["id"] != second[1]["id"]


def test_depth_validation_does_not_run_an_unbounded_query():
    client = TestClient(app)
    for depth in (0, 5, -1, 999):
        assert (
            client.get(f"/api/v1/companies/40003900027/relationships?depth={depth}").status_code
            == 422
        )


@pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local source snapshot"
)
def test_corporate_chain_expands_without_duplicate_reverse_edges():
    from sqlalchemy import text

    from atlas.core.db import engine

    # Picked at run time (no real company is named): a company owned by a company that is itself owned
    # by a third company the first one has no direct record of.
    with engine().connect() as conn:
        root, grandparent = conn.execute(
            text("""
            SELECT a.company_number, b.data->>'legal_entity_registration_number'
            FROM source_records a
            JOIN companies parent ON parent.registration_number=a.data->>'legal_entity_registration_number'
            JOIN source_records b ON b.company_number=parent.registration_number AND b.table_name='members'
                 AND b.data->>'entity_type'='LEGAL_ENTITY'
            JOIN companies top ON top.registration_number=b.data->>'legal_entity_registration_number'
            WHERE a.table_name='members' AND a.data->>'entity_type'='LEGAL_ENTITY'
              AND top.registration_number<>a.company_number
              AND NOT EXISTS (SELECT 1 FROM source_records d WHERE d.company_number=a.company_number
                              AND d.data->>'legal_entity_registration_number'=top.registration_number)
            ORDER BY 1, 2 LIMIT 1""")
        ).one()
    client = TestClient(app)
    one = client.get(f"/api/v1/companies/{root}/relationships").json()
    two = client.get(f"/api/v1/companies/{root}/relationships?depth=2").json()
    assert one["depth"] == 1 and one["can_expand"]
    assert len(two["nodes"]) > len(one["nodes"])
    assert {n["id"] for n in one["nodes"]} <= {n["id"] for n in two["nodes"]}
    assert f"company:{grandparent}" in {n["id"] for n in two["nodes"]} - {
        n["id"] for n in one["nodes"]
    }
    assert len(two["nodes"]) == len({n["id"] for n in two["nodes"]})
    assert len(two["edges"]) == len({e["id"] for e in two["edges"]})
    ids = {n["id"] for n in two["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in two["edges"])
    for key in ("birth_date", "masked_code", "identity_number", "birth_month"):
        assert key not in str(two)
