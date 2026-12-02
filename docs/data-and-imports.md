# Data sources and imports

Detailed notes on each importer, its source, validation and publication rules. Moved from the README on 11 October 2026; the README now gives the overview.

## Data

The initial importer reads the existing local public-data snapshot into PostgreSQL. The running website does not depend on the legacy PHP application or SQLite database. The bootstrap snapshot is not a live government sync. Source file dates are labelled as local acquisition dates; each profile includes source links and availability notes. Public person identity codes, birth dates and contact fields are excluded from the new published dataset.

Raw income, balance and cash-flow fields are retained, as are report types, periods, currencies and versions. The API chooses the newest filing for each identical period/type/currency. Unknown values remain null. All table creation/publication happens transactionally in the importer; failed publication retains the previous dataset.

## Development and verification

See the [day-by-day development notes](docs/DEVELOPMENT_NOTES.md) for project history, decisions, validation and open follow-ups. Pending work stays in [TODO](docs/TODO.md).

```bash
(cd backend && .venv/bin/pytest)
(cd backend && ATLAS_INTEGRATION=1 .venv/bin/pytest)
(cd apps/web && npm run build)
```

See [backend/README.md](backend/README.md), [architecture](docs/architecture.md) and [API contract](docs/api-contract.md). Python dependencies are locked in `backend/requirements.lock.txt`; frontend dependencies in `apps/web/package-lock.json`.

## MCP

Run `backend/.venv/bin/atlas-mcp` with the same `DATABASE_URL`. Read-only tools use the same service functions as the REST API. This process uses stdio for a local MCP client. It does not expose arbitrary SQL or writes.

The **Personas** navigation opens `/people`: indexed person-name search with company context, pagination and links to cross-company person overviews. REST `GET /api/v1/people` and MCP `search_people` share the same search service. Discovery ignores Latvian accents and name-token order; identity grouping still uses the existing evidence resolver and keeps namesakes separate. Blank queries return no roster. Person search and profile pages are marked `noindex` pending the public-launch privacy review.

## Scope

### Professional registers

**Personas** searches company-role and professional records together in one ranked, paginated result list. The professional sources include seven official BIS feeds: construction specialists and inspectors, energy experts, their published qualifications, employment and status history. Import or refresh them atomically:

```bash
(cd backend && .venv/bin/python -m atlas.persons.professional_importer)
```

The 23 September 2026 import contains 29,730 source profiles, 33,637 qualifications, 94,956 employment records and 63,526 status events. These are source-record counts, not unique-person counts. Separate certificates remain separate; reused certificate numbers with different structured names are split. Source timestamps and links remain attached to each record.

UR person overviews show professional **candidates** only where the accent-preserving full name and an explicit Latvian company registration number agree. These are unconfirmed and excluded from confirmed company counts and graphs. Name-only matches do not qualify. Public profiles exclude personal identity codes, birth dates and private contact details, and remain `noindex` pending launch review.

Further register research: [sources](docs/research/person-sources-expansion.md) and [linkage evidence](docs/research/person-linkage-evidence.md). Discovery or a public directory does not establish bulk-reuse permission or production legal clearance.

### Remaining scope

First slice is company search and detailed company research. Full cross-register person identity resolution, scheduled direct government refreshes, user accounts/alerts and public production deployment are future work. PostGIS is not used yet: map layers are served from local files under `.runtime/`. Docker Compose includes it for later spatial work.

## Additional professional sources

The shared person directory also contains 375 LMB surveyor profiles, 585 certificates with expiry dates and 426 published corporate affiliations. A bounded VID company lookup adapter imports the responsible accountant role; PARAUGFIRMA is the first verified lookup (one profile). This is **not** a nationwide accountant directory. Normal searches use the local snapshot and make no external register requests.

```bash
(cd backend && .venv/bin/python -m atlas.persons.import_professional_sources lmb)
(cd backend && .venv/bin/python -m atlas.persons.import_professional_sources lad)
(cd backend && .venv/bin/python -m atlas.persons.import_professional_sources vid --company 40103900008)
```

Refreshes replace only their own namespace/company; BIS refreshes preserve these sources. Failed, challenged or empty VID lookups preserve the previous snapshot and return an explicit status. A verified removal/correction needs deliberate review; an unavailable source is never treated as proof a role ended. Provider licences are parsed separately and are not published as personal qualifications.

Auditor ingestion remains unavailable because LZRA explicitly excludes register crawling. VI presents Turnstile and no permitted public bulk interface was verified. These sources were not imported or fabricated. See [access details](docs/research/regulated-professional-access.md). The LMB register and VID lookup do not provide an open-data licence; local evaluation is not public-launch legal clearance. Source dates and links remain visible.

The LAD CC0 livestock-specialist feed is also imported: 884 source profiles and 1,344 certificate activities in the evaluated snapshot. Its latest published workbook is dated 11 March 2025; that date is visible in search/profile views and must not be mistaken for today's verification of licence status. The adapter discovers resources through CKAN and validates schema/licence before replacing its own namespace. No company affiliations are inferred from names.

UR person/company roles now distinguish effective dates from registration dates. Nominal-capital percentages are calculated only where all published member holdings reconcile to capital; uncertain cases remain empty. Former company names and reorganizations appear as company history within person associations and do not increase personal relationship counts.

## GEO RĪGA map layers

38 Rīga map layers from the municipality's open data (apkaimes, municipal land, buildings and contracts, plans and red lines, buildings, heating efficiency, noise and more; © GEO RĪGA, CC BY 4.0) are imported into local vector snapshots and served without upstream requests:

```bash
(cd backend && .venv/bin/python -m atlas.maps.georiga.import_layers)          # all layers; --list, --refresh, --allow-drop
```

Each layer is validated (publisher, licence, tables, columns, CRS) and activated only when complete; the previous snapshot is kept. Until it has run the layers report "nav importēti" and the property panel omits the Rīga sections. Inventory and decisions: [research](docs/research/georiga-open-data-2026-10-09.md), [review](docs/review/georiga-layers-2026-10-09.md).

## Licences and registrations

Company profiles show a **Licences** tab when an imported official register lists the company's exact registration number. The first register is PTAC (Patērētāju tiesību aizsardzības centrs): consumer credit providers, debt recovery providers, mortgage credit intermediaries and tourism service providers, all CC0 feeds on data.gov.lv. Import or refresh them atomically:

```bash
(cd backend && .venv/bin/python -m atlas.registers.import_licences ptac)            # download, validate, publish
(cd backend && .venv/bin/python -m atlas.registers.import_licences ptac --dry-run)  # validate only
```

The adapter resolves the current CSV through CKAN `package_show` (the file names carry the export date), checks the PTAC publisher and CC0 licence, requires every expected column and status label, and keeps the raw files, content-addressed by SHA-256, under the ignored `.runtime/licence-sources/ptac/`. All four sources publish together into the shared `licences` / `licence_sources` tables through a transaction-local staging table; a validation error, or a source losing more than half of its published rows (override: `--allow-drop`), keeps the previous snapshot. Every publication is appended to `licence_source_snapshots` (source dates, hashes, row counts). Telephone numbers, e-mail addresses, websites, free-text licence notes and suspension/cancellation reasons are not imported; holders published without a registration number keep their name only. Holders link to companies by exact Latvian registration number only; foreign and unnumbered holders stay stored, unlinked. Status labels and dates are shown as published. A licence is not evidence of misconduct or creditworthiness. Until the import has run, the API reports `available: false` and the tab stays hidden. The command does not schedule refreshes.

## Source expansion

Every refreshable source and its proposed cadence is in [refresh.md](refresh.md) (`python -m atlas.refresh`); nothing is fetched on a schedule until the owner approves it.

Use the [source inventory](docs/research/source-inventory.md) for implemented sources, pending registers and the broader funding/property/service backlog. Refresh its official catalogue metadata with `python3 scripts/catalogue_sources.py`; the output is research metadata, not imported application facts.

No person/company facts or special-case identity overrides may be hardcoded. Facts must be imported or reproducibly derived with provenance. Source/schema configuration and test fixtures are separate from live records. Authenticated UR API integration is deferred.

## Centrs main-app design and review

The accepted Centrs design is now the main `/company/[id]` view: centered hero, compact year/type/currency selectors, full financial reports and Sankey, compact registry records, taxes, people, procurement and funding. Topic URLs are shareable through `?section=...#details`. Industry comparison defaults to the exact NACE class, ten companies, turnover sorting and same-year individual EUR reports; broader industry and similar-size filtering are explicit options. Relationship expansion is bounded at four levels, 120 total nodes and 400 edges, with a persons toggle. The unlimited prototype API has been removed.

Earlier design prototypes were removed from the tree; they remain available in git history before the `cleanup/codebase-refactor` branch.

Company address context resolves the exact UR address code through licensed VZD records, and displays other organisations registered at that exact code. A premises record follows its explicit building parent for a map point; the map action opens an external site only when selected. This is registration/location context, not ownership. Address unavailability is distinct from a valid empty co-location result.

Research and release decisions: [competitor comparison](docs/research/competitor-landscape-2026-09-30.md), [data/feature roadmap](docs/research/data-feature-roadmap-2026-09-30.md), [legal review](docs/research/legal-launch-requirements-2026-09-30.md), [public-release configuration](docs/public-release.md). Draft legal pages are available at `/privacy`, `/terms`, `/cookies` and `/data-corrections`; `/sources` shows source-copy coverage and dates. Actual operator/contact details and legal operational review remain required before public release.

`/procurement` searches the existing EIS snapshot by literal Latvian title, procurement identifier or verified company. Filters apply automatically, stale requests are aborted, buyer/supplier roles are explicit, and pages show twenty occurrences. The evaluated snapshot has 399,851 company/document-role occurrences: these are not unique awards, open calls or actual payments. Amendments retain their document lineage. Counterparties absent from the UR company copy stay unverified, amounts and currencies are not guessed, and direct EIS/IUB links use official-host allowlists. Company contract sections link to a filtered explorer while retaining their original source details. Search finds candidate rows through three indexes (folded title/lot/ID text, buyer and supplier numbers) before applying the full condition; every snapshot import builds them, and `python -m atlas.persons.index` adds them to an existing database.

`/procurement/tenders` lists currently open EIS and IUB procedures (deadline in Latvian time with a day countdown, CPV, buyer, planned value only when published), and the company **Iepirkumi** tab adds the buyer's open tenders, offers received per lot and EIS bidding (participations, contracts won, co-bidders, buyers). Refresh with `python -m atlas.procurement.import_notices`; see the [review](docs/review/procurement-tenders-and-bidding-2026-10-09.md).

The [upgrade overview](docs/research/atlas-upgrade-2026-09-30.md) distinguishes shipped changes from the researched next slices. Local exploration remains usable; public-mode REST/MCP publication requires separate launch/person/professional approvals. `python3 scripts/check_public_release.py` checks recorded release prerequisites without deploying or granting legal clearance.

## Company discovery and funding

`/companies` provides shareable filters for name/registration number, legal address or VID territory, NACE code, turnover, employees, status and reporting year. Sorting and pagination operate on a derived index. Finance filters use the latest individual EUR filing for an exact calendar year; missing values stay unknown. VID industry codes are retained verbatim because the extract does not state their classification revision. No company facts are embedded in the UI.

`/top` ranks companies by turnover, profit after tax, employees, assets or equity for one reporting year, optionally within a NACE prefix and a municipality. Municipality cohorts use the ATVK code VID publishes for the legal address rather than address text; ties share a rank (standard competition ranking) and the page states how many companies lack a comparable report, a NACE code or an ATVK code. See [API contract](docs/api-contract.md#top-rankings).

`/funding` lists imported CFLA projects for the 2014–2020, 2021–2027 and Recovery Fund programmes. Project pages separate awarded EU funding, total costs, published payments and procurement contract records. Company profiles include a lazy-loaded **Finansējums** section and role filters. Existing EIS public-contract sections remain separate. Joins use explicit registration and project numbers. Exact registration-number searches show the matched company's role; involvement as a contractor does not attribute the full project grant to that contractor.

Backfill/refresh from the downloaded snapshot, from the project root:

```bash
backend/.venv/bin/python -m atlas.companies.discovery
backend/.venv/bin/python -m atlas.funding.projects .runtime/ur-source
```

### Base snapshot (`atlas.companies.build_ur_snapshot`)

`python -m atlas.companies.build_ur_snapshot [DIR]` (run from `backend/`, default DIR `.runtime/ur-source`) builds the `ur_data.db` file that `atlas-import` publishes. It lists the datasets of four data.gov.lv publishers (UR, VID, VDAA for EIS, CFLA), picks the files the importer reads by their published names, and stops if a file is missing, published twice or not CC0/CC BY. Download URLs, licences and SHA-256 hashes go to `DIR/sources.json`, which the importer uses for its source list. `--skip-download` rebuilds from the CSVs already in DIR.

Loading keeps the published text. A column is stored as a number only when every value is a plain decimal without a leading zero and its name does not mark an identifier, so registration numbers and codes stay text. Two corrections are applied:

- **Unit flags.** A few annual reports state euros where the figures are in thousands, or the reverse. A report's flag is switched when its turnover sits at least 200 times away from both neighbouring years of the same report type and the other unit brings it within 5 times. A report at either end of its series also needs a same-year report of another type to agree. On the 2026-09-20 files this corrects three reports (40003900001 2025, 40003900017 2018, 40103900004 2018).
- **Quarterly VID tax totals.** VID publishes only the latest quarter. Earlier quarters are copied from the previous `ur_data.db` in DIR (or `--history-from PATH`), so the history grows with every build. A fresh install starts with one quarter.

The base snapshot importer rebuilds the discovery index before committing. Funding publication is atomic and requires all four files (projects, partners, payments, contracts) for all three programmes. Schema errors, invalid amounts, orphan payment/contract references and unexpected coverage drops retain the previous published tables. Funding is a separate import and must be rerun after a company snapshot refresh to refresh its company joins/names. These commands do not download new source files or configure scheduled updates.

The initial funding publication contains 3,887 projects linked to at least one entity in our register snapshot. The importer now also retains public institutions and other organisations that the source identifies by a legal-entity registration number absent from the UR company copy, exactly as published (identifier, name, role) and without profile links; re-running the funding import above publishes them and adds the 269 projects whose identified participants are all such organisations (4,156 projects from the 2026-09-20 files). Parties without an identifier and natural persons are not retained. This is not complete national grant coverage or a directory of open applications. Local file timestamps are acquisition metadata, not proof of government freshness. An update date later than the acquired snapshot is preserved as source metadata, flagged on the project, and excluded from freshness sorting. Payment totals use each source row once, independently of company roles; equal-looking payments are not assumed to be duplicates. Identical contract source rows are deduplicated, but contract amounts are never added to project payments. Contract amounts can describe either a whole contract or the project's share, as labelled.

Validation: `ATLAS_INTEGRATION=1 backend/.venv/bin/pytest backend/tests/test_funding_discovery.py`. These integration checks are read-only and include cross-checking all published project payment totals against payment rows.
