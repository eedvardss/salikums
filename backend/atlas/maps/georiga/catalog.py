"""Reviewed GEO RĪGA open datasets and their public map presentation.

Each layer lists the exact data.gov.lv packages/resources it may import and a
pure row function that turns one published GeoPackage row into Latvian popup
facts. Only allowlisted attributes are published: photos, e-mail addresses and
provider URLs outside a small official allowlist are never copied.
"""

import math
import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

PUBLISHER = "Rīgas dome"
LICENCE = "CC-BY-4.0"
ATTRIBUTION = "© GEO RĪGA · CC BY 4.0"
PAGE = "https://georiga.eu/atvertie-dati/"
LINK_HOSTS = {"apkaimes.lv", "www.rdpad.lv", "rdpad.lv", "geolatvija.lv"}


@dataclass(frozen=True)
class Resource:
    package: str
    filename: str
    tables: tuple[str, ...] | None = None
    required: tuple[str, ...] = ()
    part: str = ""
    fmt: str = "GPKG"


@dataclass
class Item:
    title: str
    facts: list[tuple[str, str]]
    url: str | None = None


@dataclass
class Record:
    title: str
    color: str
    facts: list[tuple[str, str]]
    designations: tuple[str, ...] = ()
    url: str | None = None
    # Rows sharing a key (e.g. several contracts on one parcel) become one map
    # feature listing every published row.
    key: str | None = None


@dataclass(frozen=True)
class Layer:
    kind: str
    title: str
    page: str
    resources: tuple[Resource, ...]
    record: object
    geometry: str
    legend: tuple[tuple[str, str], ...]
    minzoom: int = 10
    cadastral: str | None = None
    note: str = ""
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------- formatting


def text(value, limit=480):
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    result = " ".join(str(value).replace("\xa0", " ").split())
    return result[:limit] or None


def number(value, digits=0, unit=""):
    if value is None or isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return text(value)
    if not math.isfinite(value):
        return None
    rendered = f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")
    if digits and "," in rendered:
        rendered = rendered.rstrip("0").rstrip(",")
    return f"{rendered} {unit}".strip()


def positive(value, digits=0, unit=""):
    """Source zero means "not reported" in the energy tables; never show 0."""
    try:
        if value is None or float(value) <= 0:
            return None
    except (TypeError, ValueError):
        return None
    return number(value, digits, unit)


def euro(value):
    return number(value, 0, "€") if value not in (None, "") else None


def day(value):
    raw = text(value)
    if not raw:
        return None
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", raw)
    if match:
        year, month, dom = match.groups()
    else:
        match = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", raw)
        if not match:
            return None
        dom, month, year = match.groups()
    try:
        date(int(year), int(month), int(dom))
    except ValueError:
        return None
    return f"{dom}.{month}.{year}."


def designation(value, length=None):
    """Exact cadastral designation; numeric exports lost one leading zero."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        if not value.is_integer():
            return None
        value = int(value)
    raw = re.sub(r"\s", "", str(value))
    if not raw.isdigit():
        return None
    lengths = (length,) if length else (11, 14, 15, 17)
    for size in lengths:
        if len(raw) == size:
            return raw
        if len(raw) == size - 1 and isinstance(value, int):
            return "0" + raw
    return None


def official_link(value):
    raw = text(value, 500)
    if not raw:
        return None
    parts = urlsplit(raw)
    if parts.scheme != "https" or parts.hostname not in LINK_HOSTS or parts.username or parts.port:
        return None
    return raw


def facts(*pairs):
    return [(label, value) for label, value in pairs if value not in (None, "")]


def sector(value):
    """'N.Vide. Parki, skvēri' → 'Vide. Parki, skvēri' (publisher prefix N.)."""
    raw = text(value)
    return re.sub(r"^N\.\s*", "", raw) if raw else None


def share(parts, total):
    try:
        parts, total = int(parts), int(total)
    except (TypeError, ValueError):
        return None
    if parts <= 0 or total <= 0 or parts == total:
        return None
    return f"{parts}/{total}"


def titled(*values, fallback):
    return next(
        (text(value) for value in values if text(value) and text(value) != "Bez adreses"), fallback
    )


# ------------------------------------------------------------------ palettes

ENERGY = {
    "A+": "#19764e",
    "A": "#319866",
    "B": "#74ac53",
    "C": "#b2b84b",
    "D": "#d6ac3c",
    "E": "#d6873a",
    "F": "#c35d40",
}
ZONE = {
    "DzS": ("#FFF591", "Savrupmāju apbūves teritorija"),
    "DzM": ("#FFD77D", "Mazstāvu dzīvojamās apbūves teritorija"),
    "DzD": ("#D7A087", "Daudzstāvu dzīvojamās apbūves teritorija"),
    "P": ("#FF7382", "Publiskās apbūves teritorija"),
    "JC": ("#CD649B", "Jauktas centra apbūves teritorija"),
    "R": ("#C39BD7", "Rūpnieciskās apbūves teritorija"),
    "TR": ("#E1E1E1", "Transporta infrastruktūras teritorija"),
    "TA": ("#C8C8C8", "Tehniskās apbūves teritorija"),
    "DA": ("#AAFF2D", "Dabas un apstādījumu teritorija"),
    "M": ("#D2E6B4", "Mežu teritorija"),
    "Ū": ("#CDEBFF", "Ūdeņu teritorija"),
}
DAY_NOISE = [
    (80, "#8f0000"),
    (75, "#c40a0a"),
    (70, "#cf3c2b"),
    (65, "#db6d51"),
    (60, "#e69a7a"),
    (55, "#f2c5a7"),
    (50, "#ffebd6"),
    (0, "#fff6ec"),
]
NIGHT_NOISE = [
    (70, "#003994"),
    (65, "#1747a6"),
    (60, "#3357b8"),
    (55, "#556cc9"),
    (50, "#7b88db"),
    (45, "#a6abed"),
    (0, "#d6d6ff"),
]
SECTORS = [
    ("Ielas", "#8a8f98", "Ielas"),
    ("Izglītība", "#3f7fbf", "Izglītība, sports, kultūra"),
    ("Vide", "#4f9a5a", "Vide, parki, ūdeņi, meži"),
    ("transport", "#b07a2e", "Sabiedriskais transports un satiksme"),
    ("", "#8a6bb0", "Citas funkcijas"),
]


def sector_color(value):
    raw = value or ""
    return next(color for key, color, _ in SECTORS if key in raw)


# --------------------------------------------------------------- row records


def neighbourhood(row, resource, table):
    name = text(row.get("apkaime"))
    return Record(
        name or "Apkaime", "#6d5793", facts(("Apkaime", name)), url=official_link(row.get("saite"))
    )


def districts(row, resource, table):
    if resource.part == "border":
        return Record(
            "Rīgas valstspilsētas robeža",
            "#3d3a35",
            facts(("Robeža", "Rīgas valstspilsētas administratīvā robeža")),
        )
    area = row.get("area")
    return Record(
        text(row.get("nosaukums")) or "Priekšpilsēta",
        "#8a7b62",
        facts(
            ("Priekšpilsēta vai rajons", text(row.get("nosaukums"))),
            ("Izpilddirekcija", text(row.get("izpilddirekcija"))),
            (
                "Platība",
                number(area / 1_000_000, 1, "km²") if isinstance(area, (int, float)) else None,
            ),
        ),
    )


def street(row, resource, table):
    action = text(row.get("darbiba"))
    return Record(
        text(row.get("nosaukums")) or "Iela bez nosaukuma avotā",
        "#b5562f" if action else "#7c8790",
        facts(
            ("Nosaukums", text(row.get("nosaukums"))),
            ("Lēmuma veids", action),
            ("Lēmuma datums", day(row.get("lemuma_dat"))),
            ("Lēmuma Nr.", text(row.get("lemuma_nr"))),
            ("Lēmums", text(row.get("lemuma_nos"))),
            ("Piezīmes", text(row.get("piezimes"))),
        ),
    )


def red_line(row, resource, table):
    return Record(
        "Ielas sarkanā līnija",
        "#d1242f",
        facts(
            (
                "Nozīme",
                "Ielas, ceļa vai piebrauktuves (arī inženierkomunikāciju koridora) izbūvei nepieciešamās teritorijas robeža",
            )
        ),
    )


LAND_PARTS = {
    "owned": ("Pašvaldībai piederoša zeme", "#2f7d6d"),
    "assigned": ("Pašvaldībai piekritīga zeme", "#7aa33f"),
    "partly": ("Pašvaldībai daļēji piederoša zeme", "#b08a2e"),
}


def municipal_land(row, resource, table):
    status, color = LAND_PARTS[resource.part]
    code = designation(row.get("cadastre_designation"), 11)
    folio = row.get("lb_folio_num")
    if isinstance(folio, float) and folio.is_integer():
        folio = int(folio)
    return Record(
        titled(row.get("address"), code, fallback="Pašvaldības zeme"),
        color,
        facts(
            ("Statuss", status),
            ("Kadastra apzīmējums", code),
            ("Kadastra numurs", text(row.get("cadastre_number"))),
            (
                "Adrese",
                text(row.get("address")) if text(row.get("address")) != "Bez adreses" else None,
            ),
            ("Piederība", text(row.get("ownership_mark"))),
            (
                "Pašvaldības domājamā daļa",
                share(row.get("share_parts_kr"), row.get("nr_of_shares_kr")),
            ),
            ("Zemes vienības statuss", text(row.get("parcel_status_name"))),
            ("Platība", number(row.get("area"), 0, "m²")),
            ("Kadastrālā vērtība", euro(row.get("cadastre_value"))),
            ("Lietošanas mērķi", text(row.get("parcel_purpose_with_area"))),
            ("Ēku skaits zemes vienībā", number(row.get("building_count"))),
            ("Zemesgrāmatas nodalījums", text(folio)),
            (
                "Priekšpilsēta vai rajons",
                text(row.get("district_name"))
                if text(row.get("district_name")) != "Visi"
                else None,
            ),
            ("Kadastrā reģistrēts", day(row.get("cr_register_date"))),
            ("Kadastrā mainīts", day(row.get("cr_last_change_date"))),
        ),
        designations=(code,) if code else (),
    )


BUILDING_PARTS = {
    "owned": ("Pašvaldībai piederoša būve", "#2f6f9a"),
    "partly": (
        "Pašvaldībai daļēji piederoša būve (privatizācijai nodota māja vai ar to saistīta būve)",
        "#8f6bb0",
    ),
}


def municipal_building(row, resource, table):
    status, color = BUILDING_PARTS[resource.part]
    code = designation(row.get("kad_apz"), 14)
    shares = text(row.get("dom_dalas"))
    return Record(
        titled(row.get("nosaukums"), row.get("adrese"), code, fallback="Pašvaldības būve"),
        color,
        facts(
            ("Statuss", status),
            ("Kadastra apzīmējums", code),
            ("Nosaukums", text(row.get("nosaukums"))),
            (
                "Adrese",
                text(row.get("adrese")) if text(row.get("adrese")) != "Bez adreses" else None,
            ),
            ("Piederība", text(row.get("piederiba"))),
            ("Pašvaldības domājamā daļa", shares if shares not in ("1/1",) else None),
        ),
        designations=(code,) if code else (),
    )


DEAL_PARTS = {
    "sale": ("Pārdošanas vai iegādes procesā esošs īpašums", "#a8572b"),
    "leasedOut": ("Pašvaldības iznomāts īpašums", "#2f6f9a"),
    "leasedIn": ("Pašvaldības nomāts īpašums", "#7856ab"),
}
DEAL_LENGTH = {"Zemes vienība": 11, "Zemes vienības daļa": 15, "Ēka": 14, "Telpu grupa": 17}
ACCOUNTING = {
    "Debitors": "Debitors (līgumslēdzējs maksā pašvaldībai)",
    "Kreditors": "Kreditors (pašvaldība maksā līgumslēdzējam)",
}


def municipal_deal(row, resource, table):
    status, color = DEAL_PARTS[resource.part]
    object_type = text(row.get("tips"))
    code = designation(row.get("kadastra_apzimejums"), DEAL_LENGTH.get(object_type or ""))
    party = text(row.get("nosaukums"))
    party_code = text(row.get("ligumsledzejs"))
    if party_code and not re.fullmatch(r"\d{11}", party_code):
        party_code = None
    shares = text(
        row.get("kop_dom_dala") or row.get("kop_izn_dom_dalas") or row.get("kop_izn_dom_dala")
    )
    return Record(
        " · ".join(filter(None, [text(row.get("lig_veids")), text(row.get("lig_nr"))])) or status,
        color,
        facts(
            ("Darījuma grupa", status),
            ("Līguma veids", text(row.get("lig_veids"))),
            ("Līguma Nr.", text(row.get("lig_nr"))),
            ("Līguma statuss", text(row.get("lig_statuss"))),
            ("Spēkā no", day(row.get("lig_speka_no"))),
            ("Spēkā līdz", day(row.get("lig_speka_lidz"))),
            ("Klasifikācija", text(row.get("lig_klasifikacija"))),
            (
                "Pašvaldības uzskaitē",
                ACCOUNTING.get(text(row.get("lig_tips")) or "", text(row.get("lig_tips"))),
            ),
            ("Līgumslēdzējs", party),
            ("Līgumslēdzēja reģ. Nr.", party_code),
            ("Objekta veids", object_type),
            ("Kadastra apzīmējums", code),
            ("Adrese", text(row.get("adrese_adr"))),
            ("Objekta platība", number(row.get("obj_platiba"), 2, "m²")),
            ("Kopā iznomātā platība", number(row.get("kop_iznomata_platiba"), 2, "m²")),
            ("Šī līguma platība", number(row.get("iznomata_platiba"), 2, "m²")),
            ("Domājamā daļa", shares),
            ("Līgums mainīts", day(row.get("lig_izmainu_dat"))),
        ),
        designations=(code,) if code else (),
        key=f"{resource.part}:{code or row.get('kadastra_apzimejums')}",
    )


def function_land(row, resource, table):
    code = designation(row.get("cadastrename"), 11)
    field_ = sector(row.get("documentsectorname"))
    return Record(
        titled(row.get("address"), code, fallback="Funkcijām nepieciešamā zemes vienība"),
        sector_color(field_),
        facts(
            ("Statuss", "Pašvaldības funkcijām nepieciešama zemes vienība"),
            ("Kadastra apzīmējums", code),
            (
                "Adrese",
                text(row.get("address")) if text(row.get("address")) != "Bez adreses" else None,
            ),
            ("Funkcija", field_),
            ("Domes lēmums", text(row.get("documentnumber"))),
            ("Platība", number(row.get("totalarea"), 0, "m²")),
        ),
        designations=(code,) if code else (),
    )


def function_building(row, resource, table):
    code = designation(row.get("kad_apz"), 14)
    field_ = sector(row.get("nozare"))
    return Record(
        titled(row.get("adrese"), code, fallback="Funkcijām nepieciešamā būve"),
        sector_color(field_),
        facts(
            ("Statuss", "Pašvaldības funkcijām nepieciešama būve"),
            ("Kadastra apzīmējums", code),
            ("Adrese", text(row.get("adrese"))),
            ("Funkcija", field_),
            ("Apjoms", text(row.get("dalas"))),
            ("Domes lēmums", text(row.get("dok_nr"))),
        ),
        designations=(code,) if code else (),
    )


def education_ground(row, resource, table):
    name = text(row.get("izgl_iesta"))
    return Record(
        name or "Iestādes teritorija",
        "#3f7fbf",
        facts(
            ("Iestāde", name),
            ("Teritorija", "Nodota izglītības, kultūras vai sporta iestādes lietošanā"),
        ),
    )


INVESTMENT = {"Plānots": "#b07a2e", "Īstenošanā": "#2f7d6d", "Noslēdzies": "#7c8790"}


def investment(row, resource, table):
    status = text(row.get("statuss"))
    start, end = day(row.get("pl_sakdat")), day(row.get("pl_beigdat"))
    return Record(
        text(row.get("proj_nos")) or "Investīciju projekts",
        INVESTMENT.get(status or "", "#8e9089"),
        facts(
            ("Projekta ID", text(row.get("proj_id"))),
            ("Statuss", status),
            ("Prioritāte", text(row.get("prioritate"))),
            ("Galvenā prioritāte", text(row.get("galv_prior"))),
            ("Uzdevums", text(row.get("galv_uzd"))),
            ("Atbildīgais izpildītājs", text(row.get("galv_izp"))),
            ("Indikatīvā summa", euro(row.get("ind_summa"))),
            ("Plānotais periods", f"{start or '?'}–{end or '?'}" if start or end else None),
            ("Apkaime", text(row.get("apkaime"))),
        ),
        url=official_link(row.get("http_link")),
    )


def smart_city(row, resource, table):
    name = text(row.get("nosaukums"))
    return Record(name or "Pilotteritorija", "#7856ab", facts(("Pilotteritorija", name)))


PROJECTS = {
    "Ielu un ietvju seguma atjaunošana": "#4a5568",
    "Labiekārtojums": "#4f9a5a",
    "Gājēju pāreju izbūve": "#b07a2e",
    "Ielu un ietvju pārbūve": "#2f6f9a",
    "Tiltu un maģistrāļu izbūve": "#7856ab",
}


def public_space_project(row, resource, table):
    kind = text(row.get("veids"))
    return Record(
        text(row.get("nosaukums")) or "Projekts",
        PROJECTS.get(kind or "", "#8e9089"),
        facts(
            ("Veids", kind), ("Gads", text(row.get("gads"))), ("Apkaime", text(row.get("apkaime")))
        ),
    )


def street_work(row, resource, table):
    gravel = resource.part == "gravel"
    return Record(
        text(row.get("iela")) or "Iela",
        "#a0763c" if gravel else "#4a5568",
        facts(
            (
                "Darbi",
                "Grants ielas dubultā virsmas apstrāde"
                if gravel
                else "Asfaltētas ielas seguma remonts",
            ),
            ("Posms", text(row.get("posms"))),
            ("Statuss", text(row.get("piezimes"))),
            ("Apkaime", text(row.get("apkaime"))),
        ),
    )


def scooter(row, resource, table):
    if resource.part == "parking":
        return Record(
            "Elektroskrejriteņu stāvvieta",
            "#2f7d6d",
            facts(("Veids", "Stāvvieta"), ("Vieta", text(row.get("adrese")))),
        )
    if resource.part == "parkingArea":
        return Record(
            "Elektroskrejriteņu stāvvietas laukums",
            "#2f7d6d",
            facts(("Veids", "Stāvvietas laukums")),
        )
    if resource.part == "noParking":
        return Record(
            "Novietot aizliegts",
            "#c0392b",
            facts(
                ("Noteikums", "Aizliegts novietot elektroskrejriteni un pabeigt braucienu"),
                ("Vieta", text(row.get("nosaukums"))),
            ),
        )
    return Record(
        "Samazināta ātruma zona",
        "#d08a2e",
        facts(("Noteikums", "Samazināta braukšanas ātruma zona")),
    )


def police(row, resource, table):
    name = text(row.get("nosaukums"))
    phone = text(row.get("tel_nr"))
    if resource.part == "territory":
        return Record(
            name or "Pārvalde",
            "#3d5a80",
            facts(("Teritorija", name), ("Adrese", text(row.get("adrese"))), ("Tālrunis", phone)),
        )
    if resource.part == "rescue":
        return Record(
            name or "Glābšanas stacija", "#c1121f", facts(("Vieta", text(row.get("vieta"))))
        )
    return Record(
        name or "Struktūrvienība",
        "#1d3557",
        facts(("Adrese", text(row.get("adrese"))), ("Tālrunis", phone)),
    )


def evacuation(row, resource, table):
    return Record(
        titled(row.get("nosaukums"), fallback="Pulcēšanās vieta"),
        "#2a7f62",
        facts(
            ("Vieta", text(row.get("atr_vieta"))),
            ("Apkaime", text(row.get("apkaime"))),
            ("Zemes vienība", designation(row.get("zv_kad_apz"), 11)),
            ("Ēka", designation(row.get("ek_kad_apz"), 14)),
            ("Piezīme", text(row.get("piezimes"))),
        ),
    )


def tree(row, resource, table):
    species = text(row.get("suga"))
    return Record(
        species or "Vietējas nozīmes dižkoks",
        "#4c8c3a",
        facts(
            ("Suga", species),
            ("Koka Nr.", text(row.get("koka_nr"))),
            ("Adrese", text(row.get("adrese"))),
            ("Kategorija (avota kods)", text(row.get("kateg"))),
            ("Informatīvā zīme", {1: "Ir", 0: "Nav"}.get(row.get("inform_zim"))),
        ),
    )


ZONES = ["#d9b8a0", "#b8c9a0", "#a0b9c9", "#c9a0b9"]


def waste(row, resource, table):
    if resource.part == "zones":
        zone = text(row.get("zona")) or ""
        index = int(zone[0]) - 1 if zone[:1].isdigit() and 0 < int(zone[0]) <= len(ZONES) else 0
        return Record(
            f"Atkritumu apsaimniekošanas {zone}".strip(),
            ZONES[index],
            facts(("Zona", zone), ("Apsaimniekotājs", text(row.get("apsaimniek")))),
        )
    if resource.part == "hazardous":
        return Record(
            "Bīstamo atkritumu pieņemšana",
            "#b42318",
            facts(
                ("Adrese", text(row.get("adrese"))),
                ("Pieņem", text(row.get("veids"))),
                ("Piezīmes", text(row.get("piezimes"))),
            ),
        )
    accepted = ", ".join(
        label
        for key, label in (
            ("iepakojums", "iepakojums"),
            ("stikls", "stikls"),
            ("tekstils", "tekstils"),
        )
        if text(row.get(key))
    )
    return Record(
        "Šķiroto atkritumu punkts",
        "#2f7d6d",
        facts(
            ("Vieta", text(row.get("vieta"))),
            ("Pieņem", accepted or None),
            ("Piezīmes", text(row.get("piezimes"))),
        ),
    )


NOISE = {
    "lden": ("Ldvn (diennakts vidējais)", False),
    "day": ("Ldiena (7.00–19.00)", False),
    "evening": ("Lvakars (19.00–23.00)", False),
    "night": ("Lnakts (23.00–7.00)", True),
}


def noise_level(value):
    """Lower bound of a published band such as '50-54', '50-55' or '≥75'."""
    match = re.match(r"^\s*(?:≥|>=)?\s*(\d+)", text(value) or "")
    return int(match.group(1)) if match else None


def noise(row, resource, table):
    year, indicator = resource.part.split(":")
    label, night = NOISE[indicator]
    low = noise_level(row.get("db"))
    band = (text(row.get("db")) or "").replace("-", "–") or None
    palette = NIGHT_NOISE if night else DAY_NOISE
    color = next(color for limit, color in palette if low is None or low >= limit)
    return Record(
        f"{band} dB(A)" if band else "Trokšņa līmenis",
        color,
        facts(
            ("Rādītājs", label),
            ("Līmenis", f"{band} dB(A)" if band else None),
            ("Kartēšanas gads", year),
        ),
    )


def heating(row, resource, table):
    code = designation(row.get("cadastrename"), 14)
    klass = text(row.get("enef_klase"))
    compare = row.get("ipatn_siltumenergija")
    return Record(
        text(row.get("adrese")) or code or "Daudzdzīvokļu ēka",
        ENERGY.get(klass or "", "#aaaaaa"),
        facts(
            ("Apkures energoefektivitātes klase", klass),
            (
                "Vidējais apkures patēriņš (3–5 gadi)",
                positive(row.get("vid_ip_apkurei"), 1, "kWh/m² gadā"),
            ),
            (
                "Apkures patēriņš pēdējos 12 mēnešos",
                positive(row.get("ip_paterins_apkurei"), 1, "kWh/m²"),
            ),
            (
                "Salīdzinājumā ar līdzīgām ēkām",
                f"{'+' if compare > 0 else ''}{compare} %" if isinstance(compare, int) else None,
            ),
            ("Lietderīgā platība", positive(row.get("lietd_platiba"), 1, "m²")),
            ("Ekspluatācijā kopš", text(row.get("ekspl_gads"))),
            ("Renovācija", text(row.get("renovacija"))),
            ("Kadastra apzīmējums", code),
        ),
        designations=(code,) if code else (),
    )


MEASURES = (
    ("arsienu_siltinasana", "ārsienu siltināšana"),
    ("logu_nomaina", "logu nomaiņa"),
    ("ardurvju_nomaina", "ārdurvju nomaiņa"),
    ("lodziju_iestiklosana", "lodžiju iestiklošana"),
    ("cokola_siltinasana", "cokola siltināšana"),
    ("pagraba_siltinasana", "pagraba siltināšana"),
    ("jumta_siltinasana", "jumta siltināšana"),
    ("ventilacijas_nodrosinasana", "ventilācija"),
    ("ventilacijas_rekuperacija", "rekuperācija"),
    ("divcaurulu_apkure", "divcauruļu apkure"),
    ("apkures_sist_atjaunosana", "apkures sistēmas atjaunošana"),
    ("apkures_ind_regulesana", "individuāla apkures regulēšana"),
    ("karstaudens_sist_atjaunosana", "karstā ūdens sistēmas atjaunošana"),
)


def renovated(row, resource, table):
    code = designation(row.get("cadastrename"), 14)
    klass = text(row.get("enef_klase"))
    done = [
        label for key, label in MEASURES if text(row.get(key)) and text(row.get(key)) != "Nav datu"
    ]
    return Record(
        text(row.get("btrim")) or code or "Renovēta ēka",
        "#19764e",
        facts(
            ("Renovācijas gads", text(row.get("renovacijas_gads"))),
            ("Finansējums", text(row.get("finansejums"))),
            ("Kopējās renovācijas izmaksas", positive(row.get("kopejas_renov_izmaksas"), 0, "€")),
            ("Apstiprinātais atbalsts", positive(row.get("apstiprin_grants"), 0, "€")),
            ("Izmaksas uz m²", positive(row.get("renov_izmaksas_kvm"), 2, "€")),
            (
                "Patēriņš pirms renovācijas",
                positive(row.get("paterins_pirms_kwh"), 1, "kWh/m² gadā"),
            ),
            ("Patēriņš pēc renovācijas", positive(row.get("paterins_pec_kwh"), 1, "kWh/m² gadā")),
            ("Plānotais ietaupījums", positive(row.get("planotais_ietaupijums_proc"), 0, "%")),
            ("Sasniegtais ietaupījums", positive(row.get("sasniegtais_ietaupijums_proc"), 0, "%")),
            ("Energoefektivitātes klase", klass if klass in ENERGY else None),
            ("Ekspluatācijā kopš", text(row.get("ekspl_gads"))),
            ("Kopējā platība", positive(row.get("kopeja_platiba"), 1, "m²")),
            ("Veiktie darbi", ", ".join(done) if done else None),
            ("Kadastra apzīmējums", code),
        ),
        designations=(code,) if code else (),
    )


HEAT_ZONES = {
    "I zona": (
        "#b5523b",
        "Aizliegts uzstādīt jaunas cietā vai gāzveida kurināmā iekārtas; tikai centralizētā siltumapgāde vai bezemisiju tehnoloģijas.",
    ),
    "II zona": (
        "#d6a03c",
        "Aizliegts uzstādīt jaunas cietā kurināmā (arī biomasas) iekārtas; prioritāte bezemisiju risinājumiem, tad gāzei.",
    ),
    "III zona": (
        "#7aa36b",
        "Risinājumus izvēlas prioritārā secībā: bezemisiju vai centralizētā siltumapgāde, tad cietā biomasa, tad gāze.",
    ),
}


def heat_zone(row, resource, table):
    zone = text(row.get("zona"))
    color, rule = HEAT_ZONES.get(zone or "", ("#8e9089", None))
    return Record(
        f"Siltumapgādes {zone}" if zone else "Siltumapgādes zona",
        color,
        facts(
            ("Zona", zone),
            ("Noteikumi", rule),
            ("Pamats", "Rīgas domes 21.02.2024. saistošie noteikumi Nr. RD-24-260-sn"),
        ),
    )


def zoning(row, resource, table):
    code = text(row.get("Planotais_"))
    prefix = re.match(r"^(DzS|DzM|DzD|JC|TR|TA|DA|Ū|P|R|M)", code or "")
    color, label = ZONE.get(prefix.group(1) if prefix else "", ("#cccccc", None))
    return Record(
        f"{code} · {label}" if code and label else code or "Funkcionālā zona",
        color,
        facts(
            ("Funkcionālā zona", code),
            ("Zonas veids", label),
            ("Atļautais stāvu skaits vai augstums", text(row.get("Stāvi"))),
        ),
        url=official_link(row.get("Vairak_inf")),
    )


def plan_area(row, resource, table):
    if resource.part == "perimeter":
        return Record(
            "Perimetrālās apbūves teritorija",
            "#8b5e3c",
            facts(("Noteikumi", "RTIAN 14. pielikums · perimetrālās apbūves teritorija")),
        )
    kind = text(row.get("Veids"))
    return Record(kind or "Cita teritorija", "#5f6caf", facts(("Veids", kind)))


HISTORIC_USE = [
    ("Centru", "#CD649B"),
    ("Jauktas", "#e39ac0"),
    ("Dzīvojamās", "#FFD77D"),
    ("Savrupmāju", "#FFF591"),
    ("Publiskās", "#FF7382"),
    ("Apstādījumu", "#AAFF2D"),
    ("Ielu", "#E1E1E1"),
    ("Tehniskās", "#C8C8C8"),
    ("Ūdens", "#CDEBFF"),
    ("lokālplānojuma", "#6d5793"),
]
HISTORIC_EXTRA = {
    "jaunbuvejams_gajeju_tilts": ("Jaunbūvējams gājēju tilts", "#2f6f9a"),
    "pasazas": ("Pasāža", "#8b5e3c"),
    "pazemes_autonovietnu_izvietosanas_teritorija": (
        "Pazemes autonovietņu izvietošanas teritorija",
        "#5f6caf",
    ),
    "terminala_piestatnes": ("Termināla piestātne", "#2f6f9a"),
    "UNESCO_NR_852_RVC": ("UNESCO Pasaules mantojuma vietas Nr. 852 robeža", "#7a1f1f"),
    "UNESCO_NR_852_RVC_aizsardzibas_zona": (
        "UNESCO Pasaules mantojuma vietas Nr. 852 aizsardzības zonas robeža",
        "#a35a5a",
    ),
    "RVC_NR_7442": ("Valsts aizsargājams kultūras piemineklis Nr. 7442 · teritorija", "#7a1f1f"),
    "RVC_NR_8327": ("Valsts aizsargājams kultūras piemineklis Nr. 8327 · teritorija", "#a35a5a"),
}


def historic_use(row, resource, table):
    if table == "planota_atlauta_izmantosana":
        kind = text(row.get("Izm_veids"))
        detail = text(row.get("Izm_v_izv"))
        code = text(row.get("Kods"))
        color = next((value for key, value in HISTORIC_USE if key in (kind or "")), "#cccccc")
        return Record(
            kind or "Plānotā (atļautā) izmantošana",
            color,
            facts(
                ("Plānotā (atļautā) izmantošana", kind),
                ("Precizējums", detail if detail != "Nenosaka" else None),
                ("Apzīmējums", code),
                ("Iezīme", text(row.get("Labels"))),
            ),
        )
    if table == "objekti":
        kind = text(row.get("Veids"))
        return Record(kind or "Objekts", "#2f6f9a", facts(("Objekts", kind)))
    label, color = HISTORIC_EXTRA.get(table, (table, "#8e9089"))
    return Record(label, color, facts(("Plānojuma elements", label)))


HISTORIC_RULES = {
    "Buvlaides": ("Būvlaide", "#6b4f9a"),
    "Obligata_buvlaide": ("Obligātā būvlaide", "#b5523b"),
    "Obligata_buvlaide_pol": ("Obligātās būvlaides josla", "#b5523b"),
    "Atsevisku_apbuves_ansamblu_kompleksu_teritorija": (
        "Atsevišķu apbūves ansambļu un kompleksu teritorija",
        "#7a5c3d",
    ),
    "Brivstavosa_apbuve": ("Brīvstāvoša apbūve", "#d6a03c"),
    "Ekas_kulturvesturisks_vertibu_limenis": ("Ēka kultūrvēsturiskās vērtības plānā", "#a35a5a"),
    "Eku_apstadijumu_teritorija": ("Ēku un apstādījumu teritorija", "#7aa36b"),
    "Krasta_dabisko_ainavu_zona": ("Krasta dabisko ainavu zona", "#4f9a5a"),
    "Krastmalas": ("Krastmala", "#2f6f9a"),
    "Kulturvesturiski_nozimiga_apbuves_fronte": (
        "Kultūrvēsturiski nozīmīga apbūves fronte",
        "#7a1f1f",
    ),
    "Kulturvesturiski_nozimiga_autentiska_pilsetvides_teritorija": (
        "Kultūrvēsturiski nozīmīga autentiskās pilsētvides teritorija",
        "#c98a6b",
    ),
    "Kulturvesutriska_apbuve_zudusi": ("Zudusi kultūrvēsturiska apbūve", "#5d5d5d"),
    "Laukumi_promenades_uc_gajeju_zonas": ("Laukumi, promenādes un citas gājēju zonas", "#c9b27a"),
    "Neapbuvejams_pagalms": ("Neapbūvējams pagalms", "#9fbf8f"),
    "Perimetralas_apbuves_teritorija": ("Perimetrālās apbūves teritorija", "#8b5e3c"),
    "Prieksdarzi": ("Priekšdārzi", "#7aa36b"),
    "Teritorijas_fragments_ar_atskirigiem_apbuves_noteikumiem": (
        "Teritorijas fragments ar atšķirīgiem apbūves noteikumiem",
        "#5f6caf",
    ),
    "Zemes_gabals_atlauto_apbuves_blivumu_60": (
        "Zemes gabals ar atļauto apbūves blīvumu 60 %",
        "#b08a2e",
    ),
}


def historic_rules(row, resource, table):
    label, color = HISTORIC_RULES.get(table, (table, "#8e9089"))
    floors = text(row.get("StText") or row.get("StSk"))
    monument = row.get("AizsardzNr")
    return Record(
        label,
        color,
        facts(
            ("Plānojuma elements", label),
            ("Būvlaides veids", text(row.get("Legend")) if table == "Buvlaides" else None),
            ("Stāvu skaits", floors if floors and floors != "*" else None),
            ("Numurs", text(row.get("Numurs"))),
            ("Krastmalas veids", text(row.get("Krasts"))),
            (
                "Zona",
                text(row.get("Zona"))
                if table.startswith("Kulturvesturiski_nozimiga_autentiska")
                else None,
            ),
            ("Adrese", text(row.get("adrese"))),
            (
                "Valsts aizsardzības Nr.",
                text(monument) if isinstance(monument, int) and monument > 0 else None,
            ),
        ),
    )


STRUCTURE_TYPES = {
    "Kapitālas konstrukcijas": "#6b6f76",
    "Vieglas konstrukcijas": "#a3a7ad",
    "Pazemes būve": "#7b6a58",
}


def structure(row, resource, table):
    demolished = resource.part == "demolished"
    kind = text(row.get("tips"))
    floors = row.get("stavu_skaits")
    return Record(
        text(row.get("name")) or ("Nojaukta būve" if demolished else kind or "Būve"),
        "#94655f" if demolished else STRUCTURE_TYPES.get(kind or "", "#8e9089"),
        facts(
            ("Konstrukcija", kind),
            ("Stāvu skaits", number(floors, 1) if floors not in (None, "") else None),
            ("Topogrāfiskais apzīmējums", text(row.get("buves_teksts"))),
            ("Reģistrēts datubāzē", day(row.get("reg_datums"))),
            ("Reģistrācijas pamats", text(row.get("reg_info"))),
            ("Dzēsts", day(row.get("dzests_datums")) if demolished else None),
            ("Dzēšanas pamatojums", text(row.get("dzests_info")) if demolished else None),
            ("Dokuments" if demolished else "Piezīmes", text(row.get("piezimes"))),
        ),
    )


def posters(row, resource, table):
    titles = {"pillar": "Afišu stabs", "stand": "Afišu stends", "large": "Afišu lielstends"}
    return Record(
        titles[resource.part],
        {"pillar": "#b87c29", "stand": "#8b5e3c", "large": "#a8572b"}[resource.part],
        facts(
            ("Inventāra Nr.", text(row.get("inv_nr"))),
            ("Numurs", text(row.get("numeracija"))),
            ("Vieta", text(row.get("adrese"))),
            ("Stendu skaits", number(row.get("stendu_sk"))),
            ("A1 afišu vietas", number(row.get("a1_afisu_skaits"))),
            ("Lielo afišu vietas", number(row.get("liel_afisu_skaits"))),
            ("Lielās afišas izmērs", text(row.get("liel_afisu_izm"))),
            ("Kopējais laukums", number(row.get("kop_izm_m2"), 2, "m²")),
            ("Izmērs", text(row.get("izmers"))),
            ("Novietojums", text(row.get("virz_veids"))),
            ("Apkaime", text(row.get("apkaime"))),
        ),
    )


def ad_site(row, resource, table):
    placed = text(row.get("izvietots"))
    codes = ", ".join(filter(None, (text(row.get(key)) for key in ("kods1", "kods2", "kods3"))))
    return Record(
        text(row.get("adrese")) or "Reklāmas objekta vieta",
        {"Ir izvietots": "#7856ab", "Nav izvietots": "#b8a9d1"}.get(placed or "", "#8e9089"),
        facts(
            ("Vieta", text(row.get("adrese"))),
            ("Nomnieks", text(row.get("nomnieks"))),
            ("Izvietošana", placed),
            ("Objektu kodi", codes or None),
            ("Digitāls stends", text(row.get("digit_stends"))),
            ("Iznomātā platība", number(row.get("iznom_platiba"), 1, "m²")),
            ("Zemes vienība", designation(row.get("kadastra_apz"), 11)),
            ("Apkaime", text(row.get("apkaime"))),
        ),
    )


def stop_shelter(row, resource, table):
    contract = resource.part == "contract"
    return Record(
        text(row.get("pietura")) or "Pieturvieta",
        "#5b6f8a" if contract else "#b87c29",
        facts(
            (
                "Grupa",
                "Rīgas satiksmes līguma pieturvieta"
                if contract
                else "Izsolē nodota nojumes un reklāmas vieta",
            ),
            ("Iela", text(row.get("iela"))),
            ("Virziens", text(row.get("virziens"))),
            ("Pieturas ID", text(row.get("pikas_id"))),
            ("Kategorija", text(row.get("kategorija"))),
            ("Nomas zona", text(row.get("nomaszona"))),
            ("Izsoles Nr.", text(row.get("izsolesnr"))),
            ("Plānotais nojumes modelis", text(row.get("planmodel"))),
            ("Nojumju skaits", number(row.get("plannojsk"))),
            ("Reklāmas vietu skaits", number(row.get("planreklsk"))),
            ("Modifikācija", text(row.get("modifnew"))),
            ("Līgums", text(row.get("rs_jcd"))),
        ),
    )


GEODETIC_STATES = {
    "Normāls": "#1f6f8b",
    "Bojāts": "#d08a2e",
    "Neatrasts": "#8e9089",
    "Iznīcināts": "#c0c4c8",
}


def geodetic(row, resource, table):
    if resource.part == "scheme":
        return Record(
            "Ģeodēziskā tīkla shēma", "#8aa1b1", facts(("Elements", "Tīkla shēmas līnija"))
        )
    if resource.part == "zones":
        return Record(
            f"Aizsargjosla ap punktu {text(row.get('nosaukums')) or ''}".strip(),
            "#b9a06a",
            facts(
                ("Punkts", text(row.get("nosaukums"))),
                ("Platums", text(row.get("buff"))),
                ("Tīkls", text(row.get("veids"))),
                ("Apgrūtinājums", text(row.get("apgrutinajums"))),
                ("ATIS kods", text(row.get("atis"))),
            ),
        )
    state = text(row.get("punkta_stavoklis"))
    height = row.get("pilnv_h_evrs")
    return Record(
        f"Ģeodēziskais punkts {text(row.get('nosaukums')) or ''}".strip(),
        GEODETIC_STATES.get(state or "", "#8e9089"),
        facts(
            ("Nosaukums", text(row.get("nosaukums"))),
            ("Punkta veids", text(row.get("punkta_veids_p"))),
            ("Stāvoklis", state),
            ("Klase", text(row.get("klase"))),
            (
                "Zīmes tips",
                text(row.get("zimes_tips")) if text(row.get("zimes_tips")) != "nav" else None,
            ),
            ("Markas Nr.", text(row.get("markas_nr"))),
            ("Ierīkots", text(row.get("ierik_gads_no"))),
            ("Apsekots", text(row.get("apsek_gads"))),
            ("Pilnveidošana", text(row.get("punkta_statuss"))),
            ("Pilnveidots", text(row.get("pilnv_gads"))),
            (
                "Augstums (EVRS)",
                number(height, 3, "m") if isinstance(height, (int, float)) else None,
            ),
            ("Novietojums", text(row.get("novietojums"))),
            ("Adrese", text(row.get("ipasuma_adrese"))),
        ),
    )


# ------------------------------------------------------------------- layers

R = Resource


def _noise(year, indicator, label):
    return Layer(
        f"rigaNoise{year}{indicator[0].upper()}{indicator[1:]}",
        f"Troksnis {year} · {label}",
        "troksnu-kartesanas-dati",
        (
            R(
                "troksnu-kartesanas-dati",
                f"troksnu_kartesana_{year}_{ {'lden': 'videjais', 'day': 'diena', 'evening': 'vakars', 'night': 'nakts'}[indicator] }.gpkg",
                required=("db",),
                part=f"{year}:{indicator}",
            ),
        ),
        noise,
        "polygon",
        (),  # Bands differ between mapping rounds: the legend lists the published ones.
        minzoom=9,
        extra={"legendFromData": True},
    )


LAYERS = {
    layer.kind: layer
    for layer in (
        Layer(
            "rigaNeighbourhoods",
            "Rīgas apkaimes",
            "apkaimes",
            (R("rigas_apkaimes", "apkaimes.gpkg", required=("apkaime",)),),
            neighbourhood,
            "polygon",
            (("Apkaimes robeža", "#6d5793"),),
            minzoom=8,
        ),
        Layer(
            "rigaDistricts",
            "Priekšpilsētas un pilsētas robeža",
            "rigas-un-rigas-priekspilsetu-robezas",
            (
                R(
                    "rigas-un-priekspilsetu-robezas",
                    "rigas_priekspilsetas.gpkg",
                    required=("nosaukums",),
                    part="districts",
                ),
                R("rigas-un-priekspilsetu-robezas", "rigas_robeza.gpkg", part="border"),
            ),
            districts,
            "mixed",
            (("Priekšpilsēta vai rajons", "#8a7b62"), ("Rīgas robeža", "#3d3a35")),
            minzoom=8,
        ),
        Layer(
            "rigaStreets",
            "Ielas un nosaukumu lēmumi",
            "ielas-adreses",
            (
                R(
                    "rigas-ielas-un-adreses",
                    "ielas.gpkg",
                    required=("nosaukums", "darbiba", "lemuma_dat"),
                ),
            ),
            street,
            "line",
            (("Iela", "#7c8790"), ("Nosaukums piešķirts vai pārdēvēts", "#b5562f")),
            minzoom=11,
        ),
        Layer(
            "rigaRedLines",
            "Ielu sarkanās līnijas",
            "sarkanas-linijas",
            (R("rigas-ielu-sarkanas-linijas", "sarkanas_linijas.gpkg"),),
            red_line,
            "line",
            (("Sarkanā līnija", "#d1242f"),),
            minzoom=11,
        ),
        Layer(
            "rigaZoningFloors",
            "Rīgas zonējums un stāvu skaits",
            "rigas-teritorijas-planojums-speka",
            (
                R(
                    "rigas-teritorijas-planojuma-funkcionalais-zonejums",
                    "funkcionalais_zonejums.zip",
                    required=("Planotais_", "Stāvi"),
                ),
            ),
            zoning,
            "polygon",
            tuple((label, color) for color, label in ZONE.values() if label),
            minzoom=10,
        ),
        Layer(
            "rigaPlanAreas",
            "Perimetrālā apbūve un citas teritorijas",
            "rigas-teritorijas-planojums-speka",
            (
                R(
                    "rigas-teritorijas-planojuma-funkcionalais-zonejums",
                    "rtian_14_pielikums_perimetrialas_apbuves_teritorijas_gpkg.zip",
                    part="perimeter",
                ),
                R(
                    "rigas-teritorijas-planojuma-funkcionalais-zonejums",
                    "citas_teritorijas_gpkg.zip",
                    required=("Veids",),
                    part="other",
                ),
            ),
            plan_area,
            "polygon",
            (("Perimetrālās apbūves teritorija", "#8b5e3c"), ("Cita teritorija", "#5f6caf")),
            minzoom=10,
        ),
        Layer(
            "rigaHistoricUse",
            "Vēsturiskā centra plānojums · izmantošana",
            "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
            (
                R(
                    "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
                    "planota_atlauta_izmantosana_gpkg.zip",
                    tables=(
                        "planota_atlauta_izmantosana",
                        "objekti",
                        "pasazas",
                        "jaunbuvejams_gajeju_tilts",
                        "pazemes_autonovietnu_izvietosanas_teritorija",
                        "terminala_piestatnes",
                    ),
                ),
                R(
                    "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
                    "robezas_gpkg.zip",
                    tables=(
                        "UNESCO_NR_852_RVC",
                        "UNESCO_NR_852_RVC_aizsardzibas_zona",
                        "RVC_NR_7442",
                        "RVC_NR_8327",
                    ),
                ),
            ),
            historic_use,
            "mixed",
            (
                ("Centru apbūve", "#CD649B"),
                ("Jaukta apbūve", "#e39ac0"),
                ("Dzīvojamā apbūve", "#FFD77D"),
                ("Publiskā apbūve", "#FF7382"),
                ("Apstādījumi", "#AAFF2D"),
                ("Ielas", "#E1E1E1"),
                ("Ūdeņi", "#CDEBFF"),
                ("UNESCO un pieminekļa robežas", "#7a1f1f"),
            ),
            minzoom=10,
        ),
        Layer(
            "rigaHistoricRules",
            "Vēsturiskā centra plānojums · apbūves noteikumi",
            "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
            (
                R(
                    "rigas-vesturiska-centra-un-ta-aizsardzibas-zonas-teritorijas-planojums",
                    "apbuves_veidosanas_pamatnosacijumi_gpkg.zip",
                    tables=tuple(HISTORIC_RULES),
                ),
            ),
            historic_rules,
            "mixed",
            (
                ("Būvlaides", "#b5523b"),
                ("Perimetrālā apbūve", "#8b5e3c"),
                ("Brīvstāvoša apbūve", "#d6a03c"),
                ("Kultūrvēsturiskā vērtība", "#a35a5a"),
                ("Apstādījumi un pagalmi", "#7aa36b"),
            ),
            minzoom=11,
        ),
        Layer(
            "rigaMunicipalLand",
            "Pašvaldības zeme",
            "rigas-pasvaldibas-zemes",
            (
                R(
                    "rigas-pasvaldibas-zemes",
                    "rvp_piederosas_zemes.gpkg",
                    required=("cadastre_designation", "ownership_mark"),
                    part="owned",
                ),
                R(
                    "rigas-pasvaldibas-zemes",
                    "rvp_piekritigas_zemes.gpkg",
                    required=("cadastre_designation", "ownership_mark"),
                    part="assigned",
                ),
                R(
                    "rigas-pasvaldibas-zemes",
                    "rvp_daleji_piederosa_zeme.gpkg",
                    required=("cadastre_designation", "ownership_mark"),
                    part="partly",
                ),
            ),
            municipal_land,
            "polygon",
            tuple((label, color) for label, color in LAND_PARTS.values()),
            minzoom=10,
            cadastral="Rīgas pašvaldības zeme",
        ),
        Layer(
            "rigaMunicipalBuildings",
            "Pašvaldības būves",
            "rigas-pasvaldibas-buves",
            (
                R(
                    "rigas-valstspilsetas-pasvaldibai-piederosas-buves",
                    "id_buves_piederosas.gpkg",
                    required=("kad_apz", "piederiba"),
                    part="owned",
                ),
                R(
                    "pasvaldibai-daleji-piederosas-buves",
                    "id_buves_piederosas_daleji.gpkg",
                    required=("kad_apz", "piederiba"),
                    part="partly",
                ),
            ),
            municipal_building,
            "polygon",
            (("Pašvaldībai piederoša būve", "#2f6f9a"), ("Daļēji piederoša būve", "#8f6bb0")),
            minzoom=11,
            cadastral="Rīgas pašvaldības būve",
        ),
        Layer(
            "rigaMunicipalDeals",
            "Pašvaldības darījumi ar īpašumu",
            "rigas-pasvaldibas-darijumi-ar-nekustamo-ipasumu",
            (
                R(
                    "rigas-pasvaldibas-darijumi-ar-nekustamo-ipasumu",
                    "pardotie_iegutie.gpkg",
                    required=("kadastra_apzimejums", "lig_veids", "tips"),
                    part="sale",
                ),
                R(
                    "rigas-pasvaldibas-darijumi-ar-nekustamo-ipasumu",
                    "iznomatie.gpkg",
                    required=("kadastra_apzimejums", "lig_veids", "tips"),
                    part="leasedOut",
                ),
                R(
                    "rigas-pasvaldibas-darijumi-ar-nekustamo-ipasumu",
                    "nomatie.gpkg",
                    required=("kadastra_apzimejums", "lig_veids", "tips"),
                    part="leasedIn",
                ),
            ),
            municipal_deal,
            "polygon",
            tuple((label, color) for label, color in DEAL_PARTS.values()),
            minzoom=10,
            cadastral="Rīgas pašvaldības darījumi",
        ),
        Layer(
            "rigaFunctionLand",
            "Funkcijām nepieciešamā zeme",
            "funkcijam-nepieciesamas-zemes-vienibas",
            (
                R(
                    "funkcijam-nepieciesamas-zemes-vienibas-riga",
                    "funkcijam_nepieciesamas_zemes_vienibas.gpkg",
                    required=("cadastrename", "documentsectorname"),
                ),
            ),
            function_land,
            "polygon",
            tuple((label, color) for _, color, label in SECTORS),
            minzoom=10,
            cadastral="Pašvaldības funkcijām nepieciešama zeme",
        ),
        Layer(
            "rigaFunctionBuildings",
            "Funkcijām nepieciešamās būves",
            "funkcijam-nepieciesamas-buves",
            (
                R(
                    "pasvaldibas-funkcijam-nepieciesamas-buves",
                    "id_buves_funkcijam.gpkg",
                    required=("kad_apz", "nozare"),
                ),
            ),
            function_building,
            "polygon",
            tuple((label, color) for _, color, label in SECTORS),
            minzoom=11,
            cadastral="Pašvaldības funkcijām nepieciešama būve",
        ),
        Layer(
            "rigaEducationGrounds",
            "Izglītības, kultūras un sporta iestāžu teritorijas",
            "izglitibas-kulturas-un-sporta-iestazu-lietosana-nodotas-teritorijas",
            (
                R(
                    "izglitibas-kulturas-un-sporta-iestazu-lietosana-nodotas-teritorijas",
                    "iksd_lietosana_nodotas_teritorijas.gpkg",
                    required=("izgl_iesta",),
                ),
            ),
            education_ground,
            "polygon",
            (("Iestādes lietošanā", "#3f7fbf"),),
            minzoom=10,
        ),
        Layer(
            "rigaInvestment",
            "Investīciju plāna projekti",
            "investiciju-plans",
            (
                R(
                    "investiciju-plans",
                    "rdpad_investiciju_plans.gpkg",
                    required=("proj_nos", "statuss", "ind_summa"),
                ),
            ),
            investment,
            "line",
            tuple((key, color) for key, color in INVESTMENT.items()),
            minzoom=10,
        ),
        Layer(
            "rigaPublicSpaceProjects",
            "Ārtelpas un mobilitātes projekti",
            "artelpas-un-mobilitates-departamenta-istenotie-projekti",
            (
                R(
                    "amd-istenotie-projekti",
                    "amd_projekti.gpkg",
                    required=("nosaukums", "veids", "gads"),
                ),
            ),
            public_space_project,
            "polygon",
            tuple(PROJECTS.items()),
            minzoom=10,
        ),
        Layer(
            "rigaSmartCity",
            "Viedpilsētas pilotteritorijas",
            "viedpilsetas-pilotteritorijas",
            (
                R(
                    "viedpilsetas-pilotteritorijas",
                    "viedpilsetas_pilotteritorijas.gpkg",
                    required=("nosaukums",),
                ),
            ),
            smart_city,
            "polygon",
            (("Pilotteritorija", "#7856ab"),),
            minzoom=8,
        ),
        Layer(
            "rigaPosters",
            "Afišu stabi un stendi",
            "afisu-stendi-un-stabi",
            (
                R(
                    "afisu-stendi-un-stabi",
                    "afisu_stabi.gpkg",
                    required=("inv_nr", "adrese"),
                    part="pillar",
                ),
                R(
                    "afisu-stendi-un-stabi",
                    "afisu_stendi.gpkg",
                    required=("inv_nr", "adrese"),
                    part="stand",
                ),
                R(
                    "afisu-stendi-un-stabi",
                    "afisu_lielstendi.gpkg",
                    required=("adrese",),
                    part="large",
                ),
            ),
            posters,
            "mixed",
            (("Afišu stabs", "#b87c29"), ("Afišu stends", "#8b5e3c"), ("Lielstends", "#a8572b")),
            minzoom=10,
        ),
        Layer(
            "rigaAdSites",
            "Izsolītās reklāmas vietas",
            "izsolitas-tikla-reklamas-objektu-vietas-uz-pasvaldibas-zemes",
            (
                R(
                    "izsolitas-tikla-reklamas-objektu-vietas",
                    "izsolitas_tikla_reklamas_objektu_vietas.gpkg",
                    required=("adrese", "nomnieks", "izvietots"),
                ),
            ),
            ad_site,
            "point",
            (
                ("Izvietots", "#7856ab"),
                ("Nav izvietots", "#b8a9d1"),
                ("Avotā nav norādīts", "#8e9089"),
            ),
            minzoom=10,
        ),
        Layer(
            "rigaStopShelters",
            "Pieturu nojumes ar reklāmu",
            "sabiedriska-transporta-pieturvietu-nojumes",
            (
                R(
                    "sabiedriska-transporta-pieturvietu-nojumes",
                    "sabiedriska_transporta_pieturvietu_nojumes_izsoles.gpkg",
                    required=("pietura", "planmodel"),
                    part="auction",
                ),
                R(
                    "sabiedriska-transporta-pieturvietu-nojumes",
                    "rs_liguma_pieturvietas.gpkg",
                    required=("pietura", "rs_jcd"),
                    part="contract",
                ),
            ),
            stop_shelter,
            "point",
            (("Izsolē nodota vieta", "#b87c29"), ("Rīgas satiksmes līgums", "#5b6f8a")),
            minzoom=10,
        ),
        Layer(
            "rigaGeodetic",
            "Vietējais ģeodēziskais tīkls",
            "geodeziskie-tikli",
            (
                R(
                    "rigas-vietejais-geodeziskais-tikls",
                    "punkti.gpkg",
                    required=("nosaukums", "punkta_stavoklis"),
                    part="points",
                ),
                R("rigas-vietejais-geodeziskais-tikls", "shema.gpkg", part="scheme"),
                R(
                    "rigas-vietejais-geodeziskais-tikls",
                    "aizsargjoslas.gpkg",
                    required=("nosaukums", "apgrutinajums"),
                    part="zones",
                ),
            ),
            geodetic,
            "mixed",
            (*GEODETIC_STATES.items(), ("Aizsargjosla", "#b9a06a")),
            minzoom=11,
        ),
        Layer(
            "rigaStreetWorks",
            "Ielu seguma remontdarbi",
            "amd-ielu-seguma-remontdarbi",
            (
                R(
                    "amd-ielu-seguma-remontdarbi",
                    "amd_grants_ielu_segumi.gpkg",
                    required=("iela",),
                    part="gravel",
                ),
                R(
                    "amd-ielu-seguma-remontdarbi",
                    "amd_asfalteto_ielu_segumi.gpkg",
                    required=("iela", "piezimes"),
                    part="asphalt",
                ),
            ),
            street_work,
            "line",
            (("Grants ielas", "#a0763c"), ("Asfaltētās ielas", "#4a5568")),
            minzoom=10,
        ),
        Layer(
            "rigaScooters",
            "Elektroskrejriteņu noteikumi",
            "elektroskrejritenu-izmantosanas-nosacijumi",
            (
                R(
                    "elektroskrejritenu-izmantosanas-nosacijumi",
                    "elektroskrejritenu_stavvietas_punkti.gpkg",
                    part="parking",
                ),
                R(
                    "elektroskrejritenu-izmantosanas-nosacijumi",
                    "elektroskrejritenu_stavvietas_laukumi.gpkg",
                    part="parkingArea",
                ),
                R(
                    "elektroskrejritenu-izmantosanas-nosacijumi",
                    "elektroskrejritenu_no_parking_zona.gpkg",
                    part="noParking",
                ),
                R(
                    "elektroskrejritenu-izmantosanas-nosacijumi",
                    "elektroskrejritenu_low_speed_zona.gpkg",
                    part="lowSpeed",
                ),
            ),
            scooter,
            "mixed",
            (
                ("Stāvvieta", "#2f7d6d"),
                ("Novietot aizliegts", "#c0392b"),
                ("Samazināts ātrums", "#d08a2e"),
            ),
            minzoom=10,
        ),
        Layer(
            "rigaPolice",
            "Pašvaldības policija un glābēji",
            "rigas-valstspilsetas-pasvaldibas-policijas-parvaldes-un-strukturvienibas",
            (
                R(
                    "rigas-valstspilsetas-pasvaldibas-policijas-parvaldes-un-strukturvienibas",
                    "parvaldes.gpkg",
                    required=("nosaukums", "adrese"),
                    part="territory",
                ),
                R(
                    "rigas-valstspilsetas-pasvaldibas-policijas-parvaldes-un-strukturvienibas",
                    "strukturvienibas.gpkg",
                    required=("nosaukums", "adrese"),
                    part="unit",
                ),
                R(
                    "rigas-valstspilsetas-pasvaldibas-policijas-parvaldes-un-strukturvienibas",
                    "glabsanas_stacijas.gpkg",
                    required=("nosaukums", "vieta"),
                    part="rescue",
                ),
            ),
            police,
            "mixed",
            (
                ("Pārvaldes teritorija", "#3d5a80"),
                ("Struktūrvienība", "#1d3557"),
                ("Glābšanas stacija vai postenis", "#c1121f"),
            ),
            minzoom=9,
        ),
        Layer(
            "rigaEvacuation",
            "Evakuācijas pulcēšanās vietas",
            "evakuacijas-pulcesanas-vietas",
            (
                R(
                    "evakuacijas-pulcesanas-vietas",
                    "caoip_evakuacijas_vietas.gpkg",
                    required=("atr_vieta", "nosaukums"),
                ),
            ),
            evacuation,
            "polygon",
            (("Pulcēšanās vieta", "#2a7f62"),),
            minzoom=10,
        ),
        Layer(
            "rigaTrees",
            "Rīgas vietējas nozīmes dižkoki",
            "rigas-dizkoku-datubaze",
            (
                R(
                    "rigas-dizkoku-datubaze",
                    "rigas_dizkoku_datubaze.gpkg",
                    required=("suga", "koka_nr"),
                ),
            ),
            tree,
            "point",
            (("Dižkoks", "#4c8c3a"),),
            minzoom=10,
        ),
        Layer(
            "rigaWaste",
            "Atkritumu šķirošana un zonas",
            "atkritumu-apsaimniekosana",
            (
                R(
                    "atkritumu-apsaimniekosana",
                    "atkritumu_skirosanas_punkti.gpkg",
                    required=("vieta",),
                    part="points",
                ),
                R(
                    "atkritumu-apsaimniekosana",
                    "bistamo_atkritumu_skirosanas_punkti.gpkg",
                    required=("adrese", "veids"),
                    part="hazardous",
                ),
                R(
                    "atkritumu-apsaimniekosana",
                    "atkritumu_apsaimniekosanas_zonas.gpkg",
                    required=("zona", "apsaimniek"),
                    part="zones",
                ),
            ),
            waste,
            "mixed",
            (
                ("Šķirošanas punkts", "#2f7d6d"),
                ("Bīstamie atkritumi", "#b42318"),
                ("Apsaimniekošanas zona", "#d9b8a0"),
            ),
            minzoom=9,
        ),
        _noise(2021, "day", "diena"),
        _noise(2021, "evening", "vakars"),
        _noise(2018, "lden", "diennakts"),
        _noise(2018, "day", "diena"),
        _noise(2018, "evening", "vakars"),
        _noise(2018, "night", "nakts"),
        Layer(
            "rigaHeatingEfficiency",
            "Daudzdzīvokļu māju apkures klase",
            "rigas-daudzdzivoklu-dzivojamo-eku-energoefektivitates-raditaji-apkurei",
            (
                R(
                    "rigas-daudzdzivoklu-maju-apkures-energoefektivitates-raditaji",
                    "majas_energoefektivitates_raditaji.gpkg",
                    required=("cadastrename", "enef_klase", "vid_ip_apkurei"),
                ),
            ),
            heating,
            "polygon",
            tuple(ENERGY.items()),
            minzoom=10,
            cadastral="Apkures energoefektivitāte (Rīgas enerģētikas aģentūra)",
        ),
        Layer(
            "rigaRenovated",
            "Renovētās daudzdzīvokļu mājas",
            "renoveto-eku-energoefektivitate",
            (
                R(
                    "renoveto-eku-energoefektivitate",
                    "renoveto_eku_energoefektiviate.gpkg",
                    required=("cadastrename", "renovacijas_gads", "finansejums"),
                ),
            ),
            renovated,
            "polygon",
            (("Renovēta ēka", "#19764e"),),
            minzoom=10,
            cadastral="Renovācija un energoefektivitāte",
        ),
        Layer(
            "rigaHeatZones",
            "Siltumapgādes veida zonas",
            "teritorialas-zonas-siltumapgades-veida-izvelei",
            (
                R(
                    "rigas-teritorialas-zonas-siltumapgades-veida-izvelei",
                    "teritorialas_zonas_siltumapgades_izvelei.gpkg",
                    required=("zona",),
                ),
            ),
            heat_zone,
            "polygon",
            tuple((zone, color) for zone, (color, _) in HEAT_ZONES.items()),
            minzoom=9,
        ),
        Layer(
            "rigaStructures",
            "Būves (topogrāfiskais plāns)",
            "buves-rigas-valstspilsetas-administrativaja-teritorija",
            (
                R(
                    "buves-rigas-administrativaja-teritorija",
                    "esosas_buves.gpkg",
                    required=("tips", "stavu_skaits", "buves_teksts"),
                    part="existing",
                ),
            ),
            structure,
            "polygon",
            (*STRUCTURE_TYPES.items(), ("Cita", "#8e9089")),
            minzoom=13,
        ),
        Layer(
            "rigaDemolished",
            "Nojauktās būves",
            "buves-rigas-valstspilsetas-administrativaja-teritorija",
            (
                R(
                    "buves-rigas-administrativaja-teritorija",
                    "nojauktas_buves.gpkg",
                    required=("tips", "dzests_datums"),
                    part="demolished",
                ),
            ),
            structure,
            "polygon",
            (("Nojaukta būve", "#94655f"),),
            minzoom=12,
        ),
    )
}
CADASTRAL_KINDS = tuple(kind for kind, layer in LAYERS.items() if layer.cadastral)


def packages():
    return sorted({resource.package for layer in LAYERS.values() for resource in layer.resources})
