"""SQL predicates over the discovery index's exact-calendar individual EUR filings.

Join the already selected filing ID rather than searching arbitrary revisions,
consolidated reports or a previous available year when a calendar year is absent.
"""
SIGNALS = ('profitable_3y', 'turnover_growing', 'employees_growing', 'margin_falling')


def sql_number(expression):
    value = f"replace(replace(replace({expression},' ',''),chr(160),''),',','.')"
    return f"CASE WHEN {value} ~ '^[+-]?[0-9]+([.][0-9]+)?$' THEN ({value})::numeric END"


def sql_profit(report_alias):
    amount = sql_number(f"{report_alias}.income->>'income_after_income_taxes'")
    return f"(({amount}) * CASE {report_alias}.metadata->>'rounded_to_nearest' WHEN 'ONES' THEN 1 WHEN 'THOUSANDS' THEN 1000 END)"


def growth_predicates(profitable_3y=False, turnover_growing=False, employees_growing=False, margin_falling=False):
    flags = dict(zip(SIGNALS, (profitable_3y, turnover_growing, employees_growing, margin_falling)))
    if not all(isinstance(flag, bool) for flag in flags.values()):
        raise ValueError('Growth filters must be booleans')
    if not any(flags.values()):
        return '', []
    joins = ''' LEFT JOIN discovery_financials previous
        ON previous.company_number=c.registration_number AND previous.year=:year-1'''
    conditions = []
    if turnover_growing or margin_falling:
        conditions.append('f.turnover > previous.turnover AND previous.turnover >= 0')
    if employees_growing:
        conditions.append('f.employees > previous.employees AND previous.employees >= 0')
    if profitable_3y or margin_falling:
        joins += ''' LEFT JOIN financial_reports current_report
            ON current_report.company_number=f.company_number AND current_report.year=f.year AND current_report.source_id=f.source_id
            LEFT JOIN financial_reports previous_report
            ON previous_report.company_number=previous.company_number AND previous_report.year=previous.year AND previous_report.source_id=previous.source_id'''
        current_profit, previous_profit = sql_profit('current_report'), sql_profit('previous_report')
    if profitable_3y:
        joins += ''' LEFT JOIN discovery_financials older
            ON older.company_number=c.registration_number AND older.year=:year-2
            LEFT JOIN financial_reports older_report
            ON older_report.company_number=older.company_number AND older_report.year=older.year AND older_report.source_id=older.source_id'''
        conditions.extend([f'{current_profit} > 0', f'{previous_profit} > 0', f"{sql_profit('older_report')} > 0"])
    if margin_falling:
        conditions.append('previous.turnover > 0')
        conditions.append(f'{current_profit} / NULLIF(f.turnover,0) < {previous_profit} / NULLIF(previous.turnover,0)')
    return joins, conditions
