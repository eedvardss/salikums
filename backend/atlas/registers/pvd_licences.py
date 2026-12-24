"""PVD supervised-establishments register (food, feed and veterinary operators) for licence storage.

The Pārtikas un veterinārais dienests publishes the "Uzņēmumu reģistrs" (CC0 on
data.gov.lv, ZIP served from ``pakalpojumi.pvd.gov.lv``) as one tab-separated
row per establishment and activity type (about 100 000 rows, 40 000 establishments).
The ZIP's ``ur-date.txt`` is the export time.

* One record per establishment, keyed by the PVD establishment number
  (``ObjektaPvdNr``); the holder is the company that registered it. A company runs
  many establishments (a retail chain lists hundreds), so holder and premises are
  separate: ``holder_*`` is the company, ``premises_address`` and the establishment
  name describe the site.
* ``Atzīts`` means at least one activity has an approval ("A" in the source,
  "PA" with an approval-with-condition end date); otherwise the establishment is
  registered. The register publishes no dates of its own except that condition end.
* Establishment names are cut at the first ``;``: the register appends the names of
  responsible persons (veterinarians, pharmacists) there, which are not stored.
* Not imported: inspection ratings (these are inspection outcomes, not register
  status) and every row of a holder without a Latvian legal-entity number
  (natural persons are published without one; foreign numbers are not linkable).
"""

import csv
import io
import re
import zipfile
from datetime import UTC, date, datetime
from functools import partial

from ..core import open_data
from ..core.paths import RUNTIME
from ..core.registration_numbers import legal_entity_number_from
from .ptac_licences import clean

REGISTER = "pvd"
PUBLISHER = "Pārtikas un veterinārais dienests"
ORGANIZATION = "partikas-un-veterinarais-dienests"
LICENCE = "CC0-1.0"
PACKAGE = "pvd-ur"
HOST = "pakalpojumi.pvd.gov.lv"
SOURCE_KEY = f"{REGISTER}:establishments"
RAW_ROOT = RUNTIME / "licence-sources" / REGISTER
MAX_BYTES = 64 * 1024 * 1024
MAX_UNPACKED = 256 * 1024 * 1024
MAX_ROWS = 400000
DATA_FILE, DATE_FILE = "ur-dati.csv", "ur-date.txt"

COLUMNS = (
    'Nosaukums', 'UznemumaRegistracijasNr', 'ObjektaNosaukums', 'ObjektaPvdNr', 'ObjektaAdrese',
    'DarbibasVeidaNosaukums', 'DarbibasVeidaKods', 'DarbibasVeidaAtzisanasVertiba',
    'DarbibasVeidaAtzinumsArNosacijumuSpekaLidzDatums', 'DarbibasVeidaPedejasPlanveidaParbaudesVertejums',
)  # fmt: skip
NOT_IMPORTED = ("DarbibasVeidaPedejasPlanveidaParbaudesVertejums",)
APPROVED = {"A": "Atzīts", "PA": "Atzīts ar nosacījumu"}
LABELS = {
    "family": "Pārtikas, barības un veterinārā uzraudzība",
    "record_number": "Objekta PVD numurs",
    "premises_address": "Darbības vietas adrese",
    "granted_on": "Reģistrēts",
}
MAX_ACTIVITIES = 8


def pvd_date(value):
    """'09.07.2026., 00:00' -> date."""
    value = clean(value)
    if not value or value == "-":
        return None
    match = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})\.?(?:,\s*\d{2}:\d{2})?", value)
    if not match:
        raise ValueError("Invalid PVD date")
    return date(int(match[3]), int(match[2]), int(match[1]))


def text(value):
    value = clean(value)
    return None if value in (None, "-") else value


def site_name(value):
    """The establishment's own name: the register appends responsible persons after ';'."""
    value = text(value)
    return clean(value.split(";")[0]) if value else None


def _register_reader(stream):
    """A tab-separated dict reader, after checking every expected column is present."""
    reader = csv.DictReader(stream, delimiter="\t")
    header = [h.lstrip("\ufeff") for h in reader.fieldnames or []]
    reader.fieldnames = header
    missing = [column for column in COLUMNS if column not in header]
    if missing:
        raise ValueError(f"PVD register schema changed; missing {missing}")
    return reader


def _establishment_number(row, line):
    number = clean(row["ObjektaPvdNr"])
    if not number or not re.fullmatch(r"\d{1,10}", number):
        raise ValueError(f"Unexpected PVD establishment number on row {line}")
    return number


def _establishment(objects, number, row, line, holder, diagnostics):
    """The establishment collected so far, started from its first row."""
    item = objects.get(number)
    if item is None:
        item = objects[number] = {
            'line': line, 'holder': holder, 'name': clean(row['Nosaukums']),
            'site': site_name(row['ObjektaNosaukums']), 'address': text(row['ObjektaAdrese']),
            'activities': {}, 'approved': {}, 'until': None,
        }  # fmt: skip
    elif (item["holder"], item["name"]) != (holder, clean(row["Nosaukums"])):
        diagnostics["conflicting_rows"] += 1
    return item


def _add_activity(item, row, approval):
    """Add one row's activity type, approval and approval-with-condition end date."""
    code, activity = (clean(row["DarbibasVeidaKods"]) or "", text(row["DarbibasVeidaNosaukums"]))
    # Activity types are hierarchical ("07." and "07.1."); the top level names the activity.
    if activity and code.count(".") <= 1:
        item["activities"].setdefault(code, activity)
    if approval in APPROVED and activity:
        item["approved"][code] = (activity, approval)
        until = pvd_date(row["DarbibasVeidaAtzinumsArNosacijumuSpekaLidzDatums"])
        if until and (item["until"] is None or until > item["until"]):
            item["until"] = until


def _collect_establishments(reader, diagnostics):
    """Rows grouped by establishment number, in first-seen order."""
    objects = {}
    for line, row in enumerate(reader, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Malformed PVD row {line}")
        diagnostics["rows"] += 1
        if diagnostics["rows"] > MAX_ROWS:
            raise ValueError("PVD register exceeds row bound")
        # Formatting such as a trailing comma ('40003900039,') is not part of the number.
        holder = legal_entity_number_from(clean(row["UznemumaRegistracijasNr"]))
        if not holder:
            # Natural persons are published without a number; others cannot be linked.
            diagnostics["rows_without_latvian_legal_entity"] += 1
            continue
        number = _establishment_number(row, line)
        approval = clean(row["DarbibasVeidaAtzisanasVertiba"])
        if approval not in ("-", "", None, *APPROVED):
            diagnostics["unknown_approval"] += 1
        item = _establishment(objects, number, row, line, holder, diagnostics)
        _add_activity(item, row, approval)
    return objects


def _shown_names(names):
    """At most MAX_ACTIVITIES names, with an ellipsis when more were cut."""
    return "; ".join(names[:MAX_ACTIVITIES]) + ("; …" if len(names) > MAX_ACTIVITIES else "")


def _establishment_status(item):
    """(status, label): approved when any activity is approved, outright approval first."""
    approvals = {approval for _, approval in item["approved"].values()}
    status = "approved" if approvals else "registered"
    label = APPROVED["A"] if "A" in approvals else APPROVED["PA"] if approvals else "Reģistrēts"
    return status, label


def _establishment_details(item):
    details = []
    if item["site"]:
        details.append({"label": "Objekta nosaukums", "value": item["site"], "type": "text"})
    names = list(dict.fromkeys(item["activities"].values()))
    if names:
        details.append({"label": "Darbības veidi", "value": _shown_names(names), "type": "text"})
    approved_names = list(dict.fromkeys(name for name, _ in item["approved"].values()))
    if approved_names:
        details.append(
            {"label": "Atzītās darbības", "value": _shown_names(approved_names), "type": "text"}
        )
    if item["until"]:
        details.append(
            {
                "label": "Atzinums ar nosacījumu spēkā līdz",
                "value": item["until"].isoformat(),
                "type": "date",
            }
        )
    return details


def _establishment_record(number, item):
    if not item["name"]:
        raise ValueError(f"PVD establishment {number} has no holder name")
    status, label = _establishment_status(item)
    return {
        "id": f"{SOURCE_KEY}:{number}",
        "source_key": SOURCE_KEY,
        "register": REGISTER,
        "family": "establishments",
        "kind": "registration",
        "record_number": number,
        "source_row": item["line"],
        "holder_name": item["name"],
        "holder_identifier": item["holder"],
        "holder_country": "LV",
        "holder_address": None,
        "premises_address": item["address"],
        "status": status,
        "status_label": label,
        "granted_on": None,
        "valid_until": None,
        "suspended_on": None,
        "cancelled_on": None,
        "restored_on": None,
        "removed_on": None,
        "scope": None,
        "details": _establishment_details(item),
    }


def parse_register(stream):
    """One validated record per establishment with a Latvian legal-entity holder."""
    reader = _register_reader(stream)
    diagnostics = {
        "rows": 0,
        "rows_without_latvian_legal_entity": 0,
        "conflicting_rows": 0,
        "unknown_approval": 0,
    }
    objects = _collect_establishments(reader, diagnostics)
    records = [_establishment_record(number, item) for number, item in objects.items()]
    if not records:
        raise ValueError("Empty PVD register publication")
    diagnostics["establishments"] = len(records)
    return records, diagnostics


def unpack(body):
    """(CSV text stream, export time) from the register ZIP, with bounded sizes."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names = {info.filename: info for info in archive.infolist()}
        if DATA_FILE not in names or DATE_FILE not in names:
            raise ValueError("PVD register archive changed; review required")
        if names[DATA_FILE].file_size > MAX_UNPACKED:
            raise ValueError("PVD register exceeds size limit")
        data = archive.read(DATA_FILE)
        stamp = archive.read(DATE_FILE).decode("utf-8-sig").strip()
    exported = datetime.fromisoformat(stamp)
    return io.StringIO(data.decode("utf-8-sig"), newline=""), exported.astimezone(UTC)


def fetch_snapshot(read=open_data.read_url, get=None, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate the register before any publication."""
    get = get or partial(open_data.read_response, hosts=(HOST,))
    result = open_data.package(PACKAGE, ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result, fmt="ZIP", url_prefix=f"https://{HOST}/")
    body, _ = get(resource["url"], MAX_BYTES)
    stream, exported = unpack(body)
    digest, path = open_data.archive_raw(raw_root, body, exported, suffix=".zip")
    records, diagnostics = parse_register(stream)
    source = open_data.source_entry(
        SOURCE_KEY, REGISTER, 'establishments', 'registration', result, resource, publisher=PUBLISHER,
        acquired=acquired_at or datetime.now(UTC), digest=digest, size=len(body), rows=len(records), labels=LABELS,
    )  # fmt: skip
    source["source_modified_at"] = exported
    return {
        "sources": [source],
        "licences": records,
        "diagnostics": {
            "register": {
                **diagnostics,
                "raw_file": str(path),
                "columns_not_imported": list(NOT_IMPORTED),
            }
        },
    }
