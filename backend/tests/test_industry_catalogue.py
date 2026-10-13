from atlas.industry_catalogue import catalogue, industry_options


def test_official_catalogue_contains_latvian_names_and_codes():
    rows=catalogue()
    assert len(rows)>900
    assert rows['6210']['code']=='62.10'
    assert 'programmē' in rows['6210']['name'].lower()
    assert all(k.isdigit() and r['name'] and '\n' not in r['name'] for k,r in rows.items())

def test_options_roll_up_available_codes_without_inventing_unknown_names():
    rows=industry_options([{'industry':'62.10','count':2},{'industry':'6210','count':3},{'industry':'6290','count':4},{'industry':'9999','count':1}])
    by_code={r['industry']:r for r in rows}
    assert by_code['62']['count']==9
    assert by_code['6210']['count']==5
    assert by_code['9999']['name'] is None
    assert '01' not in by_code


def test_identical_single_child_category_is_not_repeated():
    rows=industry_options([{'industry':'6920','count':3}])
    assert '6920' in {r['industry'] for r in rows}
    assert '692' not in {r['industry'] for r in rows}
