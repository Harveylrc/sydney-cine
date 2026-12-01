"""B81: the lean data.json. export.py's full session rows -> datafile.compact() ->
datafile.expand() gives them back; the page's expandSessions() (run in node) gives
the same sessions; and the file is much smaller."""

import gzip
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import datafile

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "stamp_data_2026-12-01.json"
PAGE = ROOT / "public" / "index.html"


def full():
    """The fixture's 50 sessions (full rows), plus the awkward cases."""
    data = json.loads(FIXTURE.read_text())
    rows = data["showings"]
    film, venue = rows[0]["film"], rows[0]["venue"]
    rows.append(
        dict(
            rows[0], start="2026-12-02T01:30:00+11:00", day="2026-12-01", time="1:30 am", late=True
        )
    )  # after midnight: the evening before
    rows.append(
        dict(rows[0], title="A different venue title", booking_url=None, attributes=["35mm"])
    )
    rows.append(dict(rows[0], type=None, stale=True))
    assert all(r["film"] == film and r["venue"] == venue for r in rows[-3:])
    data["seen"] = {"x": {"y": "2026-11-01"}}
    return data


def test_round_trip_gives_the_same_sessions():
    data = full()
    lean = datafile.compact(data)
    assert "showings" not in lean and "seen" not in lean
    assert datafile.expand(lean)["showings"] == data["showings"]
    assert {k: v for k, v in datafile.expand(lean).items() if k != "showings"} == {
        k: v for k, v in data.items() if k not in ("showings", "seen")
    }


def test_old_data_json_passes_through():
    data = full()
    assert datafile.expand(data) is data and datafile.expand(None) is None


def test_much_smaller():
    data = full()
    # The sessions themselves (the fixture is small, so its cinema details dominate).
    before = json.dumps(data["showings"], separators=(",", ":")).encode()
    after = json.dumps(datafile.compact(data)["sessions"], separators=(",", ":")).encode()
    assert len(after) < 0.5 * len(before)
    assert len(gzip.compress(after)) < 0.8 * len(gzip.compress(before))


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_makes_the_same_sessions():
    data = full()
    lean = datafile.compact(data)
    html = PAGE.read_text()
    block = html[html.index("// sessions:start") : html.index("// sessions:end")]
    script = block + f"\nconsole.log(JSON.stringify(expandSessions({json.dumps(lean)}).showings));"
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
    page_rows = json.loads(out.stdout)
    assert len(page_rows) == len(data["showings"])
    for page_row, row in zip(page_rows, data["showings"], strict=True):
        # The page keeps the start to the minute, in Sydney time; everything else as is.
        assert page_row.pop("start") == row["start"][:16]
        assert page_row == {k: v for k, v in row.items() if k != "start"}
