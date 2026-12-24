"""Do not merge framework lots/parties, title matches or conflicting lineage."""

import os
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from atlas.core.publication import PublicationUnavailable
from atlas.procurement import contract_history as module


def occurrence(document, parent=None, *, suffix="1", **updates):
    return {
        "id": f"40000000001:eis_e_iepirkumi_rezultati_2026:{suffix}",
        "history_reference": f"40000000001:eis_e_iepirkumi_rezultati_2026:{suffix}",
        "role": "supplier",
        "company": {"registration_number": "40000000001", "name": "Supplier"},
        "buyer": {"registration_number": "40000000002", "name": "Buyer"},
        "supplier": {"registration_number": "40000000001", "name": "Supplier"},
        "title": "Same title",
        "procurement_identifier": "Source 1/2026",
        "procurement_id": "100",
        "lot_number": "1",
        "lot_title": "First lot",
        "document_id": document,
        "related_document_id": parent,
        "document_kind": "Līgums",
        "signed_on": "2026-01-01",
        "published_on": "2026-01-02",
        "starts_on": None,
        "ends_on": None,
        "amount": 100,
        "currency": "EUR",
        "initial_amount": 100,
        "initial_currency": "EUR",
        "source_id": f"eis_e_iepirkumi_rezultati_2026:{suffix}",
        "source_file": "eis_e_iepirkumi_rezultati_2026.csv",
        "source_url": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/100",
        "iub_url": None,
        **updates,
    }


def test_explicit_linked_chain_collapses_only_identical_role_copies():
    first = occurrence("10", "10")
    second = occurrence(
        "11", "10", suffix="2", document_kind="Grozījumi", amount=120, published_on="2026-02-01"
    )
    third = occurrence(
        "12", "11", suffix="3", document_kind="Grozījumi", amount=125, published_on="2026-03-01"
    )
    buyer_copy = {
        **second,
        "id": "40000000002:eis_e_iepirkumi_rezultati_2026:2",
        "role": "buyer",
        "company": second["buyer"],
    }
    result = module.build_history(second, [first, second, third, buyer_copy])
    assert result["document_count"] == result["state_count"] == 3
    assert result["source_occurrence_count"] == 4
    assert [event["document_id"] for event in result["events"]] == ["10", "11", "12"]
    assert len(result["events"][1]["source_occurrences"]) == 2
    assert [event["amount"] for event in result["events"]] == [100, 120, 125]
    assert "paid_amount" not in result and "total_amount" not in result


def test_same_title_or_different_lot_party_procurement_never_creates_lineage():
    anchor = occurrence("10", "10")
    unrelated = [
        occurrence("99", "99", suffix="2"),
        occurrence("11", "10", suffix="3", lot_number="2"),
        occurrence(
            "12",
            "10",
            suffix="4",
            supplier={"registration_number": "40000000003", "name": "Other supplier"},
        ),
        occurrence("13", "10", suffix="5", procurement_id="101"),
    ]
    result = module.build_history(anchor, [anchor, *unrelated])
    assert result["document_count"] == result["source_occurrence_count"] == 1


def test_unknown_party_or_identifier_returns_only_the_anchor():
    for change in [
        {"buyer": None},
        {"supplier": None},
        {"procurement_id": None},
        {"document_id": None},
    ]:
        anchor = occurrence("10", "10", **change)
        other = occurrence("11", "10", suffix="2", **change)
        result = module.build_history(anchor, [anchor, other])
        assert result["source_occurrence_count"] == 1
        assert result["warnings"]


def test_conflicting_parent_ids_do_not_merge_different_histories():
    anchor = occurrence("11", "10")
    conflict = occurrence("11", "99", suffix="2")
    result = module.build_history(
        anchor,
        [anchor, conflict, occurrence("10", "10", suffix="3"), occurrence("99", "99", suffix="4")],
    )
    assert result["source_occurrence_count"] == 1
    assert any("pretrunīgi" in warning for warning in result["warnings"])


def test_differing_states_unknown_dates_and_zero_amounts_remain_distinct():
    anchor = occurrence("10", "10", amount=0, published_on=None, signed_on=None)
    changed = occurrence("10", "10", suffix="2", amount=None, published_on="2026-02-01")
    result = module.build_history(anchor, [anchor, changed])
    assert result["state_count"] == 2
    assert result["document_count"] == 1
    assert result["events"][0]["amount"] is None
    assert result["events"][1]["amount"] == 0
    assert result["warnings"]


def test_truncated_source_context_is_not_pretended_complete():
    anchor = occurrence("11", "10")
    result = module.build_history(
        anchor, [anchor, occurrence("10", "10", suffix="2")], truncated=True
    )
    assert result["truncated"]
    assert result["source_occurrence_count"] == 1
    assert result["warnings"]


def test_reference_validation_and_publication_gate_run_before_database():
    with patch.object(module, "engine") as database:
        for reference in [
            "doc123",
            "40000000001:foo:1 OR 1=1",
            "４０００００００００１:foo:1",
            "40000000001:../../foo:1",
        ]:
            with pytest.raises(ValueError):
                module.history(reference)
        database.assert_not_called()
    with (
        patch.dict(
            os.environ, {"ATLAS_PUBLIC_MODE": "true", "ATLAS_PUBLIC_LAUNCH_APPROVED": "false"}
        ),
        patch.object(module, "engine") as database,
    ):
        with pytest.raises(PublicationUnavailable):
            module.history("malformed")
        database.assert_not_called()


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local imported EIS snapshot"
)
def test_live_verified_amendment_lineage_preserves_original_occurrences():
    """An amendment found at run time: its chain spans documents and keeps every buyer/supplier copy."""
    from sqlalchemy import text

    field = module.documents.source_field
    with module.engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        references = (
            conn.execute(
                text(f"""
            SELECT r.company_number || ':' || r.source_id {module.documents.FROM}
            WHERE r.table_name = 'eis_contracts' AND r.data->>'role' = 'Piegādātājs' AND {module.documents.ASSOCIATION}
              AND buyer.registration_number IS NOT NULL AND supplier.registration_number IS NOT NULL
              AND {field("Liguma_dok_veids")} = 'Līguma grozījumi'
              AND coalesce({field("Saistita_liguma_ID")}, '') NOT IN ('', {field("Noslegta_liguma_dok_ID")})
            ORDER BY r.source_id, r.company_number LIMIT 60""")
            )
            .scalars()
            .all()
        )
    assert references, "no verified amendments in the EIS snapshot"
    for reference in references:
        history = module.history(reference)
        roles = {
            occurrence["role"]
            for event in history["events"]
            for occurrence in event["source_occurrences"]
        }
        if (
            not history["warnings"]
            and history["document_count"] >= 2
            and roles == {"buyer", "supplier"}
        ):
            break
    else:
        pytest.fail("no warning-free amendment chain with buyer and supplier copies")
    assert history["state_count"] == history["document_count"]
    occurrences = [row["id"] for event in history["events"] for row in event["source_occurrences"]]
    assert (
        len(set(occurrences))
        == len(occurrences)
        == history["source_occurrence_count"]
        > history["document_count"]
    )
    assert history["anchor"]["related_document_id"] in {
        event["document_id"] for event in history["events"]
    }
    assert history["anchor"]["buyer"] and history["anchor"]["supplier"]
    assert all(
        event["source_url"].startswith("https://www.eis.gov.lv/") for event in history["events"]
    )
    with pytest.raises(HTTPException) as error:
        module.history("40000000000:eis_e_iepirkumi_rezultati_2026:9999999")
    assert error.value.status_code == 404
