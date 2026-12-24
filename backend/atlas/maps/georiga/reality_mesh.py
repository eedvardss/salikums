"""One GEO RIGA mesh node (I3S triangle soup and texture) as a compact, indexed b3dm tile."""

import struct
from io import BytesIO

import numpy as np
from PIL import Image
from pyproj import Transformer

from .b3dm import Texture, encode_b3dm, encode_glb, index_shared_vertices, textured_mesh

WEB_MERCATOR_WKIDS = (3857, 102100)
_ECEF = {wkid: Transformer.from_crs(wkid, 4978, always_xy=True) for wkid in (3857, 4326)}
_VALUE_TYPES = {"Float32": np.dtype("<f4"), "UInt8": np.dtype("u1"), "UInt16": np.dtype("<u2")}


def is_geographic(scene):
    """True when the scene's coordinates are degrees rather than Web Mercator metres."""
    return scene["wkid"] not in WEB_MERCATOR_WKIDS


def to_ecef(scene):
    return _ECEF[4326 if is_geographic(scene) else 3857]


def read_soup(geometry, schema):
    """(vertex count, {attribute: flat values}) of an unindexed I3S triangle soup."""
    if schema.get("topology") != "PerAttributeArray":
        raise ValueError("Unsupported geometry layout")
    count, features = struct.unpack_from("<II", geometry)
    if count > 1_000_000 or count == 0 or count % 3:
        raise ValueError("Invalid triangle count")
    attributes = schema["vertexAttributes"]
    ordering = list(schema["ordering"])

    def dtype(name):
        return _VALUE_TYPES[attributes[name]["valueType"]]

    def byte_length(name):
        return count * attributes[name]["valuesPerElement"] * dtype(name).itemsize

    expected = 8 + sum(byte_length(name) for name in ordering) + features * 16
    # Some published tiles omit normals despite the layer default. Accept only
    # the exact alternate layout, never guess offsets in a truncated payload.
    if "normal" in ordering and len(geometry) == expected - count * 12:
        ordering.remove("normal")
    offset, values = 8, {}
    for name in ordering:
        length = byte_length(name)
        if offset + length > len(geometry):
            raise ValueError("Truncated geometry")
        values[name] = np.frombuffer(
            geometry, dtype=dtype(name), count=length // dtype(name).itemsize, offset=offset
        )
        offset += length
    return count, values


def quantize(vertices):
    """(minimum, span, ushort grid positions) of vertices within their own bounding box."""
    minimum = [float(vertices[:, axis].min()) for axis in range(3)]
    span = [float(vertices[:, axis].max()) - minimum[axis] or 1 for axis in range(3)]
    grid = np.rint(
        (vertices.astype(np.float64) - np.array(minimum)) / np.array(span) * 65535
    ).astype(np.uint16)
    return minimum, span, grid


def make_glb(scene, node, geometry, texture, schema):
    count, attributes = read_soup(geometry, schema)
    ecef = to_ecef(scene)
    cx, cy, cz, _ = node["mbs"]
    origin = ecef.transform(cx, cy, cz)
    positions = attributes["position"].astype(np.float64).reshape(count, 3)
    earth_xyz = ecef.transform(cx + positions[:, 0], cy + positions[:, 1], cz + positions[:, 2])
    vertices = np.empty((count, 3), dtype=np.float32)
    for axis, values in enumerate(earth_xyz):
        vertices[:, axis] = np.asarray(values, dtype=np.float64) - origin[axis]
    image = Image.open(BytesIO(texture)).convert("RGB")
    image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    jpg = BytesIO()
    image.save(jpg, "JPEG", quality=82, optimize=True)
    # Quantize within this tile, preserving millimetre-scale detail in close-up
    # tiles. Index shared vertices so neither network nor GPU repeats triangles.
    uv = attributes["uv0"].astype(np.float32).reshape(count, 2)
    keys = np.empty(count, dtype=[("q", "<u2", 3), ("uv", "<f4", 2)])
    keys["q"], keys["uv"] = quantize(vertices)[2], uv
    indices, picks = index_shared_vertices(keys)
    return pack_b3dm(origin, vertices[picks], uv[picks], indices, jpg.getvalue())


def pack_b3dm(origin, vertices, uv, indices, jpg):
    """Quantized, indexed, unlit-textured GLB inside a b3dm with an RTC center."""
    minimum, span, grid = quantize(vertices)
    # Tightly packed (no byteStride): the strided/interleaved layout forces
    # loaders.gl onto a per-element JavaScript path that cost ~40% of 3D load time.
    # Float VEC3 is tightly packed AND four-byte aligned. Retain the quantized
    # values so legacy tiles convert without changing their visible geometry.
    positions = np.ascontiguousarray(grid.astype(np.float32) / 65535, dtype="<f4")
    texture = Texture(jpg, "image/jpeg", mag_filter=9729, min_filter=9987)
    mesh, binary = textured_mesh(
        positions, uv, indices, texture, node={"scale": span, "translation": minimum}
    )
    document = {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["KHR_materials_unlit", "KHR_mesh_quantization"],
        "extensionsRequired": ["KHR_mesh_quantization"],
        **mesh,
    }
    return encode_b3dm(origin, encode_glb(document, binary))
