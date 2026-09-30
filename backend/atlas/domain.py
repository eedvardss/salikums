"""Pure domain transformations; no missing-value-to-zero coercion."""
from decimal import Decimal, InvalidOperation
import unicodedata

PRIVATE_FIELDS = {"birth_date", "latvian_identity_number_masked", "latvian_identity_number", "personal_code", "phone", "email", "higherAuthorityEmail"}

def public_record(row):
    return {k: v for k, v in row.items() if k not in PRIVATE_FIELDS and not any(token in k.lower() for token in ("identity_number", "birth_date", "personal_code", "email", "epasts", "phone", "talrun"))}

def clean(value):
    if value is None: return None
    value = str(value).strip()
    return value or None

def search_text(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value or "") if not unicodedata.combining(c)).casefold()

def number(value, multiplier=1):
    if value is None or (isinstance(value, str) and not value.strip()): return None
    try:
        result = Decimal(str(value).replace("\u00a0", "").replace(" ", "").replace(",", ".")) * Decimal(multiplier)
        if not result.is_finite(): return None
        return int(result) if result == result.to_integral_value() else float(result)
    except (InvalidOperation, ValueError): return None

def report_type(row):
    explicit = clean(row.get("source_type"))
    if explicit: return explicit
    schema = row.get("source_schema") or ""
    if "UKGP" in schema: return "UKGP"
    if "BNAGP" in schema: return "BNAGP"
    if "UGP" in schema: return "UGP"
    return "UNKNOWN"

def latest_reports(reports):
    """Retain distinct periods/types/currencies. Select latest filed revision per key."""
    selected = {}
    for report in reports:
        m = report["metadata"]
        key = (m.get("year"), m.get("year_started_on"), m.get("year_ended_on"), report_type(m), m.get("currency"))
        current = selected.get(key)
        version = (m.get("created_at") or "", int(m.get("id") or 0))
        if current is None or version > (current["metadata"].get("created_at") or "", int(current["metadata"].get("id") or 0)):
            selected[key] = report
    def order(r):
        m=r["metadata"]
        end="".join(c for c in (m.get("year_ended_on") or "") if c.isdigit())
        return (-int(m.get("year") or 0), report_type(m)=="UKGP", -int(end or 0))
    return sorted(selected.values(),key=order)

def financial_view(report):
    m, income, balance, cash = (report.get(k) or {} for k in ("metadata", "income", "balance", "cash_flow"))
    # Unknown scales are not guessed; values remain available in raw metadata.
    scale = {"ONES": 1, "THOUSANDS": 1000}.get(m.get("rounded_to_nearest"))
    def money(row, key): return number(row.get(key), scale) if scale else None
    current, non_current = money(balance, "current_liabilities"), money(balance, "non_current_liabilities")
    total_equities, equity = money(balance, "total_equities"), money(balance, "equity")
    provisions = money(balance, "provisions")
    liabilities = total_equities - equity if total_equities is not None and equity is not None else (current + non_current + provisions if all(v is not None for v in (current, non_current, provisions)) else None)
    cfo = money(cash, "cfo_dm_net_operating_cash_flow")
    if cfo is None: cfo = money(cash, "cfo_im_net_operating_cash_flow")
    return {
        "id": str(m["id"]), "year": m["year"], "period_start": m.get("year_started_on"), "period_end": m.get("year_ended_on"),
        "type": report_type(m), "currency": m.get("currency") or "UNKNOWN", "turnover": money(income, "net_turnover"),
        "profit": money(income, "net_income"),
        "profit_after_tax": money(income, "income_after_income_taxes"),
        "extraordinary_dividends": money(income, "extra_dividends"), "assets": money(balance, "total_assets"), "equity": money(balance, "equity"),
        "employees": number(m.get("employees")), "cash": money(balance, "cash"), "current_assets": money(balance, "total_current_assets"),
        "current_liabilities": current, "liabilities": liabilities,
        "operating_cash_flow": cfo, "investing_cash_flow": money(cash, "cfi_net_investing_cash_flow"),
        "financing_cash_flow": money(cash, "cff_net_financing_cash_flow"), "source": "UR gada pārskati",
        "raw": {"metadata": m, "income": income, "balance": balance, "cash_flow": cash},
    }

def person_node_id(table, company_number, record):
    # UR row IDs identify occurrences, not proven global identities.
    return f"person:{table}:{company_number}:{record['id']}"
