# Atlas redesign: publish evidence once, read by question

Design proposal, 2026-12-11; file names under "Today" describe the code at that date. **Start with safe publication, then split the
company profile into independently readable sections.** A faster query is of
limited use if it runs against an incomplete import. A faster profile needs
to avoid loading unopened sections, not just run the same queries in parallel.
Only [the filing and discovery slice](#already-built) is implemented here.
All new tables, routes, cache rules, targets and estimates below are proposals.

## Reading guide

- [System design](#system-design) defines what every reader and publisher can rely on.
- [Delivery order](#delivery-order) gives the critical path and release gates.
- [Platform](#platform) covers acquisition, scheduling, publication, API and search.
- [Research domains](#research-domains) covers company, person, address and related evidence.
- [Spatial platform](#spatial-platform) covers the different map workloads.
- [Web application](#web-application) covers rendering, navigation and map interaction.
- [Already built](#already-built) includes the measured wins, neutral cases and rejected plan.

Unless prefixed with `apps/web/` or `scripts/`, Python paths are relative to
`backend/atlas/`. See the [module map](module-map.md), [architecture](architecture.md)
and [current API](api-contract.md) for today's boundaries, not the proposed ones.

## System design

Keep one modular application, with **different processes for different costs**.
An HTTP or MCP request reads local data. An importer can spend minutes parsing
a release. A tile worker can spend CPU encoding geometry without occupying a
database connection or an API worker. Deploy and scale these pools separately;
do not introduce a network hop per domain. PostgreSQL owns relational facts,
joins, access-controlled data and active version pointers. Keep spatial files,
SQLite indexes and encoded tiles where local random access already works.
Moving all geometry into a new database or duplicating all text in a search
cluster would add another publication and deletion protocol before a measured need.

### Data ownership

| Record | Key and contents | Owner and lifetime |
| --- | --- | --- |
| Source revision | Source, upstream key, revision digest; effective interval, retrieved time, licence, restricted evidence locator | Source adapter; retain only as permitted, including corrections and erasure |
| Build | Domain, input revision set, parser and rule versions, schema version; attempt, checks, bytes, duration | Publisher; repeated successful inputs reuse the output, failed attempts remain auditable |
| Generation | Immutable build output ID, typed partitions or file checksums, exact dependency IDs, coverage and as-of date | Domain; keep active and rollback generations while permitted |
| Active release | Cohort, generation ID, sequence, activation time | One transactional pointer per consistency group, not one global nightly switch |
| Live restrictions | Current suppression records, rights and approval state, monotonic invalidation epoch | Policy owner; never restored from an old generation |

A domain owns its parser, typed facts, matching rules, projections and query
functions. It exports a small public result type and, where needed, a summary
keyed by company and generation. It does not expose its staging tables to
other domains. Share infrastructure for copying, checks, leases and telemetry,
not a universal fact/value schema or a single confidence score. A shared
address, an explicit contract party and a similar name are different claims.

### One request, one compatible set of inputs

1. Validate the route, permissions, bounds and named filters. Resolve only the
   required active pointers in one read transaction. A **release vector** is
   that set of IDs, including dependencies, not a timestamp guessed from files.
2. Example: discovery binds the company index, selected filings and wages from
   one build. A register filter uses a summary built for that company's key
   space. If an incompatible summary is the only one available, keep the old
   compatible set or report the feature unavailable; never silently drop the
   filter. An unrelated imagery update does not invalidate discovery.
3. Use indexed page queries, then batch enrich only returned keys. Preserve
   exact counts where promised. A CSV streams the same selection in the same
   order with bounded buffers and cancellation. Limit simultaneous long reads;
   otherwise a few exports can monopolize the pool and pin old row versions.
4. Apply current disclosure rules before serializing. A repeatable-read snapshot
   is **not** a revocation mechanism. Check the live policy epoch outside that
   snapshot before delivery and between restricted stream chunks; abort and
   retry or refuse if it changed or cannot be verified. Never rely on a client
   flag, a stale worker or a cached negative suppression lookup.
5. Cache only explicitly eligible public results. Key by representation version,
   normalized query, relevant generations, locale and applicable policy version.
   Bound by bytes and time; coalesce identical misses. TTL limits storage, not
   correctness. Restricted or personal responses stay `no-store` across API,
   Next.js and proxies. Never put sensitive searches into shared cache keys.

Keep v1 field names, status codes, sorting, nulls, offsets, CSV columns and MCP
semantics. For **new** section APIs use typed values plus `as_of`, opaque
`release`, source references, availability and an optional next cursor. Distinguish
an available empty list from an unavailable feed; an unknown number from zero;
and a possible match from verified linkage. Do not reveal suppressed membership
through counts, errors or metadata. Bind cursors to filters, stable tie-breaker
and release; on expiry require a restart rather than mixing pages. Document and
test any future public change in [the contract](api-contract.md) before rollout.

## Delivery order

Effort below is **engineering days per independently releasable step**, including
tests and rollback, not elapsed dates or promises. P0 protects publication and
privacy, P1 reduces repeated request work, P2 depends on measured use. Within
each area ship left to right. A shadow build or comparison is useful on its
own: it produces diagnostics without changing the route. No stage requires a
simultaneous web and backend cutover.

| Order | First deliverable | Proceed when |
| --- | --- | --- |
| 1 · P0 | Baseline per-route SQL count, pool wait, bytes, p50/p95, worker RSS and build/lock times; synthetic privacy fixtures (3–5d) | Existing contracts replay; metrics contain no names, input text, precise coordinates or identifiers |
| 2 · P0 | Run ledger and pre-activation checks on one company build; test live restrictions and adapters independently | Failed, partial and concurrent builds cannot displace good reads or restore a suppressed person |
| 3 · P1 | Pin the request scope, publish company summaries, serve one section, then opt the web page in | Initial query count is independent of unopened topics; v1 and MCP parity hold |
| 4 · P1 | Move high-cost domain reads and spatial caches one at a time | Paired outputs match or differences are reviewed; measure cost including refresh and disk |
| 5 · P2 | Optimize the remaining long tail, then retire fallbacks | Supported readers understand the schema, rollback window has elapsed and fallback use is zero |

For every migration use rerunnable setup, backfill beside the current model,
compare on identical inputs, enable one reader behind a reversible switch and
only later remove old storage. Test corrections, missing sources, ties, expired
rights, worker restarts and concurrent requests during activation. Replay cold
and warm traffic separately with mixed pages, exports and refreshes. Proposed
gate: no unexplained response differences, no privacy failures, and investigate
any repeated p95 regression over 10% at fixed concurrency. Track ingestion
duration, peak disk, cache hit rate and CPU alongside latency. A faster endpoint
that misses its refresh window is not a successful migration.

## Platform

### Source acquisition and publication

**Today.** `companies/build_ur_snapshot.py` matches datasets, checks licences,
builds SQLite, preserves quarter history and repairs unit flags.
`companies/import_ur.py` reads that snapshot and side files, copies and verifies
rows, stages identity, swaps tables, analyzes and rebuilds discovery before
commit. This already protects readers from a partial transaction, but expensive
work after the swap extends the lock window. A corrected number is hard to
explain if the transformation and the input cannot be replayed together.

**Design.** Keep [source-specific checks](data-and-imports.md). Land a validated
input bundle with digests for every side file, licence decision, source dates
and parser version. Record transformations as rule, evidence reference and
normalized value, including unresolved scale. Build indexed, analyzed partitions
under a new ID outside the activation lock. Validate unique keys, foreign keys,
coverage deltas, units, representative queries and disclosure rules. Under a
short lock verify expected predecessor and dependency IDs, then update the
pointer and append an invalidation event in one transaction. Reject stale builds.
Readers and source pages expose the activated date, not the last attempted run.
This buys predictable reads and replay at the cost of temporary double storage.

**Ship:** P0 record input manifests alongside current imports (3–5d) → P0 build
and compare staged company indexes before swapping (5–8d) → P1 activate by ID
and switch caches, retaining the old reader (5–8d).

### Refresh orchestration and recovery

**Today.** `refresh_sources.py` lists ordered dependencies; `refresh.py` skips
dependents on same-run failures and manages cadence, retries, timeouts and local
run records. The generic shrink warning below 80% follows a successful command,
which may already have published. Source-specific prechecks help, but running a
subset does not by itself prove the omitted inputs are fresh or compatible.

**Design.** Convert the [refresh registry](refresh.md) into a dependency graph.
Each job declares input ages, required approvals, resource class, check policy
and output cohort. Persist attempts and leased stages (`acquire`, `build`,
`validate`, `activate`) with heartbeat and fencing token. Retry transient failures
with backoff; quarantine suspect shrinkage before activation pending review.
Allow intentional deletions through explicit review, never delay mandatory
suppression. A manual subset pins acceptable prior dependencies or stops. Keep
operator approvals explicit. Run independent feeds concurrently within CPU,
source-rate, disk and database budgets. Report last success and staleness to
readers; never cache a failed run as a new empty feed.

For files, finalize and checksum immutable paths on serving hosts **before**
activation. Readers open by ID and hold a lease, not a mutable symlink. A crash
before activation leaves collectable output; after activation, replay the event
from the ledger. Roll back to a compatible permitted ID, recheck current rights,
then collect unreferenced files after leases and retention expire. More scheduler
state replaces implicit ordering and eliminates redundant rebuilds on retries.

**Ship:** P0 add durable attempt/check reporting (3–5d) → P0 split one command
at the validation barrier and simulate a crash (4–7d) → P1 enable leased parallel
jobs and safe cleanup per migrated cohort (5–9d).

### HTTP, service composition and MCP

**Today.** `api.py` mixes ordered router registration, inline handlers and
lifespan warmup. `warmup.py` repeats work per worker. `services.py` combines SQL
and response assembly; `mcp_server.py` reuses services. `models.py` allows extra
fields on `PublicModel`, so a response model alone is not a strict disclosure
boundary. `core/db.py` permits eight pooled plus eight overflow connections per
engine. Parallelizing every subquery would compound that limit across processes.

**Design.** Keep `api.py` as the composition root. Each domain supplies a router,
input type, use case, SQL reader and explicit public serializer. Pass a request
scope with policy, release vector, connection and deadline, not a global session.
HTTP, CSV and MCP translate the same result and errors; no adapter calls another
over HTTP. Inventory intentional extensions before replacing permissive output
with allowlists. Centralize `core/publication.py` enforcement, including
`ATLAS_PUBLIC_MODE`, `ATLAS_PUBLIC_LAUNCH_APPROVED`, `ATLAS_PERSON_PUBLICATION_APPROVED`
and `ATLAS_PROFESSIONAL_REUSE_APPROVED`. Retain `scripts/check_public_release.py`.
Warm safe popular outputs once per activated generation, not every route at boot.
This reduces startup bursts and makes exposure review local, at the price of
explicit mapping and invalidation. Budget total connections across all pools.

**Ship:** P0 freeze route precedence, approval/error matrix and response fields
(3–5d) → P1 move one use case behind HTTP and MCP adapters (3–5d) → P1 replace
eager warmup for measured hot keys and compare startup load (2–4d).

### Universal search

**Today.** `companies/universal_search.py` invokes up to six loaders sequentially.
Results have distinct offsets, counts and availability; people may be omitted.
A single merged top-N query would lose those semantics, while one connection
per loader would exchange serial latency for pool contention.

**Design.** Each domain publishes its own indexed search keys and stable sort
tuple with its generation. Plan only permitted requested kinds. Batch compatible
PostgreSQL lookups with independent limits and counts, then hydrate returned
keys. Keep person search behind its own live gate, not a global name index.
Return the existing groups and per-kind errors to the web tabs. Cache only
eligible non-sensitive lookups by kind and release, never the mixed response.
This removes round trips without forcing one relevance rule; exact counts can
still dominate, so measure each branch separately.

**Ship:** P1 trace loader cost and freeze ordering (2–3d) → P1 batch the two
costliest compatible kinds (3–5d) → P2 add opt-in kind selection for tabs (2–4d).

## Research domains

### Company profiles, chronology and relationships

**Today.** `services.py` loads and cleans source JSON, reads report histories,
selects latest reports in Python and probes many related datasets to assemble
one profile. The cost is paid even when a visitor opens no other topic.
`companies/chronology.py` interprets dated evidence; `companies/relationship_network.py`
bounds graph traversal. Flattening everything into a wide join would multiply
rows across unrelated one-to-many relationships.

**Design.** Publish a company header keyed by registration key, dated event
occurrences and adjacency rows indexed in both directions. Each domain publishes
its own compact section summary (key, availability, count, last evidence date).
Refresh only changed summaries; batch read them with the header, not one probe
per section. Page detail by date and source key on demand. Keep a v1/MCP
assembler for full profiles. Separate consolidated and individual histories;
never infer a removal from absent evidence. Preserve small-group tax redaction,
natural-person restrictions and graph limits (depth 4, 120 nodes, 400 edges).
Cache only eligible non-person summaries, not mixed graphs. This bounds initial
work but adds a request on first tab open and cannot accelerate a full export
by skipping fields.

**Ship:** P1 shadow section counts, including unavailable sources (4–6d) → P1
offer header and one paged topic alongside v1 (4–7d) → P2 migrate chronology
and bounded graph reads with cycle and truncation tests (5–8d).

### Discovery, analytics and comparisons

**Today.** Before the first slice, positional filter tuples risked list/export
drift, broad sorts ordered an outer join, and rankings and multi-year signals
reparsed raw reports. `companies/discovery.py`, `companies/discovery_export.py`
and `companies/filings.py` now share selection work. `companies/industry_ratios.py`,
`companies/peer_benchmarks.py`, `companies/competitors.py` and `companies/wages.py`
still answer different questions. One generic “latest” field cannot define
their periods, peer populations, wage quarters or denominators.

**Design.** Give each metric a named definition: grain, unit, period rule,
eligible population, missing-value policy and tie order. At import project
typed company-years, wage quarters and classification versions; recompute
dependent comparison years after corrections. Join matching periods only.
Compile one named selection for pages, totals and CSV; use indexed top-N for
broad pages and selective plans for narrow filters. Return coverage beside
ratios and display it in comparison and ranking views. Cache small option sets
by generation, not every possible filter combination. Extra projection cost is
justified for repeated computations, not already cheap selective predicates.

**Ship:** P1 document denominator fixtures and profile peer queries (2–4d) → P1
switch one equivalent metric after paired replay (3–5d) → P2 add rollups only
for repeatedly expensive cohorts, checking skew and missing years (4–6d).

### Persons and professional records

**Today.** `persons/identity.py` limits automatic grouping to strong evidence;
`persons/identity_store.py` stages private evidence. `persons/discovery.py`
groups directory data and resolves unique professional associations at read
time. `persons/professional_importer.py` and `persons/suppress.py` apply rules
at several stages. Process-local cache purging alone cannot coordinate workers.
That is a design constraint, not evidence of an existing disclosure.

**Design.** Store private source occurrences separately from versioned identity
decisions (rule, supporting occurrence IDs, decision state) and minimal permitted
display rows. Preserve [resolution rules](person-resolution.md): name plus
masked code for automatic grouping, no transitive weak links, candidates kept
separate. Re-evaluate affected groups on corrections; an ambiguous professional
link must not become an identity assertion. Before activation reapply current
`atlas_private.person_suppressions` and fence against concurrent changes.
At read time enforce the separate person and professional approvals and live
exclusions **before** counts, pagination, graph expansion and serialization.
Apply the same rules to company embeds, search, exports and MCP. No shared
result cache, public evidence dump or indexable detail pages. Purge derived
copies on restriction and test rollback. Private indexes speed grouping but
increase deletion obligations; prefer recomputation over retaining extra PII.

**Ship:** P0 test suppression during import, pagination and rollback across two
workers (4–6d) → P0 introduce live epoch fencing and purge verification (5–9d)
→ P1 compare a private directory projection using synthetic collision cases
before switching (5–8d).

### Addresses and co-location

**Today.** `addresses/service.py` caches token/limit searches and chooses
`addresses/search_index.py` or a source fallback. `addresses/context.py` caches
deep copies by code and joins UR address IDs. TTL keys alone do not identify
which address and company snapshots produced a result.

**Design.** Build versioned VZD address rows, token postings and an exact
company-to-address bridge. Rebuild the bridge on changes to either input;
retain unresolved codes explicitly. Search the local index, batch load labels,
then page co-located companies by exact code. Label fallback, unavailable and
no match separately in search and map inspection. Co-location is not ownership.
Cache permitted address metadata by address generation and code; company counts
also require the bridge version and current disclosure checks. Avoid storing
raw residential searches. Compact immutable values reduce copying; rebuilding
the bridge costs more than an opportunistic join.

**Ship:** P1 add generation-aware cache keys and swap tests (2–3d) → P1 shadow
bridge coverage and exact matches (3–5d) → P2 switch context and map consumers
independently after fallback parity (2–4d).

### Procurement and construction evidence

**Today.** `procurement/documents.py` materializes matches for counts and pages
over EIS role evidence, then loads documents. `procurement/overview.py`
combines activity, awards and catalogue totals. `procurement/contract_history.py`
uses verified lot and party context. Repeated notices are not new contracts,
and summing every document would turn revisions into fictitious spending.

**Design.** `procurement/import_notices.py` becomes an adapter emitting immutable
notice revisions, lots, party-role occurrences and explicit links to prior
events. Keep plans, bids, awards, amendments, catalogue orders and
`procurement/bis_construction.py` evidence at their own grains. Rebuild affected
chains and dated rollups on correction. Index party, role, date and document
key; count distinct matching documents, page keys then load details. Serve
`procurement/opportunities.py` deadlines with an as-of time. Cache eligible
aggregates by input versions and expire at the next deadline. Show linkage
basis and unresolved amounts; an award is not a payment. More indexes and
chain repair buy smaller scans and one auditable counting rule per measure.
See [plans and history](procurement-plans-and-history.md).

**Ship:** P1 freeze duplicate, amendment and ambiguous-lot fixtures (3–4d) → P1
shadow the party/document index and switch list reads (5–8d) → P2 migrate
overview totals and histories separately, reconciling by role (5–9d).

### Funding and aid

**Today.** `funding/projects.py` holds snapshot management, import and search;
it combines linked and unlinked role paths, counts matches and sorts on a JSON
update field. `funding/overview.py` has an all-results TTL cache. Project
indicators, agricultural support and de minimis records are not interchangeable.

**Design.** Split adapter, project membership resolver and query reader. Publish
project revisions with typed update dates and project-party-role rows carrying
source identifiers, optional company key and linkage status. Preserve source-only
results. Keep `funding/indicators.py`, `funding/lad_support.py` and
`funding/deminimis.py` as separate fact families with their own periods, units
and payment semantics. Rebuild membership when the company mapping changes,
not the source facts. Page distinct projects by indexed date and stable key;
hydrate roles in one batch. Cache approved overview totals by all contributing
generations. Web labels distinguish commitments, payments and indicators and
show partial coverage. This removes repeated parsing but requires explicit
deduplication when one party has several roles.

**Ship:** P1 extract typed dates and compare null ordering (2–4d) → P1 shadow
membership and switch project search (4–7d) → P2 publish and reconcile separate
instrument summaries with generation-keyed caching (3–6d).

### Registers, licences, rights and environment

**Today.** `registers/licences.py` and `registers/ip_rights.py` each handle
validation, publication and reads. `registers/environment_match.py` distinguishes
registration, permit, site/name and unique-name evidence. `companies/register_facts.py`
and `companies/discovery_signals.py` consume flags. A boolean alone loses why a
match was accepted and whether the register was available.

**Design.** Share an import envelope (revision, rights, coverage, checks), not
one generic legal-status table. Keep typed licence intervals, IP rights, permits
and dated emissions; attach subject links with method, rule version and ambiguity.
Recompute links on source or company corrections. Publish company summaries
with evidence references for indexed filtering and page the original records
for drill-down. Cache permitted summaries by source, matching version and
as-of date, expiring at validity boundaries. Web filters must distinguish
unlinked, unavailable and inactive; never promote a name match to a verified
identifier. Less repeated plumbing and faster flags cost per-source schemas.

**Ship:** P1 introduce shared validation on one licence feed (3–5d) → P1 audit
link methods and shadow flags (4–6d) → P2 adopt the envelope for IP and
environment adapters one at a time (3–5d per family).

### Jobs and vacancy history

**Today.** `jobs/vacancies.py` handles feed availability, NVA/CSP overlap,
intermediaries and historical counts. `jobs/csp_vacancies.py` separates storing
pages from closing missing ads; `jobs/csp_employer_links.py` resolves employers.
Absence from a partial crawl must not be interpreted as a closure.

**Design.** Store source-ad keys, timestamped observations, complete-run
watermarks and versioned employer/intermediary links. Only a validated complete
run can close missing ads for that feed. Maintain open intervals and explicit
cross-feed overlap decisions, preserving source-specific counts. Index open ads
by employer and deadline; read history separately. Cache eligible aggregates
by feed vector, link version and time bucket capped at the next expiry. Return
as-of time, role and availability; vacancies are not headcount. Interval repair
on late corrections costs work, but avoids reconstructing history per visit.

**Ship:** P1 record run completeness and simulate interrupted paging (2–4d) →
P1 compare open intervals across feed outages and overlaps (4–6d) → P2 switch
employer history and deadline-aware summaries (3–5d).

### Sanctions and batch screening

**Today.** `sanctions/store.py` replaces one list atomically at a time.
`sanctions/names.py`, `sanctions/matching.py` and `sanctions/service.py` produce
candidates. `sanctions/screening.py` resolves a default year via discovery
options before its batch connection and combines company facts, aid, checked
lists and CSV output. A per-list transaction is not a batch-wide snapshot.

**Design.** Publish list revisions, entries and normalized alias postings with
matcher version. Pin checked-list IDs and financial defaults inside one request
scope. Resolve up to 50 inputs in sets, deduplicate internal lookups, then restore
input order and per-row explanations. Cache only permitted list indexes, never
pasted inputs or screening results. Keep responses `no-store`, omit subjects
from traces and retain CSV formula protections. Show unavailable lists separately
from no candidates; a candidate requires review and is not proof. A typed review
result shared by UI and CSV reduces divergence. Memory for alias indexes and
additional freshness checks are preferable to stale verdicts.

**Ship:** P0 freeze review, unavailable-list and export safety cases (2–4d) →
P1 pin defaults and lists together (3–5d) → P1 batch joins and compare single,
duplicate and maximum-size inputs during list replacement (4–6d).

### Web presence and icons

**Today.** `webpresence/pipeline.py` verifies evidence; `webpresence/publication.py`
selects accepted evidence by strength and date and publishes JSON and icons.
Whole-file caches keyed by modification time still require metadata checks
during per-item enrichment and duplicate parsed data across processes.

**Design.** Keep fetching and verification offline. Publish one approved row
per company with evidence date, selection rule and content-addressed icon.
Validate icon type and size before activation. Batch read page keys from a
local keyed store, cache allowed icons by digest behind current rights checks,
and remove revoked mappings and invalidate served objects. Return optional
site/icon fields; web renders a local fallback without contacting third parties.
This replaces per-row file probes with one lookup at the cost of artifact
cleanup and coordination between the mapping and icon store.

**Ship:** P1 resolve the existing snapshot once per page (1–2d) → P1 compare a
keyed projection and icon checksums (3–5d) → P2 switch asset serving after
revocation and missing-file tests (2–4d).

## Spatial platform

Do not treat every map request as a database query or every map response as
an indefinitely cacheable image. A shaded cell, an exact parcel, a schedule
and a rendered mesh have different accuracy, freshness and rights constraints.
Use a shared **layer descriptor**: stable layer ID, generation, bounds, zoom
range, coordinate system, representation, attribution, allowed operations,
freshness, style/encoder versions and cache budget. Keep provider credentials,
upstream templates and internal paths out of the web descriptor. A click
includes the viewed generation; inspect that version or ask the client to
reload. Never silently inspect newer geometry than the displayed tile.

### Tile delivery, basemaps, imagery and history

**Today.** `maps/tiles.py` validates requests. `maps/cache.py` already provides
byte limits, in-flight coalescing, disk budgets, stored tiles and read-only
SQLite access. `maps/basemap.py` mirrors tiles, `maps/photo.py` has custom
trimming and coalescing, and `apps/web-shared/lib/map-history-store.ts` manages a
separate historical cache with persistent `.empty` markers for confirmed
absence, not failures. Permanent absence is only correct for a fixed edition.

**Design.** Keep provider-specific adapters behind a shared tile key (layer,
edition, style, format, zoom, x, y and scale). Resolve policy, validate bounds,
check memory then disk, then coalesce permitted misses. Limit upstream fetches
by provider and prioritize visible tiles. Import edition manifests and coverage
before warming. Only immutable, redistributable editions get long-lived HTTP
caching. Scope verified empties to edition; transient errors get backoff, not
empty markers. Keep same-origin history routes and attribution. A common cache
contract reduces duplicate fetches and simplifies eviction; a new edition
starts cold and needs space alongside the old one.

**Ship:** P1 test cache states, invalid coordinates and concurrent misses (2–4d)
→ P1 namespace history markers and photo entries by edition (3–5d) → P2 move
one provider at a time onto shared budgets (2–4d each).

### Context, inspection and restricted layers

**Today.** `maps/context/tiles.py` schedules bounded stale metatile refreshes.
`maps/context/gateway.py` allowlists upstream WMS operations but passes through
upstream inspection JSON. `maps/context/utilities.py` handles fixed document
sources and approval rules. `maps/context/internet.py` serves visual coverage,
not extracted address facts. Provider schema drift and differing permissions
make a generic point inspector unsafe as a source of factual claims.

**Design.** Separate raster rendering, typed feature inspection and controlled
document delivery. Publish local building, tariff, relief and environmental
facts at their source grain with effective dates. Keep remote-only providers
behind fixed allowlists, timeouts, size limits and a per-layer field mapper.
Return units, source, resolution and freshness; disable inspection for visual-only
layers. Check `ATLAS_UTILITY_DEBTS_APPROVED` and applicable document rights before
lookup or delivery, including cached paths. Permit stale metatiles only within
each layer's stated window; no shared restricted results. This shields web code
from provider JSON and bounds stalls, but adapters must track schema changes.

**Ship:** P0 inventory rights and test disabled paths including cached hits
(3–5d) → P1 add one typed inspector alongside the existing response (3–5d) →
P2 move eligible local layers to versioned bundles (3–6d per family).

### Vector geometry and warming

**Today.** `maps/vector/store.py` keeps exact geometry in SQLite, prepared MVT
levels and a bounded writable detail cache. `maps/vector/planning.py` is local
only. `maps/warm/layers.py` walks a running API while `maps/warm/occupied_vectors.py`
can target occupied bounds offline. Broad sweeps can compete with interactive
work and encode empty space. Simplified display geometry is not evidence for
a precise point determination.

**Design.** Import each source into a validated immutable spatial index with
feature IDs, extents and exact geometry. Check coordinate transforms and sample
boundary hits. Derive generalized overview levels and occupied tile ranges from
that index. Queue only occupied or measured hot detail tiles; cap CPU, bytes and
queue depth, pausing warm jobs when interactive waits rise. Serve prebuilt MVT
or coalesce a bounded local encode into a separate disposable cache keyed by
generation and encoder. Inspect exact features by ID, never clipped MVT. Web
receives layer bounds and available zooms; keep planning offline. Faster first
pan and fewer wasted encodes trade against larger build artifacts and a cold
tail. Measure occupied hit rate, encode time and eviction churn by zoom.

**Ship:** P1 add per-layer metrics and encoder namespaces (2–4d) → P1 switch
one sweep to occupied jobs and compare rendered tiles (3–6d) → P2 isolate
detail encoding and tune overview cutoffs by workload (5–8d).

### Real estate, cadastre and market context

**Today.** `maps/realestate/index.py` groups six local point layers into
multi-level cells. `maps/realestate/layers.py` exposes them while
`maps/realestate/cadastral_profile.py` can prepare regional ZIP data into SQLite
on demand. A first click can incur regional preparation; cell summaries,
parcel boundaries, transactions and risk overlays need not share a vintage.

**Design.** Publish regional bundles keyed by region and source editions with
parcel/building IDs, exact links, transaction observations and separately dated
risk facts. Keep owners out. Derive cell counts and market statistics with
period, sample size and unit. Validate region boundaries and joins before
activation. Serve viewport aggregates first; fetch one exact profile and its
available overlays only on selection. Queue missing regional builds rather than
blocking the interactive pool; a new client can display pending or unavailable,
not a fabricated zero. Cache permitted cells by bundle and zoom, never use a
cell average as a property valuation. More disk and preparation reduce cold
click latency and make geographic precision explicit.

**Ship:** P1 inventory coverage and prebuild hot regions (3–5d) → P1 pin profile
and tile bundles with cross-boundary fixtures (5–8d) → P2 add opt-in readiness
states and migrate the inspector (3–5d).

### Municipal 3D and terrain

**Today.** `maps/georiga/models_3d.py` processes CityGML while
`maps/georiga/reality.py` can reproject meshes and convert textures to cached
3D Tiles on demand. A cold fly-through can trigger expensive transformations
for content that has left the viewport.

**Design.** `maps/georiga/catalog.py` supplies source editions and spatial
coverage. Publish a level-of-detail tree with bounds, geometric error, transform
version and hashed mesh/texture references. Validate coordinates, parent-child
links and byte sizes offline. Prebuild coarse levels and popular districts;
schedule the rest with bounded workers and cancel obsolete demand. Serve
permitted versioned tiles with validators, retaining coarse parents while the
viewer loads children. Keep terrain and model editions explicit. Faster first
usable frames and simpler request logic cost build time, storage and occasional
lower detail. Track time to first coarse frame and GPU upload bytes, not just HTTP.

**Ship:** P2 instrument cold conversions and validate a sample tree (3–5d) →
P2 prebuild coarse levels behind existing URLs (5–8d) → P2 add prioritized
detail jobs and viewer fallback (4–7d).

### Mobility, schedules and routing

**Today.** `maps/mobility/transit.py` combines transit and station sources;
`maps/mobility/departures.py` uses compact SQLite schedule seconds, not live
positions. `maps/mobility/walk.py` caches rounded-coordinate routes against
graph file time. Timetable validity, network changes and coordinate rounding
have different failure modes; one blanket TTL would be misleading.

**Design.** Publish stops, trips, service exceptions and packed departure
indexes together by feed version and local service day. Preserve after-midnight
times and test DST. Keep the routing graph versioned separately by mode and
edge costs, and station/community/locker datasets separately attributed under
their own terms. Resolve a stop against its timetable, expire a departure board
at the next departure or service change and label it scheduled. Route on snapped
nodes; reuse graph structures, not publicly cached user journeys. Recompute
endpoints for each request and avoid logging precise locations. This retains
compact reads and prevents stale boards, but requires calendar and snapping
fixtures rather than simple wall-clock tests.

**Ship:** P1 pair stops and departures with calendar tests (3–5d) → P1 replace
mtime with graph version and verify rounding boundaries (3–5d) → P2 tune graph
reuse by mode after measuring route error and memory (3–6d).

## Web application

### Server rendering, navigation and disclosure

**Today.** `apps/web-shared/lib/company-profile.ts` shares metadata and profile work
via React cache; `apps/web-shared/lib/api.ts` uses uncached requests. Dynamic panels in
`apps/web/components/company-profile/topic-panel.tsx` defer UI code, not the
full profile response. `apps/web-shared/lib/types.ts` and `apps/web-shared/lib/publication.ts`
mirror backend expectations manually. UI visibility is not authorization.

**Design.** Generate wire types from reviewed public schemas and keep view
models separate. A server route loads the permitted header and initial topic
once; metadata consumes that same header. Stream independent panels with
accessible loading, empty, unavailable and retry states. Send the release token
when opening a topic; on expiry refresh the header and panel together. Keep
personal routes dynamic and non-indexable, including previews and metadata.
Preserve `apps/web/proxy.ts` asset allowlisting. Cache only safe immutable
assets or explicitly eligible public data with generation keys. Smaller initial
payloads and fewer mirrored definitions cost an extra interaction request and
a schema generation check. Measure HTML and hydration bytes, first useful
content and first tab latency together.

**Ship:** P0 test metadata, indexing and direct-route denials (2–4d) → P1
compare generated types for one family in CI (2–4d) → P1 opt one profile topic
into split loading with a full-page fallback (4–7d).

### Lists, rankings and exports

**Today.** `use-company-discovery.ts` and `use-rankings-page.ts` in
`apps/web-shared/components` manage query state, fetch effects
and cancellation. Parallel implementations can disagree on defaults, history,
pagination reset and which filters reach a download.

**Design.** Give each screen a typed URL codec and one loader for initial server
data and subsequent navigation. Share transport, cancellation and stale-response
rejection, not domain filters. Normalize sort and offset once; reset paging on
membership changes. Keep sensitive input out of shareable URLs. Seed the client
with the matching response, key eligible in-memory pages by normalized query
and release, and discard obsolete options on activation. Build export requests
from the same selection; do not export only the visible page. Reuse this pattern
for procurement and funding after checking their role semantics. Fewer duplicate
fetches and deterministic back navigation cost codec and hydration tests.

**Ship:** P1 round-trip URLs and export filters (2–3d) → P1 seed discovery and
test rapid edits plus back/forward navigation (3–5d) → P2 migrate the remaining
screens separately, measuring requests per interaction (2–4d each).

### Map interaction

**Today.** `apps/web-shared/components/use-map-explorer.ts` coordinates camera, selection,
inspection and preloading hooks. `apps/web-shared/lib/map-catalog.ts` and
`apps/web-shared/lib/map-layers.ts` also know layer capabilities and response shapes.
Viewport changes may obsolete inspection or preloading work independently.

**Design.** Keep serializable camera, layer IDs, edition and selected feature
in a small state machine. A renderer adapter owns map objects and listeners;
a loader owns request budgets and cancellation; an inspector owns typed results
and keyboard focus. Hydrate from the permitted layer descriptor, retaining
client-side URL validation. On movement, prioritize visible tiles, abort obsolete
inspections and ignore responses for an old selection or generation. Load 3D
only on demand. Bound decoded assets by bytes and release them when layers
change. Offer an accessible list/detail alternative. This isolates rendering
from domain state and reduces main-thread work, but needs explicit cleanup and
race tests. Track dropped frames, abandoned bytes and selection-to-detail time.

**Ship:** P1 test stale selection and layer teardown (2–4d) → P1 isolate the
inspector for a single layer (3–5d) → P2 move renderer and preload scheduling
behind the adapter, retaining existing links and camera behavior (5–9d).

## Already built

**`e0b8201` — named filters and ordered pages.** FastAPI builds `DiscoveryFilters`.
`Selection` supplies the count, joins, predicates and ordering to the page and
export paths. For broad turnover or employee sorts, try known values in index
order first. A full page is correct because unknowns sort last. On a short page,
repeat the complete outer join at the original offset, ordering ties by
registration number. This can cost a second query at the null boundary.

**`3974ac3` — shared filing projection.** `companies/filings.py` selects the last
individual EUR report covering the exact calendar year, breaking revision ties
by source ID. It projects turnover, employees, after-tax profit, assets and
equity together with the source ID. Unknown scales remain null; zero is a value.
Growth joins require the exact preceding years. Rankings compute available
years for all metrics in one grouped query on rebuilt snapshots. Default-year
selection now uses the caller's connection. No public fields or parameters
were added or removed; see [the API contract](api-contract.md#discovery-and-funding).

**Rollout.** Existing five-column filing indexes remain readable: the legacy
path joins the selected company, year and source ID back to the raw report.
The next snapshot import builds the new columns. For a standalone rebuild,
verify `DATABASE_URL` points to the intended database, then run
`python -m atlas.companies.discovery` from `backend` in the project environment.
It takes the importer lock, stages tables and swaps them in one transaction.
Allow space for both generations. A repeat rebuild on the disposable copy took
26.4 seconds including company and wage indexes, not just the added columns.
The old reader also ran against the expanded table in the comparison below.

### Endpoint measurements

Local FastAPI `TestClient` requests to `/api/v1/` using real PostgreSQL queries
on one disposable snapshot (1,272,884 selected company-years). Both code
versions read the same expanded table and the same published web enrichment.
Use a fresh process per version, run the paths below in order, discard the first
request per path and take the median of the next five sequential requests.
Times include application processing and response serialization, not network
or browser rendering. Speedup is baseline divided by revised latency.

| GET path | `adccd0e` ms | `3974ac3` ms | Speedup |
| --- | ---: | ---: | ---: |
| `discovery` | 65.8 | 20.2 | 3.26× |
| `discovery?sort=employees` | 64.7 | 20.1 | 3.22× |
| `discovery?industry=62` | 17.0 | 15.4 | 1.10× |
| `discovery?turnover_min=100000` | 36.7 | 37.2 | 0.99× |
| `rankings/options` | 6.6 | 6.1 | 1.08× |
| `rankings` | 101.3 | 76.5 | 1.32× |
| `rankings?metric=assets` | 383.1 | 104.6 | 3.66× |
| `rankings?metric=profit_after_tax` | 523.9 | 102.2 | 5.13× |
| `discovery?profitable_3y=true` | 441.4 | 82.2 | 5.37× |
| `discovery?margin_falling=true` | 202.8 | 47.0 | 4.31× |

The first rankings-options request took 2,344.7 ms before and 159.4 ms after.
That is one catalogue cache miss per version, not a cold-disk benchmark. The
turnover threshold was 0.5 ms slower. Small differences in this short run are
not evidence of a reliable gain or regression. No concurrent-load or production
tail-latency claim follows from these numbers.

**Discarded experiment.** Combining cohort and missing-classification counts
for unfiltered indexed rankings removed a query. Median default ranking time
fell from 76.5 to 74.2 ms, but assets went from 104.6 to 107.6 ms and profit
from 102.2 to 108.3 ms. Other paths also varied in that run. There was no
consistent benefit to justify another branch. Filtered cohorts still need
distinct predicates because a missing classification must be counted without
applying its own dimension's filter.

**Equivalence.** All 20 paired requests returned HTTP 200 and identical SHA-256
response digests after matching enrichment inputs. The ten additional cases
covered an empty year, inactive companies, a deep offset, combined signals,
CSV, equity, employees, a municipality/industry cohort and historical or empty
ranking years. The discovery and ranking OpenAPI paths matched. These checks
sample responses rather than proving equivalence for all inputs. Synthetic
PostgreSQL tests cover revision selection, rounding, missing years, ties and
the boundary between known and missing values.

These results justify reusing the selected filing, not precomputing every
cohort. No other domain migration or platform-wide speedup is claimed.
