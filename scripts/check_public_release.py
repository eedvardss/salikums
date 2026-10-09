#!/usr/bin/env python3
"""Fail a public-release preflight on missing operator/approval evidence.

No deployment, database access, external requests, or legal approval is made.
Use the same exported environment as the API and frontend deployment.
"""

import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit


def blockers(environment):
    problems = []
    if environment.get("ATLAS_PUBLIC_MODE", "").strip().lower() != "true":
        problems.append("ATLAS_PUBLIC_MODE must be true for a public deployment.")
    if environment.get("ATLAS_PUBLIC_LAUNCH_APPROVED", "").strip().lower() != "true":
        problems.append("ATLAS_PUBLIC_LAUNCH_APPROVED requires a documented operator decision.")
    # Person publication is optional: without it the site runs in company-only mode.
    if environment.get("ATLAS_PERSON_PUBLICATION_APPROVED", "").strip().lower() not in {"", "true", "false"}:
        problems.append("ATLAS_PERSON_PUBLICATION_APPROVED must be true (persons published) or false/unset (company-only).")
    for key in (
        "ATLAS_OPERATOR_NAME",
        "ATLAS_OPERATOR_ADDRESS",
        "ATLAS_OPERATOR_EMAIL",
        "ATLAS_PRIVACY_EMAIL",
    ):
        value = environment.get(key, "").strip()
        if not value or (key.endswith("EMAIL") and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value)):
            problems.append(f"{key} is missing or invalid.")
    review = environment.get("ATLAS_RELEASE_REVIEW_FILE", "")
    if not review or not Path(review).is_file():
        problems.append("ATLAS_RELEASE_REVIEW_FILE must identify the completed release review.")
    try:
        database = urlsplit(environment.get("DATABASE_URL", ""))
        valid_database = (
            database.scheme in {"postgresql", "postgresql+psycopg"}
            and database.hostname
            and database.username
            and database.path.strip("/")
            and (database.port is None or 1 <= database.port <= 65535)
        )
        password = unquote(database.password or "")
    except ValueError:
        valid_database, password = False, ""
    if not valid_database:
        problems.append("DATABASE_URL must identify a PostgreSQL server and database.")
    if not password or password == "atlas-local-dev":
        problems.append("DATABASE_URL needs production credentials distinct from the local defaults.")
    if environment.get("ATLAS_FONT_LICENSED", "").strip().lower() == "true":
        evidence = environment.get("ATLAS_FONT_LICENSE_EVIDENCE", "")
        if not evidence or not Path(evidence).is_file():
            problems.append(
                "Licensed Areal publication needs ATLAS_FONT_LICENSE_EVIDENCE; otherwise use the production Arial fallback."
            )
    return problems


def main():
    problems = blockers(os.environ)
    if problems:
        print("Public release is not ready:")
        for problem in problems:
            print(f"- {problem}")
        return 1
    print("Technical prerequisites recorded. This check does not grant legal clearance or deploy the site.")
    if os.environ.get("ATLAS_PERSON_PUBLICATION_APPROVED", "").strip().lower() != "true":
        print("Company-only mode: natural persons are not published (people, officers, owners, person pages).")
    if os.environ.get("ATLAS_PROFESSIONAL_REUSE_APPROVED", "").strip().lower() != "true":
        print("Professional and combined person-directory publication remains disabled.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
