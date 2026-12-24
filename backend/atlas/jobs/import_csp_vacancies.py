"""Import vacancies from the CSP Human Capital database (Centrālā statistikas pārvalde, CC BY 4.0).

python -m atlas.jobs.import_csp_vacancies                     # first run pulls everything, later runs the last few days
python -m atlas.jobs.import_csp_vacancies --max-requests 50   # stop cleanly after 50 requests; the next run resumes
python -m atlas.jobs.import_csp_vacancies --dry-run           # read one page and report what would be stored
python -m atlas.jobs.import_csp_vacancies --full              # start the first pull again from the beginning

The server allows 100 requests per 15 minutes per IP; this client keeps to 90, remembers its requests in
.runtime/csp-vacancies/requests.json, waits when the window is full and backs off on 429 and 5xx. A first
pull is a few hundred pages of 1 000 CSP ids; every page is committed together with its cursor, so an
interrupted run resumes where it stopped. Run it daily afterwards: one completed run appends one
snapshot-log row and the open count per employer.
"""

import argparse
import json
import sys
from collections import Counter

import psycopg

from ..core.db import psycopg_url
from . import csp_vacancies as csp
from .csp_client import CspError, HumanCapitalClient
from .csp_vacancy_parsing import normalise


def dry_run(client, size):
    client.initialize()
    as_of = csp.parse_portals(client.sql(csp.PORTAL_QUERY))
    rows = client.sql(csp.page_query(0, csp.EARLIEST, size))
    stored, reasons, portals = [], Counter(), Counter()
    for row in rows:
        record, reason = normalise(row, as_of)
        if record:
            stored.append(record)
            portals[record["portal"]] += 1
        else:
            reasons[reason] += 1
    return {
        "status": "dry-run",
        "requests": client.requests,
        "portal_as_of": {portal: value.isoformat() for portal, value in as_of.items()},
        "page_rows": len(rows),
        "would_store": len(stored),
        "by_portal": dict(portals),
        "skipped": dict(reasons),
        "sample": stored[:3],
    }


def progress(state):
    print(json.dumps(state), file=sys.stderr, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--dry-run", action="store_true", help="read one page and write nothing")
    parser.add_argument("--full", action="store_true", help="restart the first full pull")
    parser.add_argument("--max-requests", type=int, help="stop cleanly after this many requests")
    parser.add_argument("--page-size", type=int, default=csp.PAGE_SIZE)
    args = parser.parse_args(argv)
    client = HumanCapitalClient()
    try:
        if args.dry_run:
            result = dry_run(client, args.page_size)
        else:
            with psycopg.connect(psycopg_url()) as conn:
                result = csp.run(
                    client,
                    conn,
                    size=args.page_size,
                    max_requests=args.max_requests,
                    full=args.full,
                    progress=progress,
                )
    except (CspError, psycopg.Error, OSError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False, indent=2))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
