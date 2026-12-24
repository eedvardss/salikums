"""Refresh available additional professional sources without replacing BIS.

python -m atlas.persons.import_professional_sources lmb
python -m atlas.persons.import_professional_sources lad
python -m atlas.persons.import_professional_sources vid --company 40103900008
No network requests occur during normal person search or page rendering.
"""

import argparse
import json
import time

import psycopg

from ..core.db import psycopg_url
from .professional_importer import publish_source_snapshot


def refresh_surveyors():
    from .additional_professional_sources import fetch_additional_snapshot

    snapshot = fetch_additional_snapshot(("lmb",))
    if not snapshot["professional_profiles"]:
        return {"status": "unavailable", "diagnostics": snapshot["diagnostics"]}
    with psycopg.connect(psycopg_url()) as conn:
        counts = publish_source_snapshot(conn, snapshot, ("lmb:surveyor:",))
    return {"status": "imported", "counts": counts, "diagnostics": snapshot["diagnostics"]}


def refresh_accountants(numbers):
    from .regulated_professional_sources import (
        corporate_number,
        lookup_company_accountants,
    )

    numbers = list(dict.fromkeys(corporate_number(number) for number in numbers))
    if not 1 <= len(numbers) <= 10:
        raise ValueError("Provide between 1 and 10 explicit company numbers")
    output = []
    for index, number in enumerate(numbers):
        if index:
            time.sleep(3)
        result = lookup_company_accountants(number)
        entry = {"company_registration_number": number, "status": result["status"]}
        if result["status"] == "found":
            with psycopg.connect(psycopg_url()) as conn:
                entry["counts"] = publish_source_snapshot(
                    conn, result["snapshot"], (result["scope_prefix"],)
                )
            entry["status"] = "imported"
        # An unavailable/challenged/empty lookup never clears a previous snapshot.
        output.append(entry)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("lmb", "vid", "lad"))
    parser.add_argument("--company", action="append", default=[])
    args = parser.parse_args()
    if args.source == "vid" and not args.company:
        parser.error("VID requires at least one --company; no bulk crawling is performed")
    if args.source != "vid" and args.company:
        parser.error("--company applies only to VID")
    if args.source == "lad":
        from .livestock_source import PREFIX, fetch_snapshot

        snapshot = fetch_snapshot()
        with psycopg.connect(psycopg_url()) as conn:
            result = {
                "status": "imported",
                "counts": publish_source_snapshot(conn, snapshot, (PREFIX,)),
            }
    else:
        result = refresh_surveyors() if args.source == "lmb" else refresh_accountants(args.company)
    print(json.dumps(result, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
