# Company research redesign

Decision, 2026-12-11: select and normalize a filing once when publishing a
snapshot. Read that selection from every endpoint that uses the same accounting
rule. This is implemented for discovery, its CSV export and TOP rankings, not a
rewrite of the entire application.

## Problems the first slice addresses

- The API unpacked filters into positional tuples and passed them through long
  argument lists. Swapping two booleans could change the selection without a
  type error. List and export need one definition of membership and ordering.
- A broad page sorted an outer join even when the first 25 companies all had
  known values. Dropping the outer join outright would lose companies without
  filings and change pagination near the end.
- The index already knew the winning filing revision, but profit and balance
  queries repeatedly joined raw reports, parsed JSON and applied rounding.
  Three-year profitability repeated this work for three reporting periods.
- Resolving a default through the options endpoint could acquire a second
  connection, load unrelated flags and observe a different publication from
  the one used for the results.

## Target architecture

Keep the product in one repository with separate import and serving processes.
Organize each domain around its source evidence, publication rules, query model
and public contract. Use PostgreSQL transactions rather than coordinating
separate search, cache and reporting services.

1. **Acquire evidence.** Retain raw revisions, source IDs, licensing, acquisition
   times and effective dates. A correction adds evidence rather than rewriting
   the source used by an earlier release.
2. **Publish a generation.** Build typed tables for the questions readers ask.
   Validate uniqueness, coverage, provenance and null handling before switching
   readers atomically. Preserve separate projections when reporting periods,
   identity rules or publication permissions differ.
3. **Serve a query.** Validate named input once, bind values and resolve the
   generation within one read transaction. Use separate physical plans for a
   bounded page and a streamed export, but share their predicates and ordering.
   Keep authorization, approval switches, person suppression and privacy checks
   on the serving path; a cached result must never bypass them.
4. **Render results.** REST, CSV and MCP adapters should expose the same domain
   decisions. Next.js should display values, uncertainty and provenance rather
   than reconstructing accounting or identity rules.

This trades extra storage and publication time for less request work. It also
requires compatibility during rollout. Do not precompute every combination of
filters: the number of cohorts grows quickly, and selective queries already
perform well. Keep raw reports available for detailed views and audit.

## Implemented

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

## Endpoint measurements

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

## Designed, not built

1. Add a generation manifest with source versions, projection schema versions,
   validation totals and build costs. Replace column detection only after all
   supported deployments can advertise their schema.
2. Profile industry ratios and competitor views against the same snapshot.
   Reuse projections only for identical financial definitions; keep distinct
   denominators and missing-data rules explicit. Compare response digests before
   switching each reader.
3. Automate the paired benchmark with aggregate-only output. Measure p50/p95
   under concurrent page, export and publication traffic, pool wait, rebuild
   time and disk usage before adding indexes or cached cohort totals.
4. Extend contract checks across web and MCP consumers. Test release changes
   and suppression updates during requests before sharing any cached data
   across domains. No person, map or procurement pipeline was migrated here.
