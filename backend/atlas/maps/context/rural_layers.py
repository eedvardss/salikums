"""Rural WMS layers from ĢEOLatvija / VRAA services (all published as CC0).

They are rendered and stored by ``map_context_tiles`` (persistent tile cache) and
queried through ``map_gateway``. Each entry is (gateway path, WMS layers, CRS), the same
shape as the environmental layers.

* melioration: Latvijas meliorācijas kadastra karte (INSPIRE_HY_ZMNI), drawn with our own
  transparent style, since the default one paints opaque grey catchment areas.
* fieldBlocks: LAD lauku bloki (reference parcels for farm support applications).
* declaredFields: LAD declared fields of the current year ("Lauku informācija").

The two LAD services are ArcGIS WMS: no JSON point information (XML only), and they draw nothing
coarser than about 12 m per pixel (zoom 14). Below that, ``map_context_tiles`` asks for the same area
as a larger image at zoom-14 detail and shrinks it (``NATIVE_ZOOM``), so the map offers them from zoom 11.
"""

from xml.etree import ElementTree

RURAL = {
    "melioration": (
        "Latvijas_m_258_Hc1unC/7763a643-7e70-41a7-af9a-0f0e90841af8",
        (
            "zmni_drain_system,zmni_drain_collectors,zmni_big_drain_collectors,zmni_ditches,"
            "zmni_state_rivers_line,zmni_drainpipes"
        ),
        "EPSG:3857",
    ),
    "fieldBlocks": (
        "Lauku_blok_397_CNfSLh/8f0f8611-fbae-40c0-9099-ec0ccd2ebd17",
        "0",
        "EPSG:3857",
    ),
    "declaredFields": (
        "Lauku_info_185_noAUVF/27251720-693a-44d3-b700-82940c2b7ae4",
        "0",
        "EPSG:3857",
    ),
}
# Coarsest zoom at which the source draws anything; overview tiles are rendered at this detail.
NATIVE_ZOOM = {"fieldBlocks": 14, "declaredFields": 14}
# Kinds whose point information is the ArcGIS ``text/xml`` FeatureInfoResponse.
XML_INFO = frozenset({"fieldBlocks", "declaredFields"})

# Colours here are repeated in apps/web-shared/lib/map-rural.ts (the legend).
DRAIN_AREA, WATER_LIGHT, WATER, WATER_DARK = "#2f8f6b", "#6aa6d6", "#1b6fb5", "#0b3f7a"


def _rule(symbolizer, max_scale=None):
    scale = f"<MaxScaleDenominator>{max_scale}</MaxScaleDenominator>" if max_scale else ""
    return f"<Rule>{scale}{symbolizer}</Rule>"


def _line(color, width):
    return (
        f'<LineSymbolizer><Stroke><CssParameter name="stroke">{color}</CssParameter>'
        f'<CssParameter name="stroke-width">{width}</CssParameter></Stroke></LineSymbolizer>'
    )


def _layer(name, rule):
    return f"<NamedLayer><Name>{name}</Name><UserStyle><FeatureTypeStyle>{rule}</FeatureTypeStyle></UserStyle></NamedLayer>"


_AREA = (
    f'<PolygonSymbolizer><Fill><CssParameter name="fill">{DRAIN_AREA}</CssParameter>'
    '<CssParameter name="fill-opacity">0.18</CssParameter></Fill>'
    f'<Stroke><CssParameter name="stroke">{DRAIN_AREA}</CssParameter>'
    '<CssParameter name="stroke-opacity">0.7</CssParameter>'
    '<CssParameter name="stroke-width">0.7</CssParameter></Stroke></PolygonSymbolizer>'
)
MELIORATION_SLD = (
    '<?xml version="1.0" encoding="UTF-8"?><StyledLayerDescriptor version="1.0.0" '
    'xmlns="http://www.opengis.net/sld">'
    + _layer("zmni_drain_system", _rule(_AREA))
    # Dense ditch and pipe networks only draw where they can be told apart.
    + _layer("zmni_drain_collectors", _rule(_line(WATER, 1.1), 250000))
    + _layer("zmni_big_drain_collectors", _rule(_line(WATER_DARK, 1.6)))
    + _layer("zmni_ditches", _rule(_line(WATER, 0.8), 100000))
    + _layer("zmni_state_rivers_line", _rule(_line(WATER_DARK, 2.2)))
    + _layer("zmni_drainpipes", _rule(_line(WATER_LIGHT, 0.5), 15000))
    + "</StyledLayerDescriptor>"
)
STYLES = {"melioration": MELIORATION_SLD}


def esri_features(body):
    """GeoJSON-like features from an ArcGIS WMS ``FeatureInfoResponse`` document."""
    # Small responses from a fixed official host; DOCTYPE/entities are refused outright.
    if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
        raise ValueError("Unexpected DOCTYPE in feature information")
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as error:
        raise ValueError("Invalid feature information") from error
    return [
        {"type": "Feature", "properties": dict(item.attrib)}
        for item in root.iter()
        if item.tag.rsplit("}", 1)[-1] == "FIELDS"
    ]
