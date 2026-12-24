"""Latvian installations and their emissions from EU open data.

* EU ETS: the European Commission's Union Registry public files. ``verified_emissions_<year>``
  carries every stationary installation, aircraft and maritime operator per administering
  state with free allocations and verified emissions since 2008; the "list of operators"
  adds the account holder, its company registration number (where declared), the
  installation name and permit ID. Latvia publishes most installations under anonymised
  names ("Installation 7"), so the account holder is the installation's identity.
  Licence: Commission documents are reusable under CC BY 4.0 (Decision 2011/833/EU, legal
  notice). The EEA "EU ETS data viewer" dataset (CC BY 4.0) is only aggregated by country,
  sector and year, so it cannot supply installations.
* E-PRTR / Industrial Emissions Portal: the EEA "Industrial Reporting" dataset (CC BY 4.0), the
  user-friendly CSV files of facility-level air releases, water releases and off-site waste
  transfers. Releases are kg per year and only for pollutants above the reporting
  thresholds; waste transfers are tonnes per year. Confidential values are blank and skipped.

Only Latvia's rows are kept. The multi-hundred-megabyte EEA files are streamed to a temporary
file (checksummed) and the Latvian subset is archived under
``.runtime/environment-sources/emissions/``.
"""

import base64
import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import quote

from ..core.paths import RUNTIME
from .environment import download_file, read_url
from .environment_match import registration_number

RAW_ROOT = RUNTIME / "environment-sources" / "emissions"
MAX_XLSX = 32 * 1024 * 1024
MAX_CSV = 400 * 1024 * 1024
GENERIC_NAME = re.compile(r"Installation \d+|\d+")
LV_BOUNDS = (55.6, 58.2, 20.8, 28.3)

EC_HOSTS = ("climate.ec.europa.eu", "commission.europa.eu")
EC_PAGE = "https://climate.ec.europa.eu/areas-action/carbon-markets/eu-emissions-trading-system-eu-ets/union-registry_en"
EC_LEGAL = "https://commission.europa.eu/legal-notice_en"
EC_VERIFIED = re.compile(
    r'href="(/document/download/[0-9a-f-]+_en\?filename=verified_emissions_(\d{4})[^"]*\.xlsx)"'
)
EC_OPERATORS = re.compile(
    r'href="(/document/download/[0-9a-f-]+_en\?filename=policy_ets_registry_operators[^"]*\.xlsx)"'
)

EEA_HOSTS = ("sdi.eea.europa.eu",)
EEA_UUID = "ff47e25d-5d4c-491d-b9ce-de17ca61fe6d"
EEA_DOI = f"https://doi.org/10.2909/{EEA_UUID}"
EEA_METADATA = f"https://sdi.eea.europa.eu/catalogue/srv/api/records/{EEA_UUID}/formatters/xml"
EEA_LANDING = f"https://sdi.eea.europa.eu/data/{EEA_UUID}"
EEA_WEBDAV = "https://sdi.eea.europa.eu/datashare/public.php/webdav"
EEA_FILES = {
    "air": ("F1_4_Air_Releases_Facilities.csv", "E-PRTR izmešu gaisā objektu līmenī"),
    "water": ("F2_4_Water_Releases_Facilities.csv", "E-PRTR izmešu ūdenī objektu līmenī"),
    "waste": ("F4_2_WasteTransfers_Facilities.csv", "E-PRTR atkritumu nodošana ārpus objekta"),
}
EEA_COLUMNS = {
    'air': ('reportingYear', 'FacilityInspireId', 'facilityName', 'city', 'Longitude', 'Latitude', 'TargetRelease', 'Pollutant', 'Releases'),
    'water': ('reportingYear', 'FacilityInspireId', 'facilityName', 'city', 'Longitude', 'Latitude', 'TargetRelease', 'Pollutant', 'Releases'),
    'waste': ('reportingYear', 'FacilityInspireId', 'facilityName', 'city', 'Longitude', 'Latitude', 'wasteTreatment', 'wasteClassification', 'wasteTransfers'),
}  # fmt: skip
FACILITY_COLUMNS = ("EPRTR_SectorCode", "EPRTR_SectorName", "EPRTRAnnexIMainActivity")


@dataclass(frozen=True)
class EprtrValue:
    """Which columns of an E-PRTR file hold the reported value, and what it measures."""

    value_column: str
    substance_column: str
    qualifier_column: str | None
    metric: str
    unit: str


POLLUTANT_RELEASE = EprtrValue("Releases", "Pollutant", None, "release", "kg")
WASTE_TRANSFER = EprtrValue(
    "wasteTransfers", "wasteClassification", "wasteTreatment", "transfer", "t"
)
EPRTR_VALUES = {"air": POLLUTANT_RELEASE, "water": POLLUTANT_RELEASE, "waste": WASTE_TRANSFER}


@dataclass(frozen=True)
class EmissionDataset:
    """The publication that a group of source files belongs to."""

    register: str
    publisher: str
    url: str
    package_name: str


ETS_DATASET = EmissionDataset(
    "ets", "Eiropas Komisija (Savienības reģistrs)", EC_PAGE, "union-registry"
)
EPRTR_DATASET = EmissionDataset("eprtr", "Eiropas Vides aģentūra", EEA_DOI, EEA_UUID)


@dataclass(frozen=True)
class DownloadedFile:
    url: str
    sha256: str
    byte_size: int
    acquired_at: datetime


def source_row(
    dataset, key, title, file, row_count, *, modified=None, resource_id=None, version=None
):
    """Provenance of one file in the shape of the licence source tables."""
    family = key.partition(":")[2]
    return {
        "source_key": key,
        "register": dataset.register,
        "family": family,
        "kind": "emissions",
        "title": title,
        "publisher": dataset.publisher,
        "dataset_url": dataset.url,
        "package_name": dataset.package_name,
        "resource_id": resource_id or family,
        "resource_url": file.url,
        "licence_id": "CC-BY-4.0",
        "source_modified_at": modified,
        "metadata_modified_at": None,
        "acquired_at": file.acquired_at,
        "sha256": file.sha256,
        "byte_size": file.byte_size,
        "row_count": row_count,
        "labels": {"family": title, "version": version},
    }


def clean(value):
    value = " ".join(str(value if value is not None else "").split())
    return value or None


def number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None  # 'n/a', 'Excluded', blank


def ident(value):
    return str(int(value)) if isinstance(value, int | float) else clean(value)


def short_date(value):
    """'12/01/16' (dd/mm/yy) from the operator list."""
    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{2})", clean(value) or "")
    return date(2000 + int(match[3]), int(match[2]), int(match[1])) if match else None


# --- EU ETS ----------------------------------------------------------------------


def lv_sheet(body, country_column, header_row):
    """Rows of the first sheet's Latvian lines as dicts keyed by the header."""
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(body), read_only=True, data_only=True)["data"]
    rows = sheet.iter_rows(values_only=True)
    for _ in range(header_row):
        next(rows)
    header = list(next(rows))
    return header, [r for r in rows if r[country_column] == "LV"]


HOLDER_COLUMNS = (
    "Account Holder Name",
    "Company Registration Nr of Account Holder",
    "Installation ID",
    "Installation Name",
    "Activity Type",
    "Permit ID",
    "PERMIT_REVOCATION_DATE",
)
ETS_KINDS = {"AIRCRAFT": "ets_aircraft", "MARITIME": "ets_maritime"}


def _ets_holders(operators):
    """Operator-list rows keyed by installation ID; fails loudly when a needed column is gone."""
    holders_header, holder_rows = lv_sheet(operators, 3, 0)
    for column in HOLDER_COLUMNS:
        if column not in holders_header:
            raise ValueError(f"EU ETS operator list schema changed; missing {column!r}")
    return {
        ident(r[holders_header.index("Installation ID")]): dict(
            zip(holders_header, r, strict=False)
        )
        for r in holder_rows
    }


def _ets_year_columns(header):
    """Column index -> (metric, year) for the allocation and verified-emissions columns."""
    years = {}
    for index, name in enumerate(header):
        match = re.fullmatch(r"(ALLOCATION|VERIFIED_EMISSIONS)_?(\d{4})", name or "")
        if match:
            years[index] = (
                "free_allocation" if match[1] == "ALLOCATION" else "verified_emissions",
                int(match[2]),
            )
    if not years or "ACCOUNT_TYPE" not in header:
        raise ValueError("EU ETS verified emissions schema changed")
    return years


def _ets_values(row, years):
    """The row's numeric yearly values, oldest year first."""
    return [
        {"year": year, "metric": metric, "value": value}
        for index, (metric, year) in sorted(years.items(), key=lambda kv: kv[1][1])
        if (value := number(row[index])) is not None
    ]


def _ets_installation(row, header, key, holder, values):
    account_type = row[header.index("ACCOUNT_TYPE")] or ""
    # Latvia anonymises most installation names ("Installation 7"); keep only real names.
    names = (clean(holder.get("Installation Name")), clean(row[2]))
    verified_years = [v["year"] for v in values if v["metric"] == "verified_emissions"]
    closure = clean(row[header.index("ACCOUNT_CLOSURE")])
    return {
        "id": f"ets:{key}",
        "source_key": "ets:verified_emissions",
        "kind": next(
            (k for word, k in ETS_KINDS.items() if word in account_type), "ets_stationary"
        ),
        "source_ref": key,
        "name": next((n for n in names if n and not GENERIC_NAME.fullmatch(n)), None),
        "holder_name": clean(holder.get("Account Holder Name")) or clean(row[1]),
        "holder_identifier": clean(holder.get("Company Registration Nr of Account Holder")),
        "sector": clean(holder.get("Activity Type")),
        "activity_code": clean(row[5]),
        "site": None,
        "latitude": None,
        "longitude": None,
        "permit_number": clean(holder.get("Permit ID")) or clean(row[4]),
        "permit_status": clean(holder.get("Permit Expiry/Revocation Date ")),
        "permit_ended_on": short_date(holder.get("PERMIT_REVOCATION_DATE")),
        "first_year": min(verified_years, default=None),
        "last_year": max(verified_years, default=None),
        "company_number": None,
        "match_method": None,
        "match_evidence": None,
        "details": {"account_type": clean(account_type), "account_closure": closure},
    }


def _ets_emissions(installation_id, values):
    return [
        {
            "installation_id": installation_id,
            "source_key": "ets:verified_emissions",
            "year": v["year"],
            "medium": "ets",
            "metric": v["metric"],
            "substance": "",
            "qualifier": "",
            "value": v["value"],
            "unit": "tCO2e" if v["metric"] == "verified_emissions" else "EUA",
        }
        for v in values
    ]


def parse_ets(verified, operators):
    """(installations, emissions, diagnostics) from the Union Registry workbooks."""
    header, rows = lv_sheet(verified, 0, 2)
    holders = _ets_holders(operators)
    years = _ets_year_columns(header)
    installations, emissions = [], []
    diagnostics = {
        "rows": len(rows),
        "without_numeric_values": 0,
        "operators_without_registration_number": 0,
    }
    for row in rows:
        key = ident(row[3])
        values = _ets_values(row, years)
        if not values:
            diagnostics["without_numeric_values"] += 1
            continue
        installation = _ets_installation(row, header, key, holders.get(key, {}), values)
        if not registration_number(installation["holder_identifier"]):
            diagnostics["operators_without_registration_number"] += 1
        installations.append(installation)
        emissions.extend(_ets_emissions(installation["id"], values))
    if not installations:
        raise ValueError("No Latvian EU ETS installations found")
    diagnostics["installations"] = len(installations)
    return installations, emissions, diagnostics


def extraction_date(body):
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(body), read_only=True)["Read Me"]
    value = next(sheet.iter_rows(max_row=1, values_only=True))[1]
    return (
        datetime(value.year, value.month, value.day, tzinfo=UTC) if hasattr(value, "year") else None
    )


def _ets_file_urls(read):
    """(newest verified-emissions workbook, operator list) linked from the Commission page."""
    page = read(EC_PAGE, EC_HOSTS, 4 * 1024 * 1024).decode("utf-8", "replace")
    if "CC BY 4.0" not in read(EC_LEGAL, EC_HOSTS, 4 * 1024 * 1024).decode("utf-8", "replace"):
        raise ValueError("European Commission reuse notice changed; review required")
    verified_links = EC_VERIFIED.findall(page)
    operator_links = EC_OPERATORS.findall(page)
    if not verified_links or not operator_links:
        raise ValueError("Union Registry files not found on the Commission page")
    newest_path, _ = max(verified_links, key=lambda link: int(link[1]))
    site = "https://climate.ec.europa.eu"
    return site + newest_path, site + operator_links[0]


def ets_snapshot(read=read_url, acquired_at=None, raw_root=RAW_ROOT):
    verified_url, operators_url = _ets_file_urls(read)
    verified = read(verified_url, EC_HOSTS, MAX_XLSX)
    operators = read(operators_url, EC_HOSTS, MAX_XLSX)
    installations, emissions, diagnostics = parse_ets(verified, operators)
    acquired = acquired_at or datetime.now(UTC)

    def source(key, title, url, body, row_count, modified=None):
        file = DownloadedFile(url, hashlib.sha256(body).hexdigest(), len(body), acquired)
        return source_row(ETS_DATASET, key, title, file, row_count, modified=modified)

    diagnostics["ets:verified_emissions"] = {
        "raw_file": str(archive(raw_root, "ets:verified_emissions", verified, "xlsx"))
    }
    diagnostics["ets:operators"] = {
        "raw_file": str(archive(raw_root, "ets:operators", operators, "xlsx"))
    }
    sources = [
        source(
            "ets:verified_emissions",
            "ES ETS pārbaudītās emisijas un bezmaksas kvotas",
            verified_url,
            verified,
            len(emissions),
            modified=extraction_date(verified),
        ),
        source(
            "ets:operators",
            "ES ETS operatoru saraksts",
            operators_url,
            operators,
            len(installations),
        ),
    ]
    return installations, emissions, sources, diagnostics


# --- E-PRTR ------------------------------------------------------------------------


def _coordinates_in_latvia(row):
    """(latitude, longitude), or Nones when the point lies outside Latvia; a lone coordinate is kept."""
    lat, lon = number(row["Latitude"]), number(row["Longitude"])
    if lat is None or lon is None:
        return lat, lon
    south, north, west, east = LV_BOUNDS
    if south <= lat <= north and west <= lon <= east:
        return lat, lon
    return None, None


def _eprtr_facility(facility_id, row, first_year, last_year):
    latitude, longitude = _coordinates_in_latvia(row)
    return {
        "id": facility_id,
        "kind": "eprtr_facility",
        "source_ref": row["FacilityInspireId"],
        "name": clean(row["facilityName"]),
        "holder_name": None,
        "holder_identifier": None,
        "sector": clean(row["EPRTR_SectorName"]),
        "activity_code": clean(row["EPRTRAnnexIMainActivity"]),
        "site": clean(row["city"]),
        "latitude": latitude,
        "longitude": longitude,
        "permit_number": None,
        "permit_status": None,
        "permit_ended_on": None,
        "first_year": first_year,
        "last_year": last_year,
        "company_number": None,
        "match_method": None,
        "match_evidence": None,
        "details": {"sector_code": clean(row["EPRTR_SectorCode"])},
    }


def _check_eprtr_columns(kind, fieldnames):
    missing = [
        c
        for c in (*EEA_COLUMNS[kind], "countryName", *FACILITY_COLUMNS)
        if c not in (fieldnames or [])
    ]
    if missing:
        raise ValueError(f"E-PRTR {kind} schema changed; missing {missing}")


def parse_eprtr(kind, lines):
    """(facilities, emissions, diagnostics, Latvian rows) from one EEA facility-level CSV (any country)."""
    reader = csv.DictReader(lines)
    _check_eprtr_columns(kind, reader.fieldnames)
    reported = EPRTR_VALUES[kind]
    facilities, emissions, latvian_rows = {}, {}, []
    diagnostics = {"rows": 0, "confidential_or_blank": 0}
    for row in reader:
        if row["countryName"] != "Latvia":
            continue
        diagnostics["rows"] += 1
        latvian_rows.append(row)
        amount = number(row[reported.value_column])
        year = int(row["reportingYear"])
        if amount is None:
            diagnostics["confidential_or_blank"] += 1
            continue
        facility_id = f"eprtr:{row['FacilityInspireId']}"
        qualifier = row[reported.qualifier_column] if reported.qualifier_column else ""
        key = (facility_id, year, kind, reported.metric, row[reported.substance_column], qualifier)
        if key in emissions:
            raise ValueError(f"Duplicate E-PRTR {kind} value for {key}")
        emissions[key] = {"unit": reported.unit, "value": amount}
        facility = facilities.get(facility_id)
        if facility is None:
            facilities[facility_id] = _eprtr_facility(facility_id, row, year, year)
        elif year > facility["last_year"]:  # the newest report describes the facility
            facilities[facility_id] = _eprtr_facility(
                facility_id, row, facility["first_year"], year
            )
        else:
            facility["first_year"] = min(facility["first_year"], year)
    if not emissions:
        raise ValueError(f"No Latvian E-PRTR {kind} values found")
    key_fields = ("installation_id", "year", "medium", "metric", "substance", "qualifier")
    emission_rows = [
        {**dict(zip(key_fields, key, strict=True)), **value} for key, value in emissions.items()
    ]
    return facilities, emission_rows, diagnostics, latvian_rows


@dataclass(frozen=True)
class EeaShare:
    """The EEA download share: its public page, the access header and the published version."""

    url: str
    headers: dict
    version: str | None


def _open_eea_share(read):
    """Check the licence and find the current share token on the landing page."""
    metadata = read(EEA_METADATA, EEA_HOSTS, 4 * 1024 * 1024).decode("utf-8", "replace")
    if "CC-BY 4.0" not in metadata:
        raise ValueError("EEA industrial reporting licence changed; review required")
    token = re.search(
        r"/datashare/s/([A-Za-z0-9]+)",
        read(EEA_LANDING, EEA_HOSTS, 4 * 1024 * 1024).decode("utf-8", "replace"),
    )
    if not token:
        raise ValueError("EEA download share not found")
    headers = {"Authorization": "Basic " + base64.b64encode(f"{token[1]}:".encode()).decode()}
    readme = read(f"{EEA_WEBDAV}/README.md", EEA_HOSTS, 1024 * 1024, headers)
    version = re.search(r"ver\. ([\d.]+ \w+\. \d{4})", readme.decode("utf-8", "replace"))
    return EeaShare(
        f"https://sdi.eea.europa.eu/datashare/s/{token[1]}",
        headers,
        version[1] if version else None,
    )


def _merge_facilities(facilities, found, source_key):
    """Add one file's facilities; the file with the newest report describes a facility found in several."""
    for facility_id, facility in found.items():
        facility["source_key"] = source_key
        current = facilities.get(facility_id)
        if current is None or facility["last_year"] > current["last_year"]:
            facilities[facility_id] = {
                **facility,
                "first_year": min(facility["first_year"], (current or facility)["first_year"]),
            }
        else:
            current["first_year"] = min(current["first_year"], facility["first_year"])


def eea_snapshot(
    read=read_url, download=download_file, acquired_at=None, raw_root=RAW_ROOT, tmp_root=None
):
    """Download the three EEA CSVs (streamed), keep Latvia, and describe the sources."""
    share = _open_eea_share(read)
    facilities, emissions, sources, diagnostics = {}, [], [], {}
    acquired = acquired_at or datetime.now(UTC)
    tmp_root = Path(tmp_root or raw_root)
    tmp_root.mkdir(parents=True, exist_ok=True)
    for kind, (filename, title) in EEA_FILES.items():
        source_key = f"eprtr:{kind}"
        url = f"{EEA_WEBDAV}/{quote('User friendly .csv file')}/{filename}"
        temporary = tmp_root / f"{kind}.download"
        try:
            digest, size = download(url, EEA_HOSTS, temporary, MAX_CSV, share.headers)
            with open(temporary, encoding="utf-8-sig", newline="") as handle:
                found, rows, counts, latvian_rows = parse_eprtr(kind, handle)
        finally:
            temporary.unlink(missing_ok=True)
        _merge_facilities(facilities, found, source_key)
        emissions += [{**row, "source_key": source_key} for row in rows]
        subset = archive(raw_root, f"eprtr_{kind}", latvian_csv(latvian_rows), "csv")
        diagnostics[source_key] = {
            **counts,
            "download_sha256": digest,
            "download_bytes": size,
            "latvian_rows_file": str(subset),
        }
        sources.append(
            source_row(
                EPRTR_DATASET,
                source_key,
                title,
                DownloadedFile(share.url, digest, size, acquired),
                counts["rows"],
                resource_id=filename,
                version=share.version,
            )
        )
    return list(facilities.values()), emissions, sources, diagnostics


def archive(root, name, body, extension):
    digest = hashlib.sha256(body).hexdigest()
    folder = Path(root) / name.replace(":", "_")
    folder.mkdir(parents=True, exist_ok=True)
    existing = next(folder.glob(f"*-{digest[:16]}.{extension}"), None)
    if existing:
        return existing
    path = folder / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{digest[:16]}.{extension}"
    path.write_bytes(body)
    return path


def latvian_csv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def fetch_snapshot(**kwargs):
    """All emission sources; companies are linked afterwards (``environment_match``)."""
    ets_installations, ets_emissions, ets_sources, ets_diagnostics = ets_snapshot(
        **{k: v for k, v in kwargs.items() if k in ("read", "acquired_at", "raw_root")}
    )
    facilities, emissions, sources, diagnostics = eea_snapshot(**kwargs)
    return {
        "sources": ets_sources + sources,
        "installations": ets_installations + facilities,
        "emissions": ets_emissions + emissions,
        "diagnostics": {"ets": ets_diagnostics, **diagnostics},
    }
