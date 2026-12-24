"""PTAC licences and registrations from the official CC0 data.gov.lv feeds.

Four Patērētāju tiesību aizsardzības centrs (PTAC) registers: consumer credit
providers, debt recovery providers, mortgage credit intermediaries and tourism
service providers. Current resource URLs are resolved through CKAN
``package_show`` metadata (the published file names carry the export date), the
publisher and CC0 licence are checked before any file is read, and every
expected column must be present. Raw downloads are kept, content-addressed by
SHA-256, under the ignored ``.runtime/licence-sources/ptac/`` directory.

Only register facts are imported: holder name, published registration number,
holder (legal) address separately from the service/actual premises address,
record number, status and its dates, published scope and a few register
attributes. Telephone numbers, e-mail addresses, websites, free-text licence
notes and suspension/cancellation reasons are not imported. Holders published
without a registration number (natural persons in the tourism register) keep
their published name only, never an address.
"""

import csv
import hashlib
import io
import json
import re
import unicodedata
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..core.crawler import USER_AGENT
from ..core.paths import RUNTIME
from ..core.registration_numbers import legal_entity_number_from

REGISTER = "ptac"
PUBLISHER = "Patērētāju tiesību aizsardzības centrs"
ORGANIZATION = "ptac"
LICENCE = "CC0-1.0"
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"
DATASET = "https://data.gov.lv/dati/dataset/"
RAW_ROOT = RUNTIME / "licence-sources" / REGISTER
MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 50000

NAME = "Komersanta nosaukums"
IDENTIFIER = "Komersanta reģistrācijas numurs"
ADDRESS = "Komersanta juridiskā adrese"
DATE_FIELDS = (
    "granted_on",
    "valid_until",
    "suspended_on",
    "cancelled_on",
    "restored_on",
    "removed_on",
)

# Per feed: the declared record kind (from the dataset description and field
# names), the source column for each stored field, the published status labels
# and register attributes kept as (column, display label, type).
FEEDS = {
    "consumer_credit": {
        "package": "pateretaju-kreditesanas-pakalpojumu-sniedzeji",
        "kind": "licence",
        "family_label": "Patērētāju kreditēšanas pakalpojumi",
        "record_number": "Reģistrācijas numurs",
        "status": "Licences statuss",
        "statuses": {"Aktīva": "active", "Apturēta": "suspended", "Anulēta": "cancelled"},
        "dates": {
            "granted_on": "Licences spēkā no",
            "suspended_on": "Apturēšanas datums",
            "cancelled_on": "Anulēšanas datums",
        },
        "premises_address": "Komersanta faktiskā adrese",
        "scope": "Kredīta veids",
        "details": (),
    },
    "debt_recovery": {
        "package": "parada-atgusanas-pakalpojumu-sniedzeji",
        "kind": "licence",
        "family_label": "Parāda atgūšanas pakalpojumi",
        "record_number": "Licences reģistrācijas numurs",
        "status": "Licences statuss",
        "statuses": {
            "Aktīva": "active",
            "Apturēta": "suspended",
            "Neaktīva": "inactive",
            "Anulēta": "cancelled",
        },
        "dates": {
            "granted_on": "Licence spēkā no",
            "valid_until": "Licences beigu datums",
            "suspended_on": "Licences apturēšanas datums",
            "cancelled_on": "Licences anulēšanas datums",
        },
        "premises_address": "Pakalpojumu sniegšanas adrese",
        "scope": None,
        "details": (
            (
                "Pārlicencēšanas reģistrācijas numurs",
                "Pārlicencēšanas reģistrācijas numurs",
                "text",
            ),
            ("Spēkā no", "Pārlicencēšana spēkā no", "date"),
            ("Beigu datums", "Pārlicencēšanas beigu datums", "date"),
        ),
    },
    "mortgage_credit_intermediaries": {
        "package": "hipotekaro-kreditu-starpnieki-un-to-parstavji",
        "kind": "registration",
        "family_label": "Hipotekāro kredītu starpniecība",
        "record_number": "Reģistrācijas numurs",
        "status": "Licences statuss",
        "statuses": {"Reģistrā": "registered", "Izslēgts no reģistra": "removed"},
        "dates": {
            "granted_on": "Reģistrācijas datums",
            "removed_on": "Izslēgšanas no reģistra datums",
        },
        "premises_address": "Komersanta faktiskā adrese",
        "scope": "Sniegtie pakalpojumi",
        "details": (
            ("Kredītstarpniecības veids", "Kredītstarpniecības veids", "text"),
            (
                "EEZ valstis, kurās tiek sniegti pakalpojumi",
                "EEZ valstis, kurās tiek sniegti pakalpojumi",
                "text",
            ),
            ("Kompetentā (reģistra) iestāde", "Kompetentā (reģistra) iestāde", "text"),
            (
                "Kompetentās (reģistra) iestādes numurs.",
                "Kompetentās (reģistra) iestādes numurs",
                "text",
            ),
            ("Apdrošinātāja nosaukums", "Civiltiesiskās apdrošināšanas apdrošinātājs", "text"),
            (
                "Civiltiesiskās apdrošināšanas termiņš no",
                "Civiltiesiskās apdrošināšanas termiņš no",
                "date",
            ),
            (
                "Civiltiesiskās apdrošināšanas termiņš līdz",
                "Civiltiesiskās apdrošināšanas termiņš līdz",
                "date",
            ),
        ),
    },
    "tourism": {
        "package": "turisma-pakalpojumu-sniedzeji",
        # Every published field and status is a licence field ("Licences statuss").
        "kind": "licence",
        "family_label": "Tūrisma pakalpojumi",
        "record_number": "Reģistrācijas numurs",
        "status": "Licences statuss",
        "statuses": {"Aktīva": "active", "Apturēta": "suspended", "Anulēta": "cancelled"},
        "dates": {
            "granted_on": "Licence spēkā no",
            "suspended_on": "Licences apturēšanas datums",
            "cancelled_on": "Licences atcelšanas datums",
            "restored_on": "Licences atjaunošanas datums",
        },
        "premises_address": None,
        "scope": "Darbības veids",
        "details": (
            ("Sniegtie pakalpojumi", "Sniegtie pakalpojumi", "text"),
            ("Zināms arī kā", "Zināms arī kā", "text"),
            ("Nodrošinājuma apjoms (kopsumma EUR)", "Nodrošinājuma apjoms", "eur"),
        ),
    },
}


def columns(feed):
    """Every source column this adapter reads for a feed."""
    config = FEEDS[feed]
    names = [
        NAME,
        IDENTIFIER,
        ADDRESS,
        config["record_number"],
        config["status"],
        *config["dates"].values(),
    ]
    names += [config[key] for key in ("premises_address", "scope") if config[key]]
    names += [column for column, _, _ in config["details"]]
    return names


def clean(value):
    value = " ".join(unicodedata.normalize("NFC", value or "").split())
    # Tourism lists use " , " between published values.
    return value.replace(" ,", ",") or None


def source_date(value, column):
    value = clean(value)
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"Invalid PTAC date in {column!r}")
    return date.fromisoformat(value)


def timestamp(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    # CKAN's naive resource timestamps are UTC.
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def holder_identifier(value):
    """(identifier, country, personal) for a published holder number.

    '-' and blanks mean no number was published. A personal-code-shaped value
    is never stored. Only the Latvian legal-entity format is country-qualified;
    foreign numbers keep their published form without a guessed country.
    """
    value = clean(value)
    if value in (None, "-"):
        return None, None, False
    # Latvian personal codes: DDMMYY-NNNNN or 11 digits starting 0-3 (incl. 32...).
    if re.fullmatch(r"\d{6}-?\d{5}", value) and value[0] in "0123":
        return None, None, True
    if len(value) > 40 or re.search(r"[\x00-\x1f\x7f]", value):
        raise ValueError("Unexpected PTAC holder identifier")
    number = legal_entity_number_from(value)
    return (number, "LV", False) if number else (value, None, False)


def _feed_reader(feed, body):
    """A dict reader over one feed's CSV, after checking every read column is present."""
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = [column for column in columns(feed) if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"PTAC {feed} schema changed; missing {missing}")
    return reader


def _row_has_values(feed, row, line):
    """False for a blank row; malformed rows (too many or too few cells) are rejected."""
    if None in row or any(value is None for value in row.values()):
        raise ValueError(f"Malformed PTAC {feed} row {line}")
    return any((value or "").strip() for value in row.values())


def _record_number(feed, row, line):
    number = clean(row[FEEDS[feed]["record_number"]])
    # Kept exactly as published: e.g. 'NK-2016–029' (en dash), 'Pārpublikācija-3'.
    if not number or not re.fullmatch(r"\w[\w./–-]{0,59}", number):
        raise ValueError(f"Missing or unexpected PTAC record number in {feed} row {line}")
    return number


def _holder_name(feed, row, line):
    name = clean(row[NAME])
    if not name:
        raise ValueError(f"PTAC {feed} row {line} has no holder name")
    return name


def _status_label(feed, row):
    label = clean(row[FEEDS[feed]["status"]])
    if label not in FEEDS[feed]["statuses"]:
        raise ValueError(f"Unexpected PTAC {feed} status {label!r}; review required")
    return label


def _identifier_diagnostic(identifier, country, personal):
    """The diagnostics counter a holder number falls under, or None for a Latvian legal entity."""
    if personal:
        return "personal_identifier_withheld"
    if identifier is None:
        return "without_identifier"
    if country is None:
        return "foreign_or_other_identifier"
    return None


def _detail_value(value, column, kind):
    """A published register attribute as stored: ISO date, EUR amount or text."""
    if kind == "date":
        return source_date(value, column).isoformat()
    if kind == "eur":
        try:
            return float(value)
        except ValueError:
            raise ValueError(f"Invalid PTAC amount in {column!r}") from None
    return value


def _details(config, row):
    details = []
    for column, display, kind in config["details"]:
        value = clean(row[column])
        if value is not None:
            details.append(
                {"label": display, "value": _detail_value(value, column, kind), "type": kind}
            )
    return details


def _dates(config, row):
    """Every stored date field, None where the feed publishes no such date."""
    dates = {field: None for field in DATE_FIELDS}
    dates.update(
        {field: source_date(row[column], column) for field, column in config["dates"].items()}
    )
    return dates


def _feed_record(feed, row, line, diagnostics):
    config = FEEDS[feed]
    source_key = f"{REGISTER}:{feed}"
    number = _record_number(feed, row, line)
    name = _holder_name(feed, row, line)
    label = _status_label(feed, row)
    identifier, country, personal = holder_identifier(row[IDENTIFIER])
    counter = _identifier_diagnostic(identifier, country, personal)
    if counter:
        diagnostics[counter] += 1
    # Without a published registration number the holder may be a natural
    # person: keep the published name, never a home address.
    identified = identifier is not None
    details = _details(config, row)
    dates = _dates(config, row)
    return {
        "id": f"{source_key}:{number}",
        "source_key": source_key,
        "register": REGISTER,
        "family": feed,
        "kind": config["kind"],
        "record_number": number,
        "source_row": line,
        "holder_name": name,
        "holder_identifier": identifier,
        "holder_country": country,
        "holder_address": clean(row[ADDRESS]) if identified else None,
        "premises_address": (
            clean(row[config["premises_address"]])
            if identified and config["premises_address"]
            else None
        ),
        "status": config["statuses"][label],
        "status_label": label,
        **dates,
        "scope": clean(row[config["scope"]]) if config["scope"] else None,
        "details": details,
    }


def parse_feed(feed, body):
    """Validated records for one feed's CSV bytes, plus diagnostics."""
    reader = _feed_reader(feed, body)
    records, diagnostics = (
        [],
        {"columns_not_imported": sorted(set(reader.fieldnames) - set(columns(feed)))},
    )
    diagnostics.update(
        without_identifier=0, personal_identifier_withheld=0, foreign_or_other_identifier=0
    )
    for line, row in enumerate(reader, start=2):
        if not _row_has_values(feed, row, line):
            continue
        if len(records) >= MAX_ROWS:
            raise ValueError(f"PTAC {feed} exceeds row bound")
        records.append(_feed_record(feed, row, line, diagnostics))
    if not records:
        raise ValueError(f"Empty PTAC {feed} publication")
    return records, diagnostics


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_url(url, maximum=MAX_BYTES):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "data.gov.lv"
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Unexpected PTAC catalogue/resource host")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with build_opener(NoRedirect).open(request, timeout=60) as response:
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("PTAC source exceeds size limit")
    return body


def resolve_resource(feed, read=read_url):
    """The package metadata and its current CSV resource, after publisher/licence checks."""
    package_name = FEEDS[feed]["package"]
    envelope = json.loads(read(CATALOG + urlencode({"id": package_name}), 1024 * 1024))
    if envelope.get("success") is not True:
        raise ValueError(f"PTAC catalogue request failed: {feed}")
    package = envelope["result"]
    if (package.get("organization") or {}).get("name") != ORGANIZATION:
        raise ValueError(f"Unexpected PTAC publisher: {feed}")
    if str(package.get("license_id", "")).lower() != LICENCE.lower():
        raise ValueError(f"PTAC licence changed; review required: {feed}")
    resources = [
        resource
        for resource in package.get("resources", [])
        if str(resource.get("format", "")).upper().lstrip(".") == "CSV" and resource.get("url")
    ]
    if not resources:
        raise ValueError(f"No PTAC CSV resource: {feed}")
    # The catalogue lists one current export; prefer the newest if more appear.
    oldest = datetime.min.replace(tzinfo=UTC)
    resource = max(
        resources, key=lambda r: timestamp(r.get("last_modified") or r.get("created")) or oldest
    )
    return package, resource


def archive_raw(feed, body, modified, root=RAW_ROOT):
    """Keep the exact downloaded bytes; identical content is stored once."""
    digest = hashlib.sha256(body).hexdigest()
    stamp = modified.strftime("%Y%m%dT%H%M%SZ") if modified else "undated"
    folder = Path(root) / feed
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stamp}-{digest[:16]}.csv"
    if not path.exists():
        path.write_bytes(body)
    return digest, path


def fetch_snapshot(read=read_url, acquired_at=None, raw_root=RAW_ROOT):
    """Download, archive and validate all four feeds before any publication."""
    sources, licences, diagnostics = [], [], {}
    for feed, config in FEEDS.items():
        package, resource = resolve_resource(feed, read)
        body = read(resource["url"], MAX_BYTES)
        acquired = acquired_at or datetime.now(UTC)
        modified = timestamp(resource.get("last_modified"))
        digest, path = archive_raw(feed, body, modified, raw_root)
        records, feed_diagnostics = parse_feed(feed, body)
        licences += records
        diagnostics[feed] = {**feed_diagnostics, "raw_file": str(path)}
        labels = {
            "family": config["family_label"],
            "record_number": config["record_number"],
            "holder_address": ADDRESS,
            "premises_address": config["premises_address"],
            "scope": config["scope"],
            **config["dates"],
        }
        sources.append(
            {
                "source_key": f"{REGISTER}:{feed}",
                "register": REGISTER,
                "family": feed,
                "kind": config["kind"],
                "title": package.get("title") or config["family_label"],
                "publisher": PUBLISHER,
                "dataset_url": DATASET + config["package"],
                "package_name": config["package"],
                "resource_id": resource["id"],
                "resource_url": resource["url"],
                "licence_id": package["license_id"],
                "source_modified_at": modified,
                "metadata_modified_at": timestamp(package.get("metadata_modified")),
                "acquired_at": acquired,
                "sha256": digest,
                "byte_size": len(body),
                "row_count": len(records),
                "labels": labels,
            }
        )
    return {"sources": sources, "licences": licences, "diagnostics": diagnostics}
