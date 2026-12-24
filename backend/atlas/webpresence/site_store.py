"""Where the site-first pass keeps its files, and the active companies it matches against."""

import hashlib

from ..core.db import psycopg_url
from ..core.paths import RUNTIME

ROOT = RUNTIME / "company-web"
OUT = ROOT / "sites-v2"
NATURAL_PERSON_FORMS = {
    "individuālais komersants",
    "individuālais uzņēmums",
    "zemnieku saimniecība",
    "zvejnieku saimniecība",
}


def load_registry():
    import psycopg

    registry = {}
    with psycopg.connect(psycopg_url()) as db:
        rows = db.execute(
            "select registration_number, name, address, coalesce(data->>'type_text', '') "
            "from companies where status = 'active'"
        )
        for number, name, address, form in rows:
            registry[number] = {
                "registration_number": number,
                "name": name,
                "address": address or "",
                "natural_person": form.strip().lower() in NATURAL_PERSON_FORMS,
            }
    return registry


def result_path(host):
    return OUT / "sites" / (hashlib.sha256(host.encode()).hexdigest() + ".json")
