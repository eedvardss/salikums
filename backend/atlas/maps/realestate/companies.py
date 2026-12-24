"""Registered companies at address points inside the selected cadastral geometry.

No nearest-address matching. Premises inherit only their explicit VZD parent code.
This spatial address association is not ownership or evidence of on-site work.
"""

import json
import math
import re
from datetime import date

from fastapi import HTTPException
from shapely.geometry import Point
from shapely.ops import transform
from sqlalchemy import text

from ...addresses import register as addresses_register
from ...addresses.context import PREMISES_RESOURCE
from ...companies.discovery import ready
from ...core.db import engine
from ...core.publication import require_publication
from ..vector import cadastre as store
from .context import group_objects


def address_codes(db, geometry):
    minx, miny, maxx, maxy = geometry.bounds
    rows = db.execute(
        """SELECT p.code,p.lng,p.lat FROM address_spatial s
        JOIN address_points p ON p.id=s.id WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? LIMIT 2001""",
        (maxx, minx, maxy, miny),
    ).fetchall()
    if len(rows) > 2000:
        raise HTTPException(422, "Izvēlētajā objektā ir pārāk daudz adrešu.")
    # Bounding boxes are only an index filter; holes and neighbouring plots are excluded.
    parents = [code for code, lng, lat in rows if geometry.covers(Point(lng, lat))]
    codes = set(parents)
    for parent in parents:
        children = db.execute(
            # Without ANALYZE stats SQLite picks the primary key and scans the whole resource.
            """SELECT code,data FROM addresses INDEXED BY address_parent
            WHERE resource=? AND json_extract(data,'$.VKUR_CD')=? LIMIT 10001""",
            (PREMISES_RESOURCE, parent),
        ).fetchall()
        if len(children) > 10000:
            raise HTTPException(422, "Adresē ir pārāk daudz telpu grupu.")
        for code, payload in children:
            item = json.loads(payload)
            if (
                str(item.get("VKUR_TIPS")) == "108"
                and str(item.get("TIPS_CD")) == "109"
                and item.get("STATUSS") == "EKS"
                and not item.get("DAT_BEIG")
            ):
                codes.add(code)
    if len(codes) > 20000:
        raise HTTPException(422, "Izvēlētajā objektā ir pārāk daudz adrešu.")
    return sorted(codes), len(parents)


def employee_summary(rows):
    active = [row for row in rows if row["status"] == "active"]
    years = {
        row["year"]
        for row in active
        if row.get("year") is not None and row.get("employees") is not None
    }
    year = max(years) if years else None
    values = [
        float(row["employees"])
        for row in active
        if row.get("year") == year
        and row.get("employees") is not None
        and math.isfinite(float(row["employees"]))
        and float(row["employees"]) >= 0
    ]
    return {
        "year": year,
        "total": sum(values) if values else None,
        "covered": len(values),
        "eligible": len(active),
    }


# Companies registered at the given address codes, with employees of the latest year any of them reported.
_COMPANIES_SQL = """WITH matched AS MATERIALIZED (
            SELECT registration_number,coalesce(nullif(data->>'name_in_quotes',''),name) AS name,status,address
            FROM companies WHERE data->>'addressid'=ANY(:codes) LIMIT 10001
        ), reporting AS (
            SELECT max(f.year) AS year FROM discovery_financials f JOIN matched c ON c.registration_number=f.company_number
            WHERE c.status='active' AND f.year<:current_year AND f.employees>=0
        ) SELECT c.*,f.year,f.employees FROM matched c CROSS JOIN reporting y
          LEFT JOIN discovery_financials f ON f.company_number=c.registration_number AND f.year=y.year
            AND c.status='active' AND f.employees>=0
          ORDER BY (c.status='active') DESC,c.name,c.registration_number"""


def _registered_companies(conn, codes):
    parameters = {"codes": codes, "current_year": date.today().year}
    return [dict(row) for row in conn.execute(text(_COMPANIES_SQL), parameters).mappings()]


def property_companies(kind, reference, offset=0):
    require_publication()
    if kind not in ("parcels", "buildings") or not re.fullmatch(
        r"\d{11}" if kind == "parcels" else r"\d{14}", reference
    ):
        raise HTTPException(422, "Nederīgs kadastra apzīmējums.")
    with store.connect() as db:
        if dict(db.execute("SELECT key,value FROM metadata")).get("complete") != "true":
            raise HTTPException(503, "Kadastra dati vēl tiek sagatavoti.")
        rows = db.execute(
            "SELECT kind,reference,geometry,properties,region FROM features WHERE kind=? AND reference=?",
            (kind, reference),
        ).fetchall()
        if not rows:
            raise HTTPException(404, "Kadastra objekts nav atrasts.")
        geometry = transform(store.TO_WGS84, group_objects(rows)[0]["geometry"])
    try:
        with addresses_register.open_snapshot() as (db, metadata):
            codes, addresses = address_codes(db, geometry)
    except addresses_register.SnapshotUnavailable:
        raise HTTPException(503, "Vietējais adrešu indekss nav pieejams.") from None
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='5s'"))
        observed = ready(conn)
        rows = _registered_companies(conn, codes) if codes else []
    if len(rows) > 10000:
        raise HTTPException(422, "Izvēlētajā objektā ir pārāk daudz uzņēmumu.")
    employees = employee_summary(rows)
    return {
        "kind": kind,
        "reference": reference,
        "total": len(rows),
        "active": sum(r["status"] == "active" for r in rows),
        "items": [
            {**r, "employees": float(r["employees"]) if r["employees"] is not None else None}
            for r in rows[offset : offset + 30]
        ],
        "nextOffset": offset + 30 if offset + 30 < len(rows) else None,
        "employees": employees,
        "addressCount": addresses,
        "match": "address_point_in_geometry",
        "source": {
            "addressesImportedAt": metadata["imported_at"],
            "companiesObservedAt": observed.isoformat() if observed else None,
        },
    }
