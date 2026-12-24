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
from .projects import ready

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

_NUM = "nullif(data->>'{key}', '')::numeric"


def _num(key):
    return _NUM.format(key=key)


def overview():
    require_publication()
    cached = _CACHE.get("all")
    if cached and cached[0] > time.monotonic():
        return cached[1]
    result = _overview()
    _CACHE["all"] = (time.monotonic() + CACHE_SECONDS, result)
    return result


def _overview():
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        ready(conn)
        programs = [
            dict(row)
            for row in conn.execute(
                text(f"""SELECT program, count(*) AS projects,
                        coalesce(sum({_num("eu_funding")}), 0) AS eu_funding,
                        coalesce(sum({_num("total_cost")}), 0) AS total_cost,
                        coalesce(sum({_num("payments_total")}), 0) AS payments,
                        count(*) FILTER (WHERE {_num("payments_total")} IS NOT NULL) AS with_payments,
                        count(*) FILTER (WHERE data->>'status' = 'Pabeigts') AS finished
                    FROM funding_projects GROUP BY program"""),
            ).mappings()
        ]
        funds = [
            dict(row)
            for row in conn.execute(
                text(f"""SELECT program, coalesce(nullif(data->>'fund', ''), '—') AS fund, count(*) AS projects,
                        coalesce(sum({_num("eu_funding")}), 0) AS eu_funding
                    FROM funding_projects GROUP BY 1, 2 ORDER BY 1, 4 DESC"""),
            ).mappings()
        ]
        years = [
            dict(row)
            for row in conn.execute(
                text(f"""SELECT extract(year FROM (data->>'agreement_signed_on')::date)::int AS year, program,
                        count(*) AS projects, coalesce(sum({_num("eu_funding")}), 0) AS eu_funding
                    FROM funding_projects WHERE data->>'agreement_signed_on' ~ '^[0-9]{{4}}-'
                    GROUP BY 1, 2 ORDER BY 1, 2"""),
            ).mappings()
        ]
        recipients = [
            dict(row)
            for row in conn.execute(
                text(f"""SELECT p.data->'recipient'->>'registration_number' AS registration_number,
                        {public_name_sql("c")} AS name, count(*) AS projects,
                        coalesce(sum(nullif(p.data->>'eu_funding', '')::numeric), 0) AS eu_funding
                    FROM funding_projects p
                    JOIN companies c ON c.registration_number = p.data->'recipient'->>'registration_number'
                    GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 12"""),
            ).mappings()
        ]
    total_eu = sum(float(p["eu_funding"]) for p in programs)
    by_program = {key: [] for key in PROGRAMS}
    for fund in funds:
        by_program.setdefault(fund["program"], []).append(
            {
                "fund": fund["fund"],
                "projects": fund["projects"],
                "eu_funding": round(float(fund["eu_funding"]), 2),
            }
        )
    year_rows = {}
    for row in years:
        entry = year_rows.setdefault(
            row["year"], {"year": row["year"], "projects": 0, "eu_funding": 0.0, "programs": {}}
        )
        entry["projects"] += row["projects"]
        entry["eu_funding"] += float(row["eu_funding"])
        entry["programs"][row["program"]] = round(float(row["eu_funding"]), 2)
    return {
        "available": True,
        "programs": [
            {
                "program": p["program"],
                "label": PROGRAMS.get(p["program"], p["program"]),
                "projects": p["projects"],
                "finished": p["finished"],
                "eu_funding": round(float(p["eu_funding"]), 2),
                "total_cost": round(float(p["total_cost"]), 2),
                "payments": round(float(p["payments"]), 2),
                "with_payments": p["with_payments"],
                "funds": by_program.get(p["program"], []),
            }
            for p in sorted(
                programs,
                key=lambda p: list(PROGRAMS).index(p["program"]) if p["program"] in PROGRAMS else 9,
            )
        ],
        "years": [
            {**v, "eu_funding": round(v["eu_funding"], 2)} for _, v in sorted(year_rows.items())
        ],
        "recipients": [
            {
                **r,
                "eu_funding": round(float(r["eu_funding"]), 2),
                "share": round(float(r["eu_funding"]) / total_eu, 3) if total_eu else None,
            }
            for r in recipients
        ],
        "eu_funding": round(total_eu, 2),
        "note": NOTE,
    }
