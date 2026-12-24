"""SQL predicates over the discovery index's exact-calendar individual EUR filings.

Join the already selected filing ID rather than searching arbitrary revisions,
consolidated reports or a previous available year when a calendar year is absent.
"""

from . import filings

SIGNALS = ("profitable_3y", "turnover_growing", "employees_growing", "margin_falling")


def _filing(source, alias, year_offset):
    return f""" JOIN {source} {alias}
        ON {alias}.company_number=c.registration_number AND {alias}.year=:year-{year_offset}"""


def growth_predicates(
    profitable_3y=False,
    turnover_growing=False,
    employees_growing=False,
    margin_falling=False,
    *,
    source=filings.TABLE,
):
    flags = (profitable_3y, turnover_growing, employees_growing, margin_falling)
    if not all(isinstance(flag, bool) for flag in flags):
        raise ValueError("Growth filters must be booleans")
    if not any(flags):
        return "", []
    joins = _filing(source, "previous", 1)
    conditions = []
    if turnover_growing or margin_falling:
        conditions.append("f.turnover > previous.turnover AND previous.turnover >= 0")
    if employees_growing:
        conditions.append("f.employees > previous.employees AND previous.employees >= 0")
    if profitable_3y:
        joins += _filing(source, "older", 2)
        conditions.extend(f"{alias}.profit_after_tax > 0" for alias in ("f", "previous", "older"))
    if margin_falling:
        conditions.append("previous.turnover > 0")
        conditions.append(
            "f.profit_after_tax / NULLIF(f.turnover,0) < previous.profit_after_tax / NULLIF(previous.turnover,0)"
        )
    return joins, conditions


def _fact(condition):
    return f"""EXISTS (SELECT 1 FROM register_facts r
        WHERE r.company_number=c.registration_number AND r.in_latest AND {condition})"""


# Official register flags: (label, table it needs, predicate). Facts are joined by exact number.
REGISTER_FLAGS = {
    "min_wage": (
        "VID: darbinieku vidējā alga ≤ minimālā",
        "register_facts",
        _fact("r.family='min_wage'"),
    ),
    "ptac_blacklist": ("PTAC melnajā sarakstā", "register_facts", _fact("r.family='blacklist'")),
    "ptac_decision": (
        "PTAC lēmums vai apņemšanās",
        "register_facts",
        _fact("r.family IN ('decisions','commitments')"),
    ),
    "public_benefit": (
        "Sabiedriskā labuma organizācija",
        "register_facts",
        _fact("r.family='public_benefit' AND r.status='active'"),
    ),
    "interest_representative": (
        "Interešu pārstāvju sarakstā",
        "register_facts",
        _fact("r.family='interest_representatives'"),
    ),
    "excise": (
        "Spēkā esoša akcīzes preču atļauja",
        "licences",
        """EXISTS (SELECT 1 FROM licences l WHERE l.holder_country='LV'
        AND l.holder_identifier=c.registration_number AND l.source_key='vid:excise' AND l.status='active')""",
    ),
    # NVA open data and the CSP vacancy database; either importer creates both tables.
    "open_vacancies": (
        "Ir atvērtas vakances",
        "csp_vacancies",
        """(EXISTS (SELECT 1 FROM vacancies v WHERE v.company_number=c.registration_number AND v.in_latest
        AND (v.valid_until IS NULL OR v.valid_until >= (now() AT TIME ZONE 'Europe/Riga')::date))
        OR EXISTS (SELECT 1 FROM csp_vacancies v WHERE v.company_number=c.registration_number AND v.in_latest
        AND NOT v.intermediated AND (v.valid_until IS NULL OR v.valid_until >= (now() AT TIME ZONE 'Europe/Riga')::date)))""",
    ),
}


def register_flag_predicate(flag):
    """(predicate, required table) for one official register flag; ('', None) for none."""
    if not flag:
        return "", None
    if flag not in REGISTER_FLAGS:
        raise ValueError("Unknown register flag")
    _, table, predicate = REGISTER_FLAGS[flag]
    return predicate, table
