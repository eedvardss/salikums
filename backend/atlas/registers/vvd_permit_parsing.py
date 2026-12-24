"""Rows of the VVD permit exports turned into parent permits and their children.

One parser per permit family (see ``vvd_permits`` for the families and how a parent is
identified). Every parser raises ValueError on a status it does not know, so a new register
state is reviewed rather than guessed.
"""

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urlencode

from pyproj import Transformer

from ..core.registration_numbers import legal_entity_number_from

REGISTER = "vvd"
REGISTRY = "https://registri.vvd.gov.lv/izsniegtas-atlaujas-un-licences/"
# VVD is moving its registers from LKS-92 to LKS-2020 one file at a time; the column prefix says which.
TO_WGS_BY_SYSTEM = {
    "LKS92": Transformer.from_crs(3059, 4326, always_xy=True),
    "LKS2020": Transformer.from_crs(10306, 4326, always_xy=True),
}
LATVIA = (55.6, 58.2, 20.8, 28.3)  # lat min/max, lon min/max

# Published status -> normalised status; the published label is always stored alongside.
ISSUED_STATUSES = {
    "Izsniegta": "active",
    "Apturēta": "suspended",
    "Atcelta": "cancelled",
    "Beidzies termiņš": "expired",
}
POLLUTION_PERMIT_STATUSES = {
    "Izsniegta": "active",
    "Apturēta daļā": "partly_suspended",
    "Apturēta": "suspended",
}
WASTE_TRADE_STATUSES = {"Izsniegta": "registered", "Apturēts": "suspended"}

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
WASTE_TRADE_ACTIVITIES = (
    ("Atkritumu_tirdznieciba", "Atkritumu tirdzniecība"),
    ("Atkritumu_apsaimniekosanas_starpnieciba", "Atkritumu apsaimniekošanas starpniecība"),
)


def clean(value):
    value = " ".join(unicodedata.normalize("NFC", str(value) if value is not None else "").split())
    return value or None


@dataclass(frozen=True)
class PermitRows:
    """All export rows of one permit; its own fields are read from the first row."""

    number: str
    operator_name: str | None
    operator_identifier: str
    line: int
    rows: list

    @property
    def first(self):
        return self.rows[0]


def coordinate_system(columns):
    """The coordinate system whose x and y columns are published ("LKS92" or "LKS2020")."""
    for system in TO_WGS_BY_SYSTEM:
        if f"{system}_x_koordinata" in columns and f"{system}_y_koordinata" in columns:
            return system
    raise ValueError("VVD coordinate columns changed; review required")


class Parse:
    """One family's parse: reads operators, dates and places, and counts what was dropped."""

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

    def place(self, row):
        """(x, y, latitude, longitude) from the row's published northing x / easting y, or Nones."""
        system = coordinate_system(row)
        x, y = row[f"{system}_x_koordinata"], row[f"{system}_y_koordinata"]
        try:
            northing, easting = float(x), float(y)
        except (TypeError, ValueError):
            return None, None, None, None
        lon, lat = TO_WGS_BY_SYSTEM[system].transform(easting, northing)
        if not (LATVIA[0] <= lat <= LATVIA[1] and LATVIA[2] <= lon <= LATVIA[3]):
            self.counts["coordinates_outside_latvia"] += 1
            return None, None, None, None
        return northing, easting, round(lat, 6), round(lon, 6)

    def permits(self, rows, number_column, operator_column, identifier_column, issuer_column=None):
        """The export rows grouped into permits; groups without a number or a legal-entity operator are dropped."""
        groups = defaultdict(list)
        for line, row in enumerate(rows, start=2):
            identity = (clean(row[number_column]), clean(row[identifier_column]))
            if issuer_column:
                identity += (clean(row[issuer_column]),)
            groups[identity].append((line, row))
        for (number, *_), entries in groups.items():
            line, first = entries[0]
            name, identifier = self.operator(first[operator_column], first[identifier_column])
            if identifier and number:
                yield PermitRows(number, name, identifier, line, [row for _, row in entries])

    def parent(self, number, line, operator_name, operator_identifier, **fields):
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
            operator_identifier=operator_identifier,
            register_url=REGISTRY + page if page else None,
            source_row=line,
            details=[],
            items=[],
        )
        base.update(fields)
        if self.family == "ab":
            base["register_url"] += "?" + urlencode({"perm_number": number, "s": 1})
        return base

    def permit(self, permit, **fields):
        return self.parent(
            permit.number,
            permit.line,
            permit.operator_name,
            permit.operator_identifier,
            **fields,
        )


def detail(label, value, kind="text"):
    value = clean(value) if kind != "number" else value
    return {"label": label, "value": value, "type": kind} if value not in (None, "") else None


def present(*details):
    """The details that have a published value."""
    return [d for d in details if d]


def child(key, kind, code, label, category=None, details=()):
    return {
        "key": key,
        "kind": kind,
        "code": code,
        "label": label,
        "category": category,
        "details": list(details),
    }


def number_value(value):
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def status_fields(row, statuses, permit_type):
    label = clean(row["Statuss"])
    if label not in statuses:
        raise ValueError(f"Unexpected VVD {permit_type} status {label!r}; review required")
    return {"status": statuses[label], "status_label": label}


def pollution_site_fields(row, ctx):
    """Installation, address and coordinates, published alike for A/B permits and C registrations."""
    x, y, latitude, longitude = ctx.place(row)
    return {
        "installation_name": clean(row["Iekartas_nosaukums"]),
        "site_address": clean(row["Darbibas_vietas_adrese"]),
        "lks_x": x,
        "lks_y": y,
        "latitude": latitude,
        "longitude": longitude,
    }


def pollution_activities(rows, default_category=None):
    activities = []
    for row in rows:
        code = clean(row["Piesarnojoso_darbibas_kods"])
        label = clean(row["Piesarnojoso_darbibas_veids"])
        if code or label:
            category = clean(row["Piesarnojoso_darbibas_kategorija"]) or default_category
            activities.append(child(f"activity:{code}", "activity", code, label, category))
    return activities


def _site_descriptions(rows):
    columns = ("Iekartas_nosaukums", "Darbibas_vietas_adrese", "Atlaujas_izsniegsanas_datums")
    return {tuple(clean(row[c]) for c in columns) for row in rows}


def parse_ab(rows, ctx):
    parents = []
    for permit in ctx.permits(
        rows,
        "Atlaujas_numurs",
        "Operatora_nosaukums/vards_uzvards",
        "Operatora_registracijas_numurs",
    ):
        row = permit.first
        status = status_fields(row, POLLUTION_PERMIT_STATUSES, "permit")
        term = clean(row["Atlaujas_deriguma_termins"])
        open_ended = term == "beztermiņa"
        parents.append(
            ctx.permit(
                permit,
                **status,
                **pollution_site_fields(row, ctx),
                category=clean(row["Atlaujas_kategorija"]),
                issued_on=ctx.date(row["Atlaujas_izsniegsanas_datums"]),
                suspended_on=ctx.date(row["Apturesanas_datums"]),
                term_label="beztermiņa" if open_ended else None,
                valid_until=None if open_ended else ctx.date(term),
                items=pollution_activities(permit.rows),
            )
        )
        if len(_site_descriptions(permit.rows)) > 1:
            ctx.counts["parent_fields_differ_between_rows"] += 1
    return parents


def combustion_plant(row, ctx):
    source, fuel = clean(row["Emisijas_avots"]), clean(row["Kurinama_veids"])
    details = present(
        *(
            detail(label, plant_value(ctx, row[column], kind), kind)
            for column, label, kind in PLANT_DETAILS
        )
    )
    return child(
        f"plant:{source}:{clean(row['Iekartas_kods'])}:{fuel}",
        "combustion_plant",
        source,
        clean(row["Iekartas_nosaukums"]) or clean(row["Iekartas_veids"]),
        details=details,
    )


def parse_c(rows, ctx, plants):
    """C registrations; their combustion plants are taken out of ``plants``."""
    parents = []
    for permit in ctx.permits(
        rows,
        "Registracijas_numurs",
        "Operatora_nosaukums/vards_uzvards",
        "Operatora_registracijas_numurs",
    ):
        row = permit.first
        own_plants = plants.pop((permit.number, permit.operator_identifier), [])
        parents.append(
            ctx.permit(
                permit,
                **pollution_site_fields(row, ctx),
                category="C kategorija",
                status="registered",
                status_label=clean(row["Statuss"]),
                issued_on=ctx.date(row["Registracijas_datums"]),
                items=[
                    *pollution_activities(permit.rows, "C kategorija"),
                    *(combustion_plant(plant, ctx) for plant in own_plants),
                ],
            )
        )
    return parents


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
    parents = []
    for permit in ctx.permits(
        rows,
        "Atlaujas_numurs",
        "Atkritumu_apsaimniekotajs",
        "Atkritumu_apsaimniekotaja_registracijas_nr",
    ):
        row = permit.first
        status = status_fields(row, ISSUED_STATUSES, "waste permit")
        operations = [
            (column, label)
            for column, label in WASTE_OPERATIONS
            if any(clean(r[column]) == "Jā" for r in permit.rows)
        ]
        parents.append(
            ctx.permit(
                permit,
                **status,
                valid_from=ctx.date(row["Deriga_no"]),
                valid_until=ctx.date(row["Deriga_lidz"]),
                suspended_on=ctx.date(row["Apturesanas_datums"]),
                activity="; ".join(label for _, label in operations) or None,
                items=[
                    child(f"operation:{column}", "waste_operation", column, label)
                    for column, label in operations
                ],
            )
        )
    return parents


def parse_waste_trade(rows, ctx):
    parents = []
    for permit in ctx.permits(
        rows, "Lemuma_numurs", "Operatora_nosaukums", "Operatora_registracijas_numurs"
    ):
        row = permit.first
        status = status_fields(row, WASTE_TRADE_STATUSES, "waste registration")
        activities = [
            label for column, label in WASTE_TRADE_ACTIVITIES if clean(row[column]) == "Ir"
        ]
        parents.append(
            ctx.permit(
                permit,
                **status,
                issued_on=ctx.date(row["Registracijas_datums"]),
                cancelled_on=ctx.date(row["Izslegsanas_datums"]),
                activity="; ".join(activities) or None,
                details=present(detail("Finanšu nodrošinājums", row["Finansu_nodrosinajums"])),
                items=[
                    child(
                        f"waste:{code}", "waste_class", code, clean(r["Atkritumu_klases_nosaukums"])
                    )
                    for r in permit.rows
                    if (code := clean(r["Atkritumu_klases_kods"]))
                ],
            )
        )
    return parents


def parse_subsoil(rows, ctx):
    parents = []
    for permit in ctx.permits(
        rows,
        "Licences_numurs",
        "Zemes_dzilu_izmantotajs",
        "Zemes_dzilu_izmantotaja_registracijas_nr",
    ):
        row = permit.first
        parents.append(
            ctx.permit(
                permit,
                **status_fields(row, ISSUED_STATUSES, "licence"),
                issued_on=ctx.date(row["Licences_sanemsanas_datums"]),
                valid_from=ctx.date(row["Licence_deriga_no"]),
                valid_until=ctx.date(row["Licence_deriga_lidz"]),
                cancelled_on=ctx.date(row["Licences_atcelsanas_datums"]),
                activity=clean(row["Zemes_dzilu_izmantosanas_veids"]),
                site_address=clean(row["Licences_objekta_adrese"]),
                details=present(
                    detail("Piezīmes", row["Piezimes"]),
                    detail("Atcelšanas lēmuma Nr.", row["Atcelsanas_lemuma_nr"]),
                ),
            )
        )
        if len(permit.rows) > 1:
            ctx.counts["duplicate_number_rows_collapsed"] += 1
    return parents


def _other_site(site):
    return child(f"site:{hashlib.sha1(site.encode()).hexdigest()[:10]}", "site", None, site)


def parse_minerals(rows, ctx):
    """Municipal permits: their numbers repeat across issuers, so the issuer is part of the identity."""
    parents = []
    for permit in ctx.permits(
        rows,
        "Atlaujas_numurs",
        "Zemes_dzilu_izmantotajs",
        "Zemes_dzilu_izmantotaja_registracijas_nr",
        "Izsniedzejs",
    ):
        row = permit.first
        main_site = clean(row["Atradnes_objekta_nosaukums"])
        sites = {clean(r["Atradnes_objekta_nosaukums"]) for r in permit.rows} - {main_site, None}
        minerals = {clean(r["Derigo_izraktenu_veids"]) for r in permit.rows} - {None}
        parents.append(
            ctx.permit(
                permit,
                **status_fields(row, ISSUED_STATUSES, "mineral permit"),
                valid_from=ctx.date(row["Atlauja_deriga_no"]),
                valid_until=ctx.date(row["Atlauja_deriga_lidz"]),
                cancelled_on=ctx.date(row["Atlaujas_atcelsanas_datums"]),
                installation_name=main_site,
                site_address=clean(row["Adrese"]),
                issuer=clean(row["Izsniedzejs"]),
                items=[
                    *(_other_site(site) for site in sorted(sites)),
                    *(
                        child(f"mineral:{mineral}", "mineral", None, mineral)
                        for mineral in sorted(minerals)
                    ),
                ],
            )
        )
    return parents


def parse_water(rows, ctx):
    parents = []
    for permit in ctx.permits(
        rows, "Atļaujas numurs", "Operators", "Operatora reģistrācijas numurs"
    ):
        row = permit.first
        parents.append(
            ctx.permit(
                permit,
                **status_fields(row, ISSUED_STATUSES, "water permit"),
                valid_from=ctx.date(row["Atļauja derīga no"]),
                valid_until=ctx.date(row["Derīga līdz"]),
                activity=clean(row["Paredzētās darbības raksturojums"]),
                details=present(
                    detail(
                        "Plānotais īpatnējais ūdens patēriņš",
                        row["Plānotais īpatnējais ūdens patēriņš, kubikmetros"],
                    ),
                    detail("Hidroelektrostacija", row["HES"]),
                ),
            )
        )
    return parents


def _natural_resource(row, resource):
    limit = number_value(row["Limits"]) if clean(row["Limits"]) else None
    return child(
        f"resource:{resource}",
        "resource",
        None,
        resource,
        details=present(detail("Limits", limit, "number")),
    )


def parse_nature(rows, ctx):
    parents = []
    for permit in ctx.permits(
        rows, "Atlaujas_numurs", "Dabas_resursu_lietotajs", "Registracijas_numurs"
    ):
        row = permit.first
        parents.append(
            ctx.permit(
                permit,
                **status_fields(row, ISSUED_STATUSES, "natural-resource permit"),
                issued_on=ctx.date(row["Atlaujas_izsniegsanas_datums"]),
                valid_from=ctx.date(row["Darbibas_uzsaksanas_datums"]),
                valid_until=ctx.date(row["Darbibas_termins"]),
                activity=clean(row["Saimnieciska_darbiba"]),
                site_address=clean(row["Dabas_resursu_atrasanas_vieta"]),
                details=present(
                    detail(
                        "Saimnieciskās darbības parametri", row["Saimnieciskas_darbibas_parametri"]
                    )
                ),
                items=[
                    _natural_resource(r, resource)
                    for r in permit.rows
                    if (resource := clean(r["Dabas_resursa_veids"]))
                ],
            )
        )
    return parents


def parse_refrigerants(rows, ctx):
    return [
        ctx.permit(
            permit,
            issued_on=ctx.date(permit.first["Izsniegsanas_datums"]),
            valid_until=ctx.date(permit.first["Licence_deriga_lidz"]),
        )
        for permit in ctx.permits(
            rows, "Licences_numurs", "Licenciats", "Licenciata_registracijas_nr"
        )
    ]


def degrees(value):
    """Decimal degrees from '56.490692', '56 16 38' or '56°16′38″'."""
    parts = [float(p.replace(",", ".")) for p in re.findall(r"\d+(?:[.,]\d+)?", str(value or ""))]
    if len(parts) == 1:
        return parts[0]
    if len(parts) in (2, 3):
        return parts[0] + parts[1] / 60 + (parts[2] / 3600 if len(parts) == 3 else 0)
    return None


def _ghg_coordinates(row):
    """(latitude, longitude) rounded to six places when inside Latvia, else Nones."""
    latitude = degrees(row["Z platuma koordinātas"])
    longitude = degrees(row["A garuma koordinātas"])
    if latitude is None or longitude is None:
        return None, None
    if not (LATVIA[0] <= latitude <= LATVIA[1] and LATVIA[2] <= longitude <= LATVIA[3]):
        return None, None
    return round(latitude, 6), round(longitude, 6)


def parse_ghg(rows, ctx):
    """Greenhouse-gas permits: one workbook row per permit, name and number in one column."""
    parents = []
    for line, row in enumerate(rows, start=2):
        operator = re.fullmatch(r"(.+?)\s+(\d{11})", clean(row["Operators"]) or "")
        number = clean(row["Atļaujas numurs"])
        if not operator or not number:
            ctx.counts["dropped_without_legal_entity_number"] += 1
            continue
        name, identifier = ctx.operator(*operator.groups())
        if identifier is None:
            continue
        latitude, longitude = _ghg_coordinates(row)
        parents.append(
            ctx.parent(
                number,
                line,
                name,
                identifier,
                **status_fields(row, ISSUED_STATUSES, "greenhouse-gas permit"),
                issued_on=ctx.date(row["Atļaujas izsniegšanas datums"]),
                valid_until=ctx.date(row["Derīguma termiņš"]),
                activity=clean(row["Iekārta"]),
                latitude=latitude,
                longitude=longitude,
                details=present(detail("Teritorijas kods", row["Teritorijas kods"])),
            )
        )
    return parents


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
    'ab': ('Atlaujas_numurs', 'Statuss', 'Operatora_registracijas_numurs', 'Piesarnojoso_darbibas_kods'),
    'c': ('Registracijas_numurs', 'Statuss', 'Operatora_registracijas_numurs', 'Piesarnojoso_darbibas_kods'),
    'waste': ('Atlaujas_numurs', 'Statuss', 'Atkritumu_apsaimniekotaja_registracijas_nr', 'Deriga_no'),
    'waste_trade': ('Lemuma_numurs', 'Statuss', 'Operatora_registracijas_numurs', 'Atkritumu_klases_kods'),
    'subsoil': ('Licences_numurs', 'Statuss', 'Zemes_dzilu_izmantotaja_registracijas_nr', 'Licence_deriga_lidz'),
    'minerals': ('Atlaujas_numurs', 'Statuss', 'Zemes_dzilu_izmantotaja_registracijas_nr', 'Izsniedzejs'),
    'water': ('Atļaujas numurs', 'Statuss', 'Operatora reģistrācijas numurs', 'Derīga līdz'),
    'nature': ('Atlaujas_numurs', 'Statuss', 'Registracijas_numurs', 'Darbibas_termins'),
    'refrigerants': ('Licences_numurs', 'Licenciata_registracijas_nr', 'Licence_deriga_lidz'),
}  # fmt: skip
GHG_COLUMNS = ('Operators', 'Atļaujas numurs', 'Atļaujas izsniegšanas datums', 'Derīguma termiņš', 'Statuss', 'Iekārta', 'Z platuma koordinātas', 'A garuma koordinātas', 'Teritorijas kods')  # fmt: skip


FAMILIES_WITH_COORDINATES = ("ab", "c")


def csv_rows(body, family):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = [c for c in REQUIRED[family] if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"VVD {family} schema changed; missing {missing}")
    if family in FAMILIES_WITH_COORDINATES:
        coordinate_system(reader.fieldnames)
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
