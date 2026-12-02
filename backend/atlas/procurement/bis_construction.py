"""Parse BVKB construction-case and construction-merchant open data (BIS, CC0-1.0).

Pure functions only; ``atlas.procurement.import_bis_construction`` downloads and publishes.

* Cases (``Būvniecības lietu saraksts``) and the buildings they cover
  (``Būvniecības lietu objekti``) are linked to the map by cadastral designation.
  The publisher's lists carry no applicant, owner or contact fields, and cases
  in the idea stage or with restricted access are not published at all.
* Builders (``Būvuzņēmumu saraksts``, status history, annual activity) are kept
  only for Latvian legal entities. Contact addresses, phones, e-mails, web pages
  and free-text status grounds are never read.
"""

import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from ..core.domain import clean
from ..funding.projects import ORGANISATION_ID

CASE_NUMBER = re.compile(r"(?:BIS|TMP)-(?:BL-)?[0-9]{1,9}-[0-9]{1,9}")
# Stages before "Ekspluatācija" / "Izbeigta": work is planned, permitted or under way.
ACTIVE_STAGES = frozenset({
    "Iecere", "Būvniecības ieceres publiskā apspriešana", "Projektēšanas nosacījumu izpilde",
    "Būvdarbu uzsākšanas nosacījumu izpilde", "Būvdarbi", "Nodošana ekspluatācijā",
})  # fmt: skip
STATUSES = frozenset(
    {
        "Aktīvs",
        "Apturēts",
        "Apturēta saimnieciskā darbība",
        "Izslēgts",
        "Likumpārkāpējs",
    }
)
CASE_COLUMNS = {
    "Atbildigas_iestades_nosaukums", "Buvniecibas_lietas_numurs", "Buvniecibas_iesnieguma_veids",
    "Objekta_nosaukums", "Aktuala_stadija", "Buvniecibas_veids", "Lietas_izveidosanas_datums",
}  # fmt: skip
OBJECT_COLUMNS = {"Buvniecibas_lietas_numurs", "Buves_kadastra_apzimejums"}
BUILDER_COLUMNS = {
    "Mitnes_valsts", "Registracijas_numurs_mitnes_valsti", "Registra_numurs", "Registrets",
    "Aktualais_statuss", "Aktuala_kvalifikacijas_klase", "Aktualas_kvalifikacijas_klases_pieskirsanas_datums",
    "Darbibas_sferas",
}  # fmt: skip
HISTORY_COLUMNS = {
    "Mitnes_valsts",
    "Registracijas_numurs_mitnes_valsti",
    "Statusa_uzstadisanas_datums",
    "Statuss",
}
ACTIVITY_COLUMNS = {
    "Mitnes_valsts", "Registracijas_numurs_mitnes_valsti", "Kalendarais_gads_par_kuru_sniegti_dati",
    "Datu_iesniegsanas_datums", "Kopejais_sniegto_arhitekturas_un_inzeniertehnisko_pakalpojumu_apjoms_latvija_eur",
    "Kopejais_sniegto_arhitekturas_un_inzeniertehnisko_pakalpojumu_apjoms_arpus_latvijas_eur",
    "Kopejais_sniegto_buvdarbu_apjoms_latvija_eur", "Kopejais_sniegto_buvdarbu_apjoms_arpus_latvijas_eur",
    "Kopejie_ienemumi_par_sniegtajiem_buvniecibas_pakalpojumiem_eur",
    "Pasu_spekiem_sniegto_buvdarbu_apjoms_latvija_eur", "Pasu_spekiem_sniegto_buvdarbu_apjoms_arpus_latvijas_eur",
    "Kopa_buvnieciba_nodarbinato_skaits",
}  # fmt: skip


def source_date(value):
    value = clean(value)
    return (
        value if value and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) else None
    )


def money(value):
    value = clean(value)
    if not value:
        return None
    try:
        number = Decimal(value.replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None


def cases(rows):
    """Cases by number; a repeated number keeps its last row."""
    result = {}
    for row in rows:
        number = clean(row.get("Buvniecibas_lietas_numurs"))
        stage = clean(row.get("Aktuala_stadija"))
        if not number or not CASE_NUMBER.fullmatch(number) or not stage:
            continue
        name = " ".join((clean(row.get("Objekta_nosaukums")) or "").split())
        result[number] = {
            "case_number": number,
            "authority": clean(row.get("Atbildigas_iestades_nosaukums")),
            "application_type": clean(row.get("Buvniecibas_iesnieguma_veids")),
            "object_name": name[:200] or None,
            "stage": stage,
            "construction_kind": clean(row.get("Buvniecibas_veids")),
            "created_on": source_date(row.get("Lietas_izveidosanas_datums")),
        }  # fmt: skip
    return result


def case_objects(rows, known):
    """Distinct (case, building) pairs for cases in ``known``.

    A cadastral designation of a building has 14 digits (premises 17). The
    parcel is deliberately not derived from the first 11 digits: after a parcel
    is divided or merged, VZD keeps the building code but relates the building
    to another parcel. Rows without a designation (engineering structures)
    cannot be placed on the map and are skipped.
    """
    seen = set()
    for row in rows:
        number, cadastre = (
            clean(row.get("Buvniecibas_lietas_numurs")),
            clean(row.get("Buves_kadastra_apzimejums")),
        )
        if (
            number in known
            and cadastre
            and cadastre.isdigit()
            and len(cadastre) in (14, 17)
        ):
            seen.add((number, cadastre[:14]))
    return sorted(seen)


def _registration(row):
    reg = clean(row.get("Registracijas_numurs_mitnes_valsti"))
    return (
        reg
        if clean(row.get("Mitnes_valsts")) == "LV"
        and reg
        and ORGANISATION_ID.fullmatch(reg)
        else None
    )


def builders(register_rows, history_rows):
    """One record per Latvian legal entity in the construction-merchant register."""
    grouped = defaultdict(list)
    for row in register_rows:
        reg = _registration(row)
        if reg and clean(row.get("Aktualais_statuss")) in STATUSES:
            grouped[reg].append(row)
    events = defaultdict(list)
    for row in history_rows:
        reg, status, day = (
            _registration(row),
            clean(row.get("Statuss")),
            source_date(row.get("Statusa_uzstadisanas_datums")),
        )
        if reg in grouped and status in STATUSES and day:
            events[reg].append((day, status))
    result = {}
    for reg, rows in grouped.items():
        latest = max(
            rows,
            key=lambda r: (
                source_date(r.get("Aktualas_kvalifikacijas_klases_pieskirsanas_datums"))
                or ""
            ),
        )
        status = clean(latest.get("Aktualais_statuss"))
        # The status counts from its last change in the published history.
        since = max((d for d, s in events[reg] if s == status), default=None)
        result[reg] = {
            "registration_number": reg,
            "register_number": clean(latest.get("Registra_numurs")),
            "registered_on": source_date(latest.get("Registrets")),
            "status": status,
            "status_since": since,
            "class": clean(latest.get("Aktuala_kvalifikacijas_klase")),
            "class_since": source_date(latest.get("Aktualas_kvalifikacijas_klases_pieskirsanas_datums")),
            "areas": len([a for a in (clean(latest.get("Darbibas_sferas")) or "").split(";") if a.strip()]),
        }  # fmt: skip
    return result


def activity(rows, known):
    """Declared activity per builder and year; the newest submission of a year wins."""
    best = {}
    for row in rows:
        reg = _registration(row)
        year = clean(row.get("Kalendarais_gads_par_kuru_sniegti_dati"))
        if reg not in known or not year or not year.isdigit():
            continue
        submitted = source_date(row.get("Datu_iesniegsanas_datums")) or ""
        current = best.get((reg, int(year)))
        if current and (current["submitted_on"] or "") > submitted:
            continue
        staff = clean(row.get("Kopa_buvnieciba_nodarbinato_skaits"))
        best[(reg, int(year))] = entry = {
            "registration_number": reg,
            "year": int(year),
            "submitted_on": source_date(row.get("Datu_iesniegsanas_datums")),
            "works_lv": money(row.get("Kopejais_sniegto_buvdarbu_apjoms_latvija_eur")),
            "works_abroad": money(row.get("Kopejais_sniegto_buvdarbu_apjoms_arpus_latvijas_eur")),
            "own_works_lv": money(row.get("Pasu_spekiem_sniegto_buvdarbu_apjoms_latvija_eur")),
            "own_works_abroad": money(row.get("Pasu_spekiem_sniegto_buvdarbu_apjoms_arpus_latvijas_eur")),
            "services_lv": money(row.get("Kopejais_sniegto_arhitekturas_un_inzeniertehnisko_pakalpojumu_apjoms_latvija_eur")),
            "services_abroad": money(row.get("Kopejais_sniegto_arhitekturas_un_inzeniertehnisko_pakalpojumu_apjoms_arpus_latvijas_eur")),
            "revenue": money(row.get("Kopejie_ienemumi_par_sniegtajiem_buvniecibas_pakalpojumiem_eur")),
            "staff": int(staff) if staff and staff.isdigit() else None,
        }  # fmt: skip
        # Newer years report only total revenue; the headcount cell then holds a placeholder 0.
        if entry["staff"] == 0 and all(
            entry[k] is None
            for k in ("works_lv", "works_abroad", "services_lv", "services_abroad")
        ):
            entry["staff"] = None
    return sorted(best.values(), key=lambda r: (r["registration_number"], r["year"]))
