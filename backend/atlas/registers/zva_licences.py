"""ZVA pharmaceutical activity register (FDU reģistrs) for the shared licence storage.

The Zāļu valsts aģentūra publishes one CSV (CC0 on data.gov.lv, file served from
``dati.zva.gov.lv``) with one row per licence and premises: pharmacies and their
branches, wholesalers, medicine and active-substance manufacturers and EU/EEA
companies. The file's own ``Last-Modified`` time is the export date (the catalogue
entry is not refreshed). Rows are stored in three families (pharmacy, wholesale,
manufacturing) that share one downloaded file.

* Premises are keyed by ZVA's permanent ``object_initial_id``; ``object_id`` changes
  with the object's versions and is not stored. A premises can appear under several
  licences (contract wholesale holders use one warehouse), so a record is one
  licence at one premises and its number is ``{licence number}/{premises ID}``.
* The licence holder (``reg_num``) is separate from the premises: its address is
  the holder's legal address, the object address is the premises address, and for
  contract holders the premises operator is stored as a detail.
* Not imported: managers and responsible persons (natural persons), telephones,
  e-mail addresses, web addresses and coordinates. Holders without a recognisable
  legal-entity identifier are kept with their published identifier and no country;
  personal-code-shaped identifiers are not stored.
"""

import csv
import io
import re
from datetime import UTC, date, datetime
from functools import partial

from ..core import open_data
from ..core.paths import RUNTIME
from ..core.registration_numbers import legal_entity_number_from
from .ptac_licences import clean

REGISTER = "zva"
PUBLISHER = "Zāļu valsts aģentūra"
ORGANIZATION = "zalu-valsts-agentura"
LICENCE = "CC0-1.0"
PACKAGE = "farmaceitiskas-darbibas-uznemumu-registrs"
HOST = "dati.zva.gov.lv"
FIELD_DICTIONARY = "https://dati.zva.gov.lv/fdu-registrs/faq/export"
RAW_ROOT = RUNTIME / "licence-sources" / REGISTER
MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 20000

COLUMNS = (
    'object_id', 'object_initial_id', 'object_name', 'object_type', 'object_type_txt', 'pharm_owner_name',
    'reg_num', 'lic_type_txt', 'lic_code', 'lic_status', 'issued', 'valid_from', 'valid_to', 'suspended',
    'suspended_from', 'notification_date', 'owner_addr_nice', 'object_addr_nice', 'pharm_cond', 'fil_legal_person',
    'fil_legal_pers_reg_nr', 'fil_object_relation', 'scope', 'human_medicines', 'vet_medicines',
    'produce_operations', 'import_operations', 'produce_medicines', 'import_medicines',
)  # fmt: skip
# Published columns that are deliberately not read.
NOT_IMPORTED = (
    'pharm_manager', 'responsible_person', 'object_phone', 'object_email', 'owner_web', 'object_zipcode',
    'object_coord_x', 'object_coord_y', 'pharm_cond_en',
)  # fmt: skip

# Family by the register's object type ("objekta tips").
FAMILIES = {
    "pharmacy": {"types": ("5", "6", "3"), "label": "Aptiekas licence"},
    "wholesale": {"types": ("1", "82"), "label": "Zāļu lieltirdzniecība un starpniecība"},
    "manufacturing": {"types": ("2", "21"), "label": "Zāļu un aktīvo vielu ražošana"},
}
FAMILY_OF_TYPE = {code: family for family, config in FAMILIES.items() for code in config["types"]}
# The field dictionary: "4 - spēkā esoša", "3 - apturēta".
STATUSES = {"4": ("active", "Spēkā"), "3": ("suspended", "Apturēta")}
ACTIVITY_FLAGS = (
    ("human_medicines", "Cilvēkiem paredzētās zāles"),
    ("vet_medicines", "Veterinārās zāles"),
    ("produce_operations", "Ražošana"),
    ("import_operations", "Importēšana"),
    ("produce_medicines", "Pētāmo zāļu ražošana"),
    ("import_medicines", "Pētāmo zāļu importēšana"),
)
LABELS = {
    "record_number": "Licences numurs",
    "holder_address": "Licences turētāja juridiskā adrese",
    "premises_address": "Darbības vietas adrese",
    "granted_on": "Licence spēkā no",
    "valid_until": "Licence derīga līdz",
    "suspended_on": "Darbība apturēta no",
    "scope": "Speciālās darbības nosacījumi",
}
MAX_SCOPE = 30


def zva_date(value, column):
    value = clean(value)
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Invalid ZVA date in {column!r}")
    return date.fromisoformat(value)


def holder_identifier(value):
    """(identifier, country, personal): only the Latvian legal-entity format is country-qualified."""
    value = clean(value)
    if not value:
        return None, None, False
    if re.fullmatch(r"\d{6}-?\d{5}", value) and value[0] in "0123":
        return None, None, True
    if len(value) > 40 or re.search(r"[\x00-\x1f\x7f]", value):
        raise ValueError("Unexpected ZVA holder identifier")
    number = legal_entity_number_from(value)
    return (number, "LV", False) if number else (value, None, False)


def scope_items(row):
    """Special conditions without the register's outline numbers ("2.1. iegāde" -> "iegāde")."""
    items = []
    for part in (clean(row["pharm_cond"]) or "").split(";"):
        part = re.sub(r"^\d+(\.\d+)*\.?\s+", "", part.strip())
        if part and part not in items:
            items.append(part)
    # Active-substance scopes are published as English/Latvian pairs; keep the Latvian half.
    parts = [p.strip() for p in (clean(row["scope"]) or "").split(";") if p.strip()]
    items += parts[1::2] if len(parts) % 2 == 0 else parts
    return items[:MAX_SCOPE]


def _register_reader(body):
    """A dict reader over the export, after checking every imported column is present."""
    text = body.decode("utf-8-sig").lstrip("\ufeff")  # the export starts with a doubled BOM
    reader = csv.DictReader(io.StringIO(text))
    missing = [column for column in COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"ZVA register schema changed; missing {missing}")
    return reader


def _row_has_values(row, line):
    """False for a blank row; malformed rows (too many or too few cells) are rejected."""
    if None in row or any(value is None for value in row.values()):
        raise ValueError(f"Malformed ZVA row {line}")
    return any((value or "").strip() for value in row.values())


def _row_family(row, line):
    family = FAMILY_OF_TYPE.get(clean(row["object_type"]))
    if family is None:
        raise ValueError(
            f"Unexpected ZVA object type {row['object_type']!r} on row {line}; review required"
        )
    return family


def _row_status_code(row):
    status_code = clean(row["lic_status"])
    if status_code not in STATUSES:
        raise ValueError(f"Unexpected ZVA licence status {status_code!r}; review required")
    return status_code


def _row_licence_and_premises(row, line):
    """(licence number, premises ID), both required and well-formed."""
    number, object_id = clean(row["lic_code"]), clean(row["object_initial_id"])
    if (
        not number
        or not re.fullmatch(r"[\w./ –-]{1,40}", number)
        or not (object_id or "").isdigit()
    ):
        raise ValueError(f"Missing or unexpected ZVA licence or premises identifier on row {line}")
    return number, object_id


def _row_holder_name(row, line):
    name = clean(row["pharm_owner_name"])
    if not name:
        raise ValueError(f"ZVA row {line} has no holder name")
    return name


def _row_status(row, status_code, diagnostics):
    """(status, label); a suspended premises under a valid licence reads as suspended."""
    status, label = STATUSES[status_code]
    if clean(row["suspended"]) == "1" and status == "active":
        # Premises activity suspended while the licence status still reads valid.
        diagnostics["suspended_active_rows"] += 1
        return "suspended", STATUSES["3"][1]
    return status, label


def _count_identifier(identifier, country, diagnostics):
    if identifier and country is None:
        diagnostics["foreign_or_other_identifier"] += 1


def _premises_details(row, number, object_id, identifier, issued):
    """Detail rows shown with one licence at one premises."""
    details = [
        {"label": "Licences numurs", "value": number, "type": "number"},
        {"label": "Darbības vietas ID", "value": object_id, "type": "key"},
    ]
    if clean(row["object_name"]):
        details.append(
            {"label": "Darbības vieta", "value": clean(row["object_name"]), "type": "text"}
        )
    if clean(row["object_type_txt"]):
        details.append(
            {
                "label": "Darbības vietas veids",
                "value": clean(row["object_type_txt"]),
                "type": "text",
            }
        )
    if issued:
        details.append({"label": "Licence izsniegta", "value": issued.isoformat(), "type": "date"})
    recognised = zva_date(row["notification_date"], "notification_date")
    if recognised:
        details.append(
            {
                "label": "Ārvalstu licence atzīta Latvijā",
                "value": recognised.isoformat(),
                "type": "date",
            }
        )
    operator, operator_number = (
        clean(row["fil_legal_person"]),
        clean(row["fil_legal_pers_reg_nr"]),
    )
    if operator and operator_number and operator_number != identifier:
        # A contract holder's licence at a warehouse operated by another company.
        details.append(
            {
                "label": "Darbības vietu apsaimnieko",
                "value": f"{operator} ({operator_number})",
                "type": "text",
            }
        )
    flags = [text for column, text in ACTIVITY_FLAGS if clean(row[column]) == "1"]
    if flags:
        details.append({"label": "Reģistrētā darbība", "value": "; ".join(flags), "type": "text"})
    return details


def _current_versions(rows):
    """Only the newest version of each licence at each premises, in published order.

    When premises data changes, ZVA adds a row with a new, higher ``object_id`` and may leave the
    old one in the file; ``object_initial_id`` stays the same in both.
    """
    newest = {}
    for line, row in rows:
        premises = _row_licence_and_premises(row, line)
        version = clean(row["object_id"])
        if not (version or "").isdigit():
            raise ValueError(f"Missing or unexpected ZVA premises version on row {line}")
        if premises in newest and int(version) == newest[premises][0]:
            raise ValueError(f"Duplicate ZVA licence and premises {'/'.join(premises)}")
        if premises not in newest or int(version) > newest[premises][0]:
            newest[premises] = (int(version), line)
    kept = {line for _, line in newest.values()}
    return [(line, row) for line, row in rows if line in kept]


def _register_record(row, line, diagnostics):
    """One licence at one premises, or None when the holder is a natural person."""
    family = _row_family(row, line)
    status_code = _row_status_code(row)
    number, object_id = _row_licence_and_premises(row, line)
    name = _row_holder_name(row, line)
    identifier, country, personal = holder_identifier(row["reg_num"])
    if personal:
        diagnostics["personal_identifier_dropped"] += 1
        return None
    _count_identifier(identifier, country, diagnostics)
    status, label = _row_status(row, status_code, diagnostics)
    source_key = f"{REGISTER}:{family}"
    record_number = f"{number}/{object_id}"
    issued, valid_from = (
        zva_date(row["issued"], "issued"),
        zva_date(row["valid_from"], "valid_from"),
    )
    details = _premises_details(row, number, object_id, identifier, issued)
    scope = scope_items(row)
    return {
        "id": f"{source_key}:{record_number}",
        "source_key": source_key,
        "register": REGISTER,
        "family": family,
        "kind": "licence",
        "record_number": record_number,
        "source_row": line,
        "holder_name": name,
        "holder_identifier": identifier,
        "holder_country": country,
        "holder_address": clean(row["owner_addr_nice"]),
        "premises_address": clean(row["object_addr_nice"]),
        "status": status,
        "status_label": label,
        "granted_on": valid_from or issued,
        "valid_until": zva_date(row["valid_to"], "valid_to"),
        "suspended_on": zva_date(row["suspended_from"], "suspended_from"),
        "cancelled_on": None,
        "restored_on": None,
        "removed_on": None,
        "scope": "; ".join(scope) or None,
        "details": details,
    }


def parse_register(body):
    """Validated records for the three families, plus diagnostics."""
    reader = _register_reader(body)
    records = []
    diagnostics = {
        'columns_not_imported': sorted(set(reader.fieldnames) - set(COLUMNS)),
        'personal_identifier_dropped': 0, 'foreign_or_other_identifier': 0, 'suspended_active_rows': 0,
        'premises': 0,
    }  # fmt: skip
    rows = [(line, row) for line, row in enumerate(reader, start=2) if _row_has_values(row, line)]
    current = _current_versions(rows)
    diagnostics["superseded_versions"] = len(rows) - len(current)
    for line, row in current:
        if len(records) >= MAX_ROWS:
            raise ValueError("ZVA register exceeds row bound")
        record = _register_record(row, line, diagnostics)
        if record is not None:
            records.append(record)
    if not records:
        raise ValueError("Empty ZVA register publication")
    # A record number is "{licence number}/{premises ID}" and the premises ID is all digits.
    diagnostics["premises"] = len({record["record_number"].rsplit("/", 1)[1] for record in records})
    return records, diagnostics


def fetch_snapshot(read=open_data.read_url, get=None, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate the register before any publication."""
    get = get or partial(open_data.read_response, hosts=(HOST,))
    result = open_data.package(PACKAGE, ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result, url_prefix=f"https://{HOST}/")
    body, exported = get(resource["url"], MAX_BYTES)
    digest, path = open_data.archive_raw(raw_root, body, exported)
    records, diagnostics = parse_register(body)
    acquired = acquired_at or datetime.now(UTC)
    file = open_data.SourceFile(result, resource, PUBLISHER, acquired, digest, len(body))
    sources = []
    for family, config in FAMILIES.items():
        rows = [r for r in records if r["family"] == family]
        source = open_data.source_entry(
            file,
            REGISTER,
            family,
            "licence",
            rows=len(rows),
            labels={"family": config["label"], "dictionary": FIELD_DICTIONARY, **LABELS},
        )
        # The live file's own export time; the catalogue entry carries no date.
        source["source_modified_at"] = exported or source["source_modified_at"]
        sources.append(source)
    return {
        "sources": sources,
        "licences": records,
        "diagnostics": {"register": {**diagnostics, "raw_file": str(path)}},
    }
