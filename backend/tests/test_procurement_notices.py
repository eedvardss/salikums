"""Open tenders, bids and offer counts from EIS/IUB notices: parsing, privacy and API."""

import json
import os
from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.core.publication import PublicationUnavailable
from atlas.procurement import activity, notices, open_tenders
from atlas.procurement import import_notices as importer
from atlas.procurement.api import router
from atlas.procurement.open_tenders import TenderFilters

NOW = datetime(2026, 10, 9, 18, 0, tzinfo=UTC)
BUYER = "40003900007"


def announced_row(**changes):
    row = dict.fromkeys(notices.ANNOUNCED_COLUMNS, "")
    row.update({
        "Iepirkuma_ID": "990001",
        "Iepirkuma_nosaukums": "Vagonu ''Parauga'' apkope",
        "Iepirkuma_identifikacijas_numurs": "TDz 2026/89-AK",
        "Pasutitaja_nosaukums": "''Testa dzelzceļš'' VAS",
        "Pasutitaja_registracijas_numurs": BUYER,
        "Iepirkuma_prieksmeta_veids": "Pakalpojums",
        "CPV_kods_galvenais_prieksmets": "71000000-8 Arhitektūras, būvniecības pakalpojumi",
        "CPV_kodi_papildus_prieksmeti": "71247000-1 Būvdarbu uzraudzība, 79421100-9 Projektu, uzraudzība",
        "Iepirkuma_statuss": "Izsludināts",
        "Iepirkuma_izsludinasanas_datums": "06.09.2026",
        "Piedavajumu_iesniegsanas_datums": "15.10.2026",
        "Piedavajumu_iesniegsanas_laiks": "10:00",
        "Ligumcenas_veids": "Paredzamā līgumcena",
        "Planota_ligumcena": "500000",
        "Ligumcenas_valuta": "EUR",
        "Regulejosais_tiesibu_akts": "Publisko iepirkumu likums",
        "Proceduras_veids": "Atklāts konkurss",
        "Hipersaite_EIS_kura_pieejams_zinojums": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/990001",
        "Hipersaite_uz_IUB_publikaciju": "https://eformsb.pvs.iub.gov.lv/show/00000000-0000-4000-8000-000000990001",
        "Ir_dalijums_dalas": "Nē",
        "_file": "EIS_E_IEPIRKUMI_IZSLUDINATIE_2026.csv",
    })  # fmt: skip
    row.update(changes)
    return row


def opening_row(
    bidder, lot="", procurement="5001", country="LATVIJA", name="SIA Paraugfirma", **changes
):
    row = dict.fromkeys(notices.OPENING_COLUMNS, "")
    row.update({
        "Iepirkuma_ID": procurement, "Iepirkuma_nosaukums": "Ceļa remonts", "Pasutitaja_registracijas_numurs": BUYER,
        "Proceduras_veids": "Atklāts konkurss", "DIS_piemerosana": "Nē", "Iepirkuma_dalas_numurs": lot,
        "Piedavajumu_atversanas_datums": "01.03.2026", "Pretendenta_nosaukums": name,
        "Pretendenta_registracijas_numurs": bidder, "Pretendenta_valsts": country, "_year": 2026,
    })  # fmt: skip
    row.update(changes)
    return row


def iub_notice(
    identifier,
    procedure,
    form="competition",
    cloned=None,
    day=date(2026, 9, 1),
    lots=None,
    **changes,
):
    notice = {
        "identifier": identifier,
        "procurementProcedureIdentifier": procedure,
        "clonedFrom": {"identifier": cloned} if cloned else None,
        "formType": form,
        "noticeType": "pil-contract" if form == "competition" else "pil-award",
        "_day": day,
        "organizationData": {"identifier": "90000012345", "name": "Novada pašvaldība"},
        "name": "Skolas jumta remonts",
        "procurementProject": {"procurementIdentifier": "NP 2026/1", "mainNatureType": "works"},
        "cpvType": "45000000-7",
        "additionalCpvType": [],
        "procedureLegalBasis": "pil-under",
        "tenderingProcess": {"procedureType": "open", "documentsURL": "https://novads.lv/iepirkumi"},
        "tenderingTerms": {},
        "lots": lots
        or [
            {
                "sequenceNumber": 1,
                "tenderingProcess": {"deadlineReceiptTendersEndDate": "20/10/2026", "deadlineReceiptTendersEndTime": "11:00"},
                "additionalInformation": {"estimatedValue": "12000.50"},
            }
        ],
    }  # fmt: skip
    notice.update(changes)
    return notice


UUID = "00000000-0000-4000-8000-{:012d}".format


def test_announced_tender_uses_riga_time_cpv_labels_and_published_value_only():
    eis = notices.announced([announced_row()])
    tender = notices.open_tenders(eis, {}, [], NOW)[0]
    assert tender["id"] == "eis:990001"
    assert tender["title"] == 'Vagonu "Parauga" apkope'
    assert tender["buyer_name"] == '"Testa dzelzceļš" VAS'
    assert tender["deadline_at"].isoformat() == "2026-10-15T10:00:00+03:00"
    assert (tender["cpv_code"], tender["cpv_label"]) == (
        "71000000-8",
        "Arhitektūras, būvniecības pakalpojumi",
    )
    # Labels with commas stay whole; splitting happens only before the next code.
    assert [c["label"] for c in tender["cpv_additional"]] == [
        "Būvdarbu uzraudzība",
        "Projektu, uzraudzība",
    ]
    assert (tender["value_kind"], tender["value"], tender["currency"]) == (
        "estimated",
        500000,
        "EUR",
    )
    # A winter deadline is EET (+02:00).
    winter = notices.announced([announced_row(Piedavajumu_iesniegsanas_datums="15.01.2027")])
    assert (
        notices.open_tenders(winter, {}, [], NOW)[0]["deadline_at"].isoformat().endswith("+02:00")
    )
    unpriced = notices.announced([announced_row(Ligumcenas_veids="", Planota_ligumcena="")])
    assert notices.open_tenders(unpriced, {}, [], NOW)[0]["value_kind"] is None


def test_amendment_deadline_replaces_original_and_closed_or_expired_tenders_drop_off():
    eis = notices.announced([announced_row(Piedavajumu_iesniegsanas_datums="01.10.2026")])
    assert notices.open_tenders(eis, {}, [], NOW) == []
    amendment = dict.fromkeys(notices.AMENDMENT_COLUMNS, "")
    rows = [
        {**amendment, "Iepirkuma_ID": "990001", "Grozijumu_datums": "02.10.2026", "Piedavajumu_iesniegsanas_datumlaiks": "30.10.2026 09:00"},
        {**amendment, "Iepirkuma_ID": "990001", "Grozijumu_datums": "05.10.2026", "Piedavajumu_iesniegsanas_datumlaiks": "23.10.2026 12:00"},
        {**amendment, "Iepirkuma_ID": "990001", "Grozijumu_datums": "01.10.2026", "Piedavajumu_iesniegsanas_datumlaiks": "01.12.2026 12:00"},
    ]  # fmt: skip
    changes = notices.amendments(rows)
    tender = notices.open_tenders(eis, changes, [], NOW)[0]
    assert tender["deadline_at"].isoformat() == "2026-10-23T12:00:00+03:00"
    assert tender["deadline_changed_on"] == date(2026, 10, 5)
    for status in ("Pārtraukts", "Izbeigts", "Pieteikumi/piedāvājumi atvērti"):
        assert (
            notices.open_tenders(
                notices.announced([announced_row(Iepirkuma_statuss=status)]), {}, [], NOW
            )
            == []
        )
    # A divided procurement needs at least one lot still published.
    lots = [
        announced_row(
            Ir_dalijums_dalas="Jā", Iepirkuma_dalas_nr="1", Iepirkuma_dalas_statuss="Pārtraukta"
        ),
        announced_row(
            Ir_dalijums_dalas="Jā", Iepirkuma_dalas_nr="2", Iepirkuma_dalas_statuss="Pārtraukta"
        ),
    ]
    assert notices.open_tenders(notices.announced(lots), {}, [], NOW) == []
    lots[1]["Iepirkuma_dalas_statuss"] = "Publicēta"
    assert notices.open_tenders(notices.announced(lots), {}, [], NOW)[0]["lot_count"] == 1


def test_lot_values_are_summed_only_when_every_open_lot_publishes_one():
    lot = {
        "Ir_dalijums_dalas": "Jā",
        "Iepirkuma_dalas_statuss": "Publicēta",
        "Ligumcenas_veids": "",
        "Planota_ligumcena": "",
    }
    priced = [
        announced_row(**lot, Iepirkuma_dalas_nr="1", Dalas_ligumcenas_veids="Paredzamā līgumcena", Dalas_planota_ligumcena="100", Dalas_ligumcenas_valuta="EUR"),
        announced_row(**lot, Iepirkuma_dalas_nr="2", Dalas_ligumcenas_veids="Paredzamā līgumcena", Dalas_planota_ligumcena="50.5", Dalas_ligumcenas_valuta="EUR"),
    ]  # fmt: skip
    tender = notices.open_tenders(notices.announced(priced), {}, [], NOW)[0]
    assert (tender["value_kind"], float(tender["value"])) == ("lots_sum", 150.5)
    priced[1]["Dalas_planota_ligumcena"] = ""
    assert notices.open_tenders(notices.announced(priced), {}, [], NOW)[0]["value_kind"] is None


def test_openings_keep_only_company_numbers_and_count_offers_per_lot():
    rows = [
        opening_row("40003000001", lot="1"),
        opening_row("40003000002", lot="1"),
        opening_row("010101-12345", lot="1", name="Jānis Paraudziņš"),
        opening_row("32010112345", lot="2", name="Anna Testiņa"),
        opening_row("EE12345678", lot="2", country="IGAUNIJA", name="OÜ Näide"),
        opening_row("", lot="3", name="", country=""),
        opening_row("40003000001", procurement="5002", DIS_piemerosana="Jā"),
    ]
    bids, offers = notices.openings(rows)
    assert {b["bidder_kind"] for b in bids} == {"company", "person", "foreign"}
    assert all(b["bidder_number"] is None for b in bids if b["bidder_kind"] != "company")
    text = repr(bids) + repr(offers)
    for private in ("Jānis", "Paraudziņš", "010101", "32010112345", "Anna", "EE12345678", "Näide"):
        assert private not in text
    counts = {(o["procurement_id"], o["lot"]): o["offers"] for o in offers}
    # Dynamic purchasing systems are not competitions for offer statistics.
    assert counts == {("5001", "1"): 3, ("5001", "2"): 2, ("5001", "3"): 0}


def test_iub_newest_clone_is_authoritative_and_results_or_eis_procedures_close_it():
    original = iub_notice(UUID(1), UUID(100))
    corrected = iub_notice(
        UUID(2), UUID(100), cloned=UUID(1), day=date(2026, 9, 5),
        lots=[{"sequenceNumber": 1, "tenderingProcess": {"deadlineReceiptTendersEndDate": "01/10/2026", "deadlineReceiptTendersEndTime": "11:00"}}],
    )  # fmt: skip
    # The correction moved the deadline into the past: no longer open.
    assert notices.open_tenders({}, {}, notices.iub_notices([original, corrected]), NOW) == []
    tender = notices.open_tenders({}, {}, notices.iub_notices([original]), NOW)[0]
    assert tender["id"] == f"iub:{UUID(100)}"
    assert tender["iub_url"] == f"https://eformsb.pvs.iub.gov.lv/show/{UUID(1)}"
    assert (tender["procedure"], tender["legal_framework"]) == (
        "Atklāts konkurss",
        "Publisko iepirkumu likums",
    )
    assert (tender["value_kind"], float(tender["value"]), tender["currency"]) == (
        "estimated",
        12000.5,
        "EUR",
    )
    cancelled = iub_notice(UUID(3), UUID(100), form="result", day=date(2026, 9, 20))
    assert notices.open_tenders({}, {}, notices.iub_notices([original, cancelled]), NOW) == []
    in_eis = iub_notice(
        UUID(4),
        UUID(101),
        tenderingProcess={
            "documentsURL": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/990001"
        },
    )
    eis = notices.announced([announced_row(Iepirkuma_statuss="Pārtraukts")])
    assert notices.open_tenders(eis, {}, notices.iub_notices([in_eis]), NOW) == []
    # A natural-person or unidentified buyer is never listed.
    person = iub_notice(
        UUID(5), UUID(102), organizationData={"identifier": "01010112345", "name": "Persona"}
    )
    assert notices.open_tenders({}, {}, notices.iub_notices([person]), NOW) == []


def test_iub_offer_counts_fill_only_procedures_without_eis_openings():
    lots = [{"sequenceNumber": 1, "tenderingProcess": {"receivedSubmissionsStatistics": {"receivedNumberOfOffers": 4}},
             "result": {"decisionDate": "28/08/2026"}}]  # fmt: skip
    outside = iub_notice(UUID(6), UUID(200), form="result", lots=lots)
    linked = iub_notice(
        UUID(7), UUID(201), form="result", lots=lots,
        tenderingProcess={"documentsURL": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/5001"},
    )  # fmt: skip
    offers = notices.iub_offers(notices.iub_notices([outside, linked]), {"5001"})
    assert [(o["procurement_id"], o["offers"], o["year"], o["source"]) for o in offers] == [
        (UUID(200), 4, 2026, "iub")
    ]


def test_iub_offer_counts_keep_one_row_per_lot_and_skip_eis_dynamic_systems():
    def result(identifier, procedure, day, offers):
        lots = [{"sequenceNumber": 1, "tenderingProcess": {"receivedSubmissionsStatistics": {"receivedNumberOfOffers": offers}},
                 "result": {"decisionDate": day.strftime("%d/%m/%Y")}}]  # fmt: skip
        documents = {"documentsURL": "https://www.eis.gov.lv/EKEIS/Supplier/Procurement/7001"}
        return iub_notice(
            identifier, procedure, form="result", day=day, lots=lots, tenderingProcess=documents
        )

    # Two IUB procedures (e.g. calls of one dynamic purchasing system) link to one EIS procurement.
    parsed = notices.iub_notices(
        [
            result(UUID(8), UUID(300), date(2026, 7, 29), 1),
            result(UUID(9), UUID(301), date(2026, 11, 4), 2),
        ]
    )
    assert [
        (o["procurement_id"], o["lot"], o["offers"]) for o in notices.iub_offers(parsed, set())
    ] == [("7001", "1", 2)]
    # EIS opened 7001 as a dynamic purchasing system: no EIS offer rows, and IUB must not refill it.
    bids, offers = notices.openings(
        [opening_row("40003000001", procurement="7001", DIS_piemerosana="Jā")]
    )
    assert offers == [] and bids
    assert notices.iub_offers(parsed, importer.eis_opened(bids, offers)) == []


def test_impossible_deadline_days_are_rejected_before_the_database():
    with patch.object(open_tenders, "engine") as database:
        for day in ("2026-02-30", "2026-19-01", "2026-12-00"):
            with pytest.raises(ValueError):
                open_tenders.search(TenderFilters(day=day))
        database.assert_not_called()


def test_cached_sources_keep_no_contact_persons(tmp_path):
    notice = iub_notice(
        UUID(8), UUID(300),
        contactPoint={"name": "Jānis Kontakts", "telephone": "+37120000000", "electronicMail": "j@example.lv"},
        organizationData={"identifier": "90000012345", "name": "Novada pašvaldība", "electronicMail": "x@example.lv",
                          "defaultContactPoint": {"name": "Anna", "telephone": "+37120000001"}},
    )  # fmt: skip
    projected = notices.iub_projection(notice)
    for private in ("Jānis Kontakts", "+3712", "@example.lv", "Anna"):
        assert private not in repr(projected)
    assert notices.iub_notices([projected])[0]["buyer_name"] == "Novada pašvaldība"
    source = tmp_path / "full.csv"
    row = announced_row(
        Pasutitaja_kontaktpersona="Baiba Paraugiņa, baiba@example.lv, tālrunis: 60000000"
    )
    with source.open("w", newline="") as out:
        importer.csv.DictWriter(out, fieldnames=list(row), delimiter=";").writeheader()
        importer.csv.DictWriter(out, fieldnames=list(row), delimiter=";").writerow(row)
    target = tmp_path / "2026.csv"
    importer.project_csv(source, target, notices.ANNOUNCED_COLUMNS, "test")
    assert not source.exists()
    cached = target.read_text()
    assert "Baiba" not in cached and "Pasutitaja_kontaktpersona" not in cached
    rows = list(
        importer.eis_rows(
            [{"path": target, "name": "x.csv", "year": 2026}], notices.ANNOUNCED_COLUMNS, "t"
        )
    )
    assert rows[0]["Iepirkuma_ID"] == "990001"


def test_formula_wrapped_values_of_older_eis_files_are_unwrapped():
    assert notices.unwrap('="9100"') == "9100"
    assert notices.unwrap('="SIA ""Paraugfirma"""') == 'SIA "Paraugfirma"'
    assert notices.unwrap("plain") == "plain"
    assert notices.unwrap("") == ""


def test_catalogue_licence_and_publisher_are_checked_before_downloads():
    package = {"license_id": "CC-BY-4.0", "organization": {"name": "iub"}, "resources": []}
    body = json.dumps({"result": package}).encode()
    with (
        patch.object(importer, "read_source", return_value=body),
        pytest.raises(ValueError, match="Licence or publisher"),
    ):
        importer.catalogue_package("izsludinato-iepirkumu-datu-grupa", "iub")
    with pytest.raises(ValueError):
        importer._check_url("https://example.com/data.csv", "data.gov.lv")
    with pytest.raises(ValueError):
        importer._check_url("http://data.gov.lv/data.csv", "data.gov.lv")


def test_api_validates_filters_before_database_and_publication_gate_applies():
    with patch.object(open_tenders, "engine") as database:
        for kwargs in [{"cpv": "4"}, {"cpv": "45x"}, {"buyer": "400"}]:
            with pytest.raises(ValueError):
                open_tenders.search(TenderFilters(**kwargs))
        database.assert_not_called()
    env = {"ATLAS_PUBLIC_MODE": "true", "ATLAS_PUBLIC_LAUNCH_APPROVED": "false"}
    with patch.dict(os.environ, env), patch.object(activity, "engine") as database:
        with pytest.raises(PublicationUnavailable):
            activity.company_activity("40003900007")
        database.assert_not_called()
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    with patch.object(open_tenders, "search", return_value={"items": []}) as search:
        assert client.get("/api/v1/procurement/tenders?limit=0").status_code == 422
        assert client.get("/api/v1/procurement/tenders?cpv=4").status_code == 200
        search.assert_called_with(TenderFilters(cpv="4"), 20, 0)
    with patch.object(open_tenders, "search", side_effect=ValueError("bad")):
        assert client.get("/api/v1/procurement/tenders?cpv=4").status_code == 422
    with patch.object(activity, "company_activity", return_value={"available": False}) as company:
        assert client.get("/api/v1/companies/400/procurement-activity").status_code == 422
        company.assert_not_called()
        assert client.get("/api/v1/companies/40003900007/procurement-activity").json() == {
            "available": False
        }


def test_tender_presentation_reports_riga_date_time_and_countdown():
    row = {
        "id": "eis:1", "source": "eis", "title": "T", "reference": None, "buyer_number": BUYER, "buyer_name": "Raw",
        "company_name": None, "cpv_code": None, "cpv_label": None, "cpv_additional": [], "subject_type": None,
        "procedure": None, "legal_framework": None, "published_on": None,
        "deadline_at": datetime(2026, 10, 12, 6, 0, tzinfo=UTC), "deadline_changed_on": None, "lot_count": None,
        "value_kind": None, "value": None, "value_min": None, "value_max": None, "currency": None,
        "eis_url": None, "iub_url": None,
    }  # fmt: skip
    item = open_tenders.present_tender(row, date(2026, 10, 9))
    assert (item["deadline_date"], item["deadline_time"], item["days_left"]) == (
        "2026-10-12",
        "09:00",
        3,
    )
    assert item["buyer"] == {"registration_number": BUYER, "name": "Raw", "linked": False}
    assert item["value"] is None


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires imported EIS/IUB procurement notices"
)
def test_live_open_tenders_and_company_activity():
    result = open_tenders.search(limit=20)
    # How many are open swings with the season and the age of the snapshot.
    assert result["available"] and result["total"] > 0
    assert all(item["days_left"] >= 0 for item in result["items"])
    deadlines = [item["deadline_at"] for item in result["items"]]
    assert deadlines == sorted(deadlines)
    construction = open_tenders.search(TenderFilters(cpv="45"), limit=5)
    assert all(
        (item["cpv"] and item["cpv"]["code"].startswith("45")) or any(c["code"].startswith("45") for c in item["cpv_additional"])
        for item in construction["items"]
    )  # fmt: skip
    assert sum(result["due_counts"].values()) == result["total"]
    tomorrow = open_tenders.search(TenderFilters(due="1"), limit=5)
    assert tomorrow["total"] == result["due_counts"]["1"]
    assert all(item["days_left"] <= 1 for item in tomorrow["items"])
    first_day = result["days"][0]
    assert (
        open_tenders.search(TenderFilters(day=first_day["date"]), limit=1)["total"]
        == first_day["total"]
    )
    with pytest.raises(ValueError):
        open_tenders.search(TenderFilters(due="soon"))
    # A register company that buys through procurements, picked at run time.
    from sqlalchemy import text

    from atlas.core.db import engine

    now = datetime.now(UTC)
    from_year = now.year - activity.COMPETITION_YEARS + 1
    with engine().connect() as conn:
        buyer = conn.execute(
            text("""SELECT o.buyer_number FROM procurement_lot_offers o
                JOIN companies c ON c.registration_number = o.buyer_number
                WHERE o.year >= :from_year GROUP BY 1 ORDER BY count(*) DESC, 1 LIMIT 1"""),
            {"from_year": from_year},
        ).scalar_one()  # fmt: skip
        lots, with_offers = conn.execute(
            text("""SELECT count(*), count(*) FILTER (WHERE offers > 0) FROM procurement_lot_offers
                WHERE buyer_number = :reg AND year >= :from_year"""),
            {"reg": buyer, "from_year": from_year},
        ).one()  # fmt: skip
    company = activity.company_activity(buyer, now=now)
    competition = company["competition"]
    assert company["available"] and competition and competition["lots"] == lots > 0
    assert competition["with_offers"] == with_offers
    assert competition["with_offers"] + competition["no_offers"] == competition["lots"]
    assert company["open_tenders"]["total"] >= len(company["open_tenders"]["items"])
