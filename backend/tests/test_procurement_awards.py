"""IUB contract awards outside EIS: parsing, privacy, de-duplication inputs and API."""

import os
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas import award_activity
from atlas import procurement_awards as awards
from atlas.opportunity_api import router

BUYER = "90000012345"
WINNER = "40003900024"


def uuid(n):
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def winner(number=WINNER, value=1234567.89, *, natural=False, country="LVA", **extra):
    party = {
        "companyId": number,
        "countryCode": country,
        "isNaturalPerson": natural,
        "name": "SIA Slepenais",
        "street": "Iela 1",
    }
    return {"tenderValue": value, "winnerBusinessParties": [party], **extra}


def notice(
    identifier,
    procedure,
    *,
    winners=None,
    cloned=None,
    day=date(2026, 3, 21),
    kind="pil-award",
    **changes,
):
    result = {
        "identifier": identifier,
        "procurementProcedureIdentifier": procedure,
        "clonedFrom": {"identifier": cloned} if cloned else None,
        "formType": "result",
        "noticeType": kind,
        "_day": day,
        "name": "Avio pārvadājumi",
        "cpvType": "60400000-2",
        "procedureLegalBasis": "pil-over",
        "organizationData": {
            "identifier": BUYER,
            "name": "Paraugpasts VAS",
            "personType": "legal",
        },
        "procurementProject": {
            "procurementIdentifier": "PP-2025/3",
            "mainNatureType": "services",
        },
        "tenderingProcess": {
            "documentsURL": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/5001"
        },
        "tenderingTerms": {},
        "lots": [
            {
                "sequenceNumber": 1,
                "result": {
                    "decisionDate": "10/03/2026",
                    "winnerSelectionStatus": "selec-w",
                },
                "contracts": [
                    {
                        "identifier": "8-13.9/48/2026",
                        "conclusionDate": "20/03/2026",
                        "url": None,
                        "durationEndDate": "20/03/2028",
                        "frameworkAgreement": "none",
                        "winners": winners if winners is not None else [winner()],
                    }
                ],
            }
        ],
    }
    result.update(changes)
    return result


def parse(*notices):
    return awards.awards(list(notices))


def test_winner_amount_dates_and_links_come_from_the_newest_contract_version():
    rows, discarded = parse(notice(uuid(1), uuid(100)))
    assert discarded == {}
    (row,) = rows
    assert (row["supplier_number"], row["buyer_number"], row["lot"], row["year"]) == (
        WINNER,
        BUYER,
        "1",
        2026,
    )
    assert (
        row["amount"] == Decimal("1234567.89")
        and row["amount_kind"] == "tender"
        and row["currency"] == "EUR"
    )
    assert (row["concluded_on"], row["decided_on"], row["ends_on"]) == (
        date(2026, 3, 20),
        date(2026, 3, 10),
        date(2028, 3, 20),
    )
    assert row["eis_procurement_id"] == "5001"
    assert row["eis_url"].endswith("/Procurement/5001")
    assert row["iub_url"] == f"https://eformsb.pvs.iub.gov.lv/show/{uuid(1)}"
    assert row["notice_ids"] == [uuid(1)]
    assert row["subject_type"] == "Pakalpojums"


def test_a_correction_replaces_the_original_and_an_award_plus_contract_notice_count_once():
    original = notice(uuid(1), uuid(100), winners=[winner(value=100)])
    correction = notice(
        uuid(2),
        uuid(100),
        winners=[winner(value=120)],
        cloned=uuid(1),
        day=date(2026, 3, 25),
    )
    contract = notice(
        uuid(3),
        uuid(100),
        winners=[winner(value=120)],
        day=date(2026, 4, 2),
        kind="pil-concluded-contract",
    )
    rows, _ = parse(original, correction)
    assert [r["amount"] for r in rows] == [120]
    rows, _ = parse(original, correction, contract)
    assert len(rows) == 1 and rows[0]["notice_id"] == uuid(3)
    assert rows[0]["notice_ids"] == sorted(
        [uuid(1), uuid(2), uuid(3)]
    )  # Any version may be linked from EIS.


def test_separate_notices_with_different_contracts_of_one_winner_keep_both():
    """Real case 5aee5c19-…: two result notices (not clones) for lot 1, each with its own contract."""
    first = notice(
        uuid(1), uuid(100), winners=[winner(value=809.9)], day=date(2023, 11, 10)
    )
    first["lots"][0]["contracts"][0].update(
        identifier="05-14/36", conclusionDate="09/11/2023"
    )
    second = notice(
        uuid(2), uuid(100), winners=[winner(value=1249.6)], day=date(2024, 3, 19)
    )
    second["lots"][0]["contracts"][0].update(
        identifier="05-14/11", conclusionDate="18/03/2024"
    )
    rows, _ = parse(first, second)
    assert sorted((r["contract_reference"], r["amount"]) for r in rows) == [
        ("05-14/11", Decimal("1249.6")),
        ("05-14/36", Decimal("809.9")),
    ]
    assert len({r["id"] for r in rows}) == 2
    # The same contract republished with a corrected reference still counts once.
    again = notice(
        uuid(3), uuid(100), winners=[winner(value=1249.6)], day=date(2024, 3, 20)
    )
    again["lots"][0]["contracts"][0].update(
        identifier="05-14/11 (labots)", conclusionDate="18/03/2024"
    )
    assert len(parse(first, second, again)[0]) == 2


def test_natural_persons_foreign_winners_and_names_are_never_kept():
    rows, discarded = parse(
        notice(
            uuid(1),
            uuid(100),
            winners=[
                winner("12345678901", natural=True),
                winner("FI1234567", country="FIN"),
                winner("40003000001", 5),
            ],
        )
    )
    assert [r["supplier_number"] for r in rows] == ["40003000001"]
    assert discarded == {"winner": 2}
    assert "Slepenais" not in repr(rows)
    projected = awards.award_projection(notice(uuid(1), uuid(100)))
    assert "Slepenais" not in repr(projected) and "Iela 1" not in repr(projected)
    assert (
        awards.award_projection(
            {**notice(uuid(1), uuid(100)), "formType": "competition"}
        )
        is None
    )


def test_framework_ceiling_is_flagged_and_other_forms_are_ignored():
    framework = {"frameworkAgreement": "multiple", "frameworkMaximumValue": 800000000}
    note = notice(uuid(1), uuid(100), winners=[winner(value=None)])
    note["lots"][0]["contracts"][0].update(framework)
    (row,) = parse(note)[0]
    assert (row["framework"], row["amount"], row["amount_kind"]) == (
        True,
        800000000,
        "framework_maximum",
    )
    assert parse({**notice(uuid(2), uuid(101)), "formType": "competition"})[0] == []
    assert parse(notice("not-a-uuid", uuid(102)))[0] == []


def test_notices_without_contracts_and_joint_tenders_are_handled():
    empty = notice(uuid(1), uuid(100))
    empty["lots"][0][
        "contracts"
    ] = {}  # Some notices publish an object instead of a list.
    assert parse(empty)[0] == []
    joint = winner()
    joint["winnerBusinessParties"].append(
        {"companyId": "40003000002", "countryCode": "LVA", "isNaturalPerson": False}
    )
    rows, _ = parse(notice(uuid(2), uuid(101), winners=[joint]))
    assert sorted(r["supplier_number"] for r in rows) == ["40003000002", WINNER]
    assert len({r["id"] for r in rows}) == 2


def test_validation_precedes_database():
    with patch.object(award_activity, "engine") as database:
        for args in [("400",), ("40003900024", "owner")]:
            with pytest.raises(ValueError):
                award_activity.company_awards(*args)
        database.assert_not_called()
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    with patch.object(
        award_activity, "company_awards", return_value={"available": False}
    ) as call:
        assert client.get("/api/v1/companies/400/procurement-awards").status_code == 422
        assert (
            client.get(
                "/api/v1/companies/40003900024/procurement-awards?role=owner"
            ).status_code
            == 422
        )
        assert client.get(
            "/api/v1/companies/40003900024/procurement-awards?role=buyer&limit=5"
        ).json() == {"available": False}
        call.assert_called_once_with("40003900024", "buyer", 5, 0)


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires imported IUB awards"
)
def test_live_latvijas_pasts_award_outside_eis_is_listed_once():
    post = award_activity.company_awards("40003900011", "buyer", limit=50)
    airbaltic = [i for i in post["items"] if "Avio" in i["title"]]
    assert len(airbaltic) == 1 and airbaltic[0]["amount"] == pytest.approx(1234567.89)
    assert airbaltic[0]["source"] == "iub" and airbaltic[0]["iub_url"]
    supplier = award_activity.company_awards("40003900024", "supplier")
    assert supplier["summary"]["supplier"]["tender_sum"] >= 1234567.89
