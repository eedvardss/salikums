"""Registry of the official sanctions lists: where each is published and under what licence.

Sources (never OpenSanctions, whose licence forbids commercial reuse):

* ``eu_fsf``  — EU Financial Sanctions Files consolidated list (XML 1.1), European
  Commission reuse notice (Decision 2011/833/EU, attribution).
* ``un_sc``   — UN Security Council Consolidated List (XML), UN terms of use.
* ``ofac_sdn`` / ``ofac_cons`` — US Treasury OFAC SDN and consolidated non-SDN
  lists (XML), US Government works in the public domain.
* ``uk_fcdo`` — UK Sanctions List (FCDO, XML), Open Government Licence v3.0.
* ``lv_fid``  — FID data.gov.lv dataset of sanctions subjects whose funds or
  economic resources are frozen in Latvia (XLSX), CC0.
* ``lv_ur``   — UR data.gov.lv "Informācija par sankciju riskiem" (CSV), CC0:
  persons in UR registers subject to sanctions and the entities they hold roles in.

``hosts`` is the allow-list a download (including redirects) may reach.
"""

SOURCES = {
    "eu_fsf": {
        "title": "ES finanšu sankciju konsolidētais saraksts",
        "short": "ES",
        "publisher": "Eiropas Komisija",
        "list_url": "https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions",
        "resource_url": "https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw",
        "hosts": ("webgate.ec.europa.eu",),
        "licence": "Eiropas Komisijas atkalizmantošanas paziņojums (Lēmums 2011/833/ES)",
        "licence_url": "https://commission.europa.eu/legal-notice_en",
    },
    "un_sc": {
        "title": "ANO Drošības padomes konsolidētais sankciju saraksts",
        "short": "ANO",
        "publisher": "ANO Drošības padome",
        "list_url": "https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list",
        "resource_url": "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
        "hosts": ("scsanctions.un.org", "unsolprodfiles.blob.core.windows.net"),
        "licence": "ANO tīmekļa vietnes lietošanas noteikumi",
        "licence_url": "https://www.un.org/en/about-us/terms-of-use",
    },
    "ofac_sdn": {
        "title": "OFAC SDN saraksts",
        "short": "OFAC SDN",
        "publisher": "ASV Valsts kases OFAC",
        "list_url": "https://ofac.treasury.gov/sanctions-list-service",
        "resource_url": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.XML",
        "hosts": (
            "sanctionslistservice.ofac.treas.gov",
            "wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com",
        ),
        "licence": "ASV valdības darbs, publiskais īpašums",
        "licence_url": "https://www.usa.gov/government-copyright",
    },
    "ofac_cons": {
        "title": "OFAC konsolidētais (ne-SDN) saraksts",
        "short": "OFAC ne-SDN",
        "publisher": "ASV Valsts kases OFAC",
        "list_url": "https://ofac.treasury.gov/sanctions-list-service",
        "resource_url": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONSOLIDATED.XML",
        "hosts": (
            "sanctionslistservice.ofac.treas.gov",
            "wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com",
        ),
        "licence": "ASV valdības darbs, publiskais īpašums",
        "licence_url": "https://www.usa.gov/government-copyright",
    },
    "uk_fcdo": {
        "title": "Apvienotās Karalistes sankciju saraksts",
        "short": "AK",
        "publisher": "AK Ārlietu, Sadraudzības un attīstības birojs (FCDO)",
        "list_url": "https://www.gov.uk/government/publications/the-uk-sanctions-list",
        "resource_url": "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml",
        "hosts": ("sanctionslist.fcdo.gov.uk",),
        "licence": "Open Government Licence v3.0",
        "licence_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
    },
    "lv_fid": {
        "title": "FID: Latvijā iesaldēti sankciju subjektu līdzekļi",
        "short": "FID iesaldētie līdzekļi",
        "publisher": "Finanšu izlūkošanas dienests",
        "list_url": "https://data.gov.lv/dati/dataset/sankciju-subjektu-lidzekli-un-saimnieciskie-resursi-kas-iesaldeti-latvija",
        "package": "sankciju-subjektu-lidzekli-un-saimnieciskie-resursi-kas-iesaldeti-latvija",
        "organization": "finansu-izlukosanas-dienests",
        "hosts": ("data.gov.lv",),
        "licence": "CC0 1.0",
        "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    },
    "lv_ur": {
        "title": "UR: informācija par sankciju riskiem",
        "short": "UR sankciju riski",
        "publisher": "Uzņēmumu reģistrs",
        "list_url": "https://data.gov.lv/dati/dataset/sanctions",
        "package": "sanctions",
        "organization": "ur",
        "hosts": ("data.gov.lv",),
        "licence": "CC0 1.0",
        "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    },
}
