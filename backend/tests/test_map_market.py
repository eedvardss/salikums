from datetime import date

from atlas.maps.realestate import market

TODAY = date(2026, 10, 2)
POINT = (24.179, 56.885)


def land(n=1, **change):
    return {
        "DeaId": n,
        "reference": f"{n:011}",
        "DeaDate": "2026-08-12T00:00:00",
        "DeaAmount": 10000 + n * 1000,
        "Std": "Public address",
        "DdE": POINT[0],
        "DdN": POINT[1],
        "ParCount": 1,
        "ParCadNrList": f"{n:011}",
        "ParShareParts": "1",
        "ParNrOfShares": "1",
        "ParTotalArea": 1000,
        "PurCode": "0601",
        **change,
    }


def summarize(rows, kind="land"):
    return market.summarize(rows, *POINT, kind, "0601" if kind == "land" else "", TODAY, {})


def test_whole_same_use_unique_sale_sample_and_median():
    rows = [land(n) for n in range(1, 6)]
    result = summarize(
        [
            *rows,
            land(1),
            land(6, ParShareParts="1", ParNrOfShares="2"),
            land(7, ParCount=2),
            land(8, PurCode="0101"),
        ]
    )
    assert result["count"] == 5
    assert result["statistics"]["medianPriceM2"] == 13
    assert result["statistics"]["middleHalfLowM2"] == 12
    assert result["statistics"]["middleHalfHighM2"] == 14
    assert result["excluded"]["ownershipOrBundle"] == 3
    assert result["excluded"]["duplicateRows"] == 1


def test_wrong_radius_old_future_and_invalid_price_excluded():
    result = summarize(
        [
            land(1),
            land(2, DdN=57.0),
            land(3, DeaDate="2023-01-01"),
            land(4, DeaDate="2027-01-01"),
            land(5, DeaAmount=0),
            land(6, DdE=float("nan")),
        ]
    )
    assert result["count"] == 1 and result["statistics"] is None
    assert result["excluded"]["outsideRadius"] == 1
    assert result["excluded"]["invalid"] == 4


def test_conflicting_rows_never_become_a_complete_sale():
    result = summarize([land(1), land(1, DeaAmount=20000)])
    assert result["count"] == 0 and result["statistics"] is None


def test_truncated_source_never_presents_full_sample_statistics():
    result = summarize([land(n) for n in range(1, market._LIMIT + 2)])
    assert result["limited"] is True
    assert result["statistics"] is None
    assert result["annual"] == []
    assert len(result["items"]) == 12


def test_house_price_includes_land_but_area_is_building_area():
    house = land(
        1,
        reference="12345678901001",
        BuiCount=1,
        BuiUtCode=1110,
        BuiShareParts=1,
        BuiNrOfShares=1,
        BuiTotalArea=200,
        ParCount=1,
        ParShareParts=1,
        ParNrOfShares=1,
        ParTotalArea=1000,
        DeaAmount=200000,
    )
    result = summarize([house], "house")
    assert result["items"][0]["priceM2"] == 1000
    assert result["items"][0]["areaM2"] == 200
    assert summarize([{**house, "BuiCount": 2}], "house")["count"] == 0
    assert summarize([{**house, "ParShareParts": 1, "ParNrOfShares": 2}], "house")["count"] == 0


def test_apartment_common_land_shares_do_not_exclude_whole_apartment():
    apartment = land(
        1,
        reference="12345678901001001",
        FlatCount=1,
        PregCount=0,
        PregShareParts="1",
        PregNrOfShares=1,
        FlatTotalArea=50,
        PregTotalArea=50,
        ParShareParts="50",
        ParNrOfShares="2000",
        DeaAmount=50000,
    )
    assert summarize([apartment], "apartment")["count"] == 1
    assert (
        summarize([{**apartment, "PregShareParts": "1", "PregNrOfShares": 2}], "apartment")["count"]
        == 0
    )


def test_query_uses_real_date_period_and_exact_official_join():
    query = market._query(*POINT, "land", "0601", TODAY)
    assert "ParCadNrList" in query and "2023-10-02" in query and "2026-10-02" in query
    assert "d.\"PurCode\" = '0601'" in query
    assert "CuprPers" not in query and "PrevPers" not in query
    assert market.window_start(date(2024, 2, 29)) == date(2021, 2, 28)


def test_flat_sold_with_another_premises_group_is_a_bundle():
    # Real VZD deal 1285263: one flat plus a 40.7 m² non-residential group, PregCount=1.
    apartment = land(
        1,
        reference="12345678901001001",
        FlatCount=1,
        PregCount=1,
        PregShareParts="1",
        PregNrOfShares=1,
        FlatTotalArea=99,
        PregTotalArea=99,
        DeaAmount=22000,
    )
    result = summarize([apartment], "apartment")
    assert result["count"] == 0 and result["excluded"]["ownershipOrBundle"] == 1
