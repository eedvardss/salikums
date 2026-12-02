"""Aggregate EIS e-catalogue orders and deliveries per year, buyer, supplier and catalogue.

Sources (VDAA, CC0-1.0, daily): ``pirkuma-pasutijumu-datu-grupa`` (approved
orders, ``EIS_E_PASUT_APST_{year}.csv``) and ``piegazu-datu-grupa`` (qualified
deliveries, ``EIS_E_PASUT_{year}.csv``). Both are line-item files; only sums per
group are kept. Orders and deliveries describe the same purchases at two stages,
and neither is a procurement contract, so the importer keeps them in separate
columns and nothing here ever adds them to each other or to contracts.

Only parties with a Latvian legal-entity number are kept; natural persons,
foreign suppliers, item names, delivery addresses and manufacturers are dropped.
"""

import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

from ..core.domain import clean
from ..funding.projects import ORGANISATION_ID

CANCELLED = "IZBEIGTS PASŪTĪJUMS"
ORDER_COLUMNS = {
    "Pasutitajs", "Pasutitaja_registracijas_numurs", "Pasutijuma_Nr", "Pasutijuma_statuss",
    "Pasutijuma_apstiprinasanas_datums", "Piegadatajs", "Piegadataja_registracijas_numurs",
    "Kataloga_numurs", "Kataloga_nosaukums", "Summa_bez_PVN",
}  # fmt: skip
DELIVERY_COLUMNS = {
    "Pasutitajs", "Pasut_orgnr", "Piegadatajs", "Piegnr", "Kataloga_nr", "Kataloga_nos",
    "Kval_apstipr_dat", "Summa_bez_PVN",
}  # fmt: skip
# kind: (buyer number, buyer name, supplier number, supplier name, catalogue, label, date, order id, status)
FIELDS = {
    "orders": ("Pasutitaja_registracijas_numurs", "Pasutitajs", "Piegadataja_registracijas_numurs", "Piegadatajs",
               "Kataloga_numurs", "Kataloga_nosaukums", "Pasutijuma_apstiprinasanas_datums", "Pasutijuma_Nr",
               "Pasutijuma_statuss"),
    "deliveries": ("Pasut_orgnr", "Pasutitajs", "Piegnr", "Piegadatajs", "Kataloga_nr", "Kataloga_nos",
                   "Kval_apstipr_dat", None, None),
}  # fmt: skip


def _sum(value):
    try:
        number = Decimal((clean(value) or "").replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def aggregate(rows, kind):
    """(groups, parties, labels, discarded) from one yearly file's rows.

    A group is one year (of the approval/acceptance date), buyer, supplier and
    catalogue with the number of lines, distinct orders and the sum excluding VAT.
    """
    (
        buyer_f,
        buyer_name_f,
        supplier_f,
        supplier_name_f,
        code_f,
        label_f,
        date_f,
        order_f,
        status_f,
    ) = FIELDS[kind]
    groups = defaultdict(lambda: {"lines": 0, "orders": set(), "sum": Decimal(0)})
    parties, labels, discarded = {}, {}, defaultdict(int)
    for row in rows:
        if status_f and clean(row.get(status_f)) == CANCELLED:
            discarded["cancelled"] += 1
            continue
        buyer, supplier = clean(row.get(buyer_f)), clean(row.get(supplier_f))
        if not (
            buyer
            and supplier
            and ORGANISATION_ID.fullmatch(buyer)
            and ORGANISATION_ID.fullmatch(supplier)
        ):
            discarded["party"] += (
                1  # Natural persons, foreign suppliers, empty numbers.
            )
            continue
        try:
            year = datetime.strptime(clean(row.get(date_f)) or "", "%d.%m.%Y").year
        except ValueError:
            discarded["date"] += 1
            continue
        amount, code = _sum(row.get("Summa_bez_PVN")), clean(row.get(code_f))
        if amount is None or not code:
            discarded["amount"] += 1
            continue
        group = groups[(year, buyer, supplier, code)]
        group["lines"] += 1
        group["sum"] += amount
        if order_f:
            group["orders"].add(clean(row.get(order_f)))
        for number, name_f in ((buyer, buyer_name_f), (supplier, supplier_name_f)):
            name = clean(row.get(name_f))
            if name:
                parties[number] = re.sub(r"''", '"', name)
        label = clean(row.get(label_f))
        if label:
            labels[code] = label
    result = [
        {"year": y, "buyer": b, "supplier": s, "catalogue": c, "lines": g["lines"], "orders": len(g["orders"]),
         "sum": str(g["sum"])}
        for (y, b, s, c), g in sorted(groups.items())
    ]  # fmt: skip
    return result, parties, labels, dict(discarded)


def merge(orders, deliveries):
    """One row per group with order and delivery columns kept apart."""
    merged = {}
    for kind, groups in (("order", orders), ("delivery", deliveries)):
        for g in groups:
            row = merged.setdefault(
                (g["year"], g["buyer"], g["supplier"], g["catalogue"]),
                {"year": g["year"], "buyer_number": g["buyer"], "supplier_number": g["supplier"],
                 "catalogue": g["catalogue"], "order_lines": 0, "orders": 0, "order_sum": None,
                 "delivery_lines": 0, "delivery_sum": None},
            )  # fmt: skip
            row[f"{kind}_lines"] += g["lines"]
            row[f"{kind}_sum"] = (row[f"{kind}_sum"] or Decimal(0)) + Decimal(g["sum"])
            if kind == "order":
                row["orders"] += g["orders"]
    return sorted(
        merged.values(),
        key=lambda r: (
            r["year"],
            r["buyer_number"],
            r["supplier_number"],
            r["catalogue"],
        ),
    )
