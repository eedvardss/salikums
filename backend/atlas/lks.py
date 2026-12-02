"""Latvian TM source projections: LKS-92 (EPSG:3059) and its successor LKS-2020 (EPSG:10306).

Both use the same Transverse Mercator grid (central meridian 24, scale 0.9996, false easting 500 000,
false northing -6 000 000); LKS-2020 changes only the datum realisation. VZD switched its SHP exports to
LKS-2020 in November 2026 and labels them with ESRI WKT, which pyproj resolves only by authority.
"""

from pyproj import CRS

LATVIA_TM = (3059, 10306)


def latvia_tm(wkt):
    """The EPSG CRS of a .prj when it is LKS-92 or LKS-2020 TM with the official parameters, else None."""
    crs = CRS.from_wkt(wkt)
    code = crs.to_epsg()
    if code is None:
        authority = crs.to_authority(min_confidence=20)
        code = int(authority[1]) if authority and authority[0] == 'EPSG' else None
    if code not in LATVIA_TM or crs.coordinate_operation is None:
        return None
    official = CRS.from_epsg(code)

    def params(c):
        return [(p.name, p.value) for p in c.coordinate_operation.params]

    return official if params(crs) == params(official) else None
