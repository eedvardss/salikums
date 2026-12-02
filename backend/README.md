# Company Atlas backend

Python 3.11+, PostgreSQL 17 with `pg_trgm`. PostGIS is not used yet: map layers are served from local files under `.runtime/`. `scripts/start-db.sh` enables it only if it happens to be installed.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install --no-deps -e '.[test,mcp]'
export DATABASE_URL='postgresql+psycopg://atlas:atlas-local-dev@127.0.0.1:55432/atlas'
.venv/bin/atlas-import ../.runtime/ur-source/SQLite/ur_data.db
.venv/bin/uvicorn atlas.api:app --host 127.0.0.1 --port 8100
.venv/bin/pytest
ATLAS_INTEGRATION=1 .venv/bin/pytest
```

OpenAPI: `/openapi.json`; interactive docs: `/docs`. Stdio MCP: `.venv/bin/atlas-mcp`. API and MCP use exactly the same service functions. MCP offers four read-only tools; no SQL/write/import operations.

## Storage and publication

The existing SQLite snapshot is read-only migration input, not a runtime dependency. Public snapshot tables:

- `companies`: all register records, original public fields in JSONB, indexed normalized search and registered address code.
- `financial_reports`: source statement metadata and full income/balance/cash-flow records, indexed by registration number/year.
- `source_records`: source-shaped related public rows, indexed by company/table/source occurrence, table/occurrence, exact corporate ownership ID and EIS procurement context. Personal identity numbers, birth dates and contact fields are removed before public storage.
- `snapshots`: counts, acquisition/file timestamps, source URLs, import timestamp and input path.

Read-path indexes are declared once (`atlas.companies.import_ur.INDEXES`, `atlas.persons.identity_store.EVIDENCE_INDEXES`) with stable names. To bring an older import's indexes in line without reimporting, run `.venv/bin/python -m atlas.persons.index`: it creates the named indexes concurrently and drops the unnamed copies earlier imports created.

The importer takes an advisory lock, COPY-streams new staging tables, creates indexes, verifies non-empty essentials, exact report join cardinality and guards against a greater-than-10% unexpected company/report count drop, then replaces the published tables in one transaction. A failure rolls back and leaves the previous snapshot intact. Re-import is the initial schema migration mechanism; retain raw input files outside source control. Production upgrades should introduce numbered schema migrations before independently modifying these tables.

Raw EIS CSV contract documents and CFLA recipient/partner/contractor records are associated by explicit company registration numbers. Individual contract document amounts are not aggregated into income. Funding awards are not treated as paid amounts. CFLA payment rows without recipient IDs are not attached by inference; their project joins are a subsequent importer extension.

The private `atlas_private.person_evidence` table stores only the partial matching
fields needed by the resolver, alongside source occurrence identity, precision implied
by validated field formats, conflict reason and resolver version. PUBLIC schema/table
privileges are revoked. These fields are never joined into public raw records. SQLAlchemy
hides bound parameters in errors; requests use repeatable-read snapshot consistency.
This schema is backend-only; use restricted runtime database roles for production.

For an existing import, backfill **before restarting the updated API**:

```sh
.venv/bin/python -m atlas.persons.identity_store ../.runtime/ur-source/SQLite/ur_data.db
```

The backfill checks the current snapshot path and exact equality of public source
payloads before attaching private evidence, requires complete matching coverage,
and atomically replaces only the private evidence table. All future full snapshot
imports rebuild evidence in the same publication transaction. Failure rolls back.
See [resolution policy and corrections](../docs/person-resolution.md).

## Financial semantics

- NULL stays unknown; zero stays a published zero.
- Monetary scale `THOUSANDS` multiplies by 1,000, once. `ONES` stays unchanged; unknown scales return null normalized amounts and retain raw data.
- Historical LVL stays LVL. No silent cross-currency chart or aggregation is valid.
- Report periods and individual/consolidated/nonprofit types remain distinct.
- For duplicate company/period/type/currency reports, the latest `created_at` wins, with numeric statement-ID tie-breaking. All imported revisions remain stored.
- Employee counts are never scaled. Annual VID taxes are separately converted from thousand EUR. UR and VID employee concepts remain distinct.
- The public overview defaults to newest-first ordering with individual before consolidated reports in the same year. Clients must select a consistent report type/currency for charts.

## Relationship semantics

Company nodes merge only using explicit registration numbers. Person lists, person
pages and graph nodes share an evidence resolver: exact normalized name plus matching
partial code, with conflict checks. Name-only matches remain separate candidates and
are excluded from main counts and graph. Partial codes are not globally unique, and
a corroborated link is not an official identity assertion. Source occurrence IDs and
individual role edges are retained. Reverse corporate ownership remains bounded to
100 connections with an explicit truncation note.

## Current limitations

Data are local snapshots refreshed by the importers; scheduled refresh (`python -m atlas.refresh`, see [refresh runbook](../docs/refresh.md)) runs only sources the owner has approved. Local file timestamps are not official effective dates. Missing risk records do not establish an absence of risk. Some source datasets are incomplete snapshots and financial statement coverage differs by entity. No authentication/rate limiting is provided for a public production deployment yet; serve the development API on loopback. Large company overviews return their full available rows; production row pagination is a future extension.
