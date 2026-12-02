"""Read-only BIS construction-merchant register data for one company.

Rows come from ``atlas.procurement.import_bis_construction`` (BVKB, CC0-1.0). Turnover and
headcount are the figures the merchant declared for each calendar year; the
subcontracted share is derived from declared building-work volume against the
volume done with the merchant's own forces. Only the number of certified
specialists currently employed is reported, never their names.
"""

import re

from sqlalchemy import text

from ..core.db import engine
from ..core.publication import require_publication
from .activity import source_list

SOURCE_TABLE = "construction_sources"
SOURCE_KEYS = ("bis_builders", "bis_history", "bis_activity")
NOTE = (
    "Būvkomersantu reģistra dati un komersanta paša deklarētie gada rādītāji; apjomi ir bez PVN. "
    "Kopš 2023. gada datos bieži ir tikai kopējie ieņēmumi, un tad detalizētie rādītāji nav publicēti. "
    "Apakšuzņēmējiem nodotā daļa ir aprēķināta kā būvdarbu apjoma starpība starp kopējo un ar saviem "
    "spēkiem veikto. Sertificēto būvspeciālistu skaits ir pašreizējo darba attiecību ieraksti BIS."
)


def _exists(conn, table):
    return bool(conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar())


def overview(conn, registration_number):
    """Register status and class for the profile tab; None when not a registered merchant."""
    if not _exists(conn, "bis_builders"):
        return None
    row = conn.execute(
        text("SELECT status, class FROM bis_builders WHERE registration_number = :reg"), {"reg": registration_number}
    ).mappings().one_or_none()  # fmt: skip
    return dict(row) if row else None


def _share(own, total):
    """Subcontracted part of the building-work volume, or None when it cannot be derived."""
    if not total or own is None:
        return None
    return round(min(1.0, max(0.0, 1 - float(own) / float(total))), 3)


def _number(value):
    return float(value) if value is not None else None


def _year(row):
    works = None
    if row["works_lv"] is not None or row["works_abroad"] is not None:
        works = (row["works_lv"] or 0) + (row["works_abroad"] or 0)
    own = None
    if row["own_works_lv"] is not None or row["own_works_abroad"] is not None:
        own = (row["own_works_lv"] or 0) + (row["own_works_abroad"] or 0)
    return {
        "year": row["year"],
        "submitted_on": row["submitted_on"].isoformat()
        if row["submitted_on"]
        else None,
        "works_lv": _number(row["works_lv"]),
        "works_abroad": _number(row["works_abroad"]),
        "services_lv": _number(row["services_lv"]),
        "services_abroad": _number(row["services_abroad"]),
        "revenue": _number(row["revenue"]),
        "staff": row["staff"],
        "subcontracted_share": _share(own, works),
    }


def company_construction(registration_number):
    require_publication()
    if not re.fullmatch(r"[0-9]{11}", registration_number or ""):
        raise ValueError("Company must be an exact 11-digit registration number")
    params = {"reg": registration_number}
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        if not _exists(conn, "bis_builders"):
            return {"available": False, "registration_number": registration_number}
        register = (
            conn.execute(
                text("SELECT * FROM bis_builders WHERE registration_number = :reg"),
                params,
            )
            .mappings()
            .one_or_none()
        )
        years = conn.execute(
            text("SELECT * FROM bis_builder_activity WHERE registration_number = :reg ORDER BY year DESC LIMIT 10"), params
        ).mappings().all()  # fmt: skip
        specialists = None
        if _exists(conn, "professional_affiliations"):
            specialists = conn.execute(
                text("""SELECT count(DISTINCT a.profile_reference) FROM professional_affiliations a
                    JOIN professional_profiles p ON p.reference = a.profile_reference AND p.kind = 'construction_specialist'
                    WHERE a.employer_registration_number = :reg AND a.ended_on IS NULL"""),
                params,
            ).scalar_one()  # fmt: skip
        sources = source_list(conn, SOURCE_KEYS, SOURCE_TABLE)
    if register is None:
        return {
            "available": True,
            "registration_number": registration_number,
            "register": None,
            "years": [],
        }
    return {
        "available": True,
        "registration_number": registration_number,
        "register": {
            "register_number": register["register_number"],
            "status": register["status"],
            "status_since": register["status_since"].isoformat()
            if register["status_since"]
            else None,
            "registered_on": register["registered_on"].isoformat()
            if register["registered_on"]
            else None,
            "class": register["class"],
            "class_since": register["class_since"].isoformat()
            if register["class_since"]
            else None,
            "areas": register["areas"],
        },
        "years": [_year(r) for r in years],
        "specialists": specialists,
        "sources": sources,
        "note": NOTE,
    }
