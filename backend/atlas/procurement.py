"""Read-only discovery of imported EIS company/document-role occurrences.

An importer row is associated with one verified register company and one role.
The same procurement document can have several occurrences, including amendments
and the buyer/supplier copies. Counts are never unique awards or money received.
Only counterparties independently present in ``companies`` are exposed. EIS
counterparty names/codes and unrelated source fields are not public projections.
"""
import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from sqlalchemy import text

from .db import engine
from .domain import clean, search_text
from .publication import require_publication

SOURCE_URL = "https://data.gov.lv/dati/dataset/iepirkumu-rezultatu-datu-grupa"
# IUB's PVS and e-form publication hosts, verified against its official system
# guidance and published notices on 2026-09-30. Keep exact hosts, not *.iub.gov.lv.
# https://www.iub.gov.lv/lv/informacijas-sistemas-pvs-eis-ecertis
IUB_PUBLICATION_HOSTS = frozenset({
    "iub.gov.lv", "www.iub.gov.lv", "pvs.iub.gov.lv", "eformsb.pvs.iub.gov.lv",
})
ROLES = {"buyer": "Pasūtītājs", "supplier": "Piegādātājs"}
MAX_LIMIT = 50
MAX_OFFSET = 100_000
STATEMENT_TIMEOUT = "8s"
COVERAGE_NOTE = (
    "Importēti uzņēmuma un līguma dokumenta lomas ieraksti, nevis unikāli līgumi. "
    "Viens dokuments var būt saistīts gan ar pasūtītāju, gan piegādātāju; "
    "grozījumi ir atsevišķi avota ieraksti. Dokumenta summa nav faktiskais maksājums. "
    "Tiek parādīti tikai UR kopijā pārbaudīti uzņēmumi; nepārbaudītas personas, "
    "iestādes un ārvalstu darījuma puses netiek identificētas. "
    "Vietējās kopijas datums neapliecina aktuālo iepirkuma stāvokli."
)


def literal_pattern(value):
    """Latvian-aware literal substring, never a user-supplied LIKE pattern."""
    term = search_text(value)
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def source_date(value):
    value = clean(value)
    if not value:
        return None
    for fmt in ("%d.%m.%Y", "%d.%m.%Y.", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def source_amount(value):
    """Preserve zero and unknown separately; reject malformed/nonfinite amounts."""
    value = clean(value)
    if not value:
        return None
    try:
        amount = Decimal(value.replace("\u00a0", "").replace(" ", "").replace(",", "."))
        if not amount.is_finite() or not math.isfinite(float(amount)):
            return None
        return int(amount) if amount == amount.to_integral_value() else float(amount)
    except (InvalidOperation, ValueError, OverflowError):
        return None


def official_url(value, hosts):
    value = clean(value)
    if not value or len(value) > 2048 or any(ord(c) < 32 for c in value):
        return None
    try:
        parts = urlsplit(value)
        if (
            parts.scheme != "https"
            or parts.hostname not in hosts
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
        ):
            return None
    except ValueError:
        return None
    return value


def _company_reference(row, prefix):
    # These fields come only from verified companies joins, never raw EIS names.
    registration_number = clean(row.get(f"{prefix}_number"))
    name = clean(row.get(f"{prefix}_name"))
    if not registration_number or not re.fullmatch(r"[0-9]{11}", registration_number) or not name:
        return None
    return {"registration_number": registration_number, "name": name}


def present(row):
    """Explicit public projection: do not return source JSON or unknown fields."""
    company = _company_reference(row, "company")
    if company is None:
        raise ValueError("Procurement occurrence lacks its verified company")
    data = row["data"]
    role = next((k for k, v in ROLES.items() if v == clean(data.get("role"))), None)
    if role is None:
        raise ValueError("Procurement occurrence has an unknown role")
    source_id = str(row["source_id"])
    return {
        "id": f"{company['registration_number']}:{source_id}",
        "history_reference": f"{company['registration_number']}:{source_id}",
        "role": role,
        "company": company,
        "buyer": _company_reference(row, "buyer"),
        "supplier": _company_reference(row, "supplier"),
        "title": clean(data.get("Iepirkuma_nosaukums")),
        "procurement_identifier": clean(data.get("Iepirkuma_identifikacijas_numurs")),
        "procurement_id": clean(data.get("Iepirkuma_ID")),
        "lot_number": clean(data.get("Iepirkuma_dalas_nr")),
        "lot_title": clean(data.get("Iepirkuma_dalas_nosaukums")),
        "document_id": clean(data.get("Noslegta_liguma_dok_ID")),
        "related_document_id": clean(data.get("Saistita_liguma_ID")),
        "document_kind": clean(data.get("Liguma_dok_veids")),
        "signed_on": source_date(data.get("Liguma_dok_noslegsanas_datums")),
        "published_on": source_date(data.get("Liguma_dok_publicesanas_datums")),
        "starts_on": source_date(data.get("Liguma_izpilde_no")),
        "ends_on": source_date(data.get("Liguma_izpilde_lidz")),
        "amount": source_amount(data.get("Aktuala_liguma_summa")),
        "currency": clean(data.get("Aktuala_liguma_summas_valuta")),
        "initial_amount": source_amount(data.get("Sakotneja_liguma_summa")),
        "initial_currency": clean(data.get("Sakotneja_liguma_summas_valuta")),
        "source_id": source_id,
        "source_file": clean(data.get("source_file")),
        "source_url": official_url(data.get("Hipersaite_EIS_kura_pieejams_zinojums"), {"eis.gov.lv", "www.eis.gov.lv"}) or SOURCE_URL,
        "iub_url": official_url(data.get("Hipersaite_uz_IUB_publikaciju"), IUB_PUBLICATION_HOSTS),
    }


# CSV clean() strips surrounding whitespace, including tabs. PostgreSQL's
# default btrim removes only ASCII spaces; use the source whitespace explicitly.
_WHITESPACE = r"E' \t\n\r\f' || chr(11) || chr(160)"
_BUYER_NUMBER = f"btrim(r.data->>'Pasutitaja_registracijas_numurs', {_WHITESPACE})"
_SUPPLIER_NUMBER = f"btrim(r.data->>'Uzvaretaja_registracijas_numurs', {_WHITESPACE})"
_SUPPLIER_COUNTRY = f"btrim(r.data->>'Uzvaretaja_valsts', {_WHITESPACE})"
_FROM = f"""
    FROM source_records r
    JOIN companies c ON c.registration_number = r.company_number
    LEFT JOIN companies buyer ON buyer.registration_number = {_BUYER_NUMBER}
    LEFT JOIN companies supplier ON supplier.registration_number = {_SUPPLIER_NUMBER}
        AND coalesce({_SUPPLIER_COUNTRY}, '') IN ('LVA', 'LV', '')
"""
_ASSOCIATION = f"""
    ((r.data->>'role' = 'Pasūtītājs' AND r.company_number = {_BUYER_NUMBER})
    OR (r.data->>'role' = 'Piegādātājs' AND r.company_number = {_SUPPLIER_NUMBER}))
"""
# The local database has C collation: lower() alone leaves uppercase Latvian
# diacritics untouched. Translate both cases before applying ASCII lower().
_SEARCH = r"""
    (c.search_name LIKE :pattern ESCAPE '\'
    OR buyer.search_name LIKE :pattern ESCAPE '\'
    OR supplier.search_name LIKE :pattern ESCAPE '\'
    OR lower(translate(normalize(coalesce(r.data->>'Iepirkuma_nosaukums', ''), NFC), 'ĀČĒĢĪĶĻŅŠŪŽāčēģīķļņšūž', 'ACEGIKLNSUZacegiklnsuz')) LIKE :pattern ESCAPE '\'
    OR lower(translate(normalize(coalesce(r.data->>'Iepirkuma_dalas_nosaukums', ''), NFC), 'ĀČĒĢĪĶĻŅŠŪŽāčēģīķļņšūž', 'ACEGIKLNSUZacegiklnsuz')) LIKE :pattern ESCAPE '\'
    OR lower(translate(normalize(coalesce(r.data->>'Iepirkuma_identifikacijas_numurs', ''), NFC), 'ĀČĒĢĪĶĻŅŠŪŽāčēģīķļņšūž', 'ACEGIKLNSUZacegiklnsuz')) LIKE :pattern ESCAPE '\'
    OR c.registration_number = :exact
    OR buyer.registration_number = :exact
    OR supplier.registration_number = :exact)
"""
_DATE_KEY = """
    CASE
      WHEN r.data->>'Liguma_dok_publicesanas_datums' ~ '^[0-9]{2}\\.[0-9]{2}\\.[0-9]{4}\\.?$'
        THEN substring(r.data->>'Liguma_dok_publicesanas_datums' FROM 7 FOR 4)
          || substring(r.data->>'Liguma_dok_publicesanas_datums' FROM 4 FOR 2)
          || substring(r.data->>'Liguma_dok_publicesanas_datums' FROM 1 FOR 2)
      WHEN r.data->>'Liguma_dok_publicesanas_datums' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
        THEN replace(r.data->>'Liguma_dok_publicesanas_datums', '-', '')
      ELSE NULL
    END
"""
_PAGE_ORDER = "publication_key DESC NULLS LAST, source_id DESC, company_number"


def search(q="", company="", role="all", limit=20, offset=0):
    # Raw imported rows can contain names even though this projection omits them.
    require_publication(person=True)
    q = (q or "").strip()[:200]
    company = (company or "").strip()
    if company and not re.fullmatch(r"[0-9]{11}", company):
        raise ValueError("Company must be an exact 11-digit registration number")
    if role not in ("all", *ROLES):
        raise ValueError("Unknown procurement role")
    limit = max(1, min(int(limit), MAX_LIMIT))
    offset = max(0, min(int(offset), MAX_OFFSET))
    conditions = ["r.table_name = 'eis_contracts'", "c.registration_number ~ '^[0-9]{11}$'", _ASSOCIATION]
    params = {"limit": limit, "offset": offset}
    if company:
        conditions.append("r.company_number = :company")
        params["company"] = company
    if role != "all":
        conditions.append("r.data->>'role' = :role")
        params["role"] = ROLES[role]
    if q:
        conditions.append(_SEARCH)
        params.update(pattern=literal_pattern(q), exact=q)
    where = " WHERE " + " AND ".join(f"({condition})" for condition in conditions)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'"))
        # Match once. The small identity/date projection is shared by the count
        # and the page; only page rows load source JSON and public references.
        # A left join preserves the total even when an offset has no items.
        rows = conn.execute(text("""
            WITH matched AS MATERIALIZED (
                SELECT r.company_number, r.source_id,
        """ + _DATE_KEY + " AS publication_key " + _FROM + where + """
            ), page AS (
                SELECT * FROM matched ORDER BY
        """ + _PAGE_ORDER + f""" LIMIT :limit OFFSET :offset
            )
            SELECT totals.total, r.source_id, r.data,
                c.registration_number AS company_number, coalesce(nullif(c.data->>'name_in_quotes', ''), c.name) AS company_name,
                buyer.registration_number AS buyer_number, coalesce(nullif(buyer.data->>'name_in_quotes', ''), buyer.name) AS buyer_name,
                supplier.registration_number AS supplier_number, coalesce(nullif(supplier.data->>'name_in_quotes', ''), supplier.name) AS supplier_name
            FROM (SELECT count(*) AS total FROM matched) totals
            LEFT JOIN page ON true
            LEFT JOIN source_records r ON r.company_number=page.company_number
                AND r.source_id=page.source_id AND r.table_name='eis_contracts'
            LEFT JOIN companies c ON c.registration_number=r.company_number
            LEFT JOIN companies buyer ON buyer.registration_number={_BUYER_NUMBER}
            LEFT JOIN companies supplier ON supplier.registration_number={_SUPPLIER_NUMBER}
                AND coalesce({_SUPPLIER_COUNTRY}, '') IN ('LVA', 'LV', '')
            ORDER BY page.publication_key DESC NULLS LAST, page.source_id DESC, page.company_number
        """), params).mappings().all()
        observed_at = conn.execute(text("SELECT observed_at FROM snapshots WHERE id=1")).scalar_one_or_none()
        total = rows[0]["total"]
        items = [present(row) for row in rows if row["source_id"] is not None]
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "snapshot_at": observed_at.isoformat() if observed_at else None,
        "source_url": SOURCE_URL,
        "coverage_note": COVERAGE_NOTE,
    }
