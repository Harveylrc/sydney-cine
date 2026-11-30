"""The Showings view's sort order (public/index.html, between the sort:start
and sort:end markers), run in node so it is tested where it lives. One direction per
sort, no reverse (B46; DECISIONS v3 (3))."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "public" / "index.html"  # the one page (B56)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")


def order(films, sort="popular"):
    """Titles in the order the page's comparer puts the films."""
    html = PAGE.read_text()
    block = html[html.index("// sort:start") : html.index("// sort:end")]
    script = (
        block
        + f"\nconst films = {json.dumps(films)};"
        + f"\nfilms.sort(comparer({json.dumps(sort)}));"
        + "\nconsole.log(JSON.stringify(films.map((o) => o.film.title)));"
    )
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def film(title, venues, votes=0):
    """A film with one session at each venue listed."""
    return {
        "film": {"title": title, "vote_count": votes},
        "showings": [{"venue": v} for v in venues],
    }


def test_no_reverse_anywhere():
    html = PAGE.read_text()
    assert "reverse" not in html.lower()


def test_popular_sessions_come_first():
    films = [film("Few", ["a"], votes=9999), film("Many", ["a", "a", "a"])]
    assert order(films) == ["Many", "Few"]


def test_popular_tie_goes_to_more_cinemas():
    films = [film("One cinema", ["a", "a"], votes=9999), film("Two cinemas", ["a", "b"])]
    assert order(films) == ["Two cinemas", "One cinema"]


def test_popular_then_tmdb_votes():
    films = [film("Obscure", ["a"], votes=10), film("Known", ["b"], votes=5000)]
    assert order(films) == ["Known", "Obscure"]


def test_popular_full_ties_go_a_to_z():
    films = [film("Beta", ["a"], votes=5), film("Alpha", ["b"], votes=5)]
    assert order(films) == ["Alpha", "Beta"]


def test_missing_votes_count_as_none():
    films = [
        film("Voted", ["a"], votes=1),
        {"film": {"title": "Unmatched"}, "showings": [{"venue": "b"}]},
    ]
    assert order(films) == ["Voted", "Unmatched"]


def dated(title, year):
    return {"film": {"title": title, "year": year}, "showings": []}


def test_newest_latest_year_first_undated_last():
    films = [dated("Undated", None), dated("Old", 1950), dated("New", 2026), dated("Mid", 1999)]
    assert order(films, "newest") == ["New", "Mid", "Old", "Undated"]


def test_oldest_earliest_year_first_undated_last():
    films = [dated("Undated", None), dated("New", 2026), dated("Old", 1950), dated("Mid", 1999)]
    assert order(films, "oldest") == ["Old", "Mid", "New", "Undated"]


def test_same_year_goes_a_to_z():
    films = [dated("Beta", 2000), dated("Alpha", 2000)]
    assert order(films, "newest") == ["Alpha", "Beta"]
    assert order(films, "oldest") == ["Alpha", "Beta"]


def rated(title, rating, count=None):
    return {"film": {"title": title, "rating": rating, "rating_count": count}, "showings": []}


def test_best_rated_highest_first_unrated_last():
    films = [rated("Unrated", None), rated("Fine", 3.2, 50), rated("Great", 4.4, 10)]
    assert order(films, "best") == ["Great", "Fine", "Unrated"]


def test_best_rated_ties_by_number_of_ratings_then_title():
    films = [
        rated("Few", 4.0, 100),
        rated("Many", 4.0, 90000),
        rated("Beta", 3.0, 5),
        rated("Alpha", 3.0, 5),
    ]
    assert order(films, "best") == ["Many", "Few", "Alpha", "Beta"]


def test_sort_menu_order_and_no_release_date():
    html = PAGE.read_text()
    menu = html[html.index('id="sort-menu"') : html.index("</div>", html.index('id="sort-menu"'))]
    labels = re.findall(r'<span class="option-text">([^<]+)</span>', menu)
    assert labels == ["Our picks", "Best rated", "Popular", "A–Z", "Newest", "Oldest"]
    assert "Release date" not in html


def test_picks_highest_score_first():
    films = [
        {"film": {"title": "Low"}, "showings": [], "score": 1.0},
        {"film": {"title": "High"}, "showings": [], "score": 9.0},
    ]
    assert order(films, "picks") == ["High", "Low"]


def test_a_to_z_ignores_case_and_accents():
    films = [
        {"film": {"title": "beta"}, "showings": []},
        {"film": {"title": "Éclair"}, "showings": []},
        {"film": {"title": "Alpha"}, "showings": []},
    ]
    assert order(films, "az") == ["Alpha", "beta", "Éclair"]
