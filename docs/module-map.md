# Module map

## Websites

One repository holds two designs of the same site. They run as two small Next.js apps on two addresses, against one API and one database.

| Folder | What it holds |
| --- | --- |
| `apps/web` | The original design: pages, layout, components and styles. |
| `apps/web-darbgalds` | The Darbgalds ("workbench") design of the same pages. |
| `apps/web-shared` | Everything both designs use: `lib/` (types, formatting, calculations, API access, map logic), `components/` (components and hooks that are the same in both), `routes/` (request handlers), the Next.js configuration, tests and maintenance scripts. |

Why two apps and not one with a switch: the designs differ in page structure and global styles, so each stays a plain Next.js site with only its own CSS, and either can be run or removed alone. Why not two branches: a data or logic change would have to be made and tested twice.

Three import prefixes say where code comes from:

- `@shared/…` is `apps/web-shared`.
- `@/…` is the site's own code. Shared code never uses it.
- `@design/…` is the site's own `design/` folder. It is the only thing shared code may ask of a site: the style sheets, colours and few visual building blocks a shared component is drawn with. Both sites have the same file names there, and each site's type check and build verify that they fit.

### Where does a change go?

| Change | Where | How often |
| --- | --- | --- |
| Data, API types, calculations, formatting, map logic, legal texts | `apps/web-shared` | once |
| A component both designs share | `apps/web-shared/components` | once; its look, if it changes, in each `design/` folder |
| Layout, look or wording of a page | the page's components in each app | once per design |
| A new page | loading and logic in `apps/web-shared`, the page itself in each app | logic once, page twice |

A page that only one design has must be listed in `apps/web-shared/lib/other-design.ts` with the nearest page of the other design. The footer link between the sites uses that list, and a test compares the two page folders.

Packages are installed once, at the repository root (`npm ci`). `npm run typecheck`, `npm run build` and `npm test` there cover both sites.

## Backend

The backend package was reorganised from one flat `backend/atlas/` folder into domain subpackages on 2 December 2026. Older dated notes (kept outside this repository) use the old module names; this table translates them (`python -m atlas.<old>` is now `python -m atlas.<new>`).

Unchanged, at the package top level: `atlas.api`, `atlas.mcp_server`, `atlas.services`, `atlas.models`, `atlas.warmup`, `atlas.refresh`, `atlas.refresh_sources`. New: `atlas.core.paths` (repository root, `.runtime` and bundled `data/` locations shared by every module).

### Packages

| Package | Job |
| --- | --- |
| `atlas.core` | Shared plumbing: database, publication gates, identifiers, paths and fetch identity. |
| `atlas.companies` | Company register data: UR import, discovery, rankings, wages, events and search. |
| `atlas.addresses` | VZD address register: snapshot, search index and company address context. |
| `atlas.webpresence` | Company websites: discovery, verification and publication of contacts. |
| `atlas.persons` | People and professionals: identity resolution, search and rights requests. |
| `atlas.procurement` | Public procurement: EIS/IUB notices, awards, catalogue orders, plans and construction. |
| `atlas.funding` | Public funding: CFLA projects, de minimis aid and LAD support. |
| `atlas.registers` | Official licence, permit, environmental and IP registers. |
| `atlas.jobs` | Vacancies from NVA and CSP and employer matching. |
| `atlas.sanctions` | Sanctions lists: download, parsing, storage and matching. |
| `atlas.maps` | Map: shared tile and cache plumbing and the base layers. |
| `atlas.maps.context` | Map overlays from official context sources: nature, environment, planning, relief, utilities. |
| `atlas.maps.vector` | Native vector store, its tiles and summaries, and the vector-layer importers. |
| `atlas.maps.realestate` | Cadastre, property facts, recorded sales, prices and parcel risks on the map. |
| `atlas.maps.mobility` | Transport, departures, walking reach, parcel lockers and community layers. |
| `atlas.maps.georiga` | GEO RĪGA open data: 2D layers, 3D buildings, terrain and reality mesh. |
| `atlas.maps.warm` | Ahead-of-use tile and snapshot preparation scripts. |

### Old → new

| Old module | New module |
| --- | --- |
| `atlas.additional_professional_sources` | `atlas.persons.additional_professional_sources` |
| `atlas.address_context` | `atlas.addresses.context` |
| `atlas.address_register` | `atlas.addresses.register` |
| `atlas.address_search_index` | `atlas.addresses.search_index` |
| `atlas.award_activity` | `atlas.procurement.award_activity` |
| `atlas.backfill_vector_bounds` | `atlas.maps.vector.backfill_bounds` |
| `atlas.bis_construction` | `atlas.procurement.bis_construction` |
| `atlas.build_ur_snapshot` | `atlas.companies.build_ur_snapshot` |
| `atlas.bulk_publish` | `atlas.core.bulk_publish` |
| `atlas.buyer_profile` | `atlas.procurement.buyer_profile` |
| `atlas.catalogue_activity` | `atlas.procurement.catalogue_activity` |
| `atlas.catalogue_orders` | `atlas.procurement.catalogue_orders` |
| `atlas.chronology` | `atlas.companies.chronology` |
| `atlas.company_events` | `atlas.companies.events` |
| `atlas.company_web_commoncrawl` | `atlas.webpresence.commoncrawl` |
| `atlas.company_web_enrichment` | `atlas.webpresence.enrichment` |
| `atlas.company_web_pipeline` | `atlas.webpresence.pipeline` |
| `atlas.company_web_publication` | `atlas.webpresence.publication` |
| `atlas.company_web_sites` | `atlas.webpresence.sites` |
| `atlas.competitors` | `atlas.companies.competitors` |
| `atlas.construction_activity` | `atlas.procurement.construction_activity` |
| `atlas.contract_history` | `atlas.procurement.contract_history` |
| `atlas.crawler` | `atlas.core.crawler` |
| `atlas.csp_employer_links` | `atlas.jobs.csp_employer_links` |
| `atlas.csp_vacancies` | `atlas.jobs.csp_vacancies` |
| `atlas.db` | `atlas.core.db` |
| `atlas.deminimis` | `atlas.funding.deminimis` |
| `atlas.discovery` | `atlas.companies.discovery` |
| `atlas.discovery_export` | `atlas.companies.discovery_export` |
| `atlas.discovery_signals` | `atlas.companies.discovery_signals` |
| `atlas.domain` | `atlas.core.domain` |
| `atlas.employer_names` | `atlas.jobs.employer_names` |
| `atlas.env_emissions` | `atlas.registers.env_emissions` |
| `atlas.environment` | `atlas.registers.environment` |
| `atlas.environment_match` | `atlas.registers.environment_match` |
| `atlas.funding` | `atlas.funding.projects` |
| `atlas.funding_indicators` | `atlas.funding.indicators` |
| `atlas.funding_overview` | `atlas.funding.overview` |
| `atlas.georiga_3d` | `atlas.maps.georiga.models_3d` |
| `atlas.georiga_catalog` | `atlas.maps.georiga.catalog` |
| `atlas.georiga_relief` | `atlas.maps.georiga.relief` |
| `atlas.identity_store` | `atlas.persons.identity_store` |
| `atlas.import_address_register` | `atlas.addresses.import_register` |
| `atlas.import_bis_construction` | `atlas.procurement.import_bis_construction` |
| `atlas.import_cadastre_vectors` | `atlas.maps.vector.import_cadastre` |
| `atlas.import_catalogue_orders` | `atlas.procurement.import_catalogue_orders` |
| `atlas.import_context_floods` | `atlas.maps.vector.import_floods` |
| `atlas.import_context_forest` | `atlas.maps.vector.import_forest` |
| `atlas.import_context_vectors` | `atlas.maps.vector.import_noise` |
| `atlas.import_csp_employer_links` | `atlas.jobs.import_csp_employer_links` |
| `atlas.import_csp_vacancies` | `atlas.jobs.import_csp_vacancies` |
| `atlas.import_deminimis` | `atlas.funding.import_deminimis` |
| `atlas.import_environment` | `atlas.registers.import_environment` |
| `atlas.import_forest_stands` | `atlas.maps.realestate.import_forest_stands` |
| `atlas.import_georiga` | `atlas.maps.georiga.import_layers` |
| `atlas.import_georiga_3d` | `atlas.maps.georiga.import_3d` |
| `atlas.import_ip_rights` | `atlas.registers.import_ip_rights` |
| `atlas.import_lad_support` | `atlas.funding.import_lad_support` |
| `atlas.import_licences` | `atlas.registers.import_licences` |
| `atlas.import_map_civic_transport` | `atlas.maps.mobility.import_civic_transport` |
| `atlas.import_map_departures` | `atlas.maps.mobility.import_departures` |
| `atlas.import_map_energy_population` | `atlas.maps.context.import_energy_population` |
| `atlas.import_map_internet` | `atlas.maps.context.import_internet` |
| `atlas.import_map_mobility` | `atlas.maps.mobility.import_transit` |
| `atlas.import_map_relief` | `atlas.maps.context.import_relief` |
| `atlas.import_map_walk` | `atlas.maps.mobility.import_walk` |
| `atlas.import_nature_vectors` | `atlas.maps.vector.import_nature` |
| `atlas.import_parcel_lockers` | `atlas.maps.mobility.import_parcel_lockers` |
| `atlas.import_planning_vectors` | `atlas.maps.vector.import_planning` |
| `atlas.import_procurement_awards` | `atlas.procurement.import_awards` |
| `atlas.import_procurement_notices` | `atlas.procurement.import_notices` |
| `atlas.import_professional_sources` | `atlas.persons.import_professional_sources` |
| `atlas.import_property_deals` | `atlas.maps.realestate.import_deals` |
| `atlas.import_register_facts` | `atlas.companies.import_register_facts` |
| `atlas.import_risk_attributes` | `atlas.maps.realestate.import_risk_attributes` |
| `atlas.import_sanctions` | `atlas.sanctions.import_lists` |
| `atlas.import_tariff_boundaries` | `atlas.maps.context.import_tariff_boundaries` |
| `atlas.import_vacancies` | `atlas.jobs.import_vacancies` |
| `atlas.importer` | `atlas.companies.import_ur` |
| `atlas.industry_catalogue` | `atlas.companies.industry_catalogue` |
| `atlas.industry_ratios` | `atlas.companies.industry_ratios` |
| `atlas.insights_api` | `atlas.companies.insights_api` |
| `atlas.ip_rights` | `atlas.registers.ip_rights` |
| `atlas.iub_complaints` | `atlas.procurement.iub_complaints` |
| `atlas.lad_support` | `atlas.funding.lad_support` |
| `atlas.licences` | `atlas.registers.licences` |
| `atlas.livestock_source` | `atlas.persons.livestock_source` |
| `atlas.lks` | `atlas.core.lks` |
| `atlas.log_privacy` | `atlas.core.log_privacy` |
| `atlas.lrpv_ip` | `atlas.registers.lrpv_ip` |
| `atlas.map_api` | `atlas.addresses.api` |
| `atlas.map_basemap` | `atlas.maps.basemap` |
| `atlas.map_cache` | `atlas.maps.cache` |
| `atlas.map_cadastral_details` | `atlas.maps.realestate.cadastral_details` |
| `atlas.map_cadastral_profile` | `atlas.maps.realestate.cadastral_profile` |
| `atlas.map_cadastre` | `atlas.maps.realestate.cadastre` |
| `atlas.map_civic_transport` | `atlas.maps.mobility.civic_transport` |
| `atlas.map_community` | `atlas.maps.mobility.community` |
| `atlas.map_construction_cases` | `atlas.maps.realestate.construction_cases` |
| `atlas.map_context_tiles` | `atlas.maps.context.tiles` |
| `atlas.map_departures` | `atlas.maps.mobility.departures` |
| `atlas.map_energy_population` | `atlas.maps.context.energy_population` |
| `atlas.map_environment` | `atlas.maps.context.environment` |
| `atlas.map_forest_overview` | `atlas.maps.vector.forest_overview` |
| `atlas.map_forest_stands` | `atlas.maps.realestate.forest_stands` |
| `atlas.map_gateway` | `atlas.maps.context.gateway` |
| `atlas.map_georiga` | `atlas.maps.georiga.layers` |
| `atlas.map_georiga_3d` | `atlas.maps.georiga.layers_3d` |
| `atlas.map_internet` | `atlas.maps.context.internet` |
| `atlas.map_market` | `atlas.maps.realestate.market` |
| `atlas.map_mobility` | `atlas.maps.mobility.transit` |
| `atlas.map_nature` | `atlas.maps.context.nature` |
| `atlas.map_parcel_lockers` | `atlas.maps.mobility.parcel_lockers` |
| `atlas.map_photo` | `atlas.maps.photo` |
| `atlas.map_planning` | `atlas.maps.context.planning` |
| `atlas.map_prices` | `atlas.maps.realestate.prices` |
| `atlas.map_property_companies` | `atlas.maps.realestate.companies` |
| `atlas.map_property_context` | `atlas.maps.realestate.context` |
| `atlas.map_property_deals` | `atlas.maps.realestate.deals` |
| `atlas.map_property_index` | `atlas.maps.realestate.index` |
| `atlas.map_property_layers` | `atlas.maps.realestate.layers` |
| `atlas.map_property_risks` | `atlas.maps.realestate.risks` |
| `atlas.map_property_tax` | `atlas.maps.realestate.tax` |
| `atlas.map_property_tiles` | `atlas.maps.realestate.tiles` |
| `atlas.map_reality` | `atlas.maps.georiga.reality` |
| `atlas.map_relief` | `atlas.maps.context.relief` |
| `atlas.map_rural_layers` | `atlas.maps.context.rural_layers` |
| `atlas.map_service` | `atlas.addresses.service` |
| `atlas.map_tariff_areas` | `atlas.maps.context.tariff_areas` |
| `atlas.map_tiles` | `atlas.maps.tiles` |
| `atlas.map_utilities` | `atlas.maps.context.utilities` |
| `atlas.map_vector_cadastre` | `atlas.maps.vector.cadastre` |
| `atlas.map_vector_context` | `atlas.maps.vector.context` |
| `atlas.map_vector_environment` | `atlas.maps.vector.environment` |
| `atlas.map_vector_nature` | `atlas.maps.vector.nature` |
| `atlas.map_vector_noise_partitions` | `atlas.maps.vector.noise_partitions` |
| `atlas.map_vector_planning` | `atlas.maps.vector.planning` |
| `atlas.map_vector_store` | `atlas.maps.vector.store` |
| `atlas.map_vector_summaries` | `atlas.maps.vector.summaries` |
| `atlas.map_walk` | `atlas.maps.mobility.walk` |
| `atlas.migrate_reality_cache` | `atlas.maps.georiga.migrate_reality_cache` |
| `atlas.nva_vacancies` | `atlas.jobs.nva_vacancies` |
| `atlas.open_data` | `atlas.core.open_data` |
| `atlas.opportunities` | `atlas.procurement.opportunities` |
| `atlas.opportunity_api` | `atlas.procurement.api` |
| `atlas.peer_benchmarks` | `atlas.companies.peer_benchmarks` |
| `atlas.people` | `atlas.persons.presentation` |
| `atlas.person_discovery` | `atlas.persons.discovery` |
| `atlas.person_enrichment` | `atlas.persons.enrichment` |
| `atlas.person_identity` | `atlas.persons.identity` |
| `atlas.person_index` | `atlas.persons.index` |
| `atlas.person_labels` | `atlas.persons.labels` |
| `atlas.person_search` | `atlas.persons.search` |
| `atlas.person_service` | `atlas.persons.service` |
| `atlas.prepare_internet_overview` | `atlas.maps.context.prepare_internet_overview` |
| `atlas.procurement` | `atlas.procurement.documents` |
| `atlas.procurement_activity` | `atlas.procurement.activity` |
| `atlas.procurement_awards` | `atlas.procurement.awards` |
| `atlas.procurement_market` | `atlas.procurement.market` |
| `atlas.procurement_notices` | `atlas.procurement.notices` |
| `atlas.procurement_overview` | `atlas.procurement.overview` |
| `atlas.professional_importer` | `atlas.persons.professional_importer` |
| `atlas.professional_models` | `atlas.persons.professional_models` |
| `atlas.professional_service` | `atlas.persons.professional_service` |
| `atlas.ptac_licences` | `atlas.registers.ptac_licences` |
| `atlas.ptac_records` | `atlas.registers.ptac_records` |
| `atlas.publication` | `atlas.core.publication` |
| `atlas.pvd_licences` | `atlas.registers.pvd_licences` |
| `atlas.rankings` | `atlas.companies.rankings` |
| `atlas.register_facts` | `atlas.companies.register_facts` |
| `atlas.registration_numbers` | `atlas.core.registration_numbers` |
| `atlas.regulated_professional_sources` | `atlas.persons.regulated_professional_sources` |
| `atlas.relationship_network` | `atlas.companies.relationship_network` |
| `atlas.sanctions` | `atlas.sanctions.service` |
| `atlas.sanctions_download` | `atlas.sanctions.download` |
| `atlas.sanctions_entries` | `atlas.sanctions.entries` |
| `atlas.sanctions_lists` | `atlas.sanctions.lists` |
| `atlas.sanctions_matching` | `atlas.sanctions.matching` |
| `atlas.sanctions_names` | `atlas.sanctions.names` |
| `atlas.sanctions_parse_lv` | `atlas.sanctions.parse_lv` |
| `atlas.sanctions_parse_xml` | `atlas.sanctions.parse_xml` |
| `atlas.sanctions_sources` | `atlas.sanctions.sources` |
| `atlas.sanctions_store` | `atlas.sanctions.store` |
| `atlas.sprk_licences` | `atlas.registers.sprk_licences` |
| `atlas.suppress` | `atlas.persons.suppress` |
| `atlas.tender_matches` | `atlas.procurement.tender_matches` |
| `atlas.universal_search` | `atlas.companies.universal_search` |
| `atlas.ur_interest_representatives` | `atlas.companies.ur_interest_representatives` |
| `atlas.vacancies` | `atlas.jobs.vacancies` |
| `atlas.vid_registers` | `atlas.registers.vid_registers` |
| `atlas.vvd_permits` | `atlas.registers.vvd_permits` |
| `atlas.wage_index` | `atlas.companies.wage_index` |
| `atlas.wages` | `atlas.companies.wages` |
| `atlas.warm_basemap` | `atlas.maps.warm.basemap` |
| `atlas.warm_cadastre_vectors` | `atlas.maps.warm.cadastre_vectors` |
| `atlas.warm_forest_overview` | `atlas.maps.warm.forest_overview` |
| `atlas.warm_layers` | `atlas.maps.warm.layers` |
| `atlas.warm_map_vectors` | `atlas.maps.warm.vectors` |
| `atlas.warm_nature_environment` | `atlas.maps.warm.nature_environment` |
| `atlas.warm_occupied_vectors` | `atlas.maps.warm.occupied_vectors` |
| `atlas.warm_photo_tiles` | `atlas.maps.warm.photo_tiles` |
| `atlas.warm_reality_tiles` | `atlas.maps.warm.reality_tiles` |
| `atlas.zva_licences` | `atlas.registers.zva_licences` |
