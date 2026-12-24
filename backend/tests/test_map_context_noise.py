"""Source/period selection keeps verified WMS contours and geographic scope."""

from urllib.parse import parse_qs, urlsplit

import pytest

from atlas.maps.context import tiles


@pytest.mark.parametrize(
    "kind,layer",
    [
        ("noiseRigaRoad", "3"),
        ("noiseRigaRoadNight", "2"),
        ("noiseRigaRail", "5"),
        ("noiseRigaRailNight", "4"),
        ("noiseRigaAirport", "1"),
        ("noiseRigaAirportNight", "0"),
        ("noiseRigaIndustry", "7"),
        ("noiseRigaIndustryNight", "6"),
        ("noiseRailNight", "1"),
        ("noiseAirportNight", "0"),
    ],
)
def test_noise_choice_uses_exact_allowlisted_contour(kind, layer):
    url = tiles._url(kind, (1, 2, 3, 4))
    parsed = urlsplit(url)
    assert parsed.hostname == "geo-dpps.viss.gov.lv"
    params = parse_qs(parsed.query)
    assert params["LAYERS"] == [layer]
    assert params["SRS"] == ["EPSG:3857"]
    west, south, east, north = tiles.COVERAGE[kind]
    assert 23 < west < east < 25 and 56 < south < north < 58
    # A Latvia-wide tile can contain Riga; a Latgale closeup cannot trigger WMS.
    assert tiles._in_coverage(kind, tiles.tile_bounds(4, 9, 4))
    assert not tiles._in_coverage(kind, (2950000, 7700000, 2960000, 7710000))


def test_riga_and_major_airport_are_not_substituted_for_each_other():
    assert tiles.LAYERS["noiseRigaAirport"][0] != tiles.LAYERS["noiseAirport"][0]
    assert tiles.LAYERS["noiseRigaRail"][0] != tiles.LAYERS["noiseRail"][0]
    # The national airport night contour is larger; one common bbox would crop it.
    assert tiles.COVERAGE["noiseAirportNight"][0] < tiles.COVERAGE["noiseAirport"][0]
    assert tiles.COVERAGE["noiseAirportNight"][3] > tiles.COVERAGE["noiseAirport"][3]
