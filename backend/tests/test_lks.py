import pytest
from pyproj import CRS, Transformer

from atlas.core.lks import latvia_tm

# The .prj VZD ships since November 2026 (ESRI WKT; pyproj's to_epsg() returns None for it).
VZD_2020 = (
    "PROJCS[LKS_2020_Latvia_TM,GEOGCS[GCS_LKS-2020,DATUM[D_LKS-2020,SPHEROID[Geodetic_Reference_System_of_1980,"
    "6378137,298.2572221008916]],PRIMEM[Greenwich,0],UNIT[Degree,0.017453292519943295]],"
    "PROJECTION[Transverse_Mercator],PARAMETER[latitude_of_origin,0],PARAMETER[central_meridian,24],"
    "PARAMETER[scale_factor,0.9996],PARAMETER[false_easting,500000],PARAMETER[false_northing,-6000000],"
    "UNIT[Meter,1],AUTHORITY[EPSG,10306]]"
)


def test_accepts_lks92_and_the_esri_labelled_lks2020_export():
    assert CRS.from_wkt(VZD_2020).to_epsg() is None
    assert latvia_tm(VZD_2020) == CRS.from_epsg(10306)
    assert latvia_tm(CRS.from_epsg(3059).to_wkt()) == CRS.from_epsg(3059)


def test_both_systems_place_a_point_identically():
    a = Transformer.from_crs(latvia_tm(VZD_2020), 4326, always_xy=True).transform(506000, 312000)
    b = Transformer.from_crs(3059, 4326, always_xy=True).transform(506000, 312000)
    assert a == pytest.approx(b, abs=1e-9)


@pytest.mark.parametrize(
    "wkt",
    [
        VZD_2020.replace(
            "central_meridian,24", "central_meridian,25"
        ),  # labelled 10306 but another grid
        CRS.from_epsg(3857).to_wkt(),
        CRS.from_epsg(4326).to_wkt(),
    ],
)
def test_rejects_other_or_mislabelled_projections(wkt):
    assert latvia_tm(wkt) is None
