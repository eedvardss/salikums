"""Overview of CFLA-administered EU funding: programmes, funds, agreement years and largest recipients.

Project budget, EU co-funding and published payments are different measures and are shown side by side,
never added or divided into one another. The 2014–2020 payment feed covers only some projects, so each
programme states how many projects have published payments. Recipients are named only when the UR
company copy has their registration number; public institutions and others are counted together.
Project counts and sums cover only the published projects: those with at least one participant the
source identifies by a legal-entity registration number, not every project of the programme.
"""

import time

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication
from .published_projects import ready

CACHE_SECONDS = 600
_CACHE = {}
PROGRAMS = {"1420": "ES fondi 2014–2020", "2127": "ES fondi 2021–2027", "af": "Atveseļošanas fonds"}
NOTE = (
    "Avots: CFLA atvērtie dati par ES fondu 2014–2020, 2021–2027 un Atveseļošanas fonda projektiem. "
    "Projekta kopējās izmaksas, ES finansējums un publicētie maksājumi ir atšķirīgi rādītāji: tie netiek "
    "saskaitīti vai dalīti. 2014–2020 maksājumu datu kopa aptver tikai daļu projektu. Gads ir līguma "
    "noslēgšanas gads. Finansējuma saņēmēji nosaukti, ja tie ir UR kopijā. Skaitīti tikai projekti, kuros "
    "avots vismaz vienu dalībnieku norāda ar juridiskas personas reģistrācijas numuru, nevis visi "
    "programmas projekti."
)


def _number_sql(key):
    return f"nullif(data->>'{key}', '')::numeric"


def overview():
    require_publication()
    cached = _CACHE.get("all")
    if cached and cached[0] > time.monotonic():
        return cached[1]
    result = _overview()
    _CACHE["all"] = (time.monotonic() + CACHE_SECONDS, result)
    return result


def _program_totals(conn):
    rows = conn.execute(
        text(f"""SELECT program, count(*) AS projects,
                coalesce(sum({_number_sql("eu_funding")}), 0) AS eu_funding,
                coalesce(sum({_number_sql("total_cost")}), 0) AS total_cost,
                coalesce(sum({_number_sql("payments_total")}), 0) AS payments,
                count(*) FILTER (WHERE {_number_sql("payments_total")} IS NOT NULL) AS with_payments,
                count(*) FILTER (WHERE data->>'status' = 'Pabeigts') AS finished
            FROM funding_projects GROUP BY program"""),
    ).mappings()
    return [dict(row) for row in rows]


def _funds_by_program(conn):
    """Each programme's funds, largest EU funding first."""
    rows = conn.execute(
        text(f"""SELECT program, coalesce(nullif(data->>'fund', ''), '—') AS fund, count(*) AS projects,
                coalesce(sum({_number_sql("eu_funding")}), 0) AS eu_funding
            FROM funding_projects GROUP BY 1, 2 ORDER BY 1, 4 DESC"""),
    ).mappings()
    funds = {}
    for row in rows:
        funds.setdefault(row["program"], []).append(
            {
                "fund": row["fund"],
                "projects": row["projects"],
                "eu_funding": round(float(row["eu_funding"]), 2),
            }
        )
    return funds


def _agreement_years(conn):
    """Projects and EU funding per agreement year, split by programme."""
    rows = conn.execute(
        text(f"""SELECT extract(year FROM (data->>'agreement_signed_on')::date)::int AS year, program,
                count(*) AS projects, coalesce(sum({_number_sql("eu_funding")}), 0) AS eu_funding
            FROM funding_projects WHERE data->>'agreement_signed_on' ~ '^[0-9]{{4}}-'
            GROUP BY 1, 2 ORDER BY 1, 2"""),
    ).mappings()
    years = {}
    for row in rows:
        year = years.setdefault(
            row["year"], {"year": row["year"], "projects": 0, "eu_funding": 0.0, "programs": {}}
        )
        year["projects"] += row["projects"]
        year["eu_funding"] += float(row["eu_funding"])
        year["programs"][row["program"]] = round(float(row["eu_funding"]), 2)
    return [
        {**year, "eu_funding": round(year["eu_funding"], 2)} for _, year in sorted(years.items())
    ]


def _largest_recipients(conn, total_eu):
    rows = conn.execute(
        text(f"""SELECT p.data->'recipient'->>'registration_number' AS registration_number,
                {public_name_sql("c")} AS name, count(*) AS projects,
                coalesce(sum(nullif(p.data->>'eu_funding', '')::numeric), 0) AS eu_funding
            FROM funding_projects p
            JOIN companies c ON c.registration_number = p.data->'recipient'->>'registration_number'
            GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 12"""),
    ).mappings()
    return [
        {
            **row,
            "eu_funding": round(float(row["eu_funding"]), 2),
            "share": round(float(row["eu_funding"]) / total_eu, 3) if total_eu else None,
        }
        for row in rows
    ]


def _program_view(row, funds):
    return {
        "program": row["program"],
        "label": PROGRAMS.get(row["program"], row["program"]),
        "projects": row["projects"],
        "finished": row["finished"],
        "eu_funding": round(float(row["eu_funding"]), 2),
        "total_cost": round(float(row["total_cost"]), 2),
        "payments": round(float(row["payments"]), 2),
        "with_payments": row["with_payments"],
        "funds": funds.get(row["program"], []),
    }


def _program_position(program):
    """Known programmes in PROGRAMS order, any other after them."""
    return list(PROGRAMS).index(program) if program in PROGRAMS else len(PROGRAMS)


def _overview():
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        ready(conn)
        programs = _program_totals(conn)
        total_eu = sum(float(p["eu_funding"]) for p in programs)
        funds = _funds_by_program(conn)
        years = _agreement_years(conn)
        recipients = _largest_recipients(conn, total_eu)
    programs.sort(key=lambda p: _program_position(p["program"]))
    return {
        "available": True,
        "programs": [_program_view(row, funds) for row in programs],
        "years": years,
        "recipients": recipients,
        "eu_funding": round(total_eu, 2),
        "note": NOTE,
    }
