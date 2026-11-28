"""Map page (B52-B54): checks that need no browser."""

import json
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
HTML = (PUBLIC / "map" / "index.html").read_text()
FILE_AREA = (150.15, -34.20, 151.45, -33.50)  # scripts/build_map --bbox


def test_labels_file_sits_inside_the_map_file():
    labels = json.loads((PUBLIC / "map" / "labels.json").read_text())
    assert labels["regions"] and labels["suburbs"]
    for label in labels["regions"] + labels["suburbs"]:
        lat, lon = label["at"]
        assert FILE_AREA[0] <= lon <= FILE_AREA[2] + 0.2, label  # +0.2: Tasman Sea
        assert FILE_AREA[1] <= lat <= FILE_AREA[3], label
        assert label.get("side", "right") in ("left", "right")


def test_no_location_request_no_count_no_controls():
    assert "geolocation" not in HTML
    assert "GeolocateControl" not in HTML and "NavigationControl" not in HTML
    assert "attributionControl: false" in HTML  # the one switch for credits (v3 (7))


def test_map_assets_are_local():
    assert "https://" not in HTML.replace("https://www.openstreetmap.org", "")
    assert (PUBLIC / "map" / "sydney.pmtiles").stat().st_size < 50 * 1024 * 1024
