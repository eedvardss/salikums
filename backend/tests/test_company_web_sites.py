from atlas import company_web_sites as sites

REGISTRY = {
    '40003900023': {'registration_number': '40003900023', 'name': 'Akciju sabiedrība "TESTI-A"', 'address': '', 'natural_person': False},
    '40103111111': {'registration_number': '40103111111', 'name': 'SIA "Web Studija"', 'address': '', 'natural_person': False},
    '40103222222': {'registration_number': '40103222222', 'name': 'SIA "Klients Viens"', 'address': '', 'natural_person': False},
}


def page(html, url='https://testi.lv/kontakti'):
    return sites.SitePage(html, url)


def test_owner_named_with_number_after_legal_label():
    found = sites.owner_matches(page('<footer>Rekvizīti AS "TESTI-A" Reģ. Nr. 40003900023</footer>'), REGISTRY)
    assert list(found) == ['40003900023']
    assert found['40003900023']['rule'] == sites.RULE


def test_number_without_legal_label_is_not_ownership():
    assert sites.owner_matches(page('<p>TESTI-A 40003900023</p>'), REGISTRY) == {}


def test_web_studio_credit_and_client_lists_are_not_owners():
    html = (
        '<p>Mājas lapu izstrādāja SIA "Web Studija", reģ. nr. 40103111111</p>'
        '<p>Mūsu klienti: SIA "Klients Viens" reģ. nr. 40103222222</p>'
    )
    assert sites.owner_matches(page(html), REGISTRY) == {}


def test_main_phone_prefers_tel_link_and_skips_people():
    html = (
        '<header><a href="tel:+37167123456">67 123 456</a></header>'
        '<p>Tālr.: 67123456</p>'
        '<p>Valdes priekšsēdētājs Jānis Paraudziņš, tālr. <a href="tel:29111111">29111111</a></p>'
    )
    phone = sites.main_phone([page(html)])
    assert phone['number'] == '+37167123456'


def test_main_phone_abstains_on_a_tie():
    html = '<a href="tel:67123456">x</a> <a href="tel:67998123">y</a>'
    assert sites.main_phone([page(html)]) is None


def test_icon_candidates_prefer_large_declared_icons():
    html = (
        '<link rel="icon" href="/f16.png" sizes="16x16">'
        '<link rel="apple-touch-icon" href="/touch.png">'
        '<link rel="icon" href="/f192.png" sizes="192x192">'
    )
    urls = sites.icon_candidates(page(html, 'https://testi.lv/'))
    assert urls[:3] == ['https://testi.lv/f192.png', 'https://testi.lv/touch.png', 'https://testi.lv/f16.png']
    assert urls[-1] == 'https://testi.lv/favicon.ico'


def test_site_key_drops_www():
    assert sites.site_key('https://www.Testi.lv/x') == 'testi.lv'


def test_template_numbers_are_not_phones():
    assert sites._phone('+371 20000000') is None
    assert sites._phone('21234567') is None
    assert sites._phone('+371 67 123 456') == '+37167123456'
