"""VID public-database registers from the official CC0 data.gov.lv feeds.

* ``min_wage``: employers whose employees' average monthly pay in the published
  period equals the national minimum monthly wage or less
  (``pdb_dd_minalgasmaksataji_odata``, monthly). The file names natural-person
  employers by name, birth year and the second half of their personal code; such
  rows are never read beyond the identifier check.
* ``public_benefit``: public-benefit organisation (SLO) status, its validity and
  VID decisions, one record per organisation (``sabiedriska-labuma-organizacijas``).
* ``excise``: special permits (licences) for excise goods, published into the
  shared licence storage (``python -m atlas.registers.import_licences vid``). One record per
  permit; its activity sites are counted. Holders identified by a personal code
  are dropped.

VID publishes Latvian dates as `` dd.mm.yyyy `` and numbers as ``'40003900024'``.
"""

import csv
import io
import re
from collections import defaultdict
from datetime import UTC, date, datetime

from ..core import open_data
from ..core.paths import RUNTIME
from ..core.registration_numbers import compact
from .licences import lv_identifier
from .ptac_licences import clean

REGISTER = "vid"
PUBLISHER = "Valsts ieņēmumu dienests"
ORGANIZATION = "valsts-ienemumu-dienests"
LICENCE = "CC0-1.0"
RAW_ROOT = RUNTIME / "register-facts" / REGISTER
EXCISE_RAW_ROOT = RUNTIME / "licence-sources" / REGISTER
MAX_BYTES = 32 * 1024 * 1024
EXCISE_MAX_BYTES = 1024 * 1024 * 1024

MIN_WAGE = {
    "package": "pdb_dd_minalgasmaksataji_odata",
    "family_label": "Darba devēji ar darbinieku vidējo algu ≤ minimālā",
    "columns": (
        "Darba_deveja_reg_kods_vai_personas_koda_otra_dala",
        "Darba_deveja_dzimsanas_gads",
        "Darba_deveja_nosaukums_vai_uzvards_vards_vardi",
        "Periods_no",
        "Periods_lidz",
    ),
}
PUBLIC_BENEFIT = {
    "package": "sabiedriska-labuma-organizacijas",
    "family_label": "Sabiedriskā labuma organizācijas statuss",
    "columns": (
        "Organizacijas_nosaukums",
        "Registracijas_kods",
        "Organizacijas_veids",
        "Statuss",
        "Speka_no",
        "Speka_lidz",
        "Lemuma_pienemsanas_datums",
        "Lemuma_numurs",
        "Lemuma_butiba",
        "Lemuma_speka_stasanas_datums",
        "Darbibas_jomas_nosaukums",
        "Darbibas_jomas_speka_stasanas_datums",
    ),
    "statuses": {
        "Spēkā esošs": "active",
        "Atņemts": "revoked",
        "Organizācija likvidēta": "liquidated",
    },
}
EXCISE = {
    "package": "specialas-atlaujas-licences-un-izzinas-darbibam-ar-akcizes-precem",
    "family_label": "Akcīzes preču speciālās atļaujas",
    "columns": (
        "Licences_serija_un_numurs",
        "Statuss",
        "Licences_veids",
        "Nodoklu_maksatajs",
        "NMR_kods",
        "Licence_izsniegta",
        "Licence_deriga_no",
        "Licence_deriga_lidz",
        "Licence_anuleta",
        "Licences_darbiba_aptureta",
        "Licences_darbiba_atjaunota",
        "Darbibas_vietas_adrese",
        "Akcizes_precu_veidi_ar_kuriem_atlauta_darbiba_LV1_LV2_LV3",
    ),
    "statuses": {"Spēkā": "active", "Apturēta": "suspended", "Anulēta": "cancelled"},
    "dates": {
        "granted_on": "Licence_deriga_no",
        "valid_until": "Licence_deriga_lidz",
        "suspended_on": "Licences_darbiba_aptureta",
        "restored_on": "Licences_darbiba_atjaunota",
        "cancelled_on": "Licence_anuleta",
    },
}
# Source column names shown to people, in the licence UI's "labels" convention.
EXCISE_LABELS = {
    "family": EXCISE["family_label"],
    "granted_on": "Derīga no",
    "valid_until": "Derīga līdz",
    "suspended_on": "Darbība apturēta",
    "restored_on": "Darbība atjaunota",
    "cancelled_on": "Anulēta",
    "scope": "Licences veids",
    "premises_address": "Darbības vieta",
    "holder_address": None,
}


def vid_code(value):
    """``'40003900024'`` -> ``40003900024``; quotes, spaces and other number formatting removed."""
    return compact(clean(value)) or None


def vid_date(value, column):
    value = clean(value)
    if value is None:
        return None
    match = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", value)
    if not match:
        raise ValueError(f"Invalid VID date in {column!r}")
    day, month, year = map(int, match.groups())
    return date(year, month, day)


def _reader(body, columns, name):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = [column for column in columns if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"VID {name} schema changed; missing {missing}")
    return reader


def parse_min_wage(body):
    source_key = f"{REGISTER}:min_wage"
    facts, seen = [], set()
    diagnostics = {"not_legal_entity": 0, "duplicates": 0}
    for line, row in enumerate(_reader(body, MIN_WAGE["columns"], "min_wage"), start=2):
        code = vid_code(row["Darba_deveja_reg_kods_vai_personas_koda_otra_dala"])
        # Natural persons: a birth year and half a personal code. Never stored.
        if clean(row["Darba_deveja_dzimsanas_gads"]) or not lv_identifier(code):
            diagnostics["not_legal_entity"] += 1
            continue
        start = vid_date(row["Periods_no"], "Periods_no")
        end = vid_date(row["Periods_lidz"], "Periods_lidz")
        if start is None or end is None or end < start:
            raise ValueError(f"VID min_wage row {line} has no valid period")
        number = f"{code}:{start.isoformat()}"
        if number in seen:
            diagnostics["duplicates"] += 1
            continue
        seen.add(number)
        facts.append({
            'id': f'{source_key}:{number}', 'source_key': source_key, 'register': REGISTER, 'family': 'min_wage',
            'record_number': number, 'company_number': code,
            'subject_name': clean(row['Darba_deveja_nosaukums_vai_uzvards_vards_vardi']) or code,
            'role': None, 'event_on': start, 'start_on': start, 'end_on': end, 'status': None,
            'status_label': None, 'title': None, 'amount': None, 'currency': None, 'url': None, 'details': {},
        })  # fmt: skip
    if not facts:
        raise ValueError("Empty VID min_wage publication")
    return facts, diagnostics


def parse_public_benefit(body):
    source_key = f"{REGISTER}:public_benefit"
    organisations = defaultdict(list)
    diagnostics = {"not_legal_entity": 0}
    for line, row in enumerate(_reader(body, PUBLIC_BENEFIT["columns"], "public_benefit"), start=2):
        code = vid_code(row["Registracijas_kods"])
        if not lv_identifier(code):
            diagnostics["not_legal_entity"] += 1
            continue
        organisations[code].append((line, row))
    facts = []
    for code, rows in organisations.items():
        decisions, areas = {}, {}
        for _, row in rows:
            decided = vid_date(row["Lemuma_pienemsanas_datums"], "Lemuma_pienemsanas_datums")
            effective = vid_date(
                row["Lemuma_speka_stasanas_datums"], "Lemuma_speka_stasanas_datums"
            )
            key = (clean(row["Lemuma_numurs"]), decided)
            decisions[key] = {
                "number": key[0],
                "decided_on": decided.isoformat() if decided else None,
                "effective_on": effective.isoformat() if effective else None,
                "decision": clean(row["Lemuma_butiba"]),
            }
            area = clean(row["Darbibas_jomas_nosaukums"])
            if area:
                since = vid_date(
                    row["Darbibas_jomas_speka_stasanas_datums"],
                    "Darbibas_jomas_speka_stasanas_datums",
                )
                areas[area] = min(
                    filter(None, (areas.get(area), since and since.isoformat())), default=None
                )
        # Status and validity are organisation-level; the newest row decides any disagreement.
        _, latest = max(rows, key=lambda item: (vid_date(item[1]['Lemuma_speka_stasanas_datums'], 'x') or date.min,
                                                item[0]))  # fmt: skip
        label = clean(latest["Statuss"])
        if label not in PUBLIC_BENEFIT["statuses"]:
            raise ValueError(f"Unexpected VID public-benefit status {label!r}; review required")
        ordered = sorted(
            decisions.values(),
            key=lambda d: (d["effective_on"] or d["decided_on"] or "", d["number"] or ""),
        )
        facts.append({
            'id': f'{source_key}:{code}', 'source_key': source_key, 'register': REGISTER, 'family': 'public_benefit',
            'record_number': code, 'company_number': code, 'subject_name': clean(latest['Organizacijas_nosaukums']) or code,
            'role': None, 'event_on': None,
            'start_on': vid_date(latest['Speka_no'], 'Speka_no'), 'end_on': vid_date(latest['Speka_lidz'], 'Speka_lidz'),
            'status': PUBLIC_BENEFIT['statuses'][label], 'status_label': label,
            'title': clean(latest['Organizacijas_veids']), 'amount': None, 'currency': None, 'url': None,
            'details': {
                'areas': [{'name': name, 'since': since} for name, since in sorted(areas.items())],
                'decisions': ordered,
            },
        })  # fmt: skip
    if not facts:
        raise ValueError("Empty VID public-benefit publication")
    return facts, diagnostics


def _feed(read, package, raw_root, family, parse, acquired_at):
    result = open_data.package(package, ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result)
    body = read(resource["url"], MAX_BYTES)
    modified = open_data.timestamp(resource.get("last_modified"))
    digest, path = open_data.archive_raw(raw_root / family, body, modified)
    records, diagnostics = parse(body)
    return result, resource, digest, len(body), records, {**diagnostics, "raw_file": str(path)}


def fetch_snapshot(read=open_data.read_url, acquired_at=None, raw_root=RAW_ROOT):
    """Register-fact feeds (minimum-wage employers, public-benefit status)."""
    sources, facts, diagnostics = [], [], {}
    for family, config, parse in (
        ("min_wage", MIN_WAGE, parse_min_wage),
        ("public_benefit", PUBLIC_BENEFIT, parse_public_benefit),
    ):
        result, resource, digest, size, records, feed_diagnostics = _feed(
            read, config["package"], raw_root, family, parse, acquired_at
        )
        facts += records
        diagnostics[family] = feed_diagnostics
        file = open_data.SourceFile(
            result, resource, PUBLISHER, acquired_at or datetime.now(UTC), digest, size
        )
        sources.append(
            open_data.source_entry(
                file,
                REGISTER,
                family,
                "list",
                rows=len(records),
                labels={"family": config["family_label"]},
            )
        )
    return {"sources": sources, "facts": facts, "diagnostics": diagnostics}


# --- Excise permits (shared licence storage) -----------------------------------


def excise_scope(value):
    """'TM  Speciāla atļauja (licence) tabakas …' -> the text after the type code."""
    value = clean(value)
    if not value:
        return None
    match = re.fullmatch(r"([A-Z0-9]{2,3})\s+(.+)", value)
    return match.group(2) if match else value


def _excise_number(row, line):
    number = clean(row["Licences_serija_un_numurs"])
    if not number or not re.fullmatch(r"[A-Z0-9]{1,4} ?[0-9A-Z/-]{1,30}", number):
        raise ValueError(f"Unexpected VID excise permit number on row {line}")
    return number


def _new_permit(row, line, code):
    """A permit as described by its first row: holder, status, type and dates."""
    label = clean(row["Statuss"])
    if label not in EXCISE["statuses"]:
        raise ValueError(f"Unexpected VID excise status {label!r}; review required")
    return {
        'line': line, 'code': code, 'name': clean(row['Nodoklu_maksatajs']), 'label': label,
        'scope': excise_scope(row['Licences_veids']),
        'issued': vid_date(row['Licence_izsniegta'], 'Licence_izsniegta'),
        'dates': {field: vid_date(row[column], column) for field, column in EXCISE['dates'].items()},
        'sites': set(), 'goods': set(),
    }  # fmt: skip


def _add_excise_row(permits, row, line, diagnostics):
    """Fold one permit-and-site row into its permit."""
    number = _excise_number(row, line)
    code = vid_code(row["NMR_kods"])
    permit = permits.get(number)
    if permit is None:
        permit = permits[number] = _new_permit(row, line, code)
    elif (code, clean(row["Statuss"])) != (permit["code"], permit["label"]):
        diagnostics["conflicting_rows"] += 1
    site = clean(row["Darbibas_vietas_adrese"])
    if site:
        permit["sites"].add(site)
    goods = clean(row["Akcizes_precu_veidi_ar_kuriem_atlauta_darbiba_LV1_LV2_LV3"])
    if goods:
        permit["goods"].add(goods)


def _withheld_identifier_key(code):
    """The diagnostics counter for a holder code that is not stored, or None for a Latvian legal entity."""
    if lv_identifier(code):
        return None
    # Personal codes (natural persons) and anything else unrecognised are not stored.
    return "personal_identifier_withheld" if code and code[0] in "0123" else "other_identifier"


def _permit_details(permit):
    details = []
    if permit["issued"]:
        details.append(
            {"label": "Izsniegta", "value": permit["issued"].isoformat(), "type": "date"}
        )
    if len(permit["sites"]) > 1:
        details.append(
            {"label": "Darbības vietas", "value": f"{len(permit['sites'])}", "type": "text"}
        )
    if permit["goods"]:
        details.append(
            {"label": "Akcīzes preces", "value": "; ".join(sorted(permit["goods"])), "type": "text"}
        )
    return details


def _permit_record(number, permit):
    source_key = f"{REGISTER}:excise"
    code = permit["code"]
    return {
        'id': f'{source_key}:{number}', 'source_key': source_key, 'register': REGISTER, 'family': 'excise',
        'kind': 'licence', 'record_number': number, 'source_row': permit['line'],
        'holder_name': permit['name'] or code, 'holder_identifier': code, 'holder_country': 'LV',
        'holder_address': None,
        'premises_address': next(iter(permit['sites'])) if len(permit['sites']) == 1 else None,
        'status': EXCISE['statuses'][permit['label']], 'status_label': permit['label'],
        'removed_on': None, **permit['dates'], 'scope': permit['scope'], 'details': _permit_details(permit),
    }  # fmt: skip


def parse_excise(stream):
    """Licence records from the excise CSV text stream (one row per permit and site)."""
    reader = csv.DictReader(stream)
    missing = [column for column in EXCISE["columns"] if column not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"VID excise schema changed; missing {missing}")
    permits = {}
    diagnostics = {
        "rows": 0,
        "personal_identifier_withheld": 0,
        "other_identifier": 0,
        "conflicting_rows": 0,
    }
    for line, row in enumerate(reader, start=2):
        diagnostics["rows"] += 1
        _add_excise_row(permits, row, line, diagnostics)
    records = []
    for number, permit in permits.items():
        withheld = _withheld_identifier_key(permit["code"])
        if withheld:
            diagnostics[withheld] += 1
            continue
        records.append(_permit_record(number, permit))
    if not records:
        raise ValueError("Empty VID excise publication")
    diagnostics["permits"] = len(permits)
    return records, diagnostics


def fetch_excise_snapshot(read=open_data.read_url, download=open_data.download, acquired_at=None,
                          raw_root=EXCISE_RAW_ROOT):  # fmt: skip
    """The licence-register snapshot for VID excise permits (a large file, streamed to disk)."""
    result = open_data.package(EXCISE["package"], ORGANIZATION, LICENCE, read)
    resource = open_data.newest_resource(result)
    modified = open_data.timestamp(resource.get("last_modified"))
    stamp = modified.strftime("%Y%m%dT%H%M%SZ") if modified else "undated"
    folder = raw_root / "excise"
    partial = folder / f"{stamp}-download.csv"
    digest, size = download(resource["url"], partial, EXCISE_MAX_BYTES)
    path = folder / f"{stamp}-{digest[:16]}.csv"
    if path.exists():
        partial.unlink()
    else:
        partial.replace(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        records, diagnostics = parse_excise(stream)
    file = open_data.SourceFile(
        result, resource, PUBLISHER, acquired_at or datetime.now(UTC), digest, size
    )
    source = open_data.source_entry(
        file, REGISTER, "excise", "licence", rows=len(records), labels=EXCISE_LABELS
    )
    return {
        "sources": [source],
        "licences": records,
        "diagnostics": {"excise": {**diagnostics, "raw_file": str(path)}},
    }
