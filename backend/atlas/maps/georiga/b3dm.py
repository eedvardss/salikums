"""Binary glTF inside Batched 3D Model (b3dm) tiles: writing textured meshes, upgrading legacy tiles."""

import json
import struct
from dataclasses import dataclass

import numpy as np

HEADER_BYTES = 28
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963
UNSIGNED_SHORT, UNSIGNED_INT, FLOAT = 5123, 5125, 5126


class InvalidMesh(ValueError):
    """Confirmed malformed mesh bytes, never a transport failure."""


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()


def encode_glb(document, binary=None):
    """Binary glTF with a space-padded JSON chunk and an optional zero-padded BIN chunk."""
    js = compact(document)
    js += b" " * (-len(js) % 4)
    chunks = struct.pack("<II", len(js), 0x4E4F534A) + js
    if binary is not None:
        binary = bytes(binary) + b"\x00" * (-len(binary) % 4)
        chunks += struct.pack("<II", len(binary), 0x004E4942) + binary
    return struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks


def encode_b3dm(rtc_center, glb_bytes):
    """Batched 3D model wrapper whose feature table only carries the RTC centre."""
    feature = compact({"BATCH_LENGTH": 0, "RTC_CENTER": rtc_center})
    feature += b" " * (-(HEADER_BYTES + len(feature)) % 8)
    length = HEADER_BYTES + len(feature) + len(glb_bytes)
    return struct.pack("<4sIIIIII", b"b3dm", 1, length, len(feature), 0, 0, 0) + feature + glb_bytes


def empty_b3dm():
    """A valid tile with nothing to draw, for source nodes with unusable data."""
    return encode_b3dm(
        [0, 0, 0], encode_glb({"asset": {"version": "2.0"}, "scenes": [{"nodes": []}], "scene": 0})
    )


@dataclass(frozen=True)
class Texture:
    data: bytes
    mime_type: str
    mag_filter: int
    min_filter: int


class _Buffer:
    """One binary buffer filled with four-byte-aligned views."""

    def __init__(self):
        self.binary = bytearray()
        self.views = []

    def add(self, data, target=None):
        """Append a view; returns its index."""
        self.binary.extend(b"\x00" * (-len(self.binary) % 4))
        view = {"buffer": 0, "byteOffset": len(self.binary), "byteLength": len(data)}
        self.views.append({**view, "target": target} if target else view)
        self.binary.extend(data)
        return len(self.views) - 1


def _mesh_accessors(buffer, positions, uv, indices):
    """Positions, texture coordinates and indices, tightly packed (no byteStride)."""
    short_indices = len(positions) <= 65535
    return [
        {
            "bufferView": buffer.add(
                np.ascontiguousarray(positions, "<f4").tobytes(), ARRAY_BUFFER
            ),
            "componentType": FLOAT,
            "count": len(positions),
            "type": "VEC3",
            "min": positions.min(axis=0).tolist(),
            "max": positions.max(axis=0).tolist(),
        },
        {
            "bufferView": buffer.add(np.ascontiguousarray(uv, "<f4").tobytes(), ARRAY_BUFFER),
            "componentType": FLOAT,
            "count": len(uv),
            "type": "VEC2",
        },
        {
            "bufferView": buffer.add(
                np.asarray(indices).astype("<u2" if short_indices else "<u4").tobytes(),
                ELEMENT_ARRAY_BUFFER,
            ),
            "componentType": UNSIGNED_SHORT if short_indices else UNSIGNED_INT,
            "count": len(indices),
            "type": "SCALAR",
        },
    ]


def textured_mesh(positions, uv, indices, texture, node=None):
    """(glTF document parts, binary buffer) of one unlit, double-sided textured mesh.

    The caller adds the asset and extension declarations in front; ``node`` holds the
    mesh node's transform.
    """
    buffer = _Buffer()
    accessors = _mesh_accessors(buffer, positions, uv, indices)
    image_view = buffer.add(texture.data)
    parts = {
        "buffers": [{"byteLength": len(buffer.binary)}],
        "bufferViews": buffer.views,
        "accessors": accessors,
        "images": [{"bufferView": image_view, "mimeType": texture.mime_type}],
        "samplers": [
            {
                "magFilter": texture.mag_filter,
                "minFilter": texture.min_filter,
                "wrapS": 33071,
                "wrapT": 33071,
            }
        ],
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
        "nodes": [{"mesh": 0, **(node or {})}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    return parts, buffer.binary


def index_shared_vertices(keys):
    """(indices, picks) so ``keys[picks][indices] == keys``: every distinct vertex is stored once."""
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    # np.unique sorts; restore first-occurrence order so output is stable.
    order = np.argsort(first, kind="stable")
    rank = np.empty(len(order), dtype=np.int64)
    rank[order] = np.arange(len(order))
    return rank[inverse.reshape(-1)], first[order]


# ------------------------------------------------------------ legacy tiles


def _split_b3dm(data):
    """(offset of the glTF, its JSON document, its binary chunk)."""
    table_lengths = struct.unpack_from("<IIII", data, 12)
    start = HEADER_BYTES + sum(table_lengths)
    gltf = data[start:]
    json_length = struct.unpack_from("<I", gltf, 12)[0]
    return start, json.loads(gltf[20 : 20 + json_length]), gltf[28 + json_length :]


def _short_positions_as_floats(document, binary):
    """Switch every ushort POSITION accessor to float (in place); returns new bytes per buffer view."""
    positions = {
        primitive["attributes"]["POSITION"]
        for mesh in document["meshes"]
        for primitive in mesh["primitives"]
    }
    converted = {}
    for index in positions:
        accessor = document["accessors"][index]
        if accessor["componentType"] != UNSIGNED_SHORT:
            continue
        view = document["bufferViews"][accessor["bufferView"]]
        values = np.ndarray(
            (accessor["count"], 3),
            dtype="<u2",
            buffer=binary,
            offset=view["byteOffset"] + accessor.get("byteOffset", 0),
            strides=(view.get("byteStride", 6), 2),
        ).astype("<f4")
        if accessor.pop("normalized", False):
            values /= 65535
        accessor.update(
            componentType=FLOAT,
            byteOffset=0,
            min=values.min(axis=0).tolist(),
            max=values.max(axis=0).tolist(),
        )
        converted[accessor["bufferView"]] = values.tobytes()
    return converted


def _rebuild_buffer(document, binary, replaced_views):
    """Lay the views out again, four-byte aligned, with the replaced ones tightly packed."""
    rebuilt = bytearray()
    for index, view in enumerate(document["bufferViews"]):
        chunk = binary[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]
        if index in replaced_views:
            view.pop("byteStride", None)
            chunk = replaced_views[index]
        rebuilt.extend(b"\x00" * (-len(rebuilt) % 4))
        view["byteOffset"], view["byteLength"] = len(rebuilt), len(chunk)
        rebuilt.extend(chunk)
    rebuilt.extend(b"\x00" * (-len(rebuilt) % 4))
    document["buffers"][0]["byteLength"] = len(rebuilt)
    return rebuilt


def repack_b3dm(data):
    """Upgrade legacy ushort positions to aligned, tightly packed float VEC3; None when already current.

    Both the old padded layout and the nonconforming six-byte layout are
    accepted. An empty legacy tile is never reusable: it may encode an outage.
    """
    start, document, binary = _split_b3dm(data)
    if not document.get("meshes"):
        raise InvalidMesh("Legacy empty tile must be retried")
    converted = _short_positions_as_floats(document, binary)
    if not converted:
        return None
    upgraded = encode_glb(document, _rebuild_buffer(document, binary, converted))
    header = struct.pack("<4sII", b"b3dm", 1, start + len(upgraded))
    return header + data[12:start] + upgraded
