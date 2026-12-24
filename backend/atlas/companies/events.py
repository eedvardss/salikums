"""Dated source events and descriptive, same-basis annual report comparisons.

These are observations around a date, never an estimate of a causal effect.
Neither project budgets nor contracts are treated as company income.
"""

import hashlib
import json
import math
from collections import defaultdict
from datetime import date

from fastapi import HTTPException
from sqlalchemy import text

from ..core.db import engine
from ..core.domain import clean, financial_view, latest_reports
from ..persons.presentation import without_personal_codes
from ..procurement.documents import SOURCE_URL as PROCUREMENT_SOURCE
from ..procurement.documents import official_url, source_date

REPORT_SOURCE = "https://data.gov.lv/dati/dataset/gada-parskatu-finansu-dati"
MAX_EVENT_ROWS = 500
EVENT_MENU_LIMIT = 100
# The candidate window keeps the newest signed documents: EIS publishes DD.MM.YYYY, so a text
# sort (of the date or of source_id) would not be chronological. Unparsed dates sort last.
_SIGNED = "btrim(data->>'Liguma_dok_noslegsanas_datums')"
SIGNED_ORDER = f"""CASE WHEN {_SIGNED} ~ '^[0-9]{{2}}\\.[0-9]{{2}}\\.[0-9]{{4}}'
    THEN substr({_SIGNED},7,4)||substr({_SIGNED},4,2)||substr({_SIGNED},1,2)
    WHEN {_SIGNED} ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}' THEN replace(left({_SIGNED},10),'-','') END"""
METRICS = (
    ("turnover", "Apgrozījums"),
    ("profit_after_tax", "Peļņa pēc nodokļiem"),
    ("assets", "Aktīvi"),
    ("employees", "Darbinieki"),
)
COMPARISON_NOTE = (
    "Salīdzināti pilni gada pārskati ar vienādu veidu, valūtu un finanšu gada robežām. "
    "Pārskata periods, kurā notikums vēlāk sākas, nav izmantots kā pilns periods pēc notikuma. "
    "Izmaiņas var skaidrot daudzi apstākļi; salīdzinājums nepierāda notikuma ietekmi."
)


def observed_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def event_record(
    kind, identity, title, occurred_on, source_url, snapshot_at, *, project_id=None, roles=()
):
    """Only genuinely dated, already observed records become event options."""
    happened = source_date(occurred_on)
    observed = observed_date(snapshot_at)
    if not happened or not observed or date.fromisoformat(happened) > min(observed, date.today()):
        return None
    return {
        "id": hashlib.sha256(f"{kind}:{identity}:{happened}".encode()).hexdigest()[:24],
        "kind": kind,
        "label": {
            "project_start": "Projekta īstenošanas sākums",
            "project_agreement": "Projekta finansējuma līgums",
            "contract_document_signed": "Līguma dokumenta noslēgšana",
        }[kind],
        "title": clean(title),
        "date": happened,
        "source_url": source_url,
        "snapshot_at": str(snapshot_at),
        "project_id": project_id,
        "roles": sorted(set(roles)),
    }


def contract_identity(company, source_id, data):
    """A document ID is not globally unique across procurements/lots/parties.

    A natural person's code never feeds the (public) event ID, even as a hash input.
    """
    data = without_personal_codes(data)
    fields = [
        clean(data.get(key))
        for key in (
            "Iepirkuma_ID",
            "Iepirkuma_dalas_nr",
            "Pasutitaja_registracijas_numurs",
            "Uzvaretaja_registracijas_numurs",
            "Noslegta_liguma_dok_ID",
        )
    ]
    if all(fields):
        return json.dumps([company, *fields], ensure_ascii=False, separators=(",", ":"))
    return f"{company}:source-occurrence:{source_id}"


def annual_basis(report):
    """A full dated financial year; year numbers alone do not prove duration."""
    try:
        start = date.fromisoformat(report["period_start"])
        end = date.fromisoformat(report["period_end"])
    except (ValueError, TypeError, KeyError):
        return None
    if (end - start).days + 1 not in (365, 366):
        return None
    # Annual periods with different fiscal year boundaries are not compared.
    return (report["type"], report["currency"], start.month, start.day, end.month, end.day)


def report_projection(report):
    result = {
        key: report[key]
        for key in (
            "id",
            "year",
            "period_start",
            "period_end",
            "type",
            "currency",
            "turnover",
            "profit_after_tax",
            "assets",
            "employees",
        )
    }
    result["year"] = int(result["year"])
    return result


def _metric_change(key, label, before, after, currency):
    valid = all(
        isinstance(value, (int, float)) and math.isfinite(value) for value in (before, after)
    )
    delta = after - before if valid else None
    return {
        "key": key,
        "label": label,
        "before": before,
        "after": after,
        "delta": delta,
        # A negative/zero base does not yield an ordinary percentage growth.
        "change_percent": delta / before * 100 if valid and before > 0 else None,
        "unit": "cilvēki" if key == "employees" else currency,
    }


def _nearest_reports(reports, boundary):
    """(gap in days, start of the later report, before, after) around a date, or None."""
    before = [r for r in reports if date.fromisoformat(r["period_end"]) < boundary]
    after = [r for r in reports if date.fromisoformat(r["period_start"]) >= boundary]
    if not before or not after:
        return None
    left = max(before, key=lambda r: (r["period_end"], r["id"]))
    right = min(after, key=lambda r: (r["period_start"], r["id"]))
    gap = (boundary - date.fromisoformat(left["period_end"])).days + (
        date.fromisoformat(right["period_start"]) - boundary
    ).days
    return gap, right["period_start"], left, right


def comparable_pair(reports, split_on, report_type="UGP", currency="EUR"):
    """Nearest full periods entirely before/after a date, on identical basis."""
    boundary = date.fromisoformat(split_on)
    reports_by_basis = defaultdict(list)
    for report in reports:
        basis = annual_basis(report)
        if basis and basis[:2] == (report_type, currency):
            reports_by_basis[basis].append(report)
    pairs = [
        pair
        for same_basis in reports_by_basis.values()
        if (pair := _nearest_reports(same_basis, boundary))
    ]
    if not pairs:
        return None
    _, _, left, right = min(pairs, key=lambda p: (p[0], p[1], p[2]["id"], p[3]["id"]))
    return {
        "before": report_projection(left),
        "after": report_projection(right),
        "metrics": [
            _metric_change(key, label, left[key], right[key], currency) for key, label in METRICS
        ],
        "source_url": REPORT_SOURCE,
        "years_apart": int(right["year"]) - int(left["year"]),
    }


def _latest_comparable_event(reports, events, report_type, currency):
    """(event, comparison): the latest event with usable reports on both sides, else the latest event."""
    newest_first = sorted(events, key=lambda e: (e["date"], e["id"]), reverse=True)
    for event in newest_first:
        pair = comparable_pair(reports, event["date"], report_type, currency)
        if pair:
            return event, pair
    return (newest_first[0] if newest_first else None), None


def _full_years(reports, report_type, currency):
    """Years with a full annual report of this type and currency, newest first."""
    return sorted(
        {
            int(r["year"])
            for r in reports
            if annual_basis(r) and (r["type"], r["currency"]) == (report_type, currency)
        },
        reverse=True,
    )


def choose_comparison(
    reports, events, *, event_id="", reference_year=None, report_type="UGP", currency="EUR"
):
    if event_id and reference_year is not None:
        raise HTTPException(422, "Izvēlies avota notikumu vai atskaites gadu.")
    selected = None
    mode = "source_event"
    if reference_year is not None:
        mode = "reference_year"
        split_on = f"{reference_year:04d}-01-01"
        pair = comparable_pair(reports, split_on, report_type, currency)
    elif event_id:
        selected = next((event for event in events if event["id"] == event_id), None)
        if selected is None:
            raise HTTPException(404, "Notikums šajā avota kopijā nav atrasts.")
        split_on = selected["date"]
        pair = comparable_pair(reports, split_on, report_type, currency)
    else:
        selected, pair = _latest_comparable_event(reports, events, report_type, currency)
        split_on = selected["date"] if selected else None
        if selected is None:
            mode = "awaiting_reference_year"
    return {
        "mode": mode,
        "event": selected,
        "reference_year": reference_year,
        "split_on": split_on,
        "comparison": pair,
        "reference_years": _full_years(reports, report_type, currency),
        "report_type": report_type,
        "currency": currency,
        "note": COMPARISON_NOTE,
        "unavailable_reason": None
        if pair
        else (
            "Izvēlies atskaites gadu, lai salīdzinātu pieejamos pilnos gada pārskatus."
            if selected is None and reference_year is None
            else "Abās pusēs nav pilnu gada pārskatu ar vienādu veidu, valūtu un finanšu gada robežām."
        ),
    }


def _require_company(conn, registration_number):
    company = conn.execute(
        text("SELECT registration_number, name FROM companies WHERE registration_number=:reg"),
        {"reg": registration_number},
    ).first()
    if company is None:
        raise HTTPException(404, "Uzņēmums nav atrasts.")


def _company_reports(conn, registration_number):
    rows = conn.execute(
        text("""SELECT metadata,income,balance,cash_flow FROM financial_reports
            WHERE company_number=:reg"""),
        {"reg": registration_number},
    ).mappings()
    return [financial_view(r) for r in latest_reports([dict(r) for r in rows])]


def _project_events(conn, registration_number):
    """(events, truncated) from the EU projects the company received or partnered in."""
    if not conn.execute(text("SELECT to_regclass('funding_participants')")).scalar():
        return [], False
    rows = (
        conn.execute(
            text("""
                SELECT p.id,p.data,array_agg(DISTINCT f.role ORDER BY f.role) AS roles
                FROM funding_participants f JOIN funding_projects p ON p.id=f.project_id
                WHERE f.company_number=:reg AND f.role IN ('recipient','partner')
                GROUP BY p.id,p.data ORDER BY p.data->>'start' DESC NULLS LAST,p.id LIMIT :limit
            """),
            {"reg": registration_number, "limit": MAX_EVENT_ROWS + 1},
        )
        .mappings()
        .all()
    )
    events = [
        event_record(
            kind,
            row["id"],
            row["data"]["name"],
            row["data"].get(date_field),
            row["data"]["source_url"],
            row["data"]["snapshot_at"],
            project_id=row["id"],
            roles=row["roles"],
        )
        for row in rows[:MAX_EVENT_ROWS]
        for kind, date_field in (
            ("project_start", "start"),
            ("project_agreement", "agreement_signed_on"),
        )
    ]
    return [event for event in events if event], len(rows) > MAX_EVENT_ROWS


def _contract_event(registration_number, row, snapshot_at):
    contract = row["data"]
    source_url = official_url(
        contract.get("Hipersaite_EIS_kura_pieejams_zinojums"), {"eis.gov.lv", "www.eis.gov.lv"}
    )
    return event_record(
        "contract_document_signed",
        contract_identity(registration_number, row["source_id"], contract),
        contract.get("Iepirkuma_nosaukums"),
        contract.get("Liguma_dok_noslegsanas_datums"),
        source_url or PROCUREMENT_SOURCE,
        snapshot_at,
        roles=("buyer" if contract.get("role") == "Pasūtītājs" else "supplier",),
    )


def _contract_events(conn, registration_number, snapshot_at):
    """(events, truncated) from the EIS contract documents the company signed as buyer or supplier."""
    rows = (
        conn.execute(
            text(f"""
            SELECT source_id,data FROM source_records WHERE company_number=:reg AND table_name='eis_contracts'
            AND ((data->>'role'='Pasūtītājs' AND trim(data->>'Pasutitaja_registracijas_numurs')=:reg)
                 OR (data->>'role'='Piegādātājs' AND trim(data->>'Uzvaretaja_registracijas_numurs')=:reg))
            AND nullif(trim(data->>'Liguma_dok_noslegsanas_datums'),'') IS NOT NULL
            ORDER BY {SIGNED_ORDER} DESC NULLS LAST, source_id DESC LIMIT :limit
        """),
            {"reg": registration_number, "limit": MAX_EVENT_ROWS + 1},
        )
        .mappings()
        .all()
    )
    events = [
        _contract_event(registration_number, row, snapshot_at) for row in rows[:MAX_EVENT_ROWS]
    ]
    return [event for event in events if event], len(rows) > MAX_EVENT_ROWS


def _event_menu(events, selected):
    """The newest events for the selector; an older selected event stays listed, first."""
    menu = events[:EVENT_MENU_LIMIT]
    if selected and all(event["id"] != selected["id"] for event in menu):
        return [selected, *menu[: EVENT_MENU_LIMIT - 1]]
    return menu


def load(
    registration_number, *, event_id="", reference_year=None, report_type="UGP", currency="EUR"
):
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '8s'"))
        _require_company(conn, registration_number)
        snapshot = conn.execute(
            text("SELECT observed_at FROM snapshots WHERE id=1")
        ).scalar_one_or_none()
        reports = _company_reports(conn, registration_number)
        project_events, projects_truncated = _project_events(conn, registration_number)
        contract_events, contracts_truncated = _contract_events(conn, registration_number, snapshot)
    distinct_events = {event["id"]: event for event in [*project_events, *contract_events]}
    events = sorted(distinct_events.values(), key=lambda e: (e["date"], e["id"]), reverse=True)
    result = choose_comparison(
        reports,
        events,
        event_id=event_id,
        reference_year=reference_year,
        report_type=report_type,
        currency=currency,
    )
    candidates_truncated = projects_truncated or contracts_truncated
    return {
        **result,
        "company_number": registration_number,
        "events": _event_menu(events, result["event"]),
        "event_menu_limit": EVENT_MENU_LIMIT,
        "events_truncated": len(events) > EVENT_MENU_LIMIT or candidates_truncated,
        "candidate_limit_reached": candidates_truncated,
        "snapshot_at": snapshot.isoformat() if snapshot else None,
    }
