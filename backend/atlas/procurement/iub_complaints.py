"""IUB procurement complaints from the official CC0 open-data folder.

The data.gov.lv dataset ``sudzibas`` (Iepirkumu uzraudzības birojs, CC0) points to
https://open.iub.gov.lv/data/complaint: year and month folders of daily JSON
files, each listing complaints received or changed that day, from 1 Jan 2025.
The newest file wins for each complaint ID.

Complaints carry names only, no registration numbers. A party is linked to a
company only through the batch screening resolver: one exact (accent, case and
punctuation folded) register name, never an ambiguous or fuzzy match. A
complainant is linked only when its name carries a written legal form (SIA, AS
…), so a natural person's name is never matched. Unlinked parties are not stored.
"""

import json
import re
from datetime import UTC, date, datetime

from ..core import open_data
from ..core.paths import RUNTIME
from ..registers.ptac_licences import clean

REGISTER = "iub"
PUBLISHER = "Iepirkumu uzraudzības birojs"
ORGANIZATION = "iub"
LICENCE = "CC0-1.0"
PACKAGE = "sudzibas"
ROOT = "https://open.iub.gov.lv/data/complaint"
HOSTS = ("open.iub.gov.lv",)
RAW_ROOT = RUNTIME / "register-facts" / REGISTER
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_FILES = 5000
FIRST_YEAR = 2025

# Published codes -> Latvian wording. Unknown codes are kept as published and reported.
STATUSES = {
    "pending": "Izskatīšanā",
    "ready": "Lēmums pieņemts",
    "completed": "Izskatīšana pabeigta",
    "withdrawn": "Atsaukta",
}
TYPES = {
    "evaluation": "Par piedāvājumu vērtēšanu",
    "regulation": "Par iepirkuma dokumentiem",
}
# Only outcomes whose meaning the code states plainly get a wording; the rest link to the decision.
DECISIONS = {
    "allow_sign_contract": "Atļauts slēgt līgumu",
    "prohibit_sign_contract": "Aizliegts slēgt līgumu",
    "pre_decision": "Starplēmums",
}
ROLES = {"buyer": "Pasūtītājs", "complainant": "Sūdzības iesniedzējs"}


def listing(body, pattern):
    """Folder links from an index page, e.g. ``/data/complaint/2026/09/30-09-2026.json``."""
    return sorted(
        set(
            re.findall(r'href="(/data/complaint/' + pattern + ')"', body.decode("utf-8", "replace"))
        )
    )


def crawl(read=open_data.read_url, today=None):
    """[(file date, complaint list)] for every daily file, oldest first."""
    today = today or datetime.now(UTC).date()
    base = "https://open.iub.gov.lv"
    files = []
    for year in range(FIRST_YEAR, today.year + 1):
        months = listing(read(f"{ROOT}/{year}", 1024 * 1024, HOSTS), rf"{year}/\d{{2}}")
        for month in months:
            files += listing(
                read(base + month, 1024 * 1024, HOSTS),
                rf"{year}/\d{{2}}/\d{{2}}-\d{{2}}-{year}\.json",
            )
    if len(files) > MAX_FILES:
        raise ValueError("IUB complaint folder exceeds file bound")
    result = []
    for path in files:
        day, month, year = re.search(r"(\d{2})-(\d{2})-(\d{4})\.json$", path).groups()
        payload = json.loads(read(base + path, MAX_FILE_BYTES, HOSTS))
        if not isinstance(payload, list):
            raise ValueError(f"Unexpected IUB complaint file {path}")
        result.append((date(int(year), int(month), int(day)), payload))
    result.sort(key=lambda item: item[0])
    return result


def complaint_date(value):
    value = clean(value)
    if value is None:
        return None
    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value) or re.fullmatch(
        r"(\d{2})\.(\d{2})\.(\d{4})", value
    )
    if match:
        day, month, year = map(int, match.groups())
        return date(year, month, day)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", value):
        return date.fromisoformat(value[:10])
    raise ValueError(f"Invalid IUB date {value!r}")


def latest_complaints(files):
    """{complaint id: (file date, complaint)} keeping each complaint's newest version."""
    complaints = {}
    for day, payload in files:
        for complaint in payload:
            identifier = clean(str(complaint.get("id") or ""))
            if not identifier or not re.fullmatch(r"[0-9a-f-]{8,64}", identifier):
                raise ValueError("IUB complaint without a valid ID")
            complaints[identifier] = (day, complaint)
    return complaints


def decision_url(value):
    value = clean(value)
    if not value:
        return None
    if value.startswith("/"):
        value = "https://open.iub.gov.lv" + value
    return (
        value if re.fullmatch(r'https://(?:[a-z0-9-]+\.)*iub\.gov\.lv/[^\s"<>]+', value) else None
    )


def decisions(complaint):
    result = []
    for item in complaint.get("decisions") or []:
        on = complaint_date(item.get("date"))
        result.append({
            'type': DECISIONS.get(clean(item.get('type')), 'Cits lēmums'),
            'date': on.isoformat() if on else None,
            'url': decision_url(item.get('file')),
        })  # fmt: skip
    return sorted(result, key=lambda d: d["date"] or "")


def build_facts(complaints, resolve):
    """Facts for every linked party; ``resolve`` maps names to registration numbers.

    ``resolve(names, require_form)`` returns {name: number} for unique exact matches.
    """
    buyers = {clean(c.get("organizationName")) for _, c in complaints.values()} - {None}
    complainants = {clean(c.get("name")) for _, c in complaints.values()} - {None}
    buyer_numbers = resolve(sorted(buyers), False)
    complainant_numbers = resolve(sorted(complainants), True)
    source_key = f"{REGISTER}:complaints"
    facts = []
    diagnostics = {
        "complaints": len(complaints),
        "buyers": len(buyers),
        "buyers_linked": len(buyer_numbers),
        "complainants": len(complainants),
        "complainants_linked": len(complainant_numbers),
        "unknown_statuses": sorted(
            {str(c.get("status")) for _, c in complaints.values()} - set(STATUSES)
        ),
        "unknown_types": sorted(
            {str(c.get("type")) for _, c in complaints.values()} - set(TYPES) - {"None"}
        ),
    }
    for identifier, (seen_on, complaint) in sorted(complaints.items()):
        buyer, complainant = clean(complaint.get("organizationName")), clean(complaint.get("name"))
        parties = {
            "buyer": buyer_numbers.get(buyer),
            "complainant": complainant_numbers.get(complainant),
        }
        status = clean(complaint.get("status"))
        kind = clean(complaint.get("type"))
        meeting = complaint_date(complaint.get("meetingDate"))
        common = {
            "procurement_id": clean(complaint.get("procurementIdentifier")),
            "type": TYPES.get(kind, kind),
            "meeting_on": meeting.isoformat() if meeting else None,
            "decisions": decisions(complaint),
            "file_date": seen_on.isoformat(),
        }
        for role, number in parties.items():
            if not number:
                continue
            other = "complainant" if role == "buyer" else "buyer"
            other_name = complainant if other == "complainant" else buyer
            # The buyer page names a complainant only when it was linked as a company.
            if other == "complainant" and not parties["complainant"]:
                other_name = None
            details = {
                **common,
                "counterpart_role": ROLES[other],
                "counterpart_name": other_name,
                "counterpart_number": parties[other],
            }
            facts.append({
                'id': f'{source_key}:{identifier}:{role}', 'source_key': source_key, 'register': REGISTER,
                'family': 'complaints', 'record_number': f'{identifier}:{role}', 'company_number': number,
                'subject_name': buyer if role == 'buyer' else complainant, 'role': role,
                'event_on': complaint_date(complaint.get('complaintDate')), 'start_on': None, 'end_on': None,
                'status': status, 'status_label': STATUSES.get(status, status),
                'title': clean(complaint.get('procurementName')), 'amount': None, 'currency': None,
                'url': None, 'details': {k: v for k, v in details.items() if v not in (None, '', [])},
            })  # fmt: skip
    return facts, diagnostics


def screening_resolver(conn):
    """Unique exact-name resolution, the same rules as batch screening."""
    from ..sanctions.screening import parse_entry, resolve_names

    def resolve(names, require_form):
        entries = []
        for name in names:
            entry = parse_entry(name)
            if not entry or entry["kind"] != "name" or (require_form and not entry["types"]):
                continue
            entries.append({**entry, "input": name})
        for start in range(0, len(entries), 200):
            resolve_names(conn, entries[start : start + 200])
        return {e["input"]: e["number"] for e in entries if e.get("resolution") == "name"}

    return resolve


def fetch_snapshot(
    resolve, read=open_data.read_url, acquired_at=None, raw_root=RAW_ROOT, today=None
):
    result = open_data.package(PACKAGE, ORGANIZATION, LICENCE, read)
    resource = next(
        (r for r in result.get("resources", []) if str(r.get("url", "")).rstrip("/") == ROOT),
        None,
    )
    if resource is None:
        raise ValueError("IUB complaint data folder is no longer listed in the catalogue")
    files = crawl(read, today)
    body = json.dumps(
        [[day.isoformat(), payload] for day, payload in files], ensure_ascii=False
    ).encode()
    newest = files[-1][0] if files else None
    modified = datetime(newest.year, newest.month, newest.day, tzinfo=UTC) if newest else None
    digest, path = open_data.archive_raw(raw_root / "complaints", body, modified, ".json")
    facts, diagnostics = build_facts(latest_complaints(files), resolve)
    source = open_data.source_entry(
        f'{REGISTER}:complaints', REGISTER, 'complaints', 'list', result, {**resource, 'last_modified': None},
        publisher=PUBLISHER, acquired=acquired_at or datetime.now(UTC), digest=digest, size=len(body),
        rows=len(facts), labels={'family': 'IUB sūdzības', 'files': len(files)},
    )  # fmt: skip
    source["source_modified_at"] = modified
    return {
        "sources": [source],
        "facts": facts,
        "diagnostics": {"complaints": {**diagnostics, "files": len(files), "raw_file": str(path)}},
    }
