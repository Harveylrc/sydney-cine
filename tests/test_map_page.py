"""Map page (B52-B54): checks that need no browser."""

import json
import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
HTML = (PUBLIC / "index.html").read_text()  # B56: the Map is a view of the one page
FILE_AREA = (150.15, -34.20, 151.45, -33.50)  # scripts/build_map --bbox


def test_labels_file_sits_inside_the_map_file():
    labels = json.loads((PUBLIC / "map-data" / "labels.json").read_text())
    # Only the eight region names (B55), each inside the map file.
    assert set(labels) == {"_about", "regions"}
    assert [r["text"] for r in labels["regions"]] == [
        "City",
        "East",
        "Inner West",
        "North",
        "Parramatta & Hills",
        "Outer West",
        "South West",
        "St George & Sutherland",
    ]
    for label in labels["regions"]:
        lat, lon = label["at"]
        assert FILE_AREA[0] <= lon <= FILE_AREA[2], label
        assert FILE_AREA[1] <= lat <= FILE_AREA[3], label


def test_no_location_request_no_count_no_controls():
    assert "geolocation" not in HTML
    assert "GeolocateControl" not in HTML and "NavigationControl" not in HTML
    assert "attributionControl: false" in HTML  # the one switch for credits (v3 (7))


def test_map_assets_are_local():
    # The library and its stylesheet come from our own /vendor/ (B77: no PMTiles reader).
    for path in (
        "/vendor/maplibre-gl-6.18.0/maplibre-gl.mjs",
        "/vendor/maplibre-gl-6.18.0/maplibre-gl.css",
    ):
        assert path in HTML and (PUBLIC / path.lstrip("/")).is_file(), path
    for cdn in ("unpkg", "jsdelivr", "cdnjs", "googleapis", "protomaps.com"):
        assert cdn not in HTML, cdn
    assert (
        not (PUBLIC / "map-data" / "sydney.pmtiles").exists()
        and not (PUBLIC / "vendor" / "pmtiles-4.5.0").exists()
    )


def test_one_road_version():
    # B55: the light roads are the only style; the road switch in the address is gone.
    for path in ["index.html", "site.css"]:
        assert "roads" + "=" not in (PUBLIC / path).read_text()


def test_map_loads_only_when_first_shown():
    # B62: nothing of the map is in the page's head; it is requested by loadMap().
    head = HTML[: HTML.index("</head>")]
    head = re.sub(r'<style id="site-css">.*?</style>', "", head, flags=re.DOTALL)  # B74
    assert "maplibre" not in head and "pmtiles" not in head
    assert 'const MAPLIBRE_JS = "/vendor/maplibre-gl-6.18.0/maplibre-gl.mjs"' in HTML
    assert "import(MAPLIBRE_JS)" in HTML
    assert "<script src=" not in HTML and '<script type="module"' not in HTML


def test_map_program_fetched_ahead_but_not_run():
    """B75: after Showings is up, the map program is downloaded (not run), unless the
    browser asks to save data or is on a 2G-like connection; a press on Map starts
    it too."""
    assert '"sydney:showings-ready"' in HTML
    assert '["modulepreload", MAPLIBRE_JS]' in HTML
    assert "c.saveData" in HTML and "2g" in HTML
    assert 'addEventListener("pointerdown", prefetchMap)' in HTML
    # the program is still only run by loadMap(): one import of it in the page
    assert HTML.count("import(MAPLIBRE_JS)") == 1


def test_map_helper_fetched_at_the_address_the_program_uses():
    """B94: the program's worker is fetched ahead; another address would be fetched twice."""
    folder, version = re.search(r'MAPLIBRE_JS = "(/vendor/maplibre-gl-([\d.]+))/', HTML).groups()
    worker = f"{folder}/maplibre-gl-worker.mjs"
    assert f'const MAPLIBRE_WORKER = "{worker}?v={version}";' in HTML
    assert (PUBLIC / worker.lstrip("/")).is_file()
    program = (PUBLIC / folder.lstrip("/") / "maplibre-gl.mjs").read_text()
    assert "`maplibre-gl-worker.mjs`" in program and "searchParams.set(`v`" in program
    load = HTML[HTML.index("function loadMap()") : HTML.index("import(MAPLIBRE_JS)")]
    assert "prefetchMap()" in load


def test_a_poster_is_marked_lazy_before_its_address():
    """B94: set after the address, "lazy" comes too late and the poster is fetched at once."""
    attrs = HTML[HTML.index("function posterImg(") :]
    places = [attrs.index(f"      {name}: ") for name in ("loading", "srcset", "src")]
    assert places == sorted(places)


def test_first_map_and_live_map_share_their_rules():
    """B95: the page draws the opening view itself until the live map has drawn; road
    widths are written once, and a tapped dot carries over."""
    assert HTML.count("ROAD_WIDTHS.") == 3 and HTML.count("const ROAD_WIDTHS") == 1
    assert '<div id="map-first" class="map-first"></div>' in HTML
    live = HTML[HTML.index("function initMap(") :]
    assert "endFirstMap();" in live and '"data-cinema": c.slug' in live


def test_map_is_small_kept_files():
    """B77: the map as tile files under a build folder the page names; every file
    small, the whole site within Cloudflare's limits (20,000 files, 25 MB each)."""
    m = re.search(r"const TILES = (\{.*?\});", HTML)
    settings = json.loads(m.group(1))
    build = PUBLIC / "map-data" / "tiles" / settings["build"]
    assert [p.name for p in (PUBLIC / "map-data" / "tiles").iterdir()] == [settings["build"]]
    files = [f for f in PUBLIC.rglob("*") if f.is_file()]
    assert len(files) < 20000
    assert max(f.stat().st_size for f in files) < 25 * 1024 * 1024
    assert (build / "0" / "0" / "0.pbf.gz").read_bytes()[:2] == b"\x1f\x8b"  # gzip
    assert settings["maxzoom"] == 14 and len(settings["bounds"]) == 4
    assert "DecompressionStream" in HTML
    # the program waits for the tiles: they are enough to draw the first map (B95)
    assert "fetchTiles().then(() => {\n      const links" in HTML
    assert "mapReady = fetchTiles().then(" in HTML


def test_cut_tiles_reader():
    """The PMTiles reader: tile ids map to z/x/y along the Hilbert curve."""
    from scripts.cut_tiles import tile_zxy

    assert tile_zxy(0) == (0, 0, 0)
    assert [tile_zxy(i) for i in range(1, 5)] == [(1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0)]
    assert tile_zxy(5) == (2, 0, 0)


def test_lean_tiles_keep_only_what_is_drawn():
    """B78: tiles carry land and water polygons and the roads the style draws, at the
    zooms it draws them; what is kept is copied byte for byte."""
    import gzip

    from scripts.cut_tiles import SOURCE, tiles
    from scripts.lean_tiles import fields, keep, lean

    assert keep("roads", {"kind": "highway"}, 2, 9)
    assert keep("roads", {"kind": "major_road", "kind_detail": "tertiary"}, 2, 10)
    assert not keep(
        "roads", {"kind": "major_road", "kind_detail": "primary", "is_tunnel": True}, 2, 12
    )
    assert not keep("roads", {"kind": "minor_road", "kind_detail": "residential"}, 2, 13)
    assert keep("roads", {"kind": "minor_road", "kind_detail": "residential"}, 2, 14)
    assert not keep("roads", {"kind": "path", "kind_detail": "footway"}, 2, 14)
    assert not keep("buildings", {}, 3, 14) and not keep("water", {}, 2, 14)
    assert keep("earth", {}, 3, 0) and keep("water", {}, 3, 0)

    data = SOURCE.read_bytes()
    checked = 0
    for z, _x, _y, stored in tiles(data):
        if z not in (10, 14) or checked >= 6:
            continue
        before, after = gzip.decompress(stored), lean(gzip.decompress(stored), z)
        layers = [bytes(v) for n, _, v, _ in fields(after) if n == 3]
        names = {bytes(v).decode() for layer in layers for n, _, v, _ in fields(layer) if n == 1}
        assert names <= {"earth", "water", "roads"}
        kept = [raw for layer in layers for n, _, _, raw in fields(layer) if n == 2]
        assert all(raw in before for raw in kept)  # shapes untouched
        assert len(after) < len(before)
        checked += 1
    assert checked == 6
