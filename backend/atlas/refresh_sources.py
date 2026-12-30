"""Every refreshable source: its importer command, cadence, publisher and size measure.

Data only; ``atlas.refresh`` runs these. Approval for scheduled fetching is per source
(docs/refresh.md lists them with the reasons for each cadence).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    name: str
    command: tuple[str, ...]  # arguments after ``python -m``; runs from the repository root
    cadence: str
    publisher: str
    measure: str | None = None  # "SELECT count(*) ..." or "file:<path or glob under the repo root>"
    after: tuple[str, ...] = ()
    timeout: int = 2 * 3600
    note: str = ""


def _licences(register, publisher):
    return Source(
        f"licences-{register}",
        ("atlas.registers.import_licences", register),
        "weekly",
        publisher,
        f"SELECT count(*) FROM licences WHERE source_key LIKE '{register}:%'",
    )


# In dependency order: a source runs after every source it names in ``after`` (when both run).
SOURCES = (
    Source(
        "ur-snapshot",
        ("atlas.companies.build_ur_snapshot",),
        "daily",
        "UR, VID (data.gov.lv)",
        "file:.runtime/ur-source/SQLite/ur_data.db",
        note="Base company register and VID files",
    ),
    Source(
        "ur-register",
        ("atlas.companies.import_ur", ".runtime/ur-source/SQLite/ur_data.db"),
        "daily",
        "UR, VID",
        "SELECT count(*) FROM companies",
        ("ur-snapshot",),
        note="Also rebuilds the discovery index",
    ),
    Source(
        "funding",
        ("atlas.funding.projects", ".runtime/ur-source"),
        "weekly",
        "CFLA (data.gov.lv)",
        "SELECT count(*) FROM funding_projects",
        ("ur-snapshot",),
    ),
    Source(
        "funding-indicators",
        ("atlas.funding.indicators", ".runtime/funding-evidence", "--download"),
        "weekly",
        "CFLA",
        "SELECT count(*) FROM funding_indicators",
    ),
    Source(
        "opportunities",
        ("atlas.procurement.opportunities", "--folder", ".runtime/opportunities"),
        "weekly",
        "EIS procurement plans",
        "SELECT count(*) FROM procurement_opportunities",
    ),
    _licences("ptac", "PTAC"),
    _licences("vid", "VID"),
    _licences("zva", "ZVA"),
    _licences("pvd", "PVD"),
    _licences("sprk", "SPRK"),
    Source(
        "register-facts",
        ("atlas.companies.import_register_facts", "all"),
        "weekly",
        "PTAC, VID, UR, IUB",
        "SELECT count(*) FROM register_facts",
    ),
    Source(
        "sanctions",
        ("atlas.sanctions.import_lists",),
        "daily",
        "EU, UN, OFAC, UK, FID, UR",
        "SELECT count(*) FROM sanctions_entries",
    ),
    Source(
        "ip-rights",
        ("atlas.registers.import_ip_rights",),
        "weekly",
        "Patentu valde",
        "SELECT count(*) FROM ip_rights",
    ),
    Source(
        "environment-permits",
        ("atlas.registers.import_environment", "permits"),
        "weekly",
        "VVD",
        "SELECT count(*) FROM env_permits",
    ),
    Source(
        "environment-emissions",
        ("atlas.registers.import_environment", "emissions"),
        "monthly",
        "EC, EEA",
    ),
    Source(
        "vacancies",
        ("atlas.jobs.import_vacancies",),
        "daily",
        "NVA",
        note="Open ads; the count may fall",
    ),
    Source("csp-vacancies", ("atlas.jobs.import_csp_vacancies",), "daily", "CSP"),
    Source(
        "csp-employer-links",
        ("atlas.jobs.import_csp_employer_links",),
        "daily",
        "CSP",
        after=("csp-vacancies",),
    ),
    Source(
        "bis-professionals",
        ("atlas.persons.professional_importer",),
        "weekly",
        "BIS",
        "SELECT count(*) FROM professional_profiles",
    ),
    Source(
        "professional-lmb", ("atlas.persons.import_professional_sources", "lmb"), "weekly", "LMB"
    ),
    Source(
        "professional-lad", ("atlas.persons.import_professional_sources", "lad"), "weekly", "LAD"
    ),
    Source(
        "procurement-notices",
        ("atlas.procurement.import_notices",),
        "daily",
        "EIS, IUB",
        note="Open tenders; the count may fall",
    ),
    Source(
        "procurement-awards",
        ("atlas.procurement.import_awards",),
        "daily",
        "IUB",
        "SELECT count(*) FROM procurement_awards",
    ),
    Source(
        "catalogue-orders",
        ("atlas.procurement.import_catalogue_orders",),
        "weekly",
        "EIS e-catalogue",
        "SELECT count(*) FROM catalogue_order_totals",
    ),
    Source(
        "deminimis",
        ("atlas.funding.import_deminimis",),
        "weekly",
        "VID de minimis",
        "SELECT count(*) FROM deminimis_awards",
        note="Rolling 3 years: drops a year each January",
    ),
    Source(
        "lad-support",
        ("atlas.funding.import_lad_support",),
        "monthly",
        "LAD",
        "SELECT count(*) FROM lad_support_payments",
        note="Replaced each financial year",
    ),
    Source(
        "bis-construction",
        ("atlas.procurement.import_bis_construction",),
        "weekly",
        "BIS",
        "SELECT count(*) FROM bis_construction_cases",
    ),
    Source(
        "cadastre",
        ("atlas.maps.vector.import_cadastre", "--all"),
        "monthly",
        "VZD (data.gov.lv)",
        "file:.runtime/cadastre.sqlite",
        timeout=4 * 3600,
    ),
    Source(
        "nature-environment",
        ("atlas.maps.warm.nature_environment", "--refresh"),
        "weekly",
        "DAP, VVD",
        "file:.runtime/map-environment",
    ),
    Source(
        "nature-vectors",
        ("atlas.maps.vector.import_nature",),
        "weekly",
        "DAP",
        "file:.runtime/map-vectors/nature.sqlite",
        ("nature-environment",),
    ),
    Source(
        "environment-vectors",
        ("atlas.maps.vector.environment",),
        "weekly",
        "VVD",
        "file:.runtime/map-vectors/environment.sqlite",
        ("nature-environment",),
    ),
    Source(
        "noise",
        ("atlas.maps.vector.import_noise", "--refresh"),
        "monthly",
        "Rīga, LDz, Rīgas lidosta",
        "file:.runtime/context-vectors/noise.sqlite",
    ),
    Source(
        "noise-partitions",
        ("atlas.maps.vector.noise_partitions",),
        "monthly",
        "derived",
        after=("noise",),
    ),
    Source(
        "floods",
        ("atlas.maps.vector.import_floods", "--refresh"),
        "monthly",
        "LVĢMC",
        "file:.runtime/context-vectors/flood*.sqlite",
    ),
    Source(
        "forest",
        ("atlas.maps.vector.import_forest", "--refresh"),
        "monthly",
        "VMD",
        "file:.runtime/context-vectors/forest.sqlite",
        timeout=4 * 3600,
        note="Needs bsdtar (libarchive) for the 7-Zip archives",
    ),
    Source(
        "forest-stands",
        ("atlas.maps.realestate.import_forest_stands",),
        "monthly",
        "VMD",
        "file:.runtime/forest-stands/stands.sqlite",
        ("forest",),
    ),
    Source(
        "planning",
        ("atlas.maps.vector.import_planning", "--refresh"),
        "weekly",
        "VARAM TAPIS",
        "file:.runtime/planning-vectors/*.sqlite",
        note="Host refuses connections from outside Latvia",
    ),
    Source(
        "property-deals",
        ("atlas.maps.realestate.import_deals",),
        "monthly",
        "VZD",
        "file:.runtime/property-deals/deals.sqlite",
        note="After VZD's 10th-of-month publication",
    ),
    Source(
        "property-index",
        ("atlas.maps.realestate.index",),
        "monthly",
        "VZD",
        "file:.runtime/map-property-index/*.sqlite",
        ("property-deals",),
    ),
    Source(
        "map-prices", ("atlas.maps.realestate.prices",), "monthly", "VZD", after=("property-deals",)
    ),
    Source(
        "map-summaries",
        ("atlas.maps.vector.summaries", "all"),
        "monthly",
        "derived",
        after=("cadastre", "nature-vectors", "environment-vectors", "noise", "floods", "forest"),
    ),
    Source(
        "georiga",
        ("atlas.maps.georiga.import_layers",),
        "weekly",
        "GEO RĪGA",
        "file:.runtime/map-georiga",
    ),
    Source(
        "georiga-3d-lod2",
        ("atlas.maps.georiga.import_3d", "lod2"),
        "monthly",
        "GEO RĪGA",
        timeout=6 * 3600,
    ),
    Source("georiga-3d-lod1", ("atlas.maps.georiga.import_3d", "lod1"), "monthly", "GEO RĪGA"),
    Source(
        "georiga-3d-dtm",
        ("atlas.maps.georiga.import_3d", "dtm"),
        "monthly",
        "GEO RĪGA",
        timeout=6 * 3600,
    ),
    Source(
        "parcel-lockers",
        ("atlas.maps.mobility.import_parcel_lockers",),
        "daily",
        "Omniva, Venipak, SmartPosti, LP",
    ),
    Source(
        "map-mobility", ("atlas.maps.mobility.import_transit",), "weekly", "Rīgas satiksme, OSM"
    ),
    Source(
        "map-departures",
        ("atlas.maps.mobility.import_departures",),
        "weekly",
        "Rīgas satiksme, ATD, Vivi",
    ),
    Source(
        "address-register", ("atlas.addresses.import_register",), "monthly", "VZD address register"
    ),
    Source(
        "heating-arrears",
        ("atlas.maps.context.import_heating_arrears",),
        "daily",
        "Rīgas Siltums",
        "file:.runtime/utility-sources/heating-arrears/active.json",
        timeout=600,
        note="Monthly list, checked daily; matched to the last address register",
    ),
)
BY_NAME = {s.name: s for s in SOURCES}
