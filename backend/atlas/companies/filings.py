"""One company-year row for discovery, growth filters and rankings."""

from sqlalchemy import text


def sql_number(expression):
    value = f"replace(replace(replace({expression},' ',''),chr(160),''),',','.')"
    return f"CASE WHEN {value} ~ '^[+-]?[0-9]+([.][0-9]+)?$' THEN ({value})::numeric END"


def sql_amount(expression, metadata="metadata"):
    """A statement amount scaled by its declared rounding; unknown scales stay NULL."""
    scale = (
        f"CASE {metadata}->>'rounded_to_nearest' WHEN 'ONES' THEN 1 WHEN 'THOUSANDS' THEN 1000 END"
    )
    return f"(({sql_number(expression)}) * {scale})"


TABLE = "discovery_financials"
ADDITIONAL_METRICS = {
    "profit_after_tax": sql_amount("r.income->>'income_after_income_taxes'", "r.metadata"),
    "assets": sql_amount("r.balance->>'total_assets'", "r.metadata"),
    "equity": sql_amount("r.balance->>'equity'", "r.metadata"),
}
_COLUMNS = ", ".join(f"{expression} AS {name}" for name, expression in ADDITIONAL_METRICS.items())

PROJECTION = f"""WITH filings AS (
    SELECT DISTINCT ON (company_number,year) company_number,year,source_id,metadata,income,balance
    FROM financial_reports
    WHERE coalesce(nullif(metadata->>'source_type',''), CASE
      WHEN metadata->>'source_schema' LIKE '%UKGP%' THEN 'UKGP'
      WHEN metadata->>'source_schema' LIKE '%BNAGP%' THEN 'BNAGP'
      WHEN metadata->>'source_schema' LIKE '%UGP%' THEN 'UGP' END) IN ('UGP','individual')
      AND metadata->>'currency'='EUR'
      AND metadata->>'year_started_on'=year::text||'-01-01'
      AND metadata->>'year_ended_on'=year::text||'-12-31'
    ORDER BY company_number,year,coalesce(metadata->>'created_at','') DESC,
      CASE WHEN source_id ~ '^[0-9]+$' THEN source_id::numeric END DESC NULLS LAST,source_id DESC)
    SELECT company_number,year,source_id,
        {sql_amount("income->>'net_turnover'")} AS turnover,
        {sql_number("metadata->>'employees'")} AS employees,
        {_COLUMNS}
    FROM filings r"""

LEGACY_SOURCE = f"""(SELECT chosen.company_number, chosen.year, chosen.source_id,
        chosen.turnover, chosen.employees, {_COLUMNS}
    FROM discovery_financials chosen
    LEFT JOIN financial_reports r ON r.company_number=chosen.company_number AND r.year=chosen.year
        AND r.source_id=chosen.source_id)"""


def source(conn):
    """Older snapshots project the same columns from the exact selected revision at read time."""
    projected = conn.execute(
        text("""SELECT count(*) FROM pg_attribute
            WHERE attrelid=to_regclass('discovery_financials') AND NOT attisdropped
              AND attname = ANY(:columns)"""),
        {"columns": list(ADDITIONAL_METRICS)},
    ).scalar_one()
    return TABLE if projected == len(ADDITIONAL_METRICS) else LEGACY_SOURCE
