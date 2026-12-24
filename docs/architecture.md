# Architecture decision: first company research slice

Status: implementation, 2026-09-22.

## Choice
Next.js/TypeScript renders public searchable pages and interactive exploration. FastAPI/Python owns all company-data semantics. PostgreSQL is the published data store; PostGIS is the planned spatial extension for later property work (included in Docker Compose, not installed in the native preview). Python import jobs are separate from request serving. One repository, one business service layer, separate runtime processes. No public database access, external LLM dependency, or duplicated financial calculations in MCP.

Why: the product combines indexable entity pages with rich interaction and heterogeneous bulk data processing. Keeping Python import and API semantics together avoids translating financial/source rules between backend languages. Next.js is replaceable through the documented REST contract. A separate graph database and search cluster are not justified for the initial bounded searches and company neighbourhoods.

## First vertical slice
Company name/registration search, legal facts, individual/consolidated financial history, financial charts, full published statement fields, officers, shareholders, beneficial owners, tax information, registered events, available supplemental records and source provenance. Relationship nodes distinguish company identities from individual source occurrences. A name alone never establishes a person's identity across registers.

## Publication
Read existing public-source SQLite snapshots in read-only mode. Treat this as a bootstrap import, not evidence of a live government sync. COPY into staging PostgreSQL tables, validate, atomically publish. Store acquisition dates separately from source-effective dates. Source financials retain nulls, scales, currency, type and reporting period. Originals/restatements remain in storage; selected display versions are deterministic. Existing SQLite/CSV files are never modified.

The specialty tables produced by the legacy builder have weaker transformation provenance than original UR/VID tables. Label imported origin and keep this explicit; replace them with direct, versioned CSV adapters as those source integrations are implemented. Never present import time as source freshness.

## Backend layout
`backend/atlas/` keeps only the app wiring at its top level (`api.py`, `mcp_server.py`, `services.py`, `status_api.py`, `models.py`, `warmup.py`, `refresh.py`, `refresh_sources.py`). Everything else lives in one domain subpackage per job: `core` (database, publication gates, identifiers, paths, fetch identity), `companies`, `addresses`, `webpresence`, `persons`, `procurement`, `funding`, `registers`, `jobs`, `sanctions` and `maps` (with `context`, `vector`, `realestate`, `mobility`, `georiga` and `warm`). Modules import each other relatively; filesystem locations come from `atlas.core.paths`. The full old → new module table is in [module-map.md](module-map.md).

## API and MCP
Versioned REST endpoints and OpenAPI are the website contract. Read-only MCP tools call the same service functions. Neither transport can accept arbitrary SQL or access local files. Query sizes and graph expansion are bounded. Unknown company IDs return 404; unavailable data is null/empty with context, never a fabricated zero.

## UI
Latvian, quiet neutral palette and consistent typography. Search is the main action. Legal facts and latest financial overview stay visible. Deeper details use disclosure; preserve all available information in detail views. Financial charts carry currency/type/period context. Financial values are tabular; negative and missing values remain distinguishable without relying only on colour.

## Runtime
Local PostgreSQL listens on loopback port 55432; FastAPI 8100; the original website 3000 and Darbgalds 3001 (see the [module map](module-map.md)). Database state/logs live under ignored .runtime. Docker Compose is a portable database option. This Mac has an incomplete Docker installation, so a native PostgreSQL runtime is used for the working preview. Use a managed PostgreSQL/PostGIS service and separate background importer for public deployment; live authentication/rate limiting/backups/observability need deployment-specific configuration before public launch.

## Quality gate
Check unit normalization, missing/zero handling, restatement selection and person identity boundaries. Verify search+detail against known source records, malformed IDs, no results, missingfinancials and consolidated reports. Browser pass atdesktop/mobile for overflow, actions, disclosure, navigation and source context. Preserve a reproducible command and explicit scope in README.

## Person overview (2026-09-23)

Person pages are anchored to a public natural-person source occurrence and browse
exact name matches across officers, members and beneficial owners.
The overview labels this uncertainty next to the name. It does not create global
person identities or change the stored company graph. A shared service supplies
REST and MCP, with company-level pagination and explicit source dates. Record
IDs remain provenance keys, not identity keys; no personal codes or birth dates
are introduced into the import or response.

Read-path indexes (including the private person-search trigram index) are declared
once in the importer with stable names and created on staging tables. Existing
installations can run `cd backend && .venv/bin/python -m atlas.persons.index` to bring
their indexes in line concurrently without reimporting the snapshot; it also rebuilds
the private person search-name table in one short transaction. The graph and people list use
`person_ref` to reach the same overview, preferring a structured-name role within
the existing company-local presentation group.
