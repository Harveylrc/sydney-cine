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


def rating_in(rating, low, high):
    html = PAGE.read_text()
    block = html[html.index("// rating:start") : html.index("// rating:end")]
    script = (
        block + f"\nconsole.log(JSON.stringify(ratingIn({json.dumps(rating)}, [{low}, {high}])));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_rating_range_goes_by_the_nearest_half_star():
    """Harvey, 2026-12-01: a tap picks one rating, a drag a range."""
    assert rating_in(4.2, 4, 4) and rating_in(3.8, 4, 4)  # both round to 4
    assert not rating_in(4.3, 4, 4)  # rounds to 4½
    assert rating_in(3.6, 3.5, 5) and rating_in(5.0, 3.5, 5)
    assert not rating_in(3.2, 3.5, 5)
    assert not rating_in(None, 0.5, 5)  # no rating: never in a range


FIXTURE = Path(__file__).parent / "fixtures" / "letterboxd_watchlist_tdore_2026-12-01.html"


def watchlist_count(films, slugs):
    html = PAGE.read_text()
    block = html[html.index("// watchlist:start") : html.index("// watchlist:end")]
    script = (
        block + f"\nconsole.log(watchlistCount({json.dumps(films)}, new Set({json.dumps(slugs)})));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return int(out.stdout)


def test_watchlist_matches_by_letterboxd_name():
    """B72: the films we list whose Letterboxd name is on the member's watchlist
    (Harvey's first page, saved for B71)."""
    import re

    grid = FIXTURE.read_text().split('class="poster-grid"', 1)[1]
    slugs = re.findall(r'data-item-slug="([^"]+)"', grid)
    films = [
        {"title": "La Bola Negra", "letterboxd": "la-bola-negra"},  # on page 1
        {"title": "The Third Man", "letterboxd": "the-third-man"},  # on page 1
        {"title": "Dune: Part Two", "letterboxd": "dune-part-two"},  # not on it
        {"title": "Unmatched event", "letterboxd": None},  # no Letterboxd name
    ]
    assert watchlist_count(films, slugs) == 2
    assert watchlist_count(films, []) == 0
