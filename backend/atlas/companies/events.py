"""Dated source events and descriptive, same-basis annual report comparisons.

These are observations around a date, never an estimate of a causal effect.
Neither project budgets nor contracts are treated as company income.
"""

import hashlib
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
        import json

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


def comparable_pair(reports, split_on, report_type="UGP", currency="EUR"):
    """Nearest full periods entirely before/after a date, on identical basis."""
    boundary = date.fromisoformat(split_on)
    groups = defaultdict(list)
    for report in reports:
        basis = annual_basis(report)
        if basis and basis[:2] == (report_type, currency):
            groups[basis].append(report)
    pairs = []
    for rows in groups.values():
        before = [r for r in rows if date.fromisoformat(r["period_end"]) < boundary]
        after = [r for r in rows if date.fromisoformat(r["period_start"]) >= boundary]
        if not before or not after:
            continue
        left = max(before, key=lambda r: (r["period_end"], r["id"]))
        right = min(after, key=lambda r: (r["period_start"], r["id"]))
        gap = (boundary - date.fromisoformat(left["period_end"])).days + (
            date.fromisoformat(right["period_start"]) - boundary
        ).days
        pairs.append((gap, right["period_start"], left, right))
    if not pairs:
        return None
    _, _, left, right = min(pairs, key=lambda p: (p[0], p[1], p[2]["id"], p[3]["id"]))
    metrics = []
    for key, label in METRICS:
        a, b = left[key], right[key]
        valid = all(isinstance(value, (int, float)) and math.isfinite(value) for value in (a, b))
        delta = b - a if valid else None
        # A negative/zero base does not yield an ordinary percentage growth.
        percent = delta / a * 100 if valid and a > 0 else None
        metrics.append(
            {
                "key": key,
                "label": label,
                "before": a,
                "after": b,
                "delta": delta,
                "change_percent": percent,
                "unit": "cilvēki" if key == "employees" else currency,
            }
        )
    return {
        "before": report_projection(left),
        "after": report_projection(right),
        "metrics": metrics,
        "source_url": REPORT_SOURCE,
        "years_apart": int(right["year"]) - int(left["year"]),
    }


def choose_comparison(
    reports, events, *, event_id="", reference_year=None, report_type="UGP", currency="EUR"
):
    if event_id and reference_year is not None:
        raise HTTPException(422, "Izvēlies avota notikumu vai atskaites gadu.")
    full_years = sorted(
        {
            int(r["year"])
            for r in reports
            if annual_basis(r) and (r["type"], r["currency"]) == (report_type, currency)
        },
        reverse=True,
    )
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
        # Prefer the latest real event that has usable reports on both sides.
        ordered = sorted(events, key=lambda e: (e["date"], e["id"]), reverse=True)
        for event in ordered:
            pair = comparable_pair(reports, event["date"], report_type, currency)
            if pair:
                selected = event
                break
        else:
            selected = ordered[0] if ordered else None
            pair = None
        split_on = selected["date"] if selected else None
        if selected is None:
            mode = "awaiting_reference_year"
    return {
        "mode": mode,
        "event": selected,
        "reference_year": reference_year,
        "split_on": split_on,
        "comparison": pair,
        "reference_years": full_years,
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


def load(
    registration_number, *, event_id="", reference_year=None, report_type="UGP", currency="EUR"
):
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '8s'"))
        company = (
            conn.execute(
                text(
                    "SELECT registration_number, name FROM companies WHERE registration_number=:reg"
                ),
                {"reg": registration_number},
            )
            .mappings()
            .first()
        )
        if company is None:
            raise HTTPException(404, "Uzņēmums nav atrasts.")
        snapshot = conn.execute(
            text("SELECT observed_at FROM snapshots WHERE id=1")
        ).scalar_one_or_none()
        reports = [
            financial_view(r)
            for r in latest_reports(
                [
                    dict(r)
                    for r in conn.execute(
                        text(
                            """SELECT metadata,income,balance,cash_flow FROM financial_reports
                            WHERE company_number=:reg"""
                        ),
                        {"reg": registration_number},
                    ).mappings()
                ]
            )
        ]
        events = []
        rows = []
        if conn.execute(text("SELECT to_regclass('funding_participants')")).scalar():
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
            for row in rows[:MAX_EVENT_ROWS]:
                project = row["data"]
                for kind, key in (
                    ("project_start", "start"),
                    ("project_agreement", "agreement_signed_on"),
                ):
                    event = event_record(
                        kind,
                        row["id"],
                        project["name"],
                        project.get(key),
                        project["source_url"],
                        project["snapshot_at"],
                        project_id=row["id"],
                        roles=row["roles"],
                    )
                    if event:
                        events.append(event)
        documents = (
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
        for row in documents[:MAX_EVENT_ROWS]:
            data = row["data"]
            source = (
                official_url(
                    data.get("Hipersaite_EIS_kura_pieejams_zinojums"),
                    {"eis.gov.lv", "www.eis.gov.lv"},
                )
                or PROCUREMENT_SOURCE
            )
            identity = contract_identity(registration_number, row["source_id"], data)
            event = event_record(
                "contract_document_signed",
                identity,
                data.get("Iepirkuma_nosaukums"),
                data.get("Liguma_dok_noslegsanas_datums"),
                source,
                snapshot,
                roles=("buyer" if data.get("role") == "Pasūtītājs" else "supplier",),
            )
            if event:
                events.append(event)
    events = sorted(
        {event["id"]: event for event in events}.values(),
        key=lambda e: (e["date"], e["id"]),
        reverse=True,
    )
    result = choose_comparison(
        reports,
        events,
        event_id=event_id,
        reference_year=reference_year,
        report_type=report_type,
        currency=currency,
    )
    menu = events[:EVENT_MENU_LIMIT]
    if result["event"] and all(e["id"] != result["event"]["id"] for e in menu):
        menu = [result["event"], *menu[: EVENT_MENU_LIMIT - 1]]
    candidates_truncated = len(documents) > MAX_EVENT_ROWS or len(rows) > MAX_EVENT_ROWS
    return {
        **result,
        "company_number": registration_number,
        "events": menu,
        "event_menu_limit": EVENT_MENU_LIMIT,
        "events_truncated": len(events) > EVENT_MENU_LIMIT or candidates_truncated,
        "candidate_limit_reached": candidates_truncated,
        "snapshot_at": snapshot.isoformat() if snapshot else None,
    }
