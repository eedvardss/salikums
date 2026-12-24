from atlas.webpresence import site_rules, site_scan

REGISTRY = {
    "40003900023": {
        "registration_number": "40003900023",
        "name": 'Akciju sabiedrība "TESTI-A"',
        "address": "",
        "natural_person": False,
    },
    "40103111111": {
        "registration_number": "40103111111",
        "name": 'SIA "Web Studija"',
        "address": "",
        "natural_person": False,
    },
    "40103222222": {
        "registration_number": "40103222222",
        "name": 'SIA "Klients Viens"',
        "address": "",
        "natural_person": False,
    },
}


def page(html, url="https://testi.lv/kontakti"):
    return site_scan.SitePage(html, url)


def test_owner_named_with_number_after_legal_label():
    found = site_rules.owner_matches(
        page('<footer>Rekvizīti AS "TESTI-A" Reģ. Nr. 40003900023</footer>'), REGISTRY
    )
    assert list(found) == ["40003900023"]
    assert found["40003900023"]["rule"] == site_rules.RULE


def test_number_without_legal_label_is_not_ownership():
    assert site_rules.owner_matches(page("<p>TESTI-A 40003900023</p>"), REGISTRY) == {}


def test_web_studio_credit_and_client_lists_are_not_owners():
    html = (
        '<p>Mājas lapu izstrādāja SIA "Web Studija", reģ. nr. 40103111111</p>'
        '<p>Mūsu klienti: SIA "Klients Viens" reģ. nr. 40103222222</p>'
    )
    assert site_rules.owner_matches(page(html), REGISTRY) == {}


def test_main_phone_prefers_tel_link_and_skips_people():
    html = (
        '<header><a href="tel:+37160000012">60 000 012</a></header>'
        "<p>Tālr.: 60000012</p>"
        '<p>Valdes priekšsēdētājs Jānis Paraudziņš, tālr. <a href="tel:20000013">20000013</a></p>'
    )
    phone = site_rules.main_phone([page(html)])
    assert phone["number"] == "+37160000012"


def test_main_phone_abstains_on_a_tie():
    html = '<a href="tel:60000012">x</a> <a href="tel:60000098">y</a>'
    assert site_rules.main_phone([page(html)]) is None


def test_icon_candidates_prefer_large_declared_icons():
    html = (
        '<link rel="icon" href="/f16.png" sizes="16x16">'
        '<link rel="apple-touch-icon" href="/touch.png">'
        '<link rel="icon" href="/f192.png" sizes="192x192">'
    )
    urls = site_scan.icon_candidates(page(html, "https://testi.lv/"))
    assert urls[:3] == [
        "https://testi.lv/f192.png",
        "https://testi.lv/touch.png",
        "https://testi.lv/f16.png",
    ]
    assert urls[-1] == "https://testi.lv/favicon.ico"


def test_site_key_drops_www():
    assert site_rules.site_key("https://www.Testi.lv/x") == "testi.lv"


def test_template_numbers_are_not_phones():
    assert site_rules._phone("+371 20000000") is None
    assert site_rules._phone("21234567") is None
    assert site_rules._phone("+371 60 000 012") == "+37160000012"


def test_importer_site_beats_a_brand_site_showing_its_number():
    owners = {"40003900020": {"rule": site_rules.RULE}}
    own = {
        "host": "testex.lv",
        "owners": owners,
        "job": {"host": "testex.lv", "expected": "40003900020", "source": "published"},
    }
    brand = {
        "host": "zimols-paraugs.lv",
        "owners": owners,
        "job": {"host": "zimols-paraugs.lv", "source": "seed"},
    }
    rank = lambda r: site_rules.site_rank(r, "40003900020", '"Testex" SIA')
    assert rank(own) > rank(brand)
    assert site_rules.host_name_score("www.testi.lv", 'Akciju sabiedrība "TESTI-A"') > 0
    assert site_rules.host_name_score("testex.lv", '"Testex" SIA') > 0
    assert site_rules.host_name_score("zimols-paraugs.lv", '"Testex" SIA') == 0


def test_previously_verified_site_wins_when_no_domain_names_the_company():
    owners = {"40103111111": {"rule": site_rules.RULE}}
    old = {
        "host": "longer-brand.lv",
        "owners": owners,
        "job": {"host": "longer-brand.lv", "expected": "40103111111", "source": "published"},
    }
    new = {"host": "brand.lv", "owners": owners, "job": {"host": "brand.lv", "source": "seed"}}
    rank = lambda r: site_rules.site_rank(r, "40103111111", 'SIA "Web Studija"')
    assert rank(old) > rank(new)


def test_subdomains_and_partial_names_rank_below_the_main_domain():
    owners = {"40003900014": {"rule": site_rules.RULE}}
    main = {
        "host": "paraugalus.lv",
        "owners": owners,
        "job": {"host": "paraugalus.lv", "source": "seed"},
    }
    staging = {
        "host": "staging.paraugalus.lv",
        "owners": owners,
        "job": {"host": "staging.paraugalus.lv", "expected": "40003900014", "source": "published"},
    }
    rank = lambda r: site_rules.site_rank(r, "40003900014", 'Akciju sabiedrība "Paraugalus"')
    assert rank(main) > rank(staging)
    assert site_rules.host_name_score("fonds.testvieta.lv", '"Testa izpētes fonds"') == 0
    assert site_rules.host_name_score("tt-buve.lv", 'SIA "TT-BŪVE"') == 3
    assert site_rules.host_name_score("parotests.lv", 'Akciju sabiedrība "PAROTESTS"') == 3
    assert site_rules.host_name_score("parotestsmajas.lv", 'Akciju sabiedrība "PAROTESTS"') == 2
    assert site_rules.host_name_score("testbuves.lv", 'SIA "TT-BŪVE"') == 1


def test_address_pattern_matches_street_and_house_number_only():
    p = site_rules.address_pattern("Rīga, Piemēru iela 40 - 27")
    from atlas.webpresence.page_evidence import normalized

    assert p.search(normalized("Mūs atradīsiet Piemēru ielā 40, Rīgā"))
    assert p.search(normalized("Piemeru iela 40-27"))
    assert not p.search(normalized("Piemēru iela 400"))
    assert not p.search(normalized("Tērparauga iela 40"))
    assert site_rules.address_pattern("Jēkabpils, Rīgparauga iela 216B").search(
        normalized("Rīgparauga iela 216 B")
    )
    assert site_rules.address_pattern(
        "Ķekavas nov., Ķekavas pag., Rāmava, Liepparauga aleja 4"
    ).search(normalized("Liepparauga aleja 4, Rāmava"))
    assert site_rules.address_pattern('Siguldas nov., Mores pag., "Kalnieši"') is None


GROUP = {
    "42103900001": {
        "registration_number": "42103900001",
        "name": 'SIA "TESTMETS"',
        "address": "Daugavpils, Ķiršparauga iela 21K",
        "natural_person": False,
    },
    "40203900008": {
        "registration_number": "40203900008",
        "name": 'SIA "TESTMETS LATVIJA"',
        "address": "Rīga, Krastparauga iela 7",
        "natural_person": False,
    },
}


def test_name_domain_needs_name_and_registered_address_on_a_page():
    contact = page(
        "<h1>Testmets</h1><p>Mūsu birojs: Ķiršparauga iela 21K, Daugavpils</p>",
        "https://testmets.lv/kontakti/",
    )
    assert (
        site_rules.name_proof([contact], GROUP["42103900001"])["rule"] == site_rules.NAME_PROOF_RULE
    )
    assert site_rules.name_proof([contact], GROUP["40203900008"]) is None
    elsewhere = page("<h1>Testmets</h1><p>Rīga, Piemēru iela 1</p>", "https://testmets.lv/")
    assert site_rules.name_proof([elsewhere], GROUP["42103900001"]) is None
    no_name = page("<p>Ķiršparauga iela 21K, Daugavpils</p>", "https://testmets.lv/")
    assert site_rules.name_proof([no_name], GROUP["42103900001"]) is None


class FakeFetcher:
    def __init__(self, html):
        self.html = html

    def page(self, url):
        return page(self.html, url)


def test_scan_attributes_a_name_domain_only_to_the_one_company_with_proof(tmp_path, monkeypatch):
    monkeypatch.setattr(site_scan, "best_icon", lambda *a: None)
    job = {"host": "testmets.lv", "candidates": list(GROUP)}
    result = site_scan.scan_site(
        job,
        FakeFetcher("<h1>Testmets</h1><p>Ķiršparauga iela 21K, Daugavpils</p>"),
        GROUP,
        tmp_path,
    )
    assert list(result["owners"]) == ["42103900001"]
    shared = {n: {**c, "address": "Daugavpils, Ķiršparauga iela 21K"} for n, c in GROUP.items()}
    result = site_scan.scan_site(
        job,
        FakeFetcher("<h1>Testmets</h1><p>Ķiršparauga iela 21K, Daugavpils</p>"),
        shared,
        tmp_path,
    )
    assert result["owners"] == {} and result["ambiguous_name_proof"] == sorted(GROUP)


def test_name_proof_excerpt_shows_the_matched_address():
    text = (
        "<p>"
        + "Ēģīļņšžū ™ ½ " * 40
        + "</p><h1>Testmets</h1><p>Mūsu birojs: Ķiršparauga iela 21K, Daugavpils</p>"
    )
    proof = site_rules.name_proof([page(text, "https://testmets.lv/")], GROUP["42103900001"])
    assert "Ķiršparauga iela 21K" in proof["excerpt"]


def test_name_proof_abstains_when_another_registration_number_sits_at_the_address():
    known = {**GROUP, "40103900025": {"registration_number": "40103900025", "name": "SIA Cits"}}
    text = "<h1>Testmets</h1><p>Rekvizīti SIA Cits Reģ. Nr. 40103900025, Ķiršparauga iela 21K, Daugavpils</p>"
    assert (
        site_rules.name_proof([page(text, "https://testmets.lv/")], GROUP["42103900001"], known)
        is None
    )
    phone = "<h1>Testmets</h1><p>Tālr. 37120000024, Ķiršparauga iela 21K, Daugavpils</p>"
    assert site_rules.name_proof([page(phone, "https://testmets.lv/")], GROUP["42103900001"], known)
    own = "<h1>Testmets</h1><p>SIA Testmets Reģ. Nr. 42103900001, Ķiršparauga iela 21K, Daugavpils</p>"
    assert site_rules.name_proof([page(own, "https://testmets.lv/")], GROUP["42103900001"])


def test_the_currently_published_site_wins_a_tie_with_a_shorter_new_one():
    owners = {"40103111111": {"rule": site_rules.RULE}}
    current = {
        "host": "testvecmate.lv",
        "owners": owners,
        "job": {"host": "testvecmate.lv", "source": "CC"},
    }
    newer = {"host": "testfem.lv", "owners": owners, "job": {"host": "testfem.lv", "source": "CC"}}
    rank = lambda r: site_rules.site_rank(r, "40103111111", 'SIA "Web Studija"', "testvecmate.lv")
    assert rank(current) > rank(newer)


def test_a_previously_verified_own_domain_beats_a_campaign_site_showing_the_number():
    verified = {
        "host": "testwerk.lv",
        "owners": {},
        "job": {"host": "testwerk.lv", "expected": "40003900031", "source": "published"},
    }
    campaign = {
        "host": "kampana-nulle.lv",
        "owners": {"40003900031": {"rule": site_rules.RULE}},
        "job": {"host": "kampana-nulle.lv", "source": "CC"},
    }
    rank = lambda r: site_rules.site_rank(r, "40003900031", "Testwerk Latvija SIA")
    assert rank(verified) > rank(campaign)
