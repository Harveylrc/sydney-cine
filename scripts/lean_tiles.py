"""Map tiles carry only what the page draws (B78).

The page's map style (public/index.html, initMap) draws three things:
- land: polygons of the `earth` layer;
- water: polygons of the `water` layer;
- roads, never tunnels: main roads (`highway`; `major_road` trunk/primary and their
  links) and through-roads (`major_road` secondary/tertiary and links) at every zoom,
  and residential streets (`minor_road` residential/unclassified, `other`
  living_street) only from map zoom 15, which is drawn from the zoom-14 tiles.
Everything else (buildings, land use, places, points of interest, rail, paths,
names, boundaries...) is cut out of every tile here. Shapes that stay are copied
byte for byte, so the map looks exactly as before. Keys and values no remaining
feature uses are left in the layer's tables (pruning them would mean rewriting each
feature's tags; they are small).

Works on the tile's protobuf directly (Mapbox Vector Tile 2.1): no geometry is
decoded or re-encoded. If the style changes what it draws, change KEEP below and
LEAN_VERSION, and run scripts/cut_tiles.py again.
"""

import struct

LEAN_VERSION = "lean-1"  # part of the tile build id: a change here means new tile files
DEEPEST_ZOOM = 14
POLYGON = 3

MAIN = {"trunk", "trunk_link", "primary", "primary_link"}
THROUGH = {"secondary", "secondary_link", "tertiary", "tertiary_link"}
MINOR = {"residential", "unclassified"}


def keep(layer: str, props: dict, geom_type: int, z: int) -> bool:
    if layer in ("earth", "water"):
        return geom_type == POLYGON
    if layer != "roads" or props.get("is_tunnel"):
        return False
    kind, detail = props.get("kind"), props.get("kind_detail")
    if kind == "highway" or (kind == "major_road" and detail in MAIN | THROUGH):
        return True
    if z >= DEEPEST_ZOOM:  # residential streets are drawn from map zoom 15 only
        return (kind == "minor_road" and detail in MINOR) or (
            kind == "other" and detail == "living_street"
        )
    return False


# ---- protobuf, just enough of it ----


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        b = buf[i]
        i += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, i
        shift += 7


def fields(buf: bytes):
    """Yield (field number, wire type, value, raw bytes of the whole field)."""
    i = 0
    while i < len(buf):
        start = i
        key, i = _varint(buf, i)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, i = _varint(buf, i)
        elif wire == 2:
            length, i = _varint(buf, i)
            value = buf[i : i + length]
            i += length
        elif wire == 5:
            value = buf[i : i + 4]
            i += 4
        elif wire == 1:
            value = buf[i : i + 8]
            i += 8
        else:
            raise ValueError(f"wire type {wire}")
        yield number, wire, value, buf[start:i]


def _packed(buf: bytes) -> list[int]:
    out, i = [], 0
    while i < len(buf):
        v, i = _varint(buf, i)
        out.append(v)
    return out


def _value(buf: bytes):
    for number, _, value, _ in fields(buf):
        if number == 1:
            return value.decode()
        if number == 2:
            return struct.unpack("<f", value)[0]
        if number == 3:
            return struct.unpack("<d", value)[0]
        if number in (4, 5):
            return value
        if number == 6:
            return (value >> 1) ^ -(value & 1)
        if number == 7:
            return bool(value)
    return None


def lean_layer(layer: bytes, z: int) -> bytes | None:
    name, keys, values = None, [], []
    for number, _, value, _ in fields(layer):
        if number == 1:
            name = value.decode()
        elif number == 3:
            keys.append(value.decode())
        elif number == 4:
            values.append(_value(value))
    out = bytearray()
    kept = 0
    for number, _, value, raw in fields(layer):
        if number != 2:
            out += raw
            continue
        geom_type, tags = 0, []
        for fn, _, fv, _ in fields(value):
            if fn == 3:
                geom_type = fv
            elif fn == 2:
                tags = _packed(fv)
        props = {keys[tags[i]]: values[tags[i + 1]] for i in range(0, len(tags) - 1, 2)}
        if keep(name, props, geom_type, z):
            out += raw
            kept += 1
    return bytes(out) if kept else None


def lean(tile: bytes, z: int) -> bytes:
    """The tile (uncompressed protobuf) with only what the page draws."""
    out = bytearray()
    for number, _, value, raw in fields(tile):
        if number != 3:
            out += raw
            continue
        layer = lean_layer(value, z)
        if layer is not None:
            out += _tag(3, 2) + _len(len(layer)) + layer
    return bytes(out)


def _len(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _tag(number: int, wire: int) -> bytes:
    return _len((number << 3) | wire)
