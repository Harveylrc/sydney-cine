"""Map page (B52-B54): checks that need no browser."""

import json
import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
HTML = (PUBLIC / "index.html").read_text()  # B56: the Map is a view of the one page
FILE_AREA = (150.15, -34.20, 151.45, -33.50)  # scripts/build_map --bbox


def test_labels_file_sits_inside_the_map_file():
    labels = json.loads((PUBLIC / "map" / "labels.json").read_text())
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
    # The library, its stylesheet and the PMTiles reader come from our own /vendor/.
    for path in (
        "/vendor/maplibre-gl-6.18.0/maplibre-gl.mjs",
        "/vendor/maplibre-gl-6.18.0/maplibre-gl.css",
        "/vendor/pmtiles-4.5.0/pmtiles.js",
    ):
        assert path in HTML and (PUBLIC / path.lstrip("/")).is_file(), path
    for cdn in ("unpkg", "jsdelivr", "cdnjs", "googleapis", "protomaps.com"):
        assert cdn not in HTML, cdn
    assert (PUBLIC / "map" / "sydney.pmtiles").stat().st_size < 50 * 1024 * 1024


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
