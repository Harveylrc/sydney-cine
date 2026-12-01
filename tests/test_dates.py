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
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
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


def at_least(rating, stars):
    html = PAGE.read_text()
    block = html[html.index("// rating:start") : html.index("// rating:end")]
    script = block + f"\nconsole.log(JSON.stringify(ratingAtLeast({json.dumps(rating)}, {stars})));"
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_rating_is_that_many_stars_or_more():
    """Harvey, 2026-12-01: tap a star for "this many or more", to the nearest half star."""
    assert at_least(4.2, 4) and at_least(4.6, 4) and at_least(3.8, 4)  # 3.8 rounds to 4
    assert not at_least(3.7, 4)  # rounds to 3½
    assert at_least(0.6, 0.5)
    assert not at_least(None, 0.5)  # no rating: never shown under a rating filter


FIXTURE = Path(__file__).parent / "fixtures" / "letterboxd_watchlist_tdore_2026-12-01.html"


def watchlist_count(films, slugs):
    html = PAGE.read_text()
    block = html[html.index("// watchlist:start") : html.index("// watchlist:end")]
    script = (
        block + f"\nconsole.log(watchlistCount({json.dumps(films)}, new Set({json.dumps(slugs)})));"
    )
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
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


def quick_refresh(saved, saved_total, pages_read, total, last=False):
    html = PAGE.read_text()
    block = html[html.index("// refresh:start") : html.index("// refresh:end")]
    args = ", ".join(json.dumps(a) for a in (saved, saved_total, pages_read, total, last))
    script = block + f"\nconsole.log(JSON.stringify(quickRefresh({args})));"
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


SAVED = [f"film-{i}" for i in range(60)]  # newest first, 28 a page as on Letterboxd


def test_refresh_nothing_changed():
    assert quick_refresh(SAVED, 60, [SAVED[:28]], 60) == {"action": "done", "films": SAVED}


def test_refresh_one_added():
    page = ["new"] + SAVED[:27]
    assert quick_refresh(SAVED, 60, [page], 61) == {"action": "done", "films": ["new", *SAVED]}


def test_refresh_one_removed_reads_everything():
    left = [f for f in SAVED if f != "film-5"]
    assert quick_refresh(SAVED, 60, [left[:28]], 59) == {"action": "full"}


def test_refresh_one_added_one_removed_reads_everything():
    left = ["new"] + [f for f in SAVED if f != "film-5"]
    assert quick_refresh(SAVED, 60, [left[:28]], 60) == {"action": "full"}


def test_refresh_thirty_added_reads_page_two():
    now = [f"new-{i}" for i in range(30)] + SAVED
    assert quick_refresh(SAVED, 60, [now[:28]], 90) == {"action": "more"}
    done = quick_refresh(SAVED, 60, [now[:28], now[28:56]], 90)
    assert done == {"action": "done", "films": now}


def test_refresh_without_a_saved_count_reads_everything():
    assert quick_refresh(SAVED, None, [SAVED[:28]], 60) == {"action": "full"}
