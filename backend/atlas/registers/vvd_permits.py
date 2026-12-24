"""Valsts vides dienests (VVD) environmental permits, licences and registrations.

Source: the CC0 dataset ``izsniegtas-atlaujas-un-licences`` on data.gov.lv (a High Value
Dataset). The catalogue is checked (publisher, licence) before any file is read; the CSV
exports live at ``registri.vvd.gov.lv/opendata`` and the greenhouse-gas permit workbook on
data.gov.lv. Raw downloads are kept, content-addressed by SHA-256, under the ignored
``.runtime/environment-sources/vvd/`` directory.

Family -> what a parent permit and its children are:

* ``ab`` A/B pollution permits: one permit per number and operator, children = permitted
  pollution activities (code, description, A/B/C category).
* ``c`` C-category registrations: children = activities and combustion plants.
* ``waste`` waste management permits (children = permitted operations), ``waste_trade``
  waste dealer/broker registrations (children = waste classes), ``subsoil`` state subsoil
  licences, ``minerals`` municipal common-mineral permits (children = minerals/extra
  sites), ``water`` water-resource permits, ``nature`` natural-resource permits,
  ``refrigerants`` refrigerant-handling licences, ``ghg`` greenhouse-gas emission permits.

A child row is never counted as a permit. Permit numbers are not unique in the exports
(municipal numbers repeat across issuers, a few state numbers repeat across operators), so
a parent is identified by number + operator (+ issuer where needed). Only operators with a
Latvian legal-entity number are stored; rows without one (natural persons) are dropped.
Coordinates are LKS-92 TM (EPSG:3059; the ``x`` column is the northing) and are converted
to WGS 84 only when the result lies inside Latvia. Export files carry no per-permit
history: a snapshot is the current register, not an event log.
"""

import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlencode

from pyproj import Transformer

from ..core.paths import RUNTIME
from ..core.registration_numbers import legal_entity_number_from
from .environment import read_url as read_bytes

REGISTER = "vvd"
PUBLISHER = "Valsts vides dienests"
ORGANIZATION = "vvd"
PACKAGE = "izsniegtas-atlaujas-un-licences"
LICENCE = "CC0-1.0"
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"
DATASET_URL = "https://data.gov.lv/dati/dataset/" + PACKAGE
OPENDATA = "https://registri.vvd.gov.lv/opendata/"
REGISTRY = "https://registri.vvd.gov.lv/izsniegtas-atlaujas-un-licences/"
HOSTS = ("data.gov.lv", "registri.vvd.gov.lv")
RAW_ROOT = RUNTIME / "environment-sources" / REGISTER
MAX_BYTES = 32 * 1024 * 1024

TO_WGS = Transformer.from_crs(3059, 4326, always_xy=True)
LATVIA = (55.6, 58.2, 20.8, 28.3)  # lat min/max, lon min/max

# Normalised statuses; the published label is always stored alongside.
STATUSES = (
    "active",
    "partly_suspended",
    "suspended",
    "cancelled",
    "expired",
    "registered",
    "unspecified",
)
CURRENT = ("active", "partly_suspended", "registered")
ISSUED = {
    "Izsniegta": "active",
    "Apturēta": "suspended",
    "Atcelta": "cancelled",
    "Beidzies termiņš": "expired",
}

WASTE_OPERATIONS = (
    ("Savaksana_vai_Savaksana_un_parvadasana", "Savākšana vai savākšana un pārvadāšana"),
    ("Parvadasana", "Pārvadāšana"),
    ("Parkrausana_un_uzglabasana", "Pārkraušana un uzglabāšana"),
    ("Skirosana_un_uzglabasana", "Šķirošana un uzglabāšana"),
    ("Uzglabasana", "Uzglabāšana"),
    ("Atraksana", "Atrakšana"),
)
PLANT_DETAILS = (
    ("Iekartas_veids", "Iekārtas veids", "text"),
    ("Izmantosanas_merkis", "Izmantošanas mērķis", "text"),
    ("Kurinama_veids", "Kurināmais", "text"),
    ("Nominala_ievadita_siltuma_jauda", "Nominālā ievadītā siltuma jauda, MW", "number"),
    ("Maksimalais_pielaujamais_darba_stundu_skaits_gada", "Darba stundas gadā (maks.)", "number"),
    ("Darbiba_uzsakta", "Darbība uzsākta", "date"),
)

# family: (file under OPENDATA or None, columns that must exist, short label, record kind, register page)
FAMILIES = {
    'ab': ('permits/ab.csv', 'A un B kategorijas piesārņojošo darbību atļaujas', 'permit', 'a-un-b-atlaujas/'),
    'c': ('permits/c.csv', 'C kategorijas piesārņojošu darbību reģistrācijas', 'registration', 'c-kategorijas-piesarnojoso-darbibu-registrs/'),
    'waste': ('permits/grp.csv', 'Atkritumu apsaimniekošanas atļaujas', 'permit', 'atkritumu-apsaimniekosanas-atlaujas/izsniegtas-atkritumu-apsaimniekosanas-atlaujas/'),
    'waste_trade': ('appl/ats.csv', 'Atkritumu tirgotāju un starpnieku reģistrācijas', 'registration', None),
    'subsoil': ('licences/sub.csv', 'Zemes dzīļu izmantošanas licences', 'licence', 'zemes-dzilu-izmantosanas-licences/zemes-dzilu-izmantosanas-licences/'),
    'minerals': ('licences/sub2.csv', 'Bieži sastopamo derīgo izrakteņu ieguves atļaujas', 'permit', None),
    'water': ('permits/aqu.csv', 'Ūdens resursu lietošanas atļaujas', 'permit', 'udens-resursu-lietosanas-atlaujas/'),
    'nature': ('permits/drl.csv', 'Dabas resursu lietošanas atļaujas', 'permit', None),
    'refrigerants': ('licences/ref.csv', 'Licences darbībām ar aukstuma aģentiem', 'licence', 'aukstuma-agenti/'),
    'ghg': (None, 'Siltumnīcefekta gāzu emisijas atļaujas', 'permit', 'seg-atlaujas/'),
}  # fmt: skip
PLANTS = "permits/c/combustionplant.csv"


def clean(value):
    value = " ".join(unicodedata.normalize("NFC", str(value) if value is not None else "").split())
    return value or None


class Parse:
    """Per-family diagnostics shared by the row handlers."""

    def __init__(self, family):
        self.family = family
        self.source_key = f"{REGISTER}:{family}"
        self.kind = FAMILIES[family][2]
        self.counts = Counter()

    def date(self, value):
        if isinstance(value, datetime):
            return value.date()
        value = clean(value)
        if value is None:
            return None
        try:
            return (
                date.fromisoformat(value)
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
                else self._invalid()
            )
        except ValueError:
            return self._invalid()

    def _invalid(self):
        self.counts["invalid_dates"] += 1

    def operator(self, name, number):
        """(name, registration number) when the operator has a Latvian legal-entity number."""
        number = legal_entity_number_from(clean(number))
        if not number:
            self.counts["dropped_without_legal_entity_number"] += 1
            return None, None
        return clean(name), number

    def place(self, x, y):
        """(x, y, latitude, longitude) from LKS-92 northing x / easting y, or Nones."""
        try:
            northing, easting = float(x), float(y)
        except (TypeError, ValueError):
            return None, None, None, None
        lon, lat = TO_WGS.transform(easting, northing)
        if not (LATVIA[0] <= lat <= LATVIA[1] and LATVIA[2] <= lon <= LATVIA[3]):
            self.counts["coordinates_outside_latvia"] += 1
            return None, None, None, None
        return northing, easting, round(lat, 6), round(lon, 6)

    def parent(self, number, line, operator_name, operator_id, **fields):
        base = dict.fromkeys(
            ('category', 'issued_on', 'valid_from', 'valid_until', 'term_label', 'suspended_on', 'cancelled_on',
             'installation_name', 'site_address', 'activity', 'issuer', 'lks_x', 'lks_y', 'latitude', 'longitude'),
            None,
        )  # fmt: skip
        page = FAMILIES[self.family][3]
        base.update(
            source_key=self.source_key,
            family=self.family,
            kind=self.kind,
            record_number=number,
            office_code=number[:2] if re.match(r"[A-Z]{2}\d", number) else None,
            status="unspecified",
            status_label=None,
            operator_name=operator_name,
            operator_identifier=operator_id,
            register_url=REGISTRY + page if page else None,
            source_row=line,
            details=[],
            items=[],
        )
        base.update(fields)
        if self.family == "ab":
            base["register_url"] += "?" + urlencode({"perm_number": number, "s": 1})
        return base


def detail(label, value, kind="text"):
    value = clean(value) if kind != "number" else value
    return {"label": label, "value": value, "type": kind} if value not in (None, "") else None


def number_value(value):
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def group(rows, key):
    groups = defaultdict(list)
    for line, row in enumerate(rows, start=2):
        groups[key(row)].append((line, row))
    return groups


def parse_ab(rows, ctx):
    statuses = {"Izsniegta": "active", "Apturēta daļā": "partly_suspended", "Apturēta": "suspended"}
    out = []
    for (number, _), entries in group(
        rows, lambda r: (clean(r["Atlaujas_numurs"]), clean(r["Operatora_registracijas_numurs"]))
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(
            row["Operatora_nosaukums/vards_uzvards"], row["Operatora_registracijas_numurs"]
        )
        if not reg or not number:
            continue
        label = clean(row["Statuss"])
        if label not in statuses:
            raise ValueError(f"Unexpected VVD permit status {label!r}; review required")
        term = clean(row["Atlaujas_deriguma_termins"])
        x, y, lat, lon = ctx.place(row["LKS92_x_koordinata"], row["LKS92_y_koordinata"])
        parent = ctx.parent(
            number, line, name, reg, category=clean(row['Atlaujas_kategorija']), status=statuses[label], status_label=label,
            issued_on=ctx.date(row['Atlaujas_izsniegsanas_datums']), suspended_on=ctx.date(row['Apturesanas_datums']),
            term_label='beztermiņa' if term == 'beztermiņa' else None, valid_until=None if term == 'beztermiņa' else ctx.date(term),
            installation_name=clean(row['Iekartas_nosaukums']), site_address=clean(row['Darbibas_vietas_adrese']),
            lks_x=x, lks_y=y, latitude=lat, longitude=lon,
        )  # fmt: skip
        for _, r in entries:
            code = clean(r["Piesarnojoso_darbibas_kods"])
            if code or clean(r["Piesarnojoso_darbibas_veids"]):
                parent['items'].append(
                    {'key': f'activity:{code}', 'kind': 'activity', 'code': code, 'label': clean(r['Piesarnojoso_darbibas_veids']), 'category': clean(r['Piesarnojoso_darbibas_kategorija']), 'details': []}
                )  # fmt: skip
        if (
            len(entries) > 1
            and len(
                {
                    tuple(
                        clean(r[c])
                        for c in (
                            "Iekartas_nosaukums",
                            "Darbibas_vietas_adrese",
                            "Atlaujas_izsniegsanas_datums",
                        )
                    )
                    for _, r in entries
                }
            )
            > 1
        ):
            ctx.counts["parent_fields_differ_between_rows"] += 1
        out.append(parent)
    return out


def parse_c(rows, ctx, plants):
    out = []
    for (number, _), entries in group(
        rows,
        lambda r: (clean(r["Registracijas_numurs"]), clean(r["Operatora_registracijas_numurs"])),
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(
            row["Operatora_nosaukums/vards_uzvards"], row["Operatora_registracijas_numurs"]
        )
        if not reg or not number:
            continue
        x, y, lat, lon = ctx.place(row["LKS92_x_koordinata"], row["LKS92_y_koordinata"])
        parent = ctx.parent(
            number, line, name, reg, category='C kategorija', status='registered', status_label=clean(row['Statuss']),
            issued_on=ctx.date(row['Registracijas_datums']), installation_name=clean(row['Iekartas_nosaukums']),
            site_address=clean(row['Darbibas_vietas_adrese']), lks_x=x, lks_y=y, latitude=lat, longitude=lon,
        )  # fmt: skip
        for _, r in entries:
            code = clean(r["Piesarnojoso_darbibas_kods"])
            if code or clean(r["Piesarnojoso_darbibas_veids"]):
                parent['items'].append(
                    {'key': f'activity:{code}', 'kind': 'activity', 'code': code, 'label': clean(r['Piesarnojoso_darbibas_veids']), 'category': clean(r['Piesarnojoso_darbibas_kategorija']) or 'C kategorija', 'details': []}
                )  # fmt: skip
        for r in plants.pop((number, reg), []):
            details = [
                d
                for column, label, kind in PLANT_DETAILS
                if (d := detail(label, plant_value(ctx, r[column], kind), kind))
            ]
            parent['items'].append(
                {'key': f'plant:{clean(r["Emisijas_avots"])}:{clean(r["Iekartas_kods"])}:{clean(r["Kurinama_veids"])}', 'kind': 'combustion_plant', 'code': clean(r['Emisijas_avots']), 'label': clean(r['Iekartas_nosaukums']) or clean(r['Iekartas_veids']), 'category': None, 'details': details}
            )  # fmt: skip
        out.append(parent)
    return out


def plant_value(ctx, value, kind):
    if kind == "date":
        parsed = ctx.date(value)
        return parsed.isoformat() if parsed else None
    return number_value(value) if kind == "number" else value


def plant_rows(body):
    """Combustion-plant rows by (C registration number, operator number)."""
    rows = defaultdict(list)
    for row in csv.DictReader(io.StringIO(body.decode("utf-8-sig"))):
        rows[
            (clean(row["C_registracijas_numurs"]), clean(row["Operatora_registracijas_numurs"]))
        ].append(row)
    return rows


def parse_waste(rows, ctx):
    out = []
    for (number, _), entries in group(
        rows,
        lambda r: (
            clean(r["Atlaujas_numurs"]),
            clean(r["Atkritumu_apsaimniekotaja_registracijas_nr"]),
        ),
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(
            row["Atkritumu_apsaimniekotajs"], row["Atkritumu_apsaimniekotaja_registracijas_nr"]
        )
        label = clean(row["Statuss"])
        if not reg or not number:
            continue
        if label not in ISSUED:
            raise ValueError(f"Unexpected VVD waste permit status {label!r}; review required")
        operations = [
            (c, text)
            for c, text in WASTE_OPERATIONS
            if any(clean(r[c]) == "Jā" for _, r in entries)
        ]
        out.append(
            ctx.parent(
                number, line, name, reg, status=ISSUED[label], status_label=label, valid_from=ctx.date(row['Deriga_no']),
                valid_until=ctx.date(row['Deriga_lidz']), suspended_on=ctx.date(row['Apturesanas_datums']),
                activity='; '.join(text for _, text in operations) or None,
            ) | {'items': [{'key': f'operation:{c}', 'kind': 'waste_operation', 'code': c, 'label': text, 'category': None, 'details': []} for c, text in operations]}
        )  # fmt: skip
    return out


def parse_waste_trade(rows, ctx):
    statuses = {"Izsniegta": "registered", "Apturēts": "suspended"}
    out = []
    for (number, _), entries in group(
        rows, lambda r: (clean(r["Lemuma_numurs"]), clean(r["Operatora_registracijas_numurs"]))
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(row["Operatora_nosaukums"], row["Operatora_registracijas_numurs"])
        label = clean(row["Statuss"])
        if not reg or not number:
            continue
        if label not in statuses:
            raise ValueError(f"Unexpected VVD waste registration status {label!r}; review required")
        activity = [
            text
            for column, text in (
                ("Atkritumu_tirdznieciba", "Atkritumu tirdzniecība"),
                (
                    "Atkritumu_apsaimniekosanas_starpnieciba",
                    "Atkritumu apsaimniekošanas starpniecība",
                ),
            )
            if clean(row[column]) == "Ir"
        ]
        parent = ctx.parent(
            number, line, name, reg, status=statuses[label], status_label=label, issued_on=ctx.date(row['Registracijas_datums']),
            cancelled_on=ctx.date(row['Izslegsanas_datums']), activity='; '.join(activity) or None,
        )  # fmt: skip
        parent["details"] = [
            d for d in (detail("Finanšu nodrošinājums", row["Finansu_nodrosinajums"]),) if d
        ]
        for _, r in entries:
            code = clean(r["Atkritumu_klases_kods"])
            if code:
                parent["items"].append(
                    {
                        "key": f"waste:{code}",
                        "kind": "waste_class",
                        "code": code,
                        "label": clean(r["Atkritumu_klases_nosaukums"]),
                        "category": None,
                        "details": [],
                    }
                )
        out.append(parent)
    return out


def parse_subsoil(rows, ctx):
    out = []
    for (number, _), entries in group(
        rows,
        lambda r: (
            clean(r["Licences_numurs"]),
            clean(r["Zemes_dzilu_izmantotaja_registracijas_nr"]),
        ),
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(
            row["Zemes_dzilu_izmantotajs"], row["Zemes_dzilu_izmantotaja_registracijas_nr"]
        )
        label = clean(row["Statuss"])
        if not reg or not number:
            continue
        if label not in ISSUED:
            raise ValueError(f"Unexpected VVD licence status {label!r}; review required")
        parent = ctx.parent(
            number, line, name, reg, status=ISSUED[label], status_label=label, issued_on=ctx.date(row['Licences_sanemsanas_datums']),
            valid_from=ctx.date(row['Licence_deriga_no']), valid_until=ctx.date(row['Licence_deriga_lidz']),
            cancelled_on=ctx.date(row['Licences_atcelsanas_datums']), activity=clean(row['Zemes_dzilu_izmantosanas_veids']),
            site_address=clean(row['Licences_objekta_adrese']),
        )  # fmt: skip
        parent["details"] = [
            d
            for d in (
                detail("Piezīmes", row["Piezimes"]),
                detail("Atcelšanas lēmuma Nr.", row["Atcelsanas_lemuma_nr"]),
            )
            if d
        ]
        if len(entries) > 1:
            ctx.counts["duplicate_number_rows_collapsed"] += 1
        out.append(parent)
    return out


def parse_minerals(rows, ctx):
    out = []
    key = lambda r: (
        clean(r["Atlaujas_numurs"]),
        clean(r["Zemes_dzilu_izmantotaja_registracijas_nr"]),
        clean(r["Izsniedzejs"]),
    )
    for (number, _, issuer), entries in group(rows, key).items():
        line, row = entries[0]
        name, reg = ctx.operator(
            row["Zemes_dzilu_izmantotajs"], row["Zemes_dzilu_izmantotaja_registracijas_nr"]
        )
        label = clean(row["Statuss"])
        if not reg or not number:
            continue
        if label not in ISSUED:
            raise ValueError(f"Unexpected VVD mineral permit status {label!r}; review required")
        parent = ctx.parent(
            number, line, name, reg, status=ISSUED[label], status_label=label, valid_from=ctx.date(row['Atlauja_deriga_no']),
            valid_until=ctx.date(row['Atlauja_deriga_lidz']), cancelled_on=ctx.date(row['Atlaujas_atcelsanas_datums']),
            installation_name=clean(row['Atradnes_objekta_nosaukums']), site_address=clean(row['Adrese']), issuer=issuer,
        )  # fmt: skip
        sites = {clean(r["Atradnes_objekta_nosaukums"]) for _, r in entries} - {
            parent["installation_name"],
            None,
        }
        for site in sorted(sites):
            parent["items"].append(
                {
                    "key": f"site:{hashlib.sha1(site.encode()).hexdigest()[:10]}",
                    "kind": "site",
                    "code": None,
                    "label": site,
                    "category": None,
                    "details": [],
                }
            )
        for mineral in sorted({clean(r["Derigo_izraktenu_veids"]) for _, r in entries} - {None}):
            parent["items"].append(
                {
                    "key": f"mineral:{mineral}",
                    "kind": "mineral",
                    "code": None,
                    "label": mineral,
                    "category": None,
                    "details": [],
                }
            )
        out.append(parent)
    return out


def parse_water(rows, ctx):
    out = []
    key = lambda r: (clean(r["Atļaujas numurs"]), clean(r["Operatora reģistrācijas numurs"]))
    for (number, _), entries in group(rows, key).items():
        line, row = entries[0]
        name, reg = ctx.operator(row["Operators"], row["Operatora reģistrācijas numurs"])
        label = clean(row["Statuss"])
        if not reg or not number:
            continue
        if label not in ISSUED:
            raise ValueError(f"Unexpected VVD water permit status {label!r}; review required")
        parent = ctx.parent(
            number, line, name, reg, status=ISSUED[label], status_label=label, valid_from=ctx.date(row['Atļauja derīga no']),
            valid_until=ctx.date(row['Derīga līdz']), activity=clean(row['Paredzētās darbības raksturojums']),
        )  # fmt: skip
        parent["details"] = [
            d
            for d in (
                detail(
                    "Plānotais īpatnējais ūdens patēriņš",
                    row["Plānotais īpatnējais ūdens patēriņš, kubikmetros"],
                ),
                detail("Hidroelektrostacija", row["HES"]),
            )
            if d
        ]
        out.append(parent)
    return out


def parse_nature(rows, ctx):
    out = []
    for (number, _), entries in group(
        rows, lambda r: (clean(r["Atlaujas_numurs"]), clean(r["Registracijas_numurs"]))
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(row["Dabas_resursu_lietotajs"], row["Registracijas_numurs"])
        label = clean(row["Statuss"])
        if not reg or not number:
            continue
        if label not in ISSUED:
            raise ValueError(
                f"Unexpected VVD natural-resource permit status {label!r}; review required"
            )
        parent = ctx.parent(
            number, line, name, reg, status=ISSUED[label], status_label=label, issued_on=ctx.date(row['Atlaujas_izsniegsanas_datums']),
            valid_from=ctx.date(row['Darbibas_uzsaksanas_datums']), valid_until=ctx.date(row['Darbibas_termins']),
            activity=clean(row['Saimnieciska_darbiba']), site_address=clean(row['Dabas_resursu_atrasanas_vieta']),
        )  # fmt: skip
        parent["details"] = [
            d
            for d in (
                detail("Saimnieciskās darbības parametri", row["Saimnieciskas_darbibas_parametri"]),
            )
            if d
        ]
        for _, r in entries:
            resource = clean(r["Dabas_resursa_veids"])
            if resource:
                limit = detail(
                    "Limits", number_value(r["Limits"]) if clean(r["Limits"]) else None, "number"
                )
                parent["items"].append(
                    {
                        "key": f"resource:{resource}",
                        "kind": "resource",
                        "code": None,
                        "label": resource,
                        "category": None,
                        "details": [limit] if limit else [],
                    }
                )
        out.append(parent)
    return out


def parse_refrigerants(rows, ctx):
    out = []
    for (number, _), entries in group(
        rows, lambda r: (clean(r["Licences_numurs"]), clean(r["Licenciata_registracijas_nr"]))
    ).items():
        line, row = entries[0]
        name, reg = ctx.operator(row["Licenciats"], row["Licenciata_registracijas_nr"])
        if not reg or not number:
            continue
        out.append(
            ctx.parent(
                number,
                line,
                name,
                reg,
                issued_on=ctx.date(row["Izsniegsanas_datums"]),
                valid_until=ctx.date(row["Licence_deriga_lidz"]),
            )
        )
    return out


def degrees(value):
    """Decimal degrees from '56.490692', '56 16 38' or '56°16′38″'."""
    parts = [float(p.replace(",", ".")) for p in re.findall(r"\d+(?:[.,]\d+)?", str(value or ""))]
    if len(parts) == 1:
        return parts[0]
    if len(parts) in (2, 3):
        return parts[0] + parts[1] / 60 + (parts[2] / 3600 if len(parts) == 3 else 0)
    return None


def parse_ghg(rows, ctx):
    """Rows of the greenhouse-gas permit workbook as dicts keyed by its header."""
    out = []
    for line, row in enumerate(rows, start=2):
        match = re.fullmatch(r"(.+?)\s+(\d{11})", clean(row["Operators"]) or "")
        number = clean(row["Atļaujas numurs"])
        if not match or not number:
            ctx.counts["dropped_without_legal_entity_number"] += 1
            continue
        name, reg = ctx.operator(*match.groups())
        label = clean(row["Statuss"])
        if reg is None:
            continue
        if label not in ISSUED:
            raise ValueError(
                f"Unexpected VVD greenhouse-gas permit status {label!r}; review required"
            )
        lat, lon = degrees(row["Z platuma koordinātas"]), degrees(row["A garuma koordinātas"])
        if lat is None or not (
            LATVIA[0] <= lat <= LATVIA[1] and LATVIA[2] <= (lon or 0) <= LATVIA[3]
        ):
            lat = lon = None
        details = [d for d in (detail("Teritorijas kods", row["Teritorijas kods"]),) if d]
        out.append(
            ctx.parent(
                number, line, name, reg, status=ISSUED[label], status_label=label, issued_on=ctx.date(row['Atļaujas izsniegšanas datums']),
                valid_until=ctx.date(row['Derīguma termiņš']), activity=clean(row['Iekārta']),
                latitude=round(lat, 6) if lat else None, longitude=round(lon, 6) if lon else None,
            ) | {'details': details}
        )  # fmt: skip
    return out


def assign_ids(parents, source_key):
    """Stable parent IDs: the number, widened with operator (then issuer) only where numbers repeat."""
    by_number = Counter(p["record_number"] for p in parents)
    by_pair = Counter((p["record_number"], p["operator_identifier"]) for p in parents)
    for p in parents:
        ident = p["record_number"]
        if by_number[ident] > 1:
            ident += "|" + p["operator_identifier"]
            if by_pair[(p["record_number"], p["operator_identifier"])] > 1:
                ident += "|" + (p["issuer"] or "")
        p["id"] = f"{source_key}:{ident}"
    return parents


def finish(parents, ctx):
    """Assign IDs and split the children out into flat rows."""
    assign_ids(parents, ctx.source_key)
    items = []
    for p in parents:
        seen = Counter()
        for item in p.pop("items"):
            seen[item["key"]] += 1
            key = item["key"] if seen[item["key"]] == 1 else f"{item['key']}#{seen[item['key']]}"
            items.append(
                {**item, "permit_id": p["id"], "item_key": key, "source_key": p["source_key"]}
            )
    return parents, items


CSV_PARSERS = {
    'ab': parse_ab, 'waste': parse_waste, 'waste_trade': parse_waste_trade, 'subsoil': parse_subsoil, 'minerals': parse_minerals,
    'water': parse_water, 'nature': parse_nature, 'refrigerants': parse_refrigerants,
}  # fmt: skip
REQUIRED = {
    'ab': ('Atlaujas_numurs', 'Statuss', 'Operatora_registracijas_numurs', 'Piesarnojoso_darbibas_kods', 'LKS92_x_koordinata'),
    'c': ('Registracijas_numurs', 'Statuss', 'Operatora_registracijas_numurs', 'Piesarnojoso_darbibas_kods', 'LKS92_y_koordinata'),
    'waste': ('Atlaujas_numurs', 'Statuss', 'Atkritumu_apsaimniekotaja_registracijas_nr', 'Deriga_no'),
    'waste_trade': ('Lemuma_numurs', 'Statuss', 'Operatora_registracijas_numurs', 'Atkritumu_klases_kods'),
    'subsoil': ('Licences_numurs', 'Statuss', 'Zemes_dzilu_izmantotaja_registracijas_nr', 'Licence_deriga_lidz'),
    'minerals': ('Atlaujas_numurs', 'Statuss', 'Zemes_dzilu_izmantotaja_registracijas_nr', 'Izsniedzejs'),
    'water': ('Atļaujas numurs', 'Statuss', 'Operatora reģistrācijas numurs', 'Derīga līdz'),
    'nature': ('Atlaujas_numurs', 'Statuss', 'Registracijas_numurs', 'Darbibas_termins'),
    'refrigerants': ('Licences_numurs', 'Licenciata_registracijas_nr', 'Licence_deriga_lidz'),
}  # fmt: skip
GHG_COLUMNS = ('Operators', 'Atļaujas numurs', 'Atļaujas izsniegšanas datums', 'Derīguma termiņš', 'Statuss', 'Iekārta', 'Z platuma koordinātas', 'A garuma koordinātas', 'Teritorijas kods')  # fmt: skip


def csv_rows(body, family):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = [c for c in REQUIRED[family] if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"VVD {family} schema changed; missing {missing}")
    rows = []
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f"Malformed VVD {family} row {reader.line_num}")
        rows.append(row)
    return rows


def workbook_rows(body):
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(body), read_only=True, data_only=True).worksheets[0]
    lines = sheet.iter_rows(values_only=True)
    header = list(next(lines))
    missing = [c for c in GHG_COLUMNS if c not in header]
    if missing:
        raise ValueError(f"VVD ghg schema changed; missing {missing}")
    return [dict(zip(header, line, strict=False)) for line in lines if any(line)]


def parse_family(family, body, plants=None):
    """(parents, items, diagnostics) for one downloaded file."""
    ctx = Parse(family)
    if family == "ghg":
        parents = parse_ghg(workbook_rows(body), ctx)
    elif family == "c":
        by_plant = plant_rows(plants) if plants else {}
        parents = parse_c(csv_rows(body, "c"), ctx, by_plant)
        ctx.counts["combustion_plant_rows_without_registration"] = sum(
            len(v) for v in by_plant.values()
        )
    else:
        parents = CSV_PARSERS[family](csv_rows(body, family), ctx)
    if not parents:
        raise ValueError(f"Empty VVD {family} publication")
    parents, items = finish(parents, ctx)
    return parents, items, dict(ctx.counts)


def read_url(url, maximum=MAX_BYTES):
    return read_bytes(url, HOSTS, maximum)


def timestamp(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def resolve_package(read=read_url):
    envelope = json.loads(read(CATALOG + urlencode({"id": PACKAGE}), 1024 * 1024))
    if envelope.get("success") is not True:
        raise ValueError("VVD catalogue request failed")
    package = envelope["result"]
    if (package.get("organization") or {}).get("name") != ORGANIZATION:
        raise ValueError("Unexpected VVD publisher")
    if str(package.get("license_id", "")).lower() != LICENCE.lower():
        raise ValueError("VVD licence changed; review required")
    return package


def resource_for(package, family):
    """The catalogue resource that lists this family's file."""
    path = FAMILIES[family][0]
    for resource in package.get("resources", []):
        if path and resource.get("url") == OPENDATA + path:
            return resource
        if (
            not path
            and str(resource.get("format", "")).upper() == "XLSX"
            and "Siltumnīcefekta" in (resource.get("name") or "")
        ):
            return resource
    raise ValueError(f"VVD resource missing from the catalogue: {family}")


def archive_raw(family, body, extension, root=RAW_ROOT):
    digest = hashlib.sha256(body).hexdigest()
    folder = Path(root) / family
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{digest[:16]}.{extension}"
    existing = next(folder.glob(f"*-{digest[:16]}.{extension}"), None)
    if existing:
        return digest, existing
    path.write_bytes(body)
    return digest, path


def fetch_snapshot(read=read_url, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate every family before any publication."""
    package = resolve_package(read)
    sources, permits, items, diagnostics = [], [], [], {}
    for family, (path, title, kind, _) in FAMILIES.items():
        resource = resource_for(package, family)
        url = OPENDATA + path if path else resource["url"]
        body = read(url, MAX_BYTES)
        acquired = acquired_at or datetime.now(UTC)
        digest, raw = archive_raw(family, body, "csv" if path else "xlsx", raw_root)
        parents, children, counts = parse_family(
            family, body, read(OPENDATA + PLANTS, MAX_BYTES) if family == "c" else None
        )
        permits += parents
        items += children
        diagnostics[family] = {**counts, "raw_file": str(raw), "child_rows": len(children)}
        sources.append(
            {
                "source_key": f"{REGISTER}:{family}",
                "register": REGISTER,
                "family": family,
                "kind": kind,
                "title": title,
                "publisher": PUBLISHER,
                "dataset_url": DATASET_URL,
                "package_name": PACKAGE,
                "resource_id": resource["id"],
                "resource_url": url,
                "licence_id": package["license_id"],
                "source_modified_at": timestamp(resource.get("last_modified")),
                "metadata_modified_at": timestamp(package.get("metadata_modified")),
                "acquired_at": acquired,
                "sha256": digest,
                "byte_size": len(body),
                "row_count": len(parents),
                "labels": {"family": title, **FAMILY_LABELS.get(family, {})},
            }
        )
    return {"sources": sources, "permits": permits, "items": items, "diagnostics": diagnostics}


# Source column wording for the dates a family publishes (shown instead of generic names).
FAMILY_LABELS = {
    'ab': {'issued_on': 'Izsniegšanas datums', 'suspended_on': 'Apturēšanas datums', 'valid_until': 'Derīguma termiņš'},
    'c': {'issued_on': 'Reģistrācijas datums'},
    'waste': {'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz', 'suspended_on': 'Apturēšanas datums'},
    'waste_trade': {'issued_on': 'Reģistrācijas datums', 'cancelled_on': 'Izslēgšanas datums'},
    'subsoil': {'issued_on': 'Saņemšanas datums', 'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz', 'cancelled_on': 'Atcelšanas datums'},
    'minerals': {'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz', 'cancelled_on': 'Atcelšanas datums'},
    'water': {'valid_from': 'Derīga no', 'valid_until': 'Derīga līdz'},
    'nature': {'issued_on': 'Izsniegšanas datums', 'valid_from': 'Darbības uzsākšanas datums', 'valid_until': 'Darbības termiņš'},
    'refrigerants': {'issued_on': 'Izsniegšanas datums', 'valid_until': 'Derīga līdz'},
    'ghg': {'issued_on': 'Izsniegšanas datums', 'valid_until': 'Derīguma termiņš'},
}  # fmt: skip
