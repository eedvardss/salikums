"""EIS e-catalogue orders: aggregation, privacy, separation from contracts and API."""

import os
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.procurement import catalogue_activity
from atlas.procurement import catalogue_orders as co
from atlas.procurement import import_catalogue_orders as importer
from atlas.procurement.api import router

BUYER, SUPPLIER = "42103900002", "40103900012"


def order(
    amount="57.43",
    *,
    buyer=BUYER,
    supplier=SUPPLIER,
    number="PRS/1",
    status="PILNĪBĀ IZPILDĪTS PASŪTĪJUMS",
    day="02.01.2026",
    catalogue="NVD3",
):
    return {
        "Pasutitajs": "Parauga reģionālā slimnīca",
        "Pasutitaja_registracijas_numurs": buyer,
        "Pasutijuma_Nr": number,
        "Pasutijuma_statuss": status,
        "Pasutijuma_apstiprinasanas_datums": day,
        "Piegadatajs": "''TESTA MEDICĪNA'' SIA",
        "Piegadataja_registracijas_numurs": supplier,
        "Kataloga_numurs": catalogue,
        "Kataloga_nosaukums": "Medicīnas preces",
        "Summa_bez_PVN": amount,
        "Pasutitas_preces_nosaukums": "Katetrs",
        "Pasutitas_preces_razotajs": "Testražotājs",
    }


def delivery(amount="50", *, supplier=SUPPLIER, day="14.01.2026"):
    return {
        "Pasutitajs": "Parauga reģionālā slimnīca",
        "Pasut_orgnr": BUYER,
        "Piegadatajs": "''TESTA MEDICĪNA'' SIA",
        "Piegnr": supplier,
        "Kataloga_nr": "NVD3",
        "Kataloga_nos": "Medicīnas preces",
        "Kval_apstipr_dat": day,
        "Summa_bez_PVN": amount,
        "Piegades_adrese": "Rīga, Brīvības iela 1",
    }


def test_orders_are_grouped_by_year_buyer_supplier_and_catalogue():
    rows = [
        order("10.5", number="A"),
        order("4.5", number="A"),
        order("5", number="B"),
        order("7", day="05.01.2025"),
    ]
    groups, parties, labels, discarded = co.aggregate(rows, "orders")
    assert discarded == {}
    by_year = {g["year"]: g for g in groups}
    assert (
        by_year[2026]["lines"],
        by_year[2026]["orders"],
        Decimal(by_year[2026]["sum"]),
    ) == (3, 2, Decimal(20))
    assert by_year[2025]["lines"] == 1
    assert labels == {"NVD3": "Medicīnas preces"}
    assert (
        parties[SUPPLIER] == '"TESTA MEDICĪNA" SIA'
    )  # EIS escapes a quote as two apostrophes.


def test_cancelled_orders_natural_persons_foreign_suppliers_and_bad_rows_are_dropped():
    rows = [
        order(status=co.CANCELLED),
        order(supplier="12345678901"),  # Personal-code shape.
        order(supplier="LT123456789"),
        order(buyer="08030312345"),
        order("abc"),
        order(day="2026-01-02"),
        order(),
    ]
    groups, parties, _, discarded = co.aggregate(rows, "orders")
    assert [g["lines"] for g in groups] == [1]
    assert discarded == {"cancelled": 1, "party": 3, "amount": 1, "date": 1}
    assert set(parties) == {BUYER, SUPPLIER}


def test_cache_holds_only_totals_no_items_manufacturers_or_addresses():
    groups, parties, labels, _ = co.aggregate([order(), order(number="Z")], "orders")
    delivered, *_ = co.aggregate([delivery()], "deliveries")
    for forbidden in ("Katetrs", "Testražotājs", "Brīvības"):
        assert forbidden not in repr((groups, parties, labels, delivered))
    assert set(groups[0]) == {
        "year",
        "buyer",
        "supplier",
        "catalogue",
        "lines",
        "orders",
        "sum",
    }


def test_orders_and_deliveries_stay_in_separate_columns_and_never_add_up():
    orders, *_ = co.aggregate([order("100")], "orders")
    deliveries, *_ = co.aggregate([delivery("60")], "deliveries")
    (row,) = co.merge(orders, deliveries)
    assert (row["order_sum"], row["delivery_sum"]) == (Decimal(100), Decimal(60))
    assert (row["order_lines"], row["orders"], row["delivery_lines"]) == (1, 1, 1)
    only_delivery = co.merge([], deliveries)[0]
    assert only_delivery["order_sum"] is None and only_delivery[
        "delivery_sum"
    ] == Decimal(60)


def test_resource_names_distinguish_orders_from_deliveries_and_columns_are_required():
    import re

    orders = DATASET = importer.DATASETS["orders"][1]
    deliveries = importer.DATASETS["deliveries"][1]
    assert re.fullmatch(orders, "EIS_E_PASUT_APST_2026.csv") and not re.fullmatch(
        deliveries, "EIS_E_PASUT_APST_2026.csv"
    )
    assert re.fullmatch(deliveries, "EIS_E_PASUT_2026.csv") and not re.fullmatch(
        orders, "EIS_E_PASUT_2026.csv"
    )
    assert DATASET and co.ORDER_COLUMNS >= {"Summa_bez_PVN", "Pasutijuma_Nr"}
    assert co.DELIVERY_COLUMNS >= {"Piegnr", "Kval_apstipr_dat"}


def test_validation_precedes_database_and_endpoint_is_wired():
    with patch.object(catalogue_activity, "engine") as database:
        with pytest.raises(ValueError):
            catalogue_activity.company_catalogue("400")
        database.assert_not_called()
    client = TestClient(_app())
    with patch.object(
        catalogue_activity, "company_catalogue", return_value={"available": False}
    ) as call:
        assert client.get("/api/v1/companies/400/catalogue-orders").status_code == 422
        assert client.get(f"/api/v1/companies/{SUPPLIER}/catalogue-orders").json() == {
            "available": False
        }
        call.assert_called_once_with(SUPPLIER)
    assert (
        "nav tiem pieskaitāmi" in catalogue_activity.NOTE
        and "netiek summēti" in catalogue_activity.NOTE
    )


def _app():
    app = FastAPI()
    app.include_router(router)
    return app


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires imported catalogue orders"
)
def test_live_supplier_and_buyer_views():
    """The largest multi-year supplier in the snapshot, and its largest buyer, picked at run time."""
    from sqlalchemy import text

    from atlas.core.db import engine

    with engine().connect() as conn:
        number = conn.execute(
            text("""SELECT supplier_number FROM catalogue_order_totals GROUP BY 1
                HAVING count(DISTINCT year) >= 3 ORDER BY sum(order_sum) DESC NULLS LAST, 1 LIMIT 1"""),
        ).scalar_one_or_none()  # fmt: skip
    if number is None:
        pytest.skip("no multi-year catalogue supplier in the snapshot")
    supplier = catalogue_activity.company_catalogue(number)["as_supplier"]
    assert supplier["totals"]["order_sum"] > 0 and len(supplier["years"]) >= 3
    assert supplier["totals"]["order_sum"] == pytest.approx(
        sum(year["order_sum"] or 0 for year in supplier["years"])
    )
    assert [y["year"] for y in supplier["years"]] == sorted(y["year"] for y in supplier["years"])
    assert (
        supplier["catalogues"][0]["label"] and supplier["parties"][0]["company"]["name"]
    )
    assert supplier["totals"]["parties"] >= len(supplier["parties"])
    top_buyer = supplier["parties"][0]["company"]["registration_number"]
    buyer = catalogue_activity.company_catalogue(top_buyer)["as_buyer"]
    assert buyer["parties"] and buyer["totals"]["parties"] >= len(buyer["parties"])
    assert buyer["totals"]["order_sum"] >= supplier["parties"][0]["order_sum"] - 0.01
