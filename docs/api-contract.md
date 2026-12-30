# First slice API contract

## Person search

`GET /api/v1/people?q=P%C4%93teris%20Testi%C5%86%C5%A1&limit=20&offset=0` returns:

```json
{"items":[{"reference":"source:company:id","name":"Pēteris Testiņš","match_method":"name_mask","company_count":7,"role_count":13,"role_kinds":["beneficial_owners","members","officers"],"companies":[{"registration_number":"40103900008","name":"SIA PARAUGFIRMA"}]}],"total":1,"limit":20,"offset":0}
```

The example illustrates the shape; `reference` is an actual resolved source anchor
in responses. Query maximum: 200 characters. Trimmed queries shorter than three
characters return an empty page without querying PostgreSQL. Limit: 1–50; offset:
0–10000. Tokens match in any order; Latvian accents are ignored for discovery only.
Literal `%`, `_` and backslashes are escaped, not interpreted as search wildcards.

Results group **only by `resolved_ref`**, never by name. Matching one spelling
includes all evidence rows in that group in `company_count`, `role_count` and
`role_kinds`. `companies` contains up to three distinct companies as context;
open `/people/{reference}` for the full paginated overview. Namesakes remain
separate. Exact full-name matches rank first (normalized spacing, accents and
case, including reversed two-token names), then results sort deterministically
by folded name, display name and reference. Ranking does not change counts.
Public response models discard unknown fields; private codes, birth information,
matching keys and resolver internals are never selected or returned.

MCP `search_people(query, limit=20, offset=0)` shares this service and safe response
model. The private search-name table and its trigram index are built during imports
(see [person-resolution.md](person-resolution.md)); existing snapshots can sync them
with `python -m atlas.persons.index` without reimporting data.
Both uppercase and lowercase Latvian accents are folded even in PostgreSQL's C
locale; Unicode-decomposed query input is normalized to NFC.

Display labels use structured given-name/surname order where published. A unique
structured forward/reverse spelling elsewhere in the snapshot may normalize a
label only; ambiguous aliases remain unchanged. This does **not** change identity
groups, name keys or counts. Existing imports can backfill labels using
`python -m atlas.persons.labels`; future imports apply the same formatting.

## Person overview

`GET /api/v1/people/{reference}?limit=20&offset=0&candidate_offset=0` returns
`reference`, `name`, `match_method` (`name_mask` or `source_record`), `origin_company`,
`company_count`, `active_company_count`, `role_count`, paginated
`associations: [{company, is_origin, roles, history}]`, `limit`, `offset`, `snapshot_at`, and
`sources`. Limits: 1–50 linked companies per page; offsets 0–10000.

`candidates: {total,limit:20,offset,items:[{reference,name,company_count,company_name}]}`
is a separate paginated collection of unresolved name matches. Candidates are
**excluded** from main counts, associations and graph; known incompatible partial
codes/birth months are excluded from suggestions. `company_name` is one sample
company to distinguish candidate source records, not a claim about the current person.

Get `reference` from `people.groups[].person_ref` or graph nodes' `person_ref`.
It remains a source occurrence (`table:company_number:source_id`), not an official
person ID. Existing URLs continue to work. Invalid, missing or non-person references
return 404. API/MCP/UI never include masked codes, birth dates, matching keys or
private evidence. Roles retain public business fields and provenance.

Roles expose nullable `effective_from`, `registered_on` and `ownership_percent`.
`since` remains for compatibility; clients must not label a registration date as a
proven appointment date. Ownership is a derived nominal-capital proportion only
when all published member holdings reconcile to equity capital. Missing/ambiguous
denominators return null; this is not a voting-rights or beneficial-control percentage.

Association `history` contains `former_names:[{name,until}]`, `former_name_count`,
`reorganizations:[{source_company_number,target_company_number,registered_on,type}]`
and `reorganization_count`. Each list contains at most the ten newest available
records; full counts remain explicit. These are corporate history, never additional
person roles or personal relationship counts.

`name_mask` requires the same normalized name and masked code, with no detected
conflict in birth-month evidence. Structured first/last-name aliases are scoped to
the same code. Diacritics remain significant. Name-only and birth-month-only
records are not merged. Partial evidence is corroboration, not proof of unique
identity; counts cover the imported snapshot, not complete historical activity.
`source_record` means only the anchor occurrence can be attributed.

`get_person_overview(reference, limit=20, offset=0, candidate_offset=0)` uses the same
service through MCP. See [person resolution](person-resolution.md) for storage,
import/backfill and reversible separation rules.

## Professional registers

- `GET /api/v1/professionals?q=...&limit=20&offset=0`: name search, minimum three characters; accent-folded discovery, token-order independent. Returns `{items,total,limit,offset}` with safe professional summaries. Blank queries return no roster.
- `GET /api/v1/professionals/{reference}?limit=50&credential_offset=0&affiliation_offset=0&history_offset=0`: `{profile,credentials,affiliations,status_history}`. Each collection is independently paginated. Limits 1–50, offsets 0–10000. Unknown or malformed references return 404.
- `GET /api/v1/people/{reference}/professional-matches?limit=20&offset=0`: paginated **unconfirmed** professional candidates. Person overview also includes the first `professional_matches` page.

Professional references are namespaced source references, not national person IDs. Supported local sources include BIS, LMB, bounded VID lookups and LAD (`lad:livestock:`; kind `livestock_specialist`). Opaque encoded suffixes preserve unusual certificate numbers. Certificate/name collisions stay separate. Use returned references rather than constructing them. Dates are ISO dates; source acquisition/update fields are timestamps. Qualification records retain both scope status and certificate status where the source distinguishes them. LAD exposes the published snapshot date and expiry dates without asserting current certificate status or company affiliations.

Candidates require an accent-preserving name key and shared explicit Latvian corporate/institution registration number. `match_status` is always `candidate`; `evidence` is `exact_name` plus `shared_company`. Each includes `shared_company_count` and up to five company examples. Employment-period overlap is **not** asserted. Candidates never change UR identity groups, main counts or graph edges. Personal-code-shaped employer identifiers are excluded.

MCP equivalents: `search_professionals`, `get_professional_overview`, `get_person_professional_matches`. All use shared services and allowlisted response models. Professional profile/child records retain `source_url`, `source_updated_at`, `acquired_at`; affiliations expose `company_available` so clients link only to imported companies.

## Company endpoints
Base: http://127.0.0.1:8100/api/v1 (web proxies /api/v1 through Next rewrites).
GET /companies?q=paraugfirma&limit=20&offset=0
{items:[{registration_number:string,name:string,status:'active'|'inactive',address:string|null,registered_on:string|null}],total:number,limit:number,offset:number,match:'exact'|'similar'}

A name search that finds nothing containing the query falls back to the most similar names (pg_trgm word similarity ≥ 0.6, best first, active before inactive) and returns `match:'similar'`; `total` is then capped at 200. Registration numbers and queries shorter than four letters are never fuzzed. `/api/v1/search` marks such company hits `similar:true`, and the search UIs label them "Līdzīgs nosaukums".
GET /companies/{registration_number}
{company:{registration_number,name,status,address,registered_on,terminated_on,closed_on,legal_form,register,sepa,industry:string|null},financials:[{id:string,year:number,period_start:string|null,period_end:string|null,type:string,currency:string,turnover:number|null,profit:number|null,assets:number|null,equity:number|null,employees:number|null,cash:number|null,current_assets:number|null,current_liabilities:number|null,liabilities:number|null,operating_cash_flow:number|null,investing_cash_flow:number|null,financing_cash_flow:number|null,source:string,raw:{income:object,balance:object,cash_flow:object}}],people:{officers:[{id,name,position,representation,since}],members:[{id,name,registration_number:string|null,shares:number|null,nominal_value:number|null,currency,since}],beneficial_owners:[{id,name,nationality,since}]},taxes:[{year:number,total_paid:number|null,personal_income_tax:number|null,social_insurance:number|null,employees:number|null,industry:string|null}],rating:{value:string,description:string,date:string}|null,vat:{number:string,active:boolean,registered_on:string|null,excluded_on:string|null}|null,sections:[{id:string,title:string,source:string,rows:object[]}],sources:[{name:string,url:string,observed_at:string,description:string}],coverage:{snapshot_at:string,financial_count:number,notes:string[]}}
GET /companies/{registration_number}/relationships
{nodes:[{id:string,label:string,type:'company'|'person',registration_number:string|null}],edges:[{id:string,source:string,target:string,label:string,since:string|null}],notes:string[]}
GET /companies/{registration_number}/financials.csv -> CSV
GET /health -> {status:'ok',companies:number,snapshot_at:string}

People also contains `groups:[{id,name,registration_number,person_ref,match_method,roles}]` and `withheld` (true in company-only mode: natural persons, beneficial owners and person-naming registry sections are omitted). Wage points carry `minimum_employees` (the headcount below which the estimate is hidden, default 3).
Company people lists and relationship API nodes use the same evidence resolver as
person overviews. Legal entities group by registration number. Natural-person roles
merge only when the resolver has supporting name-and-code evidence. Every edge
retains its source occurrence ID, role and date; grouping does not discard roles.
Missing or conflicting evidence remains separate. Graph node IDs are source-anchor
based and can change after a new snapshot or reviewed correction; they are not an
external persistent person identifier. Original public role arrays remain available.

Monetary values are EUR when currency EUR; normalize rounded_to_nearest once in backend. Null remains null, zero remains zero. Financials newest first, prefer individual reports default; no silent aggregation of consolidated and individual. APIs 404 JSON detail for unknown IDs. Empty query returns no matches (no preloaded company roster). API uses existing snapshot migrated into PostgreSQL; schema/coverage provenance explicit. Strings in sections rows are safe public fields only, exclude personal ID numbers, birth dates and personal contact info. Frontend labels Latvian. Business rules exclusively backend.

## Unified person directory

`GET /api/v1/person-directory?q=...&limit=20&offset=0` and MCP `search_person_directory` return `{items,total,limit,offset}`. Items are a safe UR person summary or professional summary (distinguished by `kind`). UR directory items also expose `professional_match_count` and `professional_match_kinds` for matching professional records grouped beneath that result. Grouping requires an exact accent-preserving name key and the same explicit company registration number, with exactly one distinct resolved UR candidate across all professional affiliations and no invalid matching identity evidence. Name-only and ambiguous matches remain standalone. This is display grouping, not confirmed identity resolution: the original professional profiles and candidate evidence remain accessible, and UR role/company counts are unchanged. A target reached only through a professional name alias is included. One SQL union counts, ranks and paginates the grouped results globally within a repeatable-read snapshot; it never concatenates fixed first pages or deduplicates only the visible page. Existing `/people` and `/professionals` APIs remain available for clients needing source-specific discovery, but the website has no source selector.

Professional kinds now include `surveyor` and `responsible_accountant`; namespaces `lmb:surveyor:<record>` and `vid:accountant:<company>:<name-hash>`. LMB credentials expose nullable `valid_until`; registration IDs are not labelled certificate numbers. VID source_id is the corporate provider number, not a personal identifier. No provider licence dates or status are inferred as employment dates or personal qualification status. Auditor/medical records are not imported while their access constraints remain unresolved.

### Relationship depth

`GET /api/v1/companies/{registration_number}/relationships?depth=1` accepts depth
1–4 (other values return 422). Each increment traverses one more relationship
step through known companies and source-resolved people. It returns one connected
graph; companies share a registration-number node and people share only the
existing resolved source identity, never a name-only key. Forward/reverse discovery
uses the same role ID so the same holding is not counted twice.

Additional response fields: `depth` (level reached), `max_depth`, `can_expand` and
`truncated`. A probe of the next frontier disables expansion when no additional
source relationships are available. Requests are bounded to 120 nodes and 400
role edges with explicit truncation; this is not a complete national graph export.
Foreign source entities without a common registration identity remain separate.
The UI keeps the current graph on a failed expansion and supports retry. The
relationship list names both endpoints, including links between non-root nodes.
MCP `get_company_relationships` also accepts the optional depth argument.

### Relationship presentation

The company view ranks explicit corporate `Dalībnieks` / `Akcionārs` edges
from owner to held company. This is participation, not an assertion of majority
control. Strongly connected ownership components share a rank: cycles retain all
companies and links. Orthogonal connectors run between fixed-size company cards.
People are grouped by existing node identity in the selected company's panel;
multiple roles remain visible and identical labels never merge identities.
The panel previews six people, with the complete loaded list available on demand.
Companies connected only through people or other roles appear outside the root
ownership component. Shared-person details identify the actual linking records;
these links never become ownership arrows. The full relationship list retains
every loaded edge and its dates. All counts are bounded by the API response, with
truncation displayed. Run layout regressions with `npm test`.

## Discovery and funding

Discovery, its CSV export and TOP rankings resolve an omitted reporting year
from the same database snapshot as the results within each request. Separate
requests can observe different publications. For discovery turnover and employee
sorts, known values come first, descending; ties and the unknown-value group
use ascending registration number. Missing filings remain eligible unless a
filter requires a reported value.

- `GET /api/v1/discovery/options`: available filing years, coverage-based default completed year, literal VID NACE codes, suggested VID territories and snapshot date, plus `export_limit` (the CSV row cap).
- `GET /api/v1/discovery`: `q`, `location`, `industry` (numeric NACE prefix), `year`, `turnover_min/max`, `employees_min/max`, `status=active|inactive|all`, `flag=min_wage|ptac_blacklist|ptac_decision|public_benefit|interest_representative|excise` (official register flag, exact registration number; 503 while its source is not imported; `/discovery/options` lists `flags: [{value,label,available}]`), `sort=turnover|employees|name`, `limit` (1–50), `offset` (0–10000). Returns one row per company plus total, selected year and snapshot date. Monetary values normalized to EUR units; unknown scales remain null. Invalid or reversed ranges return 422. Unavailable/stale derived index returns 503.
- `GET /api/v1/discovery.csv`: exactly the `/discovery` filter and sort parameters (one shared FastAPI dependency and one shared WHERE/ORDER builder; `limit`/`offset` are not accepted, the complete selection is exported in list order). Counts first in the same repeatable-read transaction and refuses a selection above 50 000 rows with 422 and a Latvian `detail` (never truncates); otherwise streams `text/csv; charset=utf-8` with a UTF-8 BOM through a server-side cursor in 1 000-row batches, `X-Total-Count`, `Cache-Control: no-store` and `Content-Disposition: attachment; filename="uznemumu-atlase-{year}-dati-{snapshot date}.csv"`. Columns: `registration_number,name,status,legal_address,vid_territory,registered_on,nace_code,nace_vid_year,reporting_year,financial_basis,report_id,report_created_on,turnover_eur,employees,wage_estimate_monthly_gross_eur,wage_period,wage_status,financial_source_file_date,wage_source_file_date,snapshot_date,profile_path,selection`. Unknown values are empty cells (zero stays `0`; an empty `report_id` means no matching individual EUR calendar-year filing); numbers are plain dot decimals; the wage estimate uses the list's per-company VID rule and is empty unless `wage_status=estimated`; text cells starting with `= + - @` get a leading apostrophe so spreadsheets do not evaluate them. `selection` is a `/companies` link reproducing the filters with an explicit year. Separate from the per-company `/companies/{id}/financials.csv`.
- `GET /api/v1/funding`: `q`, `program=1420|2127|af`, `company` (11-digit registration), `role=recipient|partner|contractor` with company, limit/offset. One row per project; company roles are an array. An exact registration-number query is an exact participant filter and returns `matched_company`, not a broad substring match. The same exact filter also matches organisations retained without a company-register link and then returns `matched_source_entity` (`identifier`, most frequently published `name`, every published `names` variant) with their roles; it is null for register companies. `unlinked_available` is false while the imported snapshot predates retained unlinked organisations. Project rows may carry `recipient_source` (`identifier`, `name`) when the recipient is such an organisation. Project monetary values are not company receipts. Literal text matching escapes SQL wildcard characters.
- `GET /api/v1/funding/{id}`: deterministic opaque programme/project ID; project details, linked participants, paginated payment and contract collections with totals. Both collections use the supplied limit/offset. Unknown project returns 404; unimported funding returns 503. `unlinked_participants` lists organisations the publisher identifies by a legal-entity registration number absent from our company copy: one item per exact `identifier`/`name` pair with `roles` (recipient, partner, contractor order), at most 250 items, with `unlinked_participants_total`. Both are null (unknown, not empty) before an import that retains them. Contract items may carry `contractor_source` for such an organisation; `contractor` stays the register-linked company only.
- Company overview adds nullable `funding_count`. Null means funding is not imported; zero is a known empty result. The web profile replaces its legacy raw project section only when the new funding store is available.

Funding sources: CFLA datasets `4ce3df9e-b3c4-4373-af8c-afb1dc6a9a61` (2014–2020), `bfa55ed7-f58c-48c4-bf8e-cb7ff4f12b05` (2021–2027), `588f2204-ad9a-4576-bdf0-23cf5ca0bed0` (Recovery Fund). Public fields are allowlisted; contact details and unverified personal identifiers are not published. Source-only entities without a company-register match do not gain fabricated profile links. Unlinked organisations are retained only with an 11-digit identifier starting 4–9 (legal-entity registration/taxpayer numbers; personal-code shapes are dropped), never for a recipient typed `Fiziska persona`, and never matched to a company by name. Parties without an identifier are not retained.

The discovery industry picker resolves names through the CSP NACE 2.1 reference dictionary (`data.gov.lv/dati/dataset/nace21`, CC0). Options include `industry` (canonical digits for the existing prefix filter), `code` (display punctuation), `name` and count. Available parent categories are derived from observed codes; identical single-child groups are omitted. Unknown codes remain selectable without invented names. `industry_classification` and `industry_source_url` describe the lookup dictionary, not the revision of each VID record. The VID extract still lacks a revision field; no revision is inferred from tax year and no cross-revision conversion or company label assertion is introduced.

Refresh the bundled reference dictionary with `python3 scripts/update_nace_dictionary.py`, then restart the API to clear the cached dictionary. The script validates schema/coverage and records source URL, retrieval time and SHA-256 in `backend/atlas/data/nace21-source.json`. No labels are handwritten in the frontend.

## TOP rankings

- `GET /api/v1/rankings/options`: `metrics` (`turnover`, `profit_after_tax`, `employees`, `assets`, `equity`; each `{key,label,unit,share}`), `years`, `default_year`, `industries` (the discovery NACE options), `industry_classification`, `industry_source_url`, `municipalities: [{code,name,companies,active_companies,label_agreement}]`, `classification_years`, `max_limit` (100), `ranking_method` (`standard_competition`), `snapshot_at`.
- `GET /api/v1/rankings?metric=turnover&year=2024&industry=62&municipality=039&status=active&limit=100`. `metric` as above (default `turnover`); `year` 1900–2200 (default: discovery default year); `industry` a NACE prefix of any level, dots allowed (`62`, `62.01`); `municipality` a three-digit code from the options; `status=active|all`; `limit` 1–100 (default 100). Invalid values, and a municipality code absent from the options, return 422. Unpublished/stale discovery index returns 503.
- Response: `{metric, year, status, limit, industry: {code,name}|null, municipality: {code,name}|null, items, tie_continues, boundary_ties, ranking_method, coverage, cohort_total, basis, snapshot_at}`. Items: `{rank, tied, registration_number, name, status, industry, industry_name, industry_year, territory, report_id, value, share}`.
- Values use the discovery filing rule (last individual EUR filing covering exactly that calendar year); profit is `income_after_income_taxes`, assets/equity are balance-sheet totals, employees the report's average. Companies whose value is unknown are not ranked; zero is a value.
- Ranks are **standard competition** ("1, 2, 2, 4"): one plus the number of cohort companies with a strictly greater value. `tied` marks a value shared with any other cohort company; equal values are listed by registration number, which implies nothing. `tie_continues` means the last listed value is shared beyond the list; `boundary_ties` then counts all cohort companies with that value.
- `coverage`: `cohort` (companies matching status/industry/municipality), `with_report` (with a comparable filing for the year), `ranked` (with a known value), `without_report`, `without_value`, and `without_industry` / `without_municipality` (`{companies, with_report}`: companies matching the other filters that have no VID NACE / ATVK code and therefore cannot belong to an industry / municipality cohort). `share` (value / ranked cohort sum) and `cohort_total` are given only for additive non-negative metrics (turnover, assets, employees); otherwise null.
- Municipality membership uses the ATVK code VID publishes for the legal address (`Juridiska_adrese_ATVK_kods`), never address text: the first three digits of the six-digit code are the state city or novads. NACE and ATVK come from the company's newest VID annual tax record (`basis.classification_years`), not from the ranked year. Municipality `name` is the dominant first segment of the UR legal addresses carrying that code (`label_agreement`), shown only at ≥ 80 % agreement; otherwise null. `basis.municipality_code_source` is `discovery_index` (the derived `discovery_companies.municipality_code` column) or `source_records` (an index built before that column existed; same tax row and identical membership, slower). Rebuild with `python -m atlas.companies.discovery`.

## Industry ratios (peer positioning)

- `GET /api/v1/companies/{registration_number}/industry-ratios?year=2024&scope=class&similar=0`. `year` required, 1900–2200; `scope=class|division`; `similar` boolean (50–200 % of this company's turnover). Invalid values return 422, an unknown company 404, an unpublished/stale discovery index 503.
- The cohort is the `/competitors` population: other active companies with the same NACE class (or two-digit division) and the discovery filing for that year (last individual EUR report covering exactly the calendar year). The company's own values use the same filing rule. Year-over-year indicators use the discovery filing of `year − 1`.
- Response: `{registration_number, year, previous_year, scope, industry, similar, size_range: {min,max}|null, snapshot_at, basis: "individual_calendar_year_EUR", status: "active", selected_excluded: true, quantile_method: "linear_n_minus_1", percentile_method: "midrank", min_distribution_count: 4, population_count, company: {status, report_id, previous_report_id, inputs}, metrics, reason?}`. `reason` is `missing_industry`, `missing_size_reference` (size filter without a positive own turnover) or `cohort_too_large` (> 30 000 companies); distributions are then empty.
- `metrics[]`: `{key, group, unit, count, missing_count, missing_reasons: {reason: count}, p10, q1, median, q3, p90, selected_value, selected_percentile, selected_reason}`. Keys (unit): `turnover` (EUR), `profit_after_tax` (EUR), `employees` (persons), `margin` = profit after tax / turnover × 100 (percent, turnover > 0), `return_on_assets` = profit after tax / total assets × 100 (percent, assets > 0), `current_ratio` = total current assets / current liabilities (times, liabilities > 0), `cash_ratio` = cash / current liabilities (times, liabilities > 0, cash ≥ 0), `equity_ratio` = equity / total assets × 100 (percent, assets > 0), `receivables_vs_turnover_growth` = receivables growth − turnover growth in percentage points (both previous-year bases ≥ 10 × the rounding unit), `gross_margin_change` = gross margin this year − previous year in percentage points (income statement by function, positive cost of sales and turnover in both years), `cash_conversion` = operating cash flow / profit after tax (times, profit > 0 and a cash-flow statement).
- Unknown is never zero: a company or peer without a valid value has a `reason` (`missing_report`, `missing_input`, `invalid_denominator`, `invalid_input`, `missing_previous`, `base_too_small`, `no_gross_profit`, `no_cost_of_sales`, `no_cash_flow`, `non_positive_profit`). Quantiles other than the median and `selected_percentile` are null below `min_distribution_count` peers with a value, and `selected_percentile` is null whenever `selected_value` is.

## Sanctions lists

- Import: `python -m atlas.sanctions.import_lists [eu_fsf un_sc ofac_sdn ofac_cons uk_fcdo lv_fid lv_ur] [--dry-run] [--allow-drop]`. Each list is published in its own transaction (tables `sanctions_sources`, append-only `sanctions_source_snapshots`, `sanctions_entries`, `sanctions_keys`); a failed list or a > 50 % drop keeps its last good version. Raw files: `.runtime/sanctions-sources/{list}/`.
- `GET /api/v1/companies/{registration_number}/sanctions` (9 or 11 digits, else 422; 404 unknown company; person-publication gate as the company overview). Returns `{available, registration_number, checked, matches, counts: {identifier, register_link, name, hidden, withheld}, notes}`. `available: false` means no list is imported. In company-only mode list entries about natural persons (e.g. a UR-linked sanctioned beneficial owner) are not returned; `withheld` counts them and a note says so. `checked[]`: `{key, title, short_title, publisher, url, licence, licence_url, version, published_at, acquired_at, entries}`; `published_at` is the list's own generation/publication date, `acquired_at` our copy.
- Subjects screened: the company (current and quoted name, former names, registration number) and every officer, member, stockholder and beneficial owner in the UR role tables. `matches[]`: `{subject: {role, role_label, type, name, registration_number}, strength, level, evidence, matched_name, entry}`. `strength`: `identifier` (the list publishes this Latvian registration number), `register_link` (the UR sanctions-risk dataset links the entry to this company), `full_name` / `partial_name` (normalized name; partial = list name without patronymic). `level`: `confirmed` for the first two, else `strong`/`medium`/`weak`. `evidence`: `birth_date_matches`, `birth_month_matches`, `birth_year_matches` (people; compared with the date part of the masked personal code in the private identity evidence, never returned) or `latvian_entry` (organisation entry with a Latvian address/nationality/identifier and no conflicting LV number).
- Only corroborated name matches are returned; the others are counted in `counts.hidden`. People: full name plus matching birth date (strong) or month (medium); a patronymic-free match needs the full date. Organisations: Latvian entry (medium), or for foreign role holders an identical name including the legal form (weak). A name match is never an identity finding.
- `entry`: `{id, source, entry_id, subject_type, name, aliases (≤ 6), alias_count, regimes, legal_reference, listed_on, url, birth_dates (people only), nationalities, identifiers (organisation registration/tax numbers only), details}`. `details` carries `countries`, FID `assets/basis/listed_name/checked/first_published`, UR `list/position/related_registration_number/related_name`.
- `GET /api/v1/people/{reference}/sanctions`: `{available, reference, items, checked, notes}`, only UR sanctions-risk rows that UR links to a company in which this resolved person holds a role under the same name. Name-only list matches are never attached to a person.
- Company overview adds `sanctions_lists: bool` (lists imported); the web profile then shows the **Sankcijas** tab, which also takes over the UR `sanctions` registry section.

## Company licences and registrations

- `GET /api/v1/companies/{registration_number}/licences?source=&offset=&limit=` (11 digits, else 422; `source` is a source key such as `zva:pharmacy`; `limit` 1-100, default 10; `ATLAS_PUBLIC_MODE` gate as other company data). Returns `{available, registration_number, total, families, items, sources, notes}`. `available: false` (with empty `items`/`sources`/`families`) means no licence register has been imported into this database yet; it is not an empty result. Items are records whose publisher gave exactly this Latvian registration number (`holder_country = "LV"`). `total` and `families` (`[{source, total, statuses: [{status, status_label, count}]}]`, families with current records and licences first, then larger) always cover every stored record. Without `source`, `items` holds the first `limit` records of every source; with `source`, the requested page of that source only. Within a source current statuses come first, then newest grant date.
- Item: `{id, family, kind: "licence"|"registration", record_number, holder_name, holder_identifier, holder_country, holder_address, premises_address, status, status_label, granted_on, valid_until, suspended_on, cancelled_on, restored_on, removed_on, scope, details: [{label, value, type: "text"|"date"|"eur"|"number"|"key"}], source}`. `id` is `{source key}:{source record number}`; the record number is kept exactly as published (en dashes and `Pārpublikācija-N` included). `status` is a normalized code (`active`, `registered`, `approved`, `suspended`, `inactive`, `cancelled`, `removed`) and `status_label` the publisher's own label, which clients should display. Dates are as published; unpublished dates are null. `holder_address` is the holder's legal address and `premises_address` the separate service/actual address where the register publishes one. `holder_name` is the name in the register, which can differ from the UR name. Details of type `key` are machine identifiers (for ZVA the permanent premises ID) and type `number` is the human licence number when `record_number` is a composite storage key (ZVA: `{licence number}/{premises ID}`; one licence number can cover several premises and one premises several holders' licences).
- `sources[]`: `{key, register, family, kind, title, publisher, dataset_url, resource_url, licence_id, source_modified_at, acquired_at, published_at, row_count, labels}`. `labels` maps stored fields to the source's own column names (for example `granted_on: "Licences spēkā no"`) plus a short `family` label.
- Company overview adds nullable `licence_count` (null: not imported; zero: none under this number). The web profile shows the **Licences** tab only when it is positive.
- A licence or registration is not evidence of misconduct, emissions or creditworthiness; `notes` carries this caveat.

## Company environment (VVD permits, EU ETS, E-PRTR)

- `GET /api/v1/companies/{registration_number}/environment` (11 digits, else 422; `ATLAS_PUBLIC_MODE` gate). Returns `{available, registration_number, permits: {total, current, items}, installations, sources, notes}`; `available: false` means no environment data has been imported yet. No natural-person fields: permits are stored only for operators with a Latvian legal-entity number.
- Permit (`permits.items[]`, at most 200, in-force first, then newest): `{id, source, family, kind: "permit"|"licence"|"registration", record_number, category, status, status_label, issued_on, valid_from, valid_until, term_label, suspended_on, cancelled_on, operator_name, installation_name, site_address, activity, issuer, register_url, latitude, longitude, details: [{label, value, type}], items: [{kind, code, label, category, details}]}`. A permit is one **parent** row; `items` are its child activities (`activity`), combustion plants (`combustion_plant`), permitted waste operations/classes, minerals and extra sites. `id` is `vvd:{family}:{number}`, widened with `|{operator number}` (then `|{issuer}`) only where the published number repeats. `status` is `active|partly_suspended|suspended|cancelled|expired|registered|unspecified`; `status_label` is VVD's wording and is what clients display. `term_label: "beztermiņa"` means an indefinite term. Families: `ab`, `c`, `waste`, `waste_trade`, `subsoil`, `minerals`, `water`, `nature`, `refrigerants`, `ghg`. Coordinates are WGS 84 converted from the published LKS-92 TM and are null when absent or outside Latvia. `register_url` opens the VVD register (a search by permit number for A/B permits).
- Installation (`installations[]`): `{id, source, sources, kind: "ets_stationary"|"ets_aircraft"|"ets_maritime"|"eprtr_facility", source_ref, name, holder_name, sector, activity_code, site, latitude, longitude, permit_number, permit_status, permit_ended_on, first_year, last_year, match_method: "registry_number"|"permit_number"|"permit_site_name"|"exact_name", match_evidence, emissions: {series, releases, transfers}}`. `series` is the yearly EU ETS `verified_emissions` (tCO2e) and `free_allocation` (EUA) or the E-PRTR CO2 releases (kg); `releases` the latest value per pollutant (kg); `transfers` the latest year's off-site waste transfers (t, classification `HW|NONHW`, treatment `Recovery|Disposal`). Points are `{year, medium, metric, substance, qualifier, value, unit}`.
- Links to companies are only by an exact registration number, a permit number, a permit site plus operator name, or an exact unique company name; ambiguous names stay unlinked. `match_method` and `match_evidence` say how.
- Company overview adds nullable `environment_count` (permits plus linked installations; null: not imported). The web profile shows the **Vide** tab only when it is positive.
- Imports (run `permits` before `emissions`): `python -m atlas.registers.import_environment permits|emissions|rematch [--dry-run] [--allow-drop]`. Tables `env_permits`, `env_permit_items`, `env_installations`, `env_emissions`, `env_sources` and the append-only `env_source_snapshots` (a row per source per publication with checksum, URL, licence and dates, for later diffs).

## Official register facts (VID, PTAC, IUB, UR)

- `GET /api/v1/companies/{registration_number}/records` (11 digits, else 422). Returns `{available, registration_number, counts: {family: n}, items, sources, notes}`; `available: false` means nothing is imported yet. Families: `min_wage` (VID employers whose employees' average monthly pay is at or below the minimum wage, one item per published period; earlier periods are kept with `in_latest: false`), `public_benefit` (VID public-benefit status with `details.areas` and `details.decisions`), `blacklist`, `decisions` (with `amount` = fine in EUR), `commitments` (PTAC), `complaints` (IUB; `role: buyer|complainant`, `details.counterpart_*`, `details.decisions[{type,date,url}]`), `interest_representatives` (UR list). Items: `{id, family, record_number, subject_name, role, event_on, start_on, end_on, status, status_label, title, amount, currency, url, details, in_latest, source}`, at most 200 per family, newest first. Sources follow the licence source shape (`key, register, family, title, publisher, dataset_url, licence_id, source_modified_at, acquired_at, published_at, row_count, labels`).
- Company overview adds `register_facts: {available, counts, items, sources}` with the small families (all except `complaints`). Chronology adds `min_wage` (category `tax`), `ptac_blacklist`, `ptac_decision`, `ptac_commitment`, `iub_complaint` (category `authority`), `public_benefit` and `interest_representative` (category `register`) events; `date_kind` adds `decision`, `received`, `period`, `period_end`. `/api/v1/sources` appends register-fact and licence sources (`name` = source key).
- Facts are linked by an exact Latvian legal-entity number; IUB complaints carry names only and link through the exact-name resolver (`companies/name_resolver.py`) (unique match only; a complainant only when its name has a written legal form). Natural persons are never stored. Import: `python -m atlas.companies.import_register_facts vid|ptac|iub|ur|all [--dry-run] [--allow-drop]`; excise permits: `python -m atlas.registers.import_licences vid`; ZVA pharmaceutical licences, PVD food/feed/veterinary establishments and SPRK regulated providers: `python -m atlas.registers.import_licences zva|pvd|sprk`.

## Procurement tenders and bidding

- `GET /api/v1/procurement/tenders?q=&cpv=45&buyer=40003900011&limit=20&offset=0`. `cpv` is 2–8 leading CPV digits (main or additional code), `buyer` an exact 11-digit number, `limit` 1–50, `offset` 0–10000; invalid values 422. Only tenders whose deadline is still ahead, nearest first. Response: `{available, items, total, limit, offset, has_more, as_of, buyer, cpv_options: [{value, label, total}], sources, coverage_note}`; `available: false` before the first import.
- Item: `{id: "eis:{ID}"|"iub:{procedure UUID}", source, title, reference, buyer: {registration_number, name, linked}, cpv: {code, label}|null, cpv_additional, subject_type, procedure, legal_framework, published_on, deadline_at (ISO, +02:00/+03:00), deadline_date, deadline_time (Europe/Riga), days_left, deadline_changed_on, lot_count, value: {kind: estimated|range|lots_sum, amount, min, max, currency}|null, eis_url, iub_url}`. `value` is null when the source publishes none. `linked` is true when the buyer is in the UR company copy.
- `GET /api/v1/companies/{registration_number}/procurement-activity` (11 digits, else 422): `{available, registration_number, as_of, open_tenders: {total, items (≤ 6)}, competition, bidding, sources, notes}`. `competition` (buyer, last three calendar years): `{lots, with_offers, no_offers, single_offer, from_iub, first_year, last_year, average_offers, single_offer_share}` or null. `bidding` (EIS openings since 2018): `{procurements, lots, won_procurements, won_lots, first_year, last_year, co_bidders: [{company, shared_procurements}] (≤ 10), buyers: [{buyer, procurements, won}] (≤ 10), recent (≤ 8)}` or null. A win is an EIS contract record with the same procurement ID, lot and supplier registration number. Co-bidders are UR companies only; natural persons and foreign bidders are not identified.
- Company overview adds nullable `procurement_activity: {open_tenders, bids, offer_lots}` (null: not imported). The web profile shows the **Iepirkumi** tab when contract documents exist or any count is positive.
- Import: `python -m atlas.procurement.import_notices` (EIS izsludinātie, grozījumi, piedāvājumu atvēršana; IUB eForms notices; all CC0-1.0).

## IUB awards, EIS catalogue orders and BIS construction

- `GET /api/v1/companies/{registration_number}/procurement-awards?role=all|supplier|buyer&limit=10&offset=0` (11 digits, role/limit/offset validated, else 422): IUB result-notice awards that EIS does not publish. `{available, registration_number, summary: {supplier?|buyer?: {awards, tender_awards, framework_awards, tender_sum, first_year, last_year}}, items, total, limit, offset, has_more, sources, note}`. Item: `{id, role, source: "iub", title, reference, lot, contract_reference, counterparty: {registration_number, name, linked}|null, amount, amount_kind: tender|framework_maximum|null, currency, framework, date, ends_on, subject_type, cpv_code, iub_url, eis_url}`. An award is hidden when EIS holds a contract record with the same EIS procurement ID (any party) or, for the viewed company, an EIS record whose IUB link is one of the same notice versions. `tender_sum` adds only winning tender values of non-framework awards; a framework ceiling is shown but never summed. Natural persons and foreign winners are never stored.
- `GET /api/v1/companies/{registration_number}/catalogue-orders`: EIS e-catalogue totals, `{available, as_supplier, as_buyer, sources, note}`; each side is `{years: [{year, order_sum, orders, order_lines, delivery_sum}], totals: {…, first_year, last_year, parties}, catalogues: [{code, label, …}] (≤ 10), parties: [{company: {registration_number, name, linked}, …}] (≤ 10)}` or null. `order_sum` is approved orders and `delivery_sum` qualified deliveries, both excluding VAT; they are two stages of the same purchases and are never added to each other or to procurement contracts.
- `GET /api/v1/companies/{registration_number}/construction`: BIS construction-merchant register, `{available, register: {register_number, status, status_since, registered_on, class, class_since, areas}|null, years: [{year, submitted_on, works_lv, works_abroad, services_lv, services_abroad, revenue, staff, subcontracted_share}] (≤ 10), specialists (current certified specialists, count only), sources, note}`. Figures are declared by the merchant; newer years often carry only `revenue`.
- `GET /api/v1/map/construction-cases/{building|parcel}/{cadastral designation}` (14 / 11 digits, else 422): `{available, kind, reference, count, active, items (≤ 25, in-progress first, then newest), bis_url, sources}`. Item: `{case_number, stage, active, construction_kind, application_type, name, authority, created_on}`. A parcel lists the cases of any building on it.
- Company overview adds `construction_register: {status, class}|null` and extends `procurement_activity` with `awards`, `catalogue_supplier` and `catalogue_buyer` when those sources are imported; the web profile shows **Būvniecība** for registered merchants and counts the new keys for the **Iepirkumi** tab.
- Imports (all CC0-1.0): `python -m atlas.procurement.import_awards`, `python -m atlas.procurement.import_catalogue_orders [--from-year 2022]`, `python -m atlas.procurement.import_bis_construction`.

## Chronology (Hronoloģija)

- `GET /api/v1/companies/{registration_number}/chronology?limit=50&offset=0` and `GET /api/v1/people/{reference}/chronology?limit=50&offset=0`. Limit 1–100, offset 0–10000. A malformed registration number returns 422, an unknown company or person reference 404. The company endpoint needs only the launch approval and omits events naming natural persons (and `beneficial_owner` events) without person approval; the person endpoint uses the person publication gate (`require_publication(person=True)`); person pages remain `noindex`.
- Response: `{items, total, limit, offset, has_more, years: [{year, count}], undated_count, snapshot_at, sources: [{name, url, observed_at}], notes}` plus `company_number` or `reference`; companies also return `source_rows_truncated` (more than 20 000 source rows).
- Items, newest first: `{id, type, category, label, date, date_kind, date_label, other_dates: [{kind, label, date}], party, role, detail, flow, shares, votes, amount, currency, source: {table, record_id}}`. `date_kind` is `registered`, `effective`, `document`, `started`, `ended`, `until` or `listed`; when a record publishes a second, different date (e.g. a member's `date_from` and `registered_on`), it is in `other_dates`, never merged. `party` is `{name, kind, registration_number, person_ref}` (`status` on person chronologies, where the party is the company); natural-person links use only the existing source-occurrence `person_ref`.
- Company types: `registered`, `terminated` (register row), `officer`, `member`, `stockholder`, `beneficial_owner`, `capital`, `name_change` (date the earlier name was used until), `memorandum`, `reorganization` (`flow.from`/`flow.to` with the published codes), `liquidation`, `insolvency_started`/`insolvency_ended`, `suspension`, `securing_measure`, `sanction`, `vat_registered`/`vat_excluded` (VID VAT register). A person chronology contains only that resolved person's own role records.
- Only dates present in the source become events; years before 1800 are treated as data-entry errors. Records without a usable date are counted in `undated_count`. UR role and capital files are current-state snapshots, so no ended role or removal is inferred from absence. Annual reports are not events: the financial dataset publishes only a record-creation time, not a filing date.

## Property risks and forest detail (map)

- `GET /api/v1/map/property-risks?lng=&lat=&kind=parcel|building&reference=` (`reference` 11 or 14 digits, optional; without it the checks use the point and the parcel under it; unknown object 404, bad values 422). Response `{subject, rows, summary: {signals, clear, nodata}, thresholds, generatedAt}`. Each row `{id, label, state, parts: [{label, state, value, date}], sources: [{name, url, licence, date}], note}` with `state` = `signal`, `clear` (covered, nothing found), `nodata` (source does not cover the territory), `unavailable` (source could not be read) or `info` (zone, not counted). Rows: `heritage`, `noise`, `flood`, `pollutionHistorical`, `degradedBuildings`, `nature`, `zone`. All checks read local stores in parallel (about 0.1 s warm); the cadastral encumbrance packet of a municipality that was never opened can take up to 12 s once and is then `unavailable` until prepared. The response never contains a verdict on value.
- `GET /api/v1/map/forest-stands/parcel/{reference}` (11 digits, else 400): `{reference, covered, recordCount, stands (≤ 200, by quarter and stand number), inventoryYears, summary: {standCount, areaHa, forestHa, m3Total, species: [{name, share}], ageClasses: [{label, ha}], readyHa, dependsHa, otherLand}, source, note}`. A stand carries species with age, height, diameter and basal area, `ageNow` (register age plus years since the inventory), `m3PerHa` / `m3Total` (estimate: basal area × height × form factor, not a register field), `fellingStatus` (`reached`, `depends` on site class, `not`, or null for species the law table omits) and `fellingAge: {from, to}`. `covered: false` when the register holds no stand for the parcel.
- Imports: `python -m atlas.maps.realestate.import_forest_stands` (attribute table from the retained VMD archives, `.runtime/forest-stands/stands.sqlite`) and `python -m atlas.maps.realestate.import_risk_attributes` (OZOLS names, `.runtime/map-risk/protected-areas-v1.json`).

## Utility context (map)

- `GET /api/v1/map/utilities?address=` (3–500 chars): `{tariffs, debts, sources, heatingArrears, historicalWaterArrears}`. `tariffs` are SPRK service-area tariffs for the exact locality; `debts` holds the building's row in the last good Rīgas Siltums list, if any. `heatingArrears` is `null` outside Rīga (or when not approved in public mode), else `{provider, status: listed|not-listed|unavailable, asOf, sourceUrl, checkedAt, checkOverdue, unplacedRows}`; `unavailable` has only `provider` and `status`. A missing row is unknown, never €0. See [utility data sources](utility-data-sources.md).
- `historicalWaterArrears` is a separate, explicitly dated historical Rīgas ūdens report and never part of `debts`. `null` when no report is loaded (or not approved in public mode). Otherwise `{provider, asOf, sourceUrl, fixture, status, reason?, records}`: `status` `listed` (the building is in the reported-debt report), `not-listed` (a Rīga building the report does not mention: unknown, **not €0**) or `not-attributable` with `reason` `outside-riga`, `unrecognised-address` (not one building), `ambiguous` (duplicate report rows or several register addresses share the building key) or `unmatched` (report row not in the address register). `records[]`: `{provider, kind: reported-debt|repayment-agreement, amount, currency: "EUR", scope: building-total|building-repayment-balance, asOf, sourceUrl, address (VZD), reportAddress, repaymentDelayed?}`; a repayment balance is a separate record, never added to the debt.
- `GET /api/v1/map/utilities/water-arrears?kind=reported-debt|repayment-agreement`: metadata only. Loaded: `{available: true, provider, kind, kinds, asOf, sourceUrl, fixture, importedAt, pages, sha256, dateCheck, scope, statistics}` (`statistics` as printed by the importer). Not loaded: `{available: false, reason: not-loaded|not-approved|kind-not-loaded, provider}`.
- `GET /api/v1/map/utilities/water-arrears.geojson?bbox=W,S,E,N&kind=`: `{type: FeatureCollection, features, metadata (as above), total, limited: false, aggregates: false}`; an invalid bbox is 400. When nothing is loaded the response is 200 with no features and `metadata.available: false` — the layer says no data is loaded, never €0. Point features carry `{id, code (VZD), reportKind, address, reportAddress, amount, currency, scope, match: exact|key, asOf, sourceUrl, provider, fixture, repaymentDelayed?}`. Ambiguous and unmatched report rows are never features. `Cache-Control: public, max-age=300` for a real report, `no-store` when unavailable or test data.
- Test data (`fixture: true`) is served only when the API runs with `ATLAS_ALLOW_FIXTURE_LAYERS=true` outside public mode, and is always flagged. Import: `python -m atlas.maps.context.import_water_arrears` (manual; not a scheduled refresh).
