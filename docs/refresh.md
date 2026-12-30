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

## Known constraints (24 December 2026)

- `planning` (TAPIS, `geo-dpps.viss.gov.lv`) and `licences-pvd` (`pakalpojumi.pvd.gov.lv`) refuse TCP connections from outside Latvia. Run them from a Latvian address; [deployment](deployment.md#only-from-a-computer-in-latvia) shows how the result reaches a server abroad.
- The live VZD map service (also `geo-dpps.viss.gov.lv`) is not a refresh source but has the same limit: on 30 December 2026 it answered a Latvian address in 0.3 s and never accepted a connection from Germany. Parcels come from the stored cadastre, so only some extra building facts are missing there, and the page says so.
- `environment-emissions` depends on the EEA SDI portal, which returned 503 for every page on 2 and 24 December 2026.
- `csp-vacancies` and `csp-employer-links` fail cleanly while CSP's Human Capital MCP redirects (HTTP 307) to the PxWeb server. That started around CSP's 25 November – 1 December data-centre move. Re-check before approving them.
- `map-mobility` uses the public Overpass server, which answers 502 when it is at capacity. Nothing is published then and the last map data stays; run it again later.
- The register no longer publishes joint-stock company shareholders (`stockholders.csv`), after a Constitutional Court ruling in autumn 2026. The importers leave them out; do not restore them from an old copy.
- The EIS datasets moved from VDAA to IUB in December 2026, and VVD started publishing coordinates in LKS-2020. Both are handled; a further move stops the import with a clear message.
- `forest` needs `bsdtar` (libarchive; Debian/Ubuntu: `libarchive-tools`). VMD publishes 7-Zip archives.
- One-off or manually supplied map inputs (relief, walking network, internet coverage, tariff boundaries, energy and population, civic transport archives) are not in the registry.

## Sources

Check: what the shrink check measures. "After": sources that must run first when both run.

| Source | Command (`python -m …`) | Proposed cadence | Publisher | Check | After | Note |
|---|---|---|---|---|---|---|
| `ur-snapshot` | `atlas.companies.build_ur_snapshot` | daily | UR, VID (data.gov.lv) | file size |  | Base company register and VID files |
| `ur-register` | `atlas.companies.import_ur .runtime/ur-source/SQLite/ur_data.db` | daily | UR, VID | row count | ur-snapshot | Also rebuilds the discovery index |
| `funding` | `atlas.funding.projects .runtime/ur-source` | weekly | CFLA (data.gov.lv) | row count | ur-snapshot |  |
| `funding-indicators` | `atlas.funding.indicators .runtime/funding-evidence --download` | weekly | CFLA | row count |  |  |
| `opportunities` | `atlas.procurement.opportunities --folder .runtime/opportunities` | weekly | EIS procurement plans | row count |  |  |
| `licences-ptac` | `atlas.registers.import_licences ptac` | weekly | PTAC | row count |  |  |
| `licences-vid` | `atlas.registers.import_licences vid` | weekly | VID | row count |  |  |
| `licences-zva` | `atlas.registers.import_licences zva` | weekly | ZVA | row count |  |  |
| `licences-pvd` | `atlas.registers.import_licences pvd` | weekly | PVD | row count |  |  |
| `licences-sprk` | `atlas.registers.import_licences sprk` | weekly | SPRK | row count |  |  |
| `register-facts` | `atlas.companies.import_register_facts all` | weekly | PTAC, VID, UR, IUB | row count |  |  |
| `sanctions` | `atlas.sanctions.import_lists` | daily | EU, UN, OFAC, UK, FID, UR | row count |  |  |
| `ip-rights` | `atlas.registers.import_ip_rights` | weekly | Patentu valde | row count |  |  |
| `environment-permits` | `atlas.registers.import_environment permits` | weekly | VVD | row count |  |  |
| `environment-emissions` | `atlas.registers.import_environment emissions` | monthly | EC, EEA | — |  |  |
| `vacancies` | `atlas.jobs.import_vacancies` | daily | NVA | — |  | Open ads; the count may fall |
| `csp-vacancies` | `atlas.jobs.import_csp_vacancies` | daily | CSP | — |  |  |
| `csp-employer-links` | `atlas.jobs.import_csp_employer_links` | daily | CSP | — | csp-vacancies |  |
| `bis-professionals` | `atlas.persons.professional_importer` | weekly | BIS | row count |  |  |
| `professional-lmb` | `atlas.persons.import_professional_sources lmb` | weekly | LMB | — |  |  |
| `professional-lad` | `atlas.persons.import_professional_sources lad` | weekly | LAD | — |  |  |
| `procurement-notices` | `atlas.procurement.import_notices` | daily | EIS, IUB | — |  | Open tenders; the count may fall |
| `procurement-awards` | `atlas.procurement.import_awards` | daily | IUB | row count |  |  |
| `catalogue-orders` | `atlas.procurement.import_catalogue_orders` | weekly | EIS e-catalogue | row count |  |  |
| `deminimis` | `atlas.funding.import_deminimis` | weekly | VID de minimis | row count |  | Rolling 3 years: drops a year each January |
| `lad-support` | `atlas.funding.import_lad_support` | monthly | LAD | row count |  | Replaced each financial year |
| `bis-construction` | `atlas.procurement.import_bis_construction` | weekly | BIS | row count |  |  |
| `cadastre` | `atlas.maps.vector.import_cadastre --all` | monthly | VZD (data.gov.lv) | file size |  |  |
| `nature-environment` | `atlas.maps.warm.nature_environment --refresh` | weekly | DAP, VVD | file size |  |  |
| `nature-vectors` | `atlas.maps.vector.import_nature` | weekly | DAP | file size | nature-environment |  |
| `environment-vectors` | `atlas.maps.vector.environment` | weekly | VVD | file size | nature-environment |  |
| `noise` | `atlas.maps.vector.import_noise --refresh` | monthly | Rīga, LDz, Rīgas lidosta | file size |  |  |
| `noise-partitions` | `atlas.maps.vector.noise_partitions` | monthly | derived | — | noise |  |
| `floods` | `atlas.maps.vector.import_floods --refresh` | monthly | LVĢMC | file size |  |  |
| `forest` | `atlas.maps.vector.import_forest --refresh` | monthly | VMD | file size |  | Needs bsdtar (libarchive) for the 7-Zip archives |
| `forest-stands` | `atlas.maps.realestate.import_forest_stands` | monthly | VMD | file size | forest |  |
| `planning` | `atlas.maps.vector.import_planning --refresh` | weekly | VARAM TAPIS | file size |  | Host refuses connections from outside Latvia |
| `property-deals` | `atlas.maps.realestate.import_deals` | monthly | VZD | file size |  | After VZD's 10th-of-month publication |
| `property-index` | `atlas.maps.realestate.index` | monthly | VZD | file size | property-deals |  |
| `map-prices` | `atlas.maps.realestate.prices` | monthly | VZD | — | property-deals |  |
| `map-summaries` | `atlas.maps.vector.summaries all` | monthly | derived | — | cadastre, nature-vectors, environment-vectors, noise, floods, forest |  |
| `georiga` | `atlas.maps.georiga.import_layers` | weekly | GEO RĪGA | file size |  |  |
| `georiga-3d-lod2` | `atlas.maps.georiga.import_3d lod2` | monthly | GEO RĪGA | — |  |  |
| `georiga-3d-lod1` | `atlas.maps.georiga.import_3d lod1` | monthly | GEO RĪGA | — |  |  |
| `georiga-3d-dtm` | `atlas.maps.georiga.import_3d dtm` | monthly | GEO RĪGA | — |  |  |
| `parcel-lockers` | `atlas.maps.mobility.import_parcel_lockers` | daily | Omniva, Venipak, SmartPosti, LP | — |  |  |
| `map-mobility` | `atlas.maps.mobility.import_transit` | weekly | Rīgas satiksme, OSM | — |  |  |
| `map-departures` | `atlas.maps.mobility.import_departures` | weekly | Rīgas satiksme, ATD, Vivi | — |  |  |
| `address-register` | `atlas.addresses.import_register` | monthly | VZD address register | — |  |  |
