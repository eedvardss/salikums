# Source refresh

`python -m atlas.refresh` (run from `backend/`, or with `PYTHONPATH=backend` from the root) is the one updater for every refreshable source. It runs each source's own importer, which keeps its validation, drop guard and last-good publication, and adds:

- **Order:** sources run in registry order (`backend/atlas/refresh_sources.py`); a source that runs after another is skipped when that one failed in the same run.
- **A timeout** per source (2 h by default, longer for the national map imports).
- **A log per run** in `.runtime/refresh/logs/` and an append-only run log, `.runtime/refresh/runs.jsonl`.
- **A shrink check:** a run that exits 0 but leaves under 80% of the rows (or bytes) measured before it is reported as `shrunk`.
- **Loud failures:** any `failed`, `timeout`, `shrunk` or `skipped` source prints a summary to stderr and exits 1. With `ATLAS_REFRESH_ALERT_URL` set, it also POSTs `{"text": ...}` there (a Slack incoming webhook works as is).

```bash
cd backend
.venv/bin/python -m atlas.refresh list                     # cadence, approval, last result, last success
.venv/bin/python -m atlas.refresh run sanctions ip-rights  # run now (or --all); no approval needed
.venv/bin/python -m atlas.refresh approve sanctions        # allow scheduled fetching of a source
.venv/bin/python -m atlas.refresh revoke sanctions
.venv/bin/python -m atlas.refresh due                      # scheduled entry point (approved and due only)
.venv/bin/python -m atlas.refresh status                   # exit 1 if an approved source failed or is stale
```

## Owner approval comes first

Nothing is fetched on a schedule until the owner approves that source. `due` only runs approved sources. A source is due when its last success is older than its cadence. A failed source is retried at most every 6 hours, so an outage does not hammer the publisher. `status` reports an approved source whose last run did not succeed, that has never succeeded, or whose last success is older than twice its cadence.

Approvals are stored per deployment in `.runtime/refresh/approved.json`. Once sources are approved, schedule `due` hourly and `status` daily, for example with cron:

```cron
# m h dom mon dow  command
15 * * * *  cd /path/to/company-atlas/backend && .venv/bin/python -m atlas.refresh due    >> ../.runtime/refresh/cron.log 2>&1
0  7 * * *  cd /path/to/company-atlas/backend && .venv/bin/python -m atlas.refresh status >> ../.runtime/refresh/cron.log 2>&1
```

On macOS, use a launchd agent with the same two commands. Only one refresh runs at a time; a second one exits straight away.

## Known constraints (2 December 2026)

- `planning` (TAPIS, `geo-dpps.viss.gov.lv`) and `licences-pvd` (`pakalpojumi.pvd.gov.lv`) refuse TCP connections from outside Latvia. Run them from a Latvian address.
- `environment-emissions` depends on the EEA SDI portal, which returned 503 for every page on 2 December 2026.
- `csp-vacancies` and `csp-employer-links` fail cleanly while CSP's Human Capital MCP redirects (HTTP 307) to the PxWeb server. That started around CSP's 25 November – 1 December data-centre move. Re-check before approving them.
- `forest` needs `bsdtar` (libarchive; Debian/Ubuntu: `libarchive-tools`). VMD publishes 7-Zip archives.
- One-off or manually supplied map inputs (relief, walking network, internet coverage, tariff boundaries, energy and population, civic transport archives) are not in the registry.

## Sources

Check: what the shrink check measures. "After": sources that must run first when both run.

| Source | Command (`python -m …`) | Proposed cadence | Publisher | Check | After | Note |
|---|---|---|---|---|---|---|
| `ur-snapshot` | `atlas.build_ur_snapshot` | daily | UR, VID (data.gov.lv) | file size |  | Base company register and VID files |
| `ur-register` | `atlas.importer .runtime/ur-source/SQLite/ur_data.db` | daily | UR, VID | row count | ur-snapshot | Also rebuilds the discovery index |
| `funding` | `atlas.funding .runtime/ur-source` | weekly | CFLA (data.gov.lv) | row count | ur-snapshot |  |
| `funding-indicators` | `atlas.funding_indicators .runtime/funding-evidence --download` | weekly | CFLA | row count |  |  |
| `opportunities` | `atlas.opportunities --folder .runtime/opportunities` | weekly | EIS procurement plans | row count |  |  |
| `licences-ptac` | `atlas.import_licences ptac` | weekly | PTAC | row count |  |  |
| `licences-vid` | `atlas.import_licences vid` | weekly | VID | row count |  |  |
| `licences-zva` | `atlas.import_licences zva` | weekly | ZVA | row count |  |  |
| `licences-pvd` | `atlas.import_licences pvd` | weekly | PVD | row count |  |  |
| `licences-sprk` | `atlas.import_licences sprk` | weekly | SPRK | row count |  |  |
| `register-facts` | `atlas.import_register_facts all` | weekly | PTAC, VID, UR, IUB | row count |  |  |
| `sanctions` | `atlas.import_sanctions` | daily | EU, UN, OFAC, UK, FID, UR | row count |  |  |
| `ip-rights` | `atlas.import_ip_rights` | weekly | Patentu valde | row count |  |  |
| `environment-permits` | `atlas.import_environment permits` | weekly | VVD | row count |  |  |
| `environment-emissions` | `atlas.import_environment emissions` | monthly | EC, EEA | — |  |  |
| `vacancies` | `atlas.import_vacancies` | daily | NVA | — |  | Open ads; the count may fall |
| `csp-vacancies` | `atlas.import_csp_vacancies` | daily | CSP | — |  |  |
| `csp-employer-links` | `atlas.import_csp_employer_links` | daily | CSP | — | csp-vacancies |  |
| `bis-professionals` | `atlas.professional_importer` | weekly | BIS | row count |  |  |
| `professional-lmb` | `atlas.import_professional_sources lmb` | weekly | LMB | — |  |  |
| `professional-lad` | `atlas.import_professional_sources lad` | weekly | LAD | — |  |  |
| `procurement-notices` | `atlas.import_procurement_notices` | daily | EIS, IUB | — |  | Open tenders; the count may fall |
| `procurement-awards` | `atlas.import_procurement_awards` | daily | IUB | row count |  |  |
| `catalogue-orders` | `atlas.import_catalogue_orders` | weekly | EIS e-catalogue | row count |  |  |
| `deminimis` | `atlas.import_deminimis` | weekly | VID de minimis | row count |  | Rolling 3 years: drops a year each January |
| `lad-support` | `atlas.import_lad_support` | monthly | LAD | row count |  | Replaced each financial year |
| `bis-construction` | `atlas.import_bis_construction` | weekly | BIS | row count |  |  |
| `cadastre` | `atlas.import_cadastre_vectors --all` | monthly | VZD (data.gov.lv) | file size |  |  |
| `nature-environment` | `atlas.warm_nature_environment --refresh` | weekly | DAP, VVD | file size |  |  |
| `nature-vectors` | `atlas.import_nature_vectors` | weekly | DAP | file size | nature-environment |  |
| `environment-vectors` | `atlas.map_vector_environment` | weekly | VVD | file size | nature-environment |  |
| `noise` | `atlas.import_context_vectors --refresh` | monthly | Rīga, LDz, Rīgas lidosta | file size |  |  |
| `noise-partitions` | `atlas.map_vector_noise_partitions` | monthly | derived | — | noise |  |
| `floods` | `atlas.import_context_floods --refresh` | monthly | LVĢMC | file size |  |  |
| `forest` | `atlas.import_context_forest --refresh` | monthly | VMD | file size |  | Needs bsdtar (libarchive) for the 7-Zip archives |
| `forest-stands` | `atlas.import_forest_stands` | monthly | VMD | file size | forest |  |
| `planning` | `atlas.import_planning_vectors --refresh` | weekly | VARAM TAPIS | file size |  | Host refuses connections from outside Latvia |
| `property-deals` | `atlas.import_property_deals` | monthly | VZD | file size |  | After VZD's 10th-of-month publication |
| `property-index` | `atlas.map_property_index` | monthly | VZD | file size | property-deals |  |
| `map-prices` | `atlas.map_prices` | monthly | VZD | — | property-deals |  |
| `map-summaries` | `atlas.map_vector_summaries all` | monthly | derived | — | cadastre, nature-vectors, environment-vectors, noise, floods, forest |  |
| `georiga` | `atlas.import_georiga` | weekly | GEO RĪGA | file size |  |  |
| `georiga-3d-lod2` | `atlas.import_georiga_3d lod2` | monthly | GEO RĪGA | — |  |  |
| `georiga-3d-lod1` | `atlas.import_georiga_3d lod1` | monthly | GEO RĪGA | — |  |  |
| `georiga-3d-dtm` | `atlas.import_georiga_3d dtm` | monthly | GEO RĪGA | — |  |  |
| `parcel-lockers` | `atlas.import_parcel_lockers` | daily | Omniva, Venipak, SmartPosti, LP | — |  |  |
| `map-mobility` | `atlas.import_map_mobility` | weekly | Rīgas satiksme, OSM | — |  |  |
| `map-departures` | `atlas.import_map_departures` | weekly | Rīgas satiksme, ATD, Vivi | — |  |  |
| `address-register` | `atlas.import_address_register` | monthly | VZD address register | — |  |  |
