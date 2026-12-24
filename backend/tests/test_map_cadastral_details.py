import pytest

from atlas.maps.realestate import cadastral_details as details
from atlas.maps.realestate import tax


def test_housing_bands_follow_the_law():
    assert tax.housing(50_000) == pytest.approx(100)
    # 56,915 × 0.2 % + 49,800 × 0.4 % + 13,285 × 0.6 %
    assert tax.housing(120_000) == pytest.approx(113.83 + 199.2 + 79.71)


def test_single_house_and_land_by_owner_type():
    result = tax.estimate(
        [
            {"type": "parcel", "value": 20_000},
            {"type": "building", "value": 80_000, "useCode": "1110"},
        ]
    )
    assert result["merchant"] == pytest.approx(300 + 1200)
    natural = 300 + tax.housing(80_000)
    assert result["natural"] == {"min": pytest.approx(natural), "max": pytest.approx(natural)}


def test_auxiliary_and_several_houses_become_a_bounded_range():
    result = tax.estimate(
        [
            {"type": "parcel", "value": 10_000},
            {"type": "building", "value": 60_000, "useCode": "1110"},
            {"type": "building", "value": 60_000, "useCode": "1121"},
            {"type": "building", "value": 5_000, "useCode": "1274"},
        ]
    )
    low = 150 + 2 * tax.housing(60_000) + 5_000 * 0.002
    high = 150 + tax.housing(120_000) + 5_000 * 0.015
    assert result["natural"] == {"min": pytest.approx(low), "max": pytest.approx(high)}
    assert low < high


def test_ambiguous_or_incomplete_inputs_show_less():
    flats = tax.estimate([{"type": "building", "value": 1e6, "useCode": "1220", "flatArea": 700}])
    assert flats["natural"] is None and flats["reason"] == "flats-in-non-residential"
    assert tax.estimate([{"type": "parcel", "value": None}]) == {"reason": "missing-value"}


def test_marks_never_show_raw_codes():
    assert details.mark_label("2008", "Daugava") == "Publiskā upe · Daugava"
    assert details.mark_label("1124", "Ķīšezers") == "Publiskais ezers · Ķīšezers"
    assert details.mark_label("04", "Atsavināšanas aizliegumi") == "Atsavināšanas aizliegumi"


def test_divided_house_aggregates_flat_owner_types_and_skips_tax(monkeypatch):
    building, parcel = "12345678901001", "12345678901"
    properties = {
        "12345678901": {
            "reference": parcel,
            "kind": "Zemes un būvju īpašums",
            "division": "pilnībā sadalīts dzīvokļa īpašumos",
            "objects": [
                {"type": "parcel", "reference": parcel},
                {"type": "building", "reference": building},
            ],
        },
        "12340000001": {"reference": "12340000001", "kind": "Dzīvokļa īpašums", "objects": []},
        "12340000002": {"reference": "12340000002", "kind": "Dzīvokļa īpašums", "objects": []},
    }
    owners = {
        "12340000001": {"owners": [["Īpašnieks", "fiziska persona"]]},
        "12340000002": {"owners": [["Īpašnieks", "fiziska persona"], ["Īpašnieks", "pašvaldība"]]},
    }
    source = {"preparedAt": "2026-09-26"}

    def lookup(resource, region, kind, refs):
        data = {
            "property": properties,
            "ownership": owners,
            "valuation": {
                parcel: {"values": [{"kind": "fisc", "amount": 26418, "date": "2026-03-19"}]},
                building: {"values": [{"kind": "fisc", "amount": 89839, "date": "2025-01-01"}]},
            },
            "building": {building: {"use": "Triju vai vairāku dzīvokļu mājas", "useCode": "1122"}},
            "mark": {},
        }[resource]
        return {r: data[r] for r in refs if r in data}, source

    monkeypatch.setattr(details.cadastre, "region_of", lambda kind, ref: "0001000")
    monkeypatch.setattr(details, "municipality", lambda region: "Rīga")
    monkeypatch.setattr(details.cadastre, "lookup_facts", lookup)
    monkeypatch.setattr(
        details.cadastre, "load_facts", lambda *a: ({"wearGroup": "V4", "use": "x"}, source)
    )
    monkeypatch.setattr(
        details.cadastre,
        "child_facts",
        lambda resource, region, kind, parent, limit=1000: (
            [(p, {}) for p in properties]
            if resource == "property"
            else [("12345678901001001", {"floor": 1})],
            source,
        ),
    )
    result = details.details("building", building)
    assert result["building"] == {"wearGroup": "V4"}
    assert result["ownership"]["flats"] == [
        {
            "kind": "Dzīvokļa īpašums",
            "count": 2,
            "persons": {"fiziska persona": 2, "pašvaldība": 1},
            "mixed": 1,
            "unknown": 0,
        }
    ]
    assert result["composition"]["total"] == 26418 + 89839
    assert [o["type"] for o in result["composition"]["objects"]] == ["parcel", "building"]
    assert result["tax"]["reason"] == "divided" and "merchant" not in result["tax"]
    assert result["unavailable"] == []


def test_unknown_building_use_is_never_taxed_as_non_residential():
    house = {"type": "building", "value": 80_000}
    assert tax.estimate([{"type": "parcel", "value": 20_000}, {**house, "useCode": ""}]) == {
        "reason": "missing-use"
    }
    assert tax.estimate([house]) == {"reason": "missing-use"}


def test_tax_is_withheld_when_the_building_packet_is_unavailable(monkeypatch):
    """Real case 01000012004001 (use 1110): with the Building packet down the old code
    published €1,926.76 for natural persons instead of €1,185.36."""
    building, parcel = "12345678901001", "12345678901"
    properties = {
        parcel: {
            "reference": parcel,
            "kind": "Zemes un būvju īpašums",
            "objects": [
                {"type": "parcel", "reference": parcel},
                {"type": "building", "reference": building},
            ],
        }
    }
    source = {"preparedAt": "2026-09-26"}

    def lookup(resource, region, kind, refs):
        if resource == "building":
            raise ValueError("Building packet unavailable")
        data = {
            "property": properties,
            "ownership": {},
            "valuation": {
                parcel: {"values": [{"kind": "fisc", "amount": 20_000, "date": "2026-01-01"}]},
                building: {"values": [{"kind": "fisc", "amount": 80_000, "date": "2026-01-01"}]},
            },
            "mark": {},
        }[resource]
        return {r: data[r] for r in refs if r in data}, source

    def load(resource, *args):
        if resource == "building":
            raise ValueError("Building packet unavailable")
        return {}, source

    monkeypatch.setattr(details.cadastre, "region_of", lambda kind, ref: "0001000")
    monkeypatch.setattr(details, "municipality", lambda region: "Rīga")
    monkeypatch.setattr(details.cadastre, "lookup_facts", lookup)
    monkeypatch.setattr(details.cadastre, "load_facts", load)
    monkeypatch.setattr(
        details.cadastre,
        "child_facts",
        lambda resource, region, kind, parent, limit=1000: (
            ([(parcel, {})] if resource == "property" else []),
            source,
        ),
    )
    result = details.details("building", building)
    assert "building" in result["unavailable"]
    assert result["tax"]["reason"] == "missing-use" and "natural" not in result["tax"]


def test_statutory_minimum_is_documented_as_not_modelled():
    # 3.¹ daļa: €7 per taxpayer per municipality; one property cannot show it.
    assert not hasattr(tax, "MINIMUM")
    head, _, rest = tax.__doc__.partition("Not modelled:")
    assert "3.¹ daļa" in rest and "3.¹ daļa" not in head
