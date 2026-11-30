"""The Showings Date filter (public/index.html, between the dates:start and
dates:end markers), run in node: several days at once, none ticked means every day,
and a change of view keeps only the ticked days that are in it (B67; DECISIONS
v3.1 (4))."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "public" / "index.html"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

# Sessions of three films; Thu 3, Sat 5 and Sun 6 December 2026.
SESSIONS = [
    {"film": "Thursday only", "day": "2026-12-03"},
    {"film": "Weekend", "day": "2026-12-05"},
    {"film": "Weekend", "day": "2026-12-06"},
    {"film": "Sunday only", "day": "2026-12-06"},
]


def run(body: str):
    html = PAGE.read_text()
    block = html[html.index("// dates:start") : html.index("// dates:end")]
    script = (
        block
        + f"\nconst sessions = {json.dumps(SESSIONS)};"
        + "\nconst listed = (days) => [...new Set(sessions"
        + ".filter((s) => dayMatches(s.day, new Set(days))).map((s) => s.film))];"
        + f"\nconsole.log(JSON.stringify((() => {{ {body} }})()));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_no_date_ticked_lists_every_film():
    assert run("return listed([]);") == ["Thursday only", "Weekend", "Sunday only"]
    assert run("return dateSummary(new Set());") == "Any date"


def test_one_date():
    assert run('return listed(["2026-12-03"]);') == ["Thursday only"]
    assert run('return dateSummary(new Set(["2026-12-05"]));') == "Sat 5"


def test_several_dates_list_a_film_on_any_of_them():
    assert run('return listed(["2026-12-03", "2026-12-06"]);') == [
        "Thursday only",
        "Weekend",
        "Sunday only",
    ]
    # And a film's count covers the ticked days only.
    sessions = run(
        'return sessions.filter((s) => s.film === "Weekend" '
        '&& dayMatches(s.day, new Set(["2026-12-05"]))).length;'
    )
    assert sessions == 1
    assert run('return dateSummary(new Set(["2026-12-06", "2026-12-05"]));') == "Sat 5, Sun 6"
    three = 'return dateSummary(new Set(["2026-12-03", "2026-12-05", "2026-12-06"]));'
    assert run(three) == "3 dates"


def test_a_day_outside_the_view_is_dropped():
    view = '["2026-12-05", "2026-12-06"]'
    kept = run(f'return [...keepDays(new Set(["2026-12-05", "2026-12-14"]), {view})];')
    assert kept == ["2026-12-05"]
    # With every ticked day gone, nothing is filtered by date.
    none = run('return [...keepDays(new Set(["2026-12-14"]), ["2026-12-05"])];')
    assert none == []
    assert run("return listed([]);") == ["Thursday only", "Weekend", "Sunday only"]
