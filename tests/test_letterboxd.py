"""B69: Letterboxd ratings, read from a saved film page; no network."""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
import requests
from requests.structures import CaseInsensitiveDict

import export
import letterboxd
from export import apply_ratings, rating_fields
from letterboxd import Film, Letterboxd, Store, allowed, gather, parse_film, robots_rules

FIXTURE = Path(__file__).parent / "fixtures" / "letterboxd_in-the-mood-for-love_2026-11-30.html"
TODAY = date(2026, 11, 30)

# The parts of letterboxd.com/robots.txt (2026-11-30) that matter here.
ROBOTS = """
User-agent: GPTBot
Disallow: /

User-agent: *
Disallow: /*/by/*                     # sorting options
Disallow: /*/genre/*                  # Films by genre
Disallow: /films/year/*               # Films by year
"""


def response(status=200, text="", headers=None):
    r = requests.Response()
    r.status_code = status
    r._content = text.encode()
    r.headers = CaseInsensitiveDict(headers or {})
    return r


class FakeSession:
    """Answers by path; records every path asked for."""

    def __init__(self, answers):
        self.answers = answers
        self.headers = {}
        self.asked = []

    def get(self, url, timeout, allow_redirects):
        assert allow_redirects is False  # each redirect is a request of its own
        path = url.removeprefix(letterboxd.BASE)
        self.asked.append(path)
        answer = self.answers.get(path, response(404))
        return answer(path) if callable(answer) else answer


def film_page(slug, value=3.9, count=1234, tmdb_id=0):
    return (
        '<html><head><title>Film</title></head><script type="application/ld+json">\n'
        '/* <![CDATA[ */\n{"@type":"Movie","url":"https://letterboxd.com/film/'
        f'{slug}/","aggregateRating":{{"ratingValue":{value},"ratingCount":{count}}}}}'
        "\n/* ]]> */\n</script>"
        f'<a href="https://www.themoviedb.org/movie/{tmdb_id}/">TMDB</a></html>'
    )


def site(films):
    """A Letterboxd stand-in: tmdb id -> slug."""
    answers = {"/robots.txt": response(text=ROBOTS)}
    for tmdb_id, slug in films.items():
        answers[f"/film/{slug}/"] = response(text=film_page(slug, tmdb_id=tmdb_id))
    return answers


def client(answers, max_requests=150):
    sleeps = []
    c = Letterboxd(FakeSession(answers), max_requests, sleep=sleeps.append, clock=lambda: 0.0)
    return c, sleeps


def store():
    return Store(sqlite3.connect(":memory:"))


def test_saved_film_page():
    film = parse_film(FIXTURE.read_text())
    assert film == Film("in-the-mood-for-love", 4.37, 1136707)


def test_page_with_no_film_is_none():
    assert parse_film("<html><title>Letterboxd</title></html>") is None


def test_robots_wildcards_and_our_group():
    rules = robots_rules(ROBOTS)
    assert allowed(rules, "/tmdb/843/")
    assert allowed(rules, "/film/in-the-mood-for-love/")
    assert not allowed(rules, "/films/year/2000/")
    assert not allowed(rules, "/films/by/rating/")
    assert not allowed(rules, "/films/genre/drama/")
    # A group naming us wins over *.
    assert not allowed(
        robots_rules(ROBOTS + "\nUser-agent: sydney-cine\nDisallow: /film/\n"), "/film/x/"
    )


def test_refusals_are_recognised():
    assert letterboxd.refused(response(403)) == "HTTP 403"
    assert letterboxd.refused(response(429)) == "HTTP 429"
    assert letterboxd.refused(response(200, headers={"cf-mitigated": "challenge"}))
    assert letterboxd.refused(response(503, "<title>Just a moment...</title>"))
    # An ordinary page loads Cloudflare's challenge-platform script: not a refusal.
    assert letterboxd.refused(response(200, FIXTURE.read_text())) is None


def test_names_for_titles():
    names = letterboxd.names_for
    assert names(["Dune: Part Three"], 2026) == ["dune-part-three", "dune-part-three-2026"]
    assert names(["Big Girls Don't Cry"], None) == ["big-girls-dont-cry"]
    assert names(["Amélie"], None) == ["amelie"] and names(["花樣年華"], 2000) == []


def test_a_page_naming_another_film_is_not_believed():
    """Two films share a title: only the page naming our TMDB id counts."""
    c, _ = client(site({5: "dada", 7: "dada-2026"}))
    assert c.film(7, None, lambda: letterboxd.names_for(["Dada"], 2026)).slug == "dada-2026"
    assert c.film(9, None, lambda: letterboxd.names_for(["Dada"], 2026)) == Film(None)


def test_a_renamed_film_is_followed():
    answers = site({7: "new-name"})
    answers["/film/old-name/"] = response(301, headers={"Location": "/film/new-name/"})
    c, _ = client(answers)
    assert c.film(7, "old-name") == Film("new-name", 3.9, 1234)


def test_title_leads_to_the_film_one_request_a_second():
    c, sleeps = client(site({843: "in-the-mood-for-love"}))
    c.read_robots()
    assert c.film(843, None, lambda: letterboxd.names_for(["Nope"], 1999)) == Film(None)
    c.session.asked.clear()
    sleeps.clear()
    c.read_robots()
    assert (
        c.film(843, None, lambda: letterboxd.names_for(["In the Mood for Love"], 2000)).slug
        == "in-the-mood-for-love"
    )
    assert c.session.asked == ["/robots.txt", "/film/in-the-mood-for-love/"]
    assert "/tmdb/" not in "".join(c.session.asked)  # closed to robots: never asked
    assert sleeps == [1.0, 1.0]
    assert c.session.headers["User-Agent"].startswith("sydney-cine/")


def test_known_name_goes_straight_to_the_film():
    c, _ = client(site({843: "in-the-mood-for-love"}))
    c.film(843, "in-the-mood-for-love")
    assert c.session.asked == ["/film/in-the-mood-for-love/"]


def test_not_on_letterboxd():
    c, _ = client(site({}))
    assert c.film(1) == Film(None)


def test_new_films_first_then_the_oldest_due():
    s = store()
    s.put(10, Film("fresh", 4.0, 99), TODAY - timedelta(days=3))
    s.put(20, Film("old", 3.0, 99), TODAY - timedelta(days=20))
    s.put(30, Film("older", 2.0, 99), TODAY - timedelta(days=30))
    c, _ = client(site({10: "fresh", 20: "old", 30: "older", 40: "new"}))
    found, report = gather([10, 20, 30, 40], s, c, TODAY, names=lambda i: ["new"])
    # 10 is fresh (re-read at most every 14 days); 40 is new so goes first.
    assert c.session.asked == [
        "/robots.txt",
        "/film/new/",
        "/film/older/",
        "/film/old/",
    ]
    assert found[10] == Film("fresh", 4.0, 99) and found[40] == Film("new", 3.9, 1234)
    assert (report.reachable, report.read, report.left, report.requests) == (True, 3, 0, 4)


def test_nothing_due_asks_nothing():
    s = store()
    s.put(10, Film("fresh", 4.0, 99), TODAY)
    c, _ = client(site({10: "fresh"}))
    found, report = gather([10], s, c, TODAY)
    assert c.session.asked == [] and found == {10: Film("fresh", 4.0, 99)}
    assert report.reachable is None


def test_request_limit():
    c, _ = client(site({1: "a", 2: "b", 3: "c"}), max_requests=3)
    names = {1: ["a"], 2: ["b"], 3: ["c"]}
    found, report = gather([1, 2, 3], store(), c, TODAY, names=names.get)
    assert sorted(found) == [1, 2] and report.left == 1 and report.requests == 3


@pytest.mark.parametrize(
    "refusal",
    [
        response(403),
        response(429),
        response(200, "<title>Just a moment...</title>"),
        response(200, "<html><title>Not a film</title></html>"),  # a block page in disguise
    ],
)
def test_refused_stops_at_once_and_keeps_what_we_have(refusal):
    s = store()
    s.put(9, Film("kept", 4.1, 50), TODAY - timedelta(days=40))  # due, read last
    answers = site({1: "a", 2: "b", 9: "kept"})
    answers["/film/b/"] = refusal
    c, _ = client(answers)
    names = {1: ["a"], 2: ["b"]}
    found, report = gather([1, 2, 9], s, c, TODAY, names=names.get)
    assert c.session.asked == ["/robots.txt", "/film/a/", "/film/b/"]
    assert report.reachable is False and report.refused and report.left == 2
    assert found == {1: Film("a", 3.9, 1234), 9: Film("kept", 4.1, 50)}


def test_robots_refusal_reads_nothing():
    answers = site({1: "a"})
    answers["/robots.txt"] = response(429)
    c, _ = client(answers)
    found, report = gather([1], store(), c, TODAY)
    assert c.session.asked == ["/robots.txt"] and found == {} and report.refused


def test_disallowed_page_is_never_fetched():
    answers = site({1: "a"})
    answers["/robots.txt"] = response(text="User-agent: *\nDisallow: /film/\n")
    c, _ = client(answers)
    _, report = gather([1], store(), c, TODAY, names=lambda i: ["a"])
    assert "/film/a/" not in c.session.asked and "robots.txt" in report.refused


# ---- export: one rating out of 5 ----


def test_letterboxd_rating_first():
    film = {"tmdb_rating": 8.0, "vote_count": 5000}
    out = rating_fields(film, {"slug": "x", "rating": 4.37, "count": 1136707})
    assert out == {
        "letterboxd": "x",
        "rating": 4.4,
        "rating_source": "letterboxd",
        "rating_count": 1136707,
    }


def test_tmdb_halved_with_twenty_votes_or_more():
    assert rating_fields({"tmdb_rating": 7.5, "vote_count": 20}, None)["rating"] == 3.8  # 3.75 up
    out = rating_fields({"tmdb_rating": 7.5, "vote_count": 19}, {"slug": "x", "rating": None})
    assert out == {"letterboxd": "x", "rating": None, "rating_source": None, "rating_count": None}


def test_apply_ratings_counts_sources_and_reads_old_data():
    films = [
        {"tmdb_id": 1, "tmdb_rating": 8.0, "vote_count": 100},
        {"tmdb_id": 2, "tmdb_rating": 6.0, "vote_count": 100},
        {"tmdb_id": None, "rating": 6.0, "vote_count": 3},  # kept from a pre-B69 data.json
    ]
    sources = apply_ratings(films, {1: {"slug": "one", "rating": 3.96, "count": 10}})
    assert [f["rating"] for f in films] == [4.0, 3.0, None]
    assert films[2]["tmdb_rating"] == 6.0
    assert sources == {"letterboxd": 1, "tmdb": 1, "none": 1}


def test_recent_film_with_no_rating_is_read_again_after_two_days():
    """Harvey, 2026-12-01: a film out in the last 3 months (or not out yet) that
    Letterboxd shows no rating for is read every 2 days, not every 14."""
    s = store()
    two_days_ago = TODAY - timedelta(days=2)
    s.put(1, Film("new-no-rating"), two_days_ago)  # released last month: due
    s.put(2, Film("coming-soon"), two_days_ago)  # not released yet: due
    s.put(3, Film("old-no-rating"), two_days_ago)  # released years ago: 14 days
    s.put(4, Film("new-rated", 3.5, 900), two_days_ago)  # has a rating: 14 days
    s.put(5, Film("new-no-rating-yesterday"), TODAY - timedelta(days=1))  # too soon
    released = {
        1: TODAY - timedelta(days=30),
        2: TODAY + timedelta(days=10),
        3: date(2019, 5, 1),
        4: TODAY - timedelta(days=30),
        5: TODAY - timedelta(days=30),
    }
    answers = site({1: "new-no-rating", 2: "coming-soon"})
    c, _ = client(answers)
    _, report = gather([1, 2, 3, 4, 5], s, c, TODAY, released)
    assert c.session.asked == ["/robots.txt", "/film/new-no-rating/", "/film/coming-soon/"]
    assert report.read == 2


def test_no_release_date_keeps_fourteen_days():
    s = store()
    s.put(1, Film("unknown-date"), TODAY - timedelta(days=5))
    c, _ = client(site({1: "unknown-date"}))
    gather([1], s, c, TODAY, {1: None})
    assert c.session.asked == []


def test_official_title_is_tried_before_the_cinemas():
    class TMDB:
        def movie(self, i):
            return {
                "title": "Lancelot of the Lake",
                "original_title": "Lancelot du Lac",
                "release_date": "1974-09-26",
            }

    films = [{"tmdb_id": 3, "title": "Lancelot 4K", "year": None}]
    names = export.letterboxd_names(3, films, TMDB())
    assert names[:2] == ["lancelot-of-the-lake", "lancelot-of-the-lake-1974"]
    assert len(names) == letterboxd.MAX_NAMES


def test_a_film_not_found_is_tried_again_after_a_week():
    s = store()
    s.put(1, Film(None), TODAY - timedelta(days=7))
    s.put(2, Film(None), TODAY - timedelta(days=6))
    c, _ = client(site({1: "found-now", 2: "too-soon"}))
    found, report = gather([1, 2], s, c, TODAY, names=lambda i: ["found-now"])
    assert found[1].slug == "found-now" and report.read == 1


def test_a_name_that_only_redirects_is_not_a_refusal():
    answers = site({})
    for a, b in (("x", "y"), ("y", "z")):
        answers[f"/film/{a}/"] = response(301, headers={"Location": f"/film/{b}/"})
    c, _ = client(answers)
    assert c.film(1, None, lambda: ["x"]) == Film(None)
