"""Cut the map file into small tile files that browsers keep (B77).

    python -m scripts.cut_tiles [map/sydney.pmtiles]

Reads the one PMTiles file that scripts/build_map makes (kept outside public/),
cuts out of each tile whatever the page never draws (scripts/lean_tiles.py, B78),
and writes it to public/map-data/tiles/<build id>/<z>/<x>/<y>.pbf.gz; a tile left with
nothing to draw is not written (the page treats a missing tile as empty). The build
id is the first 10 hex of the SHA-256 of the source file and the lean rules'
version, so it changes only when either does and a browser can keep a tile for good. Earlier builds'
folders are removed. The page's tile settings (between the `tiles:start` and
`tiles:end` markers in public/index.html) are rewritten to match.

Tiles stay gzip-compressed as they are in the file, and are served as plain bytes:
GitHub Pages does not compress file types it does not know, so the page unpacks
them itself (DecompressionStream). What a tile weighs on disk is what it weighs on
the wire.

The PMTiles v3 reader below follows the specification at
github.com/protomaps/PMTiles/blob/main/spec/v3/spec.md.
"""

import gzip
import hashlib
import json
import re
import shutil
import struct
import sys
from pathlib import Path

from scripts.lean_tiles import LEAN_VERSION, lean

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "map" / "sydney.pmtiles"
TILES = ROOT / "public" / "map-data" / "tiles"
PAGE = ROOT / "public" / "index.html"
MARKERS = re.compile(r"(// tiles:start[^\n]*\n).*?(\s*// tiles:end)", re.DOTALL)

GZIP = 2  # PMTiles compression code


def header(data: bytes) -> dict:
    if data[:7] != b"PMTiles" or data[7] != 3:
        raise ValueError("not a PMTiles v3 file")
    (root_off, root_len, meta_off, meta_len, leaf_off, leaf_len, tile_off, tile_len,
     addressed, entries, contents) = struct.unpack_from("<11Q", data, 8)  # fmt: skip
    clustered, internal, tile_comp, tile_type, minzoom, maxzoom = struct.unpack_from(
        "<6B", data, 96
    )
    min_lon, min_lat, max_lon, max_lat = struct.unpack_from("<4i", data, 102)
    return dict(
        root=(root_off, root_len), metadata=(meta_off, meta_len), leaves=leaf_off, tiles=tile_off,
        internal=internal, tile_compression=tile_comp, tile_type=tile_type,
        minzoom=minzoom, maxzoom=maxzoom, addressed=addressed,
        bounds=[min_lon / 1e7, min_lat / 1e7, max_lon / 1e7, max_lat / 1e7],
    )  # fmt: skip


def varints(buf: bytes):
    value = shift = 0
    for byte in buf:
        value |= (byte & 0x7F) << shift
        if byte & 0x80:
            shift += 7
        else:
            yield value
            value = shift = 0


def directory(buf: bytes) -> list[tuple[int, int, int, int]]:
    """[(tile_id, offset, length, run_length)] of one directory."""
    it = varints(buf)
    n = next(it)
    ids, tile_id = [], 0
    for _ in range(n):
        tile_id += next(it)
        ids.append(tile_id)
    runs = [next(it) for _ in range(n)]
    lengths = [next(it) for _ in range(n)]
    offsets = []
    for i in range(n):
        raw = next(it)
        offsets.append(offsets[i - 1] + lengths[i - 1] if raw == 0 and i > 0 else raw - 1)
    return list(zip(ids, offsets, lengths, runs, strict=True))


def tile_zxy(tile_id: int) -> tuple[int, int, int]:
    """PMTiles tile id -> (z, x, y): levels in order, Hilbert curve within a level."""
    acc, z = 0, 0
    while acc + (1 << (2 * z)) <= tile_id:
        acc += 1 << (2 * z)
        z += 1
    n, t = 1 << z, tile_id - acc
    x = y = 0
    s = 1
    while s < n:
        rx = 1 & (t // 2)
        ry = 1 & (t ^ rx)
        if ry == 0:
            if rx == 1:
                x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        x += s * rx
        y += s * ry
        t //= 4
        s *= 2
    return z, x, y


def tiles(data: bytes):
    """Yield (z, x, y, stored bytes) for every tile in the file."""
    h = header(data)
    unpack = gzip.decompress if h["internal"] == GZIP else (lambda b: b)

    def walk(offset: int, length: int, base: int):
        for tile_id, off, ln, run in directory(
            unpack(data[base + offset : base + offset + length])
        ):
            if run == 0:  # a leaf directory
                yield from walk(off, ln, h["leaves"])
            else:
                body = data[h["tiles"] + off : h["tiles"] + off + ln]
                for i in range(run):
                    yield (*tile_zxy(tile_id + i), body)

    yield from walk(*h["root"], 0)


def cut(source: Path = SOURCE, out: Path = TILES, page: Path = PAGE) -> dict:
    data = source.read_bytes()
    h = header(data)
    build = hashlib.sha256(data + LEAN_VERSION.encode()).hexdigest()[:10]
    if out.exists():
        for old in out.iterdir():
            if old.name != build:
                shutil.rmtree(old)
    target = out / build
    if target.exists():
        shutil.rmtree(target)
    count = size = biggest = empty = 0
    for z, x, y, stored in tiles(data):
        plain = gzip.decompress(stored) if h["tile_compression"] == GZIP else stored
        kept = lean(plain, z)
        if not kept:
            empty += 1
            continue
        body = gzip.compress(kept, 9, mtime=0)
        path = target / str(z) / str(x) / f"{y}.pbf.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        count += 1
        size += len(body)
        biggest = max(biggest, len(body))
    settings = {
        "build": build,
        "minzoom": h["minzoom"],
        "maxzoom": h["maxzoom"],
        "bounds": h["bounds"],
    }
    html = page.read_text()
    line = f"  const TILES = {json.dumps(settings)};"
    new, n = MARKERS.subn(lambda m: m.group(1) + line + m.group(2), html)
    if n != 1:
        raise SystemExit("index.html has no tiles:start/tiles:end markers")
    page.write_text(new)
    return {
        **settings,
        "tiles": count,
        "empty, not written": empty,
        "bytes": size,
        "biggest": biggest,
    }


if __name__ == "__main__":
    result = cut(Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE)
    print(json.dumps(result))
