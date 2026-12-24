"""GEO RĪGA 3D open data (LOD1/LOD2 building models, DTM): sources and geometry.

Shared by the offline importer (``atlas.maps.georiga.import_3d``) and the map routes
(``atlas.maps.georiga.layers_3d``). Only the official resources listed here are fetched:
data.gov.lv CKAN packages for the CityGML building models, and GEO RĪGA's
published sheet index plus GeoTIFF sheets for the terrain model.
"""

import hashlib
import json
import math
import re
import struct
import time
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from itertools import pairwise
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import numpy as np
import shapely
from pyproj import Transformer
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Polygon

from ...core.crawler import USER_AGENT
from ...core.paths import ROOT

STORE = ROOT / ".runtime/georiga-3d"
SOURCES = STORE / "sources"
LOD2_PATH = STORE / "lod2.sqlite"
LOD1_PATH = STORE / "lod1.sqlite"
DTM_PATH = STORE / "dtm.sqlite"

LICENSE = "CC BY 4.0"
ATTRIBUTION = "© GEO RĪGA · CC BY 4.0"
PAGES = {
    "lod1": "https://georiga.eu/atvertie-dati/lod1/",
    "lod2": "https://georiga.eu/atvertie-dati/lod2/",
    "dtm": "https://georiga.eu/atvertie-dati/digitalais-reljefa-modelis-dtm/",
}
CKAN_PACKAGE = "https://data.gov.lv/dati/api/3/action/package_show?id={}"
DATASETS = {
    "lod1": "7ec08c38-4a2b-4d43-b483-65c2f6e9e2ea",
    "lod2": "93d4239b-a9d9-4dd9-8500-6ce15fcf5e4e",
}
DTM_SHEETS = (
    "https://services-eu1.arcgis.com/JzVauvrMa89dBJ9D/arcgis/rest/services/"
    "DTM_plansetes_1_5000/FeatureServer/1/query"
)
DTM_HOST_PREFIX = "https://s3.lvdc.gov.lv/rdgis-opendata/DTM_2022/"
ALLOWED_HOSTS = {"data.gov.lv", "services-eu1.arcgis.com", "s3.lvdc.gov.lv"}

# Rīga with a generous margin, in LKS-92 TM (EPSG:3059) easting/northing.
RIGA_LKS = (480000.0, 290000.0, 540000.0, 335000.0)
TO_WGS = Transformer.from_crs(3059, 4326, always_xy=True)
FROM_WGS = Transformer.from_crs(4326, 3059, always_xy=True)
TO_MERCATOR = Transformer.from_crs(3059, 3857, always_xy=True)
FROM_MERCATOR = Transformer.from_crs(3857, 3059, always_xy=True)
TO_ECEF = Transformer.from_crs(3059, 4978, always_xy=True)


# ---------------------------------------------------------------- HTTP sources


def checked_url(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"Not an allowed GEO RĪGA open data URL: {url}")
    return url


def http_open(url, headers=None, timeout=120):
    """GET an allowed official URL; a redirect must stay on an allowed host."""
    response = urlopen(
        Request(checked_url(url), headers={"User-Agent": USER_AGENT, **(headers or {})}),
        timeout=timeout,
    )
    checked_url(response.geturl())
    return response


def http_bytes(url, headers=None, limit=64 * 1024**2, attempts=4):
    for attempt in range(attempts):
        try:
            with http_open(url, headers) as response:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("Response exceeds the import budget")
            return data
        except (OSError, ValueError) as error:
            if attempt == attempts - 1 or (
                isinstance(error, ValueError) and "budget" in str(error)
            ):
                raise
            time.sleep(0.5 * 2**attempt)
    raise AssertionError("unreachable")


def ckan_resources(dataset):
    """CityGML resources of a GEO RĪGA CKAN package, with size and modification date."""
    package = json.loads(http_bytes(CKAN_PACKAGE.format(DATASETS[dataset])))["result"]
    resources = []
    for item in package["resources"]:
        if (item.get("format") or "").upper() != "CITYGML":
            continue
        url = checked_url(item["url"])
        name = url.rsplit("/", 1)[-1]
        if not re.fullmatch(r"[a-z0-9_]+\.(gml|zip)", name):
            raise ValueError(f"Unexpected resource file name: {name}")
        label = re.sub(r"\s+LOD[12]$", "", (item.get("name") or name).strip())
        resources.append(
            {
                "id": name.split("_lod")[0].split(".")[0],
                "label": label,
                "file": name,
                "url": url,
                "size": item.get("size"),
                "modified": item.get("last_modified") or item.get("created"),
            }
        )
    return {
        "title": package.get("title"),
        "license": package.get("license_id"),
        "modified": package.get("metadata_modified"),
        "organization": (package.get("organization") or {}).get("title"),
        "page": PAGES[dataset],
        "package": CKAN_PACKAGE.format(DATASETS[dataset]),
        "resources": sorted(resources, key=lambda r: r["id"]),
    }


def download(resource, directory):
    """Resumable, size-checked download; returns (path, sha256)."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / resource["file"]
    expected = resource.get("size")
    if not (path.is_file() and expected and path.stat().st_size == expected):
        part = path.with_suffix(path.suffix + ".part")
        with http_open(resource["url"], timeout=600) as response, open(part, "wb") as output:
            while chunk := response.read(1 << 20):
                output.write(chunk)
        if expected and part.stat().st_size != expected:
            part.unlink(missing_ok=True)
            raise ValueError(f"Incomplete download: {resource['file']}")
        part.replace(path)
    return path, file_sha256(path)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while chunk := stream.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


def open_citygml(path):
    """A binary stream of the CityGML document (zip archives hold exactly one)."""
    if path.suffix == ".zip":
        archive = zipfile.ZipFile(path)
        members = [m for m in archive.namelist() if m.lower().endswith((".gml", ".xml"))]
        if len(members) != 1:
            raise ValueError(f"Expected one CityGML document in {path.name}")
        return archive.open(members[0])
    return open(path, "rb")


# ---------------------------------------------------------------- CityGML


GML = "{http://www.opengis.net/gml}"
_ATTRIBUTE_TAGS = ("stringAttribute", "intAttribute", "doubleAttribute")


@dataclass
class CityObject:
    attributes: dict
    triangles: np.ndarray  # (T, 3, 3) easting, northing, height (LAS-2000.5)


def _number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return text
    return int(value) if value.is_integer() and "." not in str(text) else value


def iter_city_objects(stream):
    """Stream city objects with their generic attributes and triangulated surfaces.

    GEO RĪGA exports EPSG:3059 in its official (northing, easting) axis order;
    coordinates are swapped to (easting, northing) and checked against Rīga.
    """
    swap = None
    for _, element in ET.iterparse(stream):
        if not element.tag.endswith("}cityObjectMember"):
            continue
        attributes = _member_attributes(element)
        triangles, swap = _member_triangles(element, swap)
        element.clear()
        if triangles:
            yield CityObject(attributes, np.asarray(triangles, dtype=np.float64))


def _member_attributes(element):
    """Generic string/int/double attributes of one city object member."""
    attributes = {}
    for node in element.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in _ATTRIBUTE_TAGS and node.get("name"):
            attributes[node.get("name")] = _number(node.findtext("{*}value"))
    return attributes


def _polygon_rings(polygon):
    """The 3D coordinate rings of one gml:Polygon, in document axis order."""
    rings = []
    for ring in polygon.iter(GML + "posList"):
        values = np.array(ring.text.split(), dtype=np.float64)
        if values.size % 3:
            raise ValueError("posList must hold 3D coordinates")
        rings.append(values.reshape(-1, 3))
    return rings


def _member_triangles(element, swap):
    """Triangles of a member's polygons and the (possibly newly detected) axis swap."""
    triangles = []
    for polygon in element.iter(GML + "Polygon"):
        rings = _polygon_rings(polygon)
        if not rings:
            continue
        if swap is None:
            swap = _axis_swap(rings[0])
        if swap:
            rings = [r[:, [1, 0, 2]] for r in rings]
        triangles.extend(triangulate(rings[0], rings[1:]))
    return triangles, swap


def _axis_swap(points):
    west, south, east, north = RIGA_LKS
    first, second = points[:, 0].mean(), points[:, 1].mean()
    if south <= first <= north and west <= second <= east:
        return True
    if west <= first <= east and south <= second <= north:
        return False
    raise ValueError("City model coordinates are not in Rīga (EPSG:3059)")


def triangulate(exterior, holes=()):
    """Triangles of one planar 3D polygon (exterior ring may repeat its start)."""
    ring = (
        exterior[:-1] if len(exterior) > 3 and np.allclose(exterior[0], exterior[-1]) else exterior
    )
    if len(ring) < 3:
        return []
    if len(ring) == 3 and not holes:
        return [ring]
    normal = _newell(ring)
    if not np.any(normal):
        return []
    drop = int(np.argmax(np.abs(normal)))
    keep = [axis for axis in range(3) if axis != drop]
    hole_rings = [h[:-1] if np.allclose(h[0], h[-1]) else h for h in holes]
    lookup = {}
    for points in (ring, *hole_rings):
        for point in points:
            lookup[(round(point[keep[0]], 4), round(point[keep[1]], 4))] = point
    flat = Polygon(ring[:, keep], [h[:, keep] for h in hole_rings if len(h) >= 3])
    if not flat.is_valid:
        flat = shapely.make_valid(flat)
    result = []
    for triangle in shapely.get_parts(shapely.constrained_delaunay_triangles(flat)):
        corners = np.asarray(triangle.exterior.coords)[:3]
        try:
            points = np.array([lookup[(round(x, 4), round(y, 4))] for x, y in corners])
        except KeyError:
            continue  # make_valid introduced a vertex: drop that sliver
        # Keep the source winding: outward faces stay outward.
        if np.dot(np.cross(points[1] - points[0], points[2] - points[0]), normal) < 0:
            points = points[[0, 2, 1]]
        result.append(points)
    return result


def _newell(ring):
    shifted = np.roll(ring, -1, axis=0)
    return np.array(
        [
            np.sum((ring[:, 1] - shifted[:, 1]) * (ring[:, 2] + shifted[:, 2])),
            np.sum((ring[:, 2] - shifted[:, 2]) * (ring[:, 0] + shifted[:, 0])),
            np.sum((ring[:, 0] - shifted[:, 0]) * (ring[:, 1] + shifted[:, 1])),
        ]
    )


# ---------------------------------------------------------------- buildings

# Light from the north-west and above, as on printed relief maps.
LIGHT = np.array([-0.55, 0.55, 0.63]) / np.linalg.norm([-0.55, 0.55, 0.63])
SHADES = 32
UP = 0.25


@dataclass
class Building:
    triangles: np.ndarray  # (T, 3, 3) with ground faces removed
    shade: np.ndarray  # (T,) uint8 palette column
    roof: np.ndarray  # (T,) bool: upward-facing surface
    base: float
    top: float
    roof_mean: float
    footprint: object  # shapely (Multi)Polygon in EPSG:3059


def building(triangles):
    """Shading, roof classification, heights and 2D footprint of one model.

    Surfaces face outwards in the source, so a downward face at the lowest level
    is the ground plate: invisible on a map and dropped from the mesh.
    """
    edges1 = triangles[:, 1] - triangles[:, 0]
    edges2 = triangles[:, 2] - triangles[:, 0]
    normal = np.cross(edges1, edges2)
    length = np.linalg.norm(normal, axis=1)
    usable = length > 1e-6
    triangles, normal, length = triangles[usable], normal[usable], length[usable]
    if not len(triangles):
        return None
    normal /= length[:, None]
    base = float(triangles[..., 2].min())
    top = float(triangles[..., 2].max())
    ground = (normal[:, 2] < -UP) & (triangles[..., 2].max(axis=1) < base + 0.3)
    flat_faces = np.abs(normal[:, 2]) >= UP
    footprint = triangle_footprint(triangles[flat_faces] if flat_faces.any() else triangles)
    if footprint is None:
        return None
    visible = ~ground
    triangles, normal, area = triangles[visible], normal[visible], length[visible] / 2
    if not len(triangles):
        return None
    roof = normal[:, 2] >= UP
    lit = np.clip(0.5 + 0.5 * normal @ LIGHT, 0, 1)
    shade = np.minimum((lit * SHADES).astype(np.uint8), SHADES - 1)
    if roof.any():
        weights = area[roof]
        roof_mean = float(np.average(triangles[roof][..., 2].mean(axis=1), weights=weights))
    else:
        roof_mean = top
    return Building(triangles, shade, roof, base, top, roof_mean, footprint)


def triangle_footprint(triangles):
    polygons = [Polygon(t[:, :2]) for t in triangles]
    polygons = [p for p in polygons if p.is_valid and p.area > 1e-4]
    if not polygons:
        return None
    try:
        merged = shapely.union_all(polygons, grid_size=0.01)
    except GEOSException:
        # Snapping can collapse slivers into invalid rings; a tiny buffer always merges.
        merged = shapely.union_all([p.buffer(0.005) for p in polygons]).buffer(-0.005)
    parts = [p for p in shapely.get_parts(merged) if p.geom_type == "Polygon" and p.area >= 0.05]
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else MultiPolygon(parts)


def prism(footprint, base, height, tolerance=0.5):
    """Flat-roofed block of a footprint (EPSG:3059), for the coarse overview level."""
    shape = footprint.simplify(tolerance, preserve_topology=True)
    if shape.is_empty or height <= 0.2:
        return None
    triangles, roof = [], []
    top = base + height
    for polygon in shapely.get_parts(shape):
        for ring in (polygon.exterior, *polygon.interiors):
            coords = np.asarray(ring.coords)[:, :2]
            for (x1, y1), (x2, y2) in pairwise(coords):
                lower1, lower2 = (x1, y1, base), (x2, y2, base)
                upper1, upper2 = (x1, y1, top), (x2, y2, top)
                triangles += [(lower1, lower2, upper2), (lower1, upper2, upper1)]
                roof += [False, False]
        for triangle in shapely.get_parts(shapely.constrained_delaunay_triangles(polygon)):
            corners = np.asarray(triangle.exterior.coords)[:3]
            triangles.append([(x, y, top) for x, y in corners])
            roof.append(True)
    triangles = np.asarray(triangles, dtype=np.float64)
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normal, axis=1)
    keep = length > 1e-6
    triangles, normal, roof = (
        triangles[keep],
        normal[keep] / length[keep, None],
        np.asarray(roof)[keep],
    )
    # Exterior rings of shapely polygons are not guaranteed to be oriented, so
    # point every wall away from the footprint and every roof upwards.
    centre = np.asarray(shape.centroid.coords[0])
    middle = triangles[..., :2].mean(axis=1)
    inward = ~roof & (np.einsum("ij,ij->i", normal[:, :2], middle - centre) < 0)
    downward = roof & (normal[:, 2] < 0)
    normal[inward | downward] *= -1
    lit = np.clip(0.5 + 0.5 * normal @ LIGHT, 0, 1)
    shade = np.minimum((lit * SHADES).astype(np.uint8), SHADES - 1)
    return triangles, shade, roof


# ---------------------------------------------------------------- glTF / b3dm

WALL_COLOR = np.array([227, 224, 216])
ROOF_COLOR = np.array([178, 160, 148])


def palette_png():
    """SHADES x 2 palette: row 0 walls, row 1 roofs, darkest shade on the left."""
    from io import BytesIO

    from PIL import Image

    light = 0.58 + 0.46 * (np.arange(SHADES) + 0.5) / SHADES
    rows = [np.clip(color[None, :] * light[:, None], 0, 255) for color in (WALL_COLOR, ROOF_COLOR)]
    # deck.gl's glTF shader decodes base colour textures from sRGB to linear and
    # an unlit material writes that linear value: pre-encode to keep the tones.
    rows = [255 * (row / 255) ** (1 / 2.2) for row in rows]
    image = Image.fromarray(np.stack(rows).astype(np.uint8), "RGB")
    out = BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


_PALETTE = None


def _palette():
    global _PALETTE
    if _PALETTE is None:
        _PALETTE = palette_png()
    return _PALETTE


def mesh_b3dm(parts, origin_lks):
    """b3dm (RTC) of building meshes given as (triangles EPSG:3059, shade, roof).

    Heights are already relative to each building's lowest point, so models
    stand on MapLibre's flat ground. Shading is baked into a tiny palette
    texture and the material is unlit: no lighting setup or normals are needed.
    """
    triangles = np.concatenate([p[0] for p in parts]).reshape(-1, 3)
    shade = np.repeat(np.concatenate([p[1] for p in parts]), 3)
    roof = np.repeat(np.concatenate([p[2] for p in parts]), 3)
    ox, oy = origin_lks
    origin = np.array(TO_ECEF.transform(ox, oy, 0.0))
    x, y, z = TO_ECEF.transform(triangles[:, 0], triangles[:, 1], triangles[:, 2])
    local = np.column_stack(
        [np.asarray(x) - origin[0], np.asarray(y) - origin[1], np.asarray(z) - origin[2]]
    )
    uv = np.column_stack([(shade + 0.5) / SHADES, np.where(roof, 0.75, 0.25)]).astype(np.float32)
    keys = np.empty(len(local), dtype=[("q", "<i8", 3), ("u", "<u1"), ("r", "?")])
    keys["q"], keys["u"], keys["r"] = np.rint(local * 1000).astype(np.int64), shade, roof
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    order = np.argsort(first, kind="stable")
    rank = np.empty(len(order), dtype=np.int64)
    rank[order] = np.arange(len(order))
    indices = rank[inverse.reshape(-1)]
    picks = first[order]
    return _pack(origin.tolist(), local[picks].astype(np.float32), uv[picks], indices)


def _pack(rtc, vertices, uv, indices):
    binary = bytearray()
    views = []

    def add(data, target=None):
        binary.extend(b"\x00" * (-len(binary) % 4))
        view = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)}
        views.append({**view, "target": target} if target else view)
        binary.extend(data)
        return len(views) - 1

    short = len(vertices) <= 65535
    accessors = [
        {
            "bufferView": add(np.ascontiguousarray(vertices, "<f4").tobytes(), 34962),
            "componentType": 5126,
            "count": len(vertices),
            "type": "VEC3",
            "min": vertices.min(axis=0).tolist(),
            "max": vertices.max(axis=0).tolist(),
        },
        {
            "bufferView": add(np.ascontiguousarray(uv, "<f4").tobytes(), 34962),
            "componentType": 5126,
            "count": len(uv),
            "type": "VEC2",
        },
        {
            "bufferView": add(
                np.asarray(indices).astype("<u2" if short else "<u4").tobytes(), 34963
            ),
            "componentType": 5123 if short else 5125,
            "count": len(indices),
            "type": "SCALAR",
        },
    ]
    image = add(_palette())
    document = {
        "asset": {"version": "2.0", "copyright": "GEO RĪGA · CC BY 4.0"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": accessors,
        "images": [{"bufferView": image, "mimeType": "image/png"}],
        "samplers": [{"magFilter": 9728, "minFilter": 9728, "wrapS": 33071, "wrapT": 33071}],
        "textures": [{"source": 0, "sampler": 0}],
        "materials": [
            {
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicFactor": 0,
                    "roughnessFactor": 1,
                },
                "extensions": {"KHR_materials_unlit": {}},
                "doubleSided": True,
            }
        ],
        "meshes": [
            {
                "primitives": [
                    {"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}
                ]
            }
        ],
        "nodes": [{"mesh": 0}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    return _b3dm(rtc, _glb(document, binary))


def _compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def _glb(document, binary):
    js = _compact(document)
    js += b" " * (-len(js) % 4)
    binary = bytes(binary) + b"\x00" * (-len(binary) % 4)
    chunks = (
        struct.pack("<II", len(js), 0x4E4F534A)
        + js
        + struct.pack("<II", len(binary), 0x004E4942)
        + binary
    )
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


def _b3dm(rtc, glb):
    feature = _compact({"BATCH_LENGTH": 0, "RTC_CENTER": rtc})
    feature += b" " * (-(28 + len(feature)) % 8)
    return (
        struct.pack("<4sIIIIII", b"b3dm", 1, 28 + len(feature) + len(glb), len(feature), 0, 0, 0)
        + feature
        + glb
    )


def region(bounds_lks, height):
    """3D Tiles bounding region (radians, metres) of an EPSG:3059 box."""
    west, south, east, north = bounds_lks
    lng, lat = TO_WGS.transform([west, east, west, east], [south, south, north, north])
    # 1e-8 rad is under 7 cm: ample for culling, and keeps the tileset small.
    return [
        math.floor(math.radians(min(lng)) * 1e8) / 1e8,
        math.floor(math.radians(min(lat)) * 1e8) / 1e8,
        math.ceil(math.radians(max(lng)) * 1e8) / 1e8,
        math.ceil(math.radians(max(lat)) * 1e8) / 1e8,
        -1.0,
        round(max(1.0, float(height)) + 1.0, 1),
    ]


def coverage_runs(blocks, size):
    """Merge occupied grid blocks (ix, iy) into row runs of WGS84 boxes.

    The map hides its generic extruded buildings inside these boxes; runs keep
    that filter short (one box per contiguous stretch of a row).
    """
    runs = []
    for iy in sorted({b[1] for b in blocks}):
        row = sorted(ix for ix, y in blocks if y == iy)
        start = previous = row[0]
        for ix in [*row[1:], None]:
            if ix is not None and ix == previous + 1:
                previous = ix
                continue
            runs.append(
                wgs_bounds((start * size, iy * size, (previous + 1) * size, (iy + 1) * size))
            )
            if ix is not None:
                start = previous = ix
    return runs


def wgs_bounds(bounds_lks):
    west, south, east, north = bounds_lks
    lng, lat = TO_WGS.transform([west, east, west, east], [south, south, north, north])
    return [round(min(lng), 6), round(min(lat), 6), round(max(lng), 6), round(max(lat), 6)]


# ---------------------------------------------------------------- DTM GeoTIFF


@dataclass
class TiffLayout:
    width: int
    height: int
    offsets: np.ndarray
    counts: np.ndarray
    rows_per_strip: int
    origin: tuple  # (easting, northing) of the top-left pixel corner
    pixel: float
    nodata: float | None


def read_tiff_layout(url, size):
    """Strip layout of an uncompressed float32 GeoTIFF via HTTP range requests."""
    head = http_bytes(url, {"Range": "bytes=0-15"}, limit=16)
    if head[:4] != b"II*\x00":
        raise ValueError("Expected a little-endian classic TIFF")
    (ifd,) = struct.unpack_from("<I", head, 4)
    block = http_bytes(url, {"Range": f"bytes={ifd}-{min(size - 1, ifd + 8191)}"}, limit=8192)
    (count,) = struct.unpack_from("<H", block, 0)
    tags = {}
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 11: 4, 12: 8, 16: 8}
    codes = {1: "B", 2: "s", 3: "H", 4: "I", 11: "f", 12: "d", 16: "Q"}
    for index in range(count):
        tag, kind, number, value = struct.unpack_from("<HHII", block, 2 + index * 12)
        length = sizes.get(kind, 1) * number
        if length <= 4:
            raw = block[2 + index * 12 + 8 :][:length]
        elif length > 512 * 1024:
            raise ValueError("TIFF tag too large")
        else:
            raw = http_bytes(url, {"Range": f"bytes={value}-{value + length - 1}"}, limit=length)
        if kind == 2:
            tags[tag] = raw.rstrip(b"\x00").decode("ascii", "replace")
        elif kind in codes:
            tags[tag] = struct.unpack("<" + codes[kind] * number, raw)
    width, height = tags[256][0], tags[257][0]
    if tags.get(258, (0,))[0] != 32 or tags.get(259, (1,))[0] != 1 or tags.get(339, (1,))[0] != 3:
        raise ValueError("Expected uncompressed 32-bit float samples")
    if tags.get(277, (1,))[0] != 1 or tags.get(284, (1,))[0] != 1:
        raise ValueError("Expected one band")
    scale = tags[33550]
    tie = tags[33922]
    if abs(scale[0] - scale[1]) > 1e-9:
        raise ValueError("Expected square pixels")
    # GeoTIFF tie point names the top-left corner (PixelIsArea) or the centre of
    # the top-left pixel (PixelIsPoint, GeoKey 1025 = 2).
    keys = tags.get(34735, ())
    point = any(keys[i] == 1025 and keys[i + 3] == 2 for i in range(4, len(keys), 4))
    shift = scale[0] / 2 if point else 0
    nodata = float(tags[42113]) if 42113 in tags else None
    return TiffLayout(
        width,
        height,
        np.asarray(tags[273], dtype=np.int64),
        np.asarray(tags[279], dtype=np.int64),
        tags.get(278, (1,))[0],
        (tie[3] - shift, tie[4] + shift),
        scale[0],
        nodata,
    )


def sample_rows(url, layout, step, workers=32, progress=None):
    """Grid at ``step`` metres: one central source row per output row, averaged
    across ``step`` horizontally. Missing samples are NaN."""
    from concurrent.futures import ThreadPoolExecutor

    factor = round(step / layout.pixel)
    if factor < 1 or abs(factor * layout.pixel - step) > 1e-6:
        raise ValueError("Step must be a multiple of the source pixel size")
    if layout.rows_per_strip != 1:
        raise ValueError("Expected one row per strip")
    rows, cols = layout.height // factor, layout.width // factor
    grid = np.full((rows, cols), np.nan, dtype=np.float32)

    def fetch(row):
        source = row * factor + factor // 2
        start, length = int(layout.offsets[source]), int(layout.counts[source])
        if length != layout.width * 4:
            raise ValueError("Unexpected strip length")
        data = http_bytes(url, {"Range": f"bytes={start}-{start + length - 1}"}, limit=length)
        values = np.frombuffer(data, dtype="<f4").astype(np.float32)
        if layout.nodata is not None:
            values = np.where(values == layout.nodata, np.nan, values)
        values = np.where(np.abs(values) > 1000, np.nan, values)[: cols * factor].reshape(
            cols, factor
        )
        valid = np.isfinite(values)
        count = valid.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            mean = np.where(valid, values, 0).sum(axis=1) / count
        mean[count < factor / 2] = np.nan
        return row, mean

    with ThreadPoolExecutor(workers) as pool:
        for done, (row, values) in enumerate(pool.map(fetch, range(rows)), 1):
            grid[row] = values
            if progress and done % 250 == 0:
                progress(done, rows)
    return grid


def dtm_sheets():
    """GEO RĪGA's published DTM sheet index (TKS-93 1:5000) with download links."""
    query = (
        "?where=1%3D1&outFields=NAME,LINK&returnGeometry=true&outSR=3059&f=json&orderByFields=NAME"
    )
    data = json.loads(http_bytes(DTM_SHEETS + query))
    sheets = []
    for feature in data.get("features", []):
        name = feature["attributes"]["NAME"]
        link = feature["attributes"]["LINK"]
        if (
            not re.fullmatch(r"\d{4}-\d{2}\.\d", name or "")
            or link != f"{DTM_HOST_PREFIX}{name}.tif"
        ):
            raise ValueError(f"Unexpected DTM sheet entry: {name} {link}")
        ring = np.asarray(feature["geometry"]["rings"][0])
        west, south = ring.min(axis=0)
        east, north = ring.max(axis=0)
        sheets.append(
            {
                "name": name,
                "url": link,
                "bounds": [round(float(v), 1) for v in (west, south, east, north)],
            }
        )
    if not sheets or data.get("exceededTransferLimit"):
        raise ValueError("Incomplete DTM sheet index")
    return sheets


def head(url):
    request = Request(checked_url(url), method="HEAD", headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=60) as response:
        checked_url(response.geturl())
        return {
            "size": int(response.headers.get("Content-Length", "0")),
            "etag": (response.headers.get("ETag") or "").strip('"'),
            "modified": response.headers.get("Last-Modified"),
        }
