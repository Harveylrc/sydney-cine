"""B89: the readers of the cinemas' own pages, offline from pages saved on 2 Dec 2026
(tests/fixtures/watch/pages/). Each finds sessions with a Sydney date and time and
the film's title as the cinema writes it. Also: the polite fetcher's rules."""

import gzip
import json
from datetime import date
from pathlib import Path

import pytest

from watch.readers import (
    Polite,
    Refused,
    clock,
    event,
    hoyts,
    orpheum,
    palace,
    reading,
    ritz,
    rotate,
    small,
)

PAGES = Path(__file__).parent / "fixtures" / "watch" / "pages"
TODAY = date(2026, 12, 2)


def page(name: str) -> str:
    return gzip.open(PAGES / f"{name}.gz", "rt", encoding="utf-8", errors="replace").read()


def sane(sessions, at_least=5):
    assert len(sessions) >= at_least
    for s in sessions:
        assert s.day >= "2026-12-01" and len(s.time) == 5 and s.title.strip()
    return sessions


def test_clock():
    times = ("8:20 pm", "3:40pm", "10:30am", "12:05 AM", "12:10 pm", "19:30")
    assert [clock(t) for t in times] == [
        "20:20", "15:40", "10:30", "00:05", "12:10", "19:30"
    ]  # fmt: skip


def test_rotate_reads_every_film_in_turn():
    films = list(range(10))
    seen = set()
    for n in range(5):
        seen |= set(rotate(films, date(2026, 12, 2 + n), 4))
    assert seen == set(films)


def test_hoyts():
    found = sane(hoyts.parse_cinema_page(page("hoyts-broadway.html"), TODAY))
    assert {s.day for s in found} == {"2026-12-02"}
    names = {
        v.strip(): m["name"]
        for m in json.loads(page("hoyts-movies.json"))
        for v in m["vistaId"].split(",")
    }
    week = hoyts.parse_all_sessions(json.loads(page("hoyts-sessions-broadway.json")), names)
    sane(week["BROADW"], 100)
    assert len({s.day for s in week["BROADW"]}) >= 7


def test_palace():
    films = palace.parse_now_showing(page("palace-now-showing.html"))
    assert ("the-fox", "The Fox") in films
    found = palace.parse_film_page(page("palace-fatherland.html"))
    assert set(found) == {"palace-central", "palace-norton-street", "palace-moore-park"}
    sane(found["palace-central"])
    assert all(s.title == "Fatherland" for s in found["palace-central"])


def test_ritz():
    assert "/movies/chopin" in ritz.parse_home(page("ritz-home.html"))
    sessions, days, title = ritz.parse_film_page(page("ritz-chopin.html"), TODAY)
    assert title == "Chopin" and sane(sessions, 5)
    assert ("2026-12-02", "20:20") in {(s.day, s.time) for s in sessions}
    assert ritz.tab_day("Friday", TODAY) == date(2026, 12, 4)
    assert ritz.tab_day("Wed 9 Dec", TODAY) == date(2026, 12, 9)
    assert ritz.tab_day("Tomorrow", date(2026, 12, 31)) == date(2027, 1, 1)
    assert ritz.tab_day("Fri 1 Jan", date(2026, 12, 31)) == date(2027, 1, 1)


def test_orpheum():
    found = sane(orpheum.parse_film(json.loads(page("orpheum-the-fox.json"))))
    assert found[0].title == "The Fox" and ("2026-12-02", "15:40") in {
        (s.day, s.time) for s in found
    }
    xml = "<urlset><url><loc>https://www.orpheum.com.au/movie/the-fox</loc></url></urlset>"
    assert orpheum.parse_sitemap(xml) == ["the-fox"]


def test_event():
    per_venue, right_day = event.parse_day(
        json.loads(page("event-getsessions-2026-12-05.json")), "2026-12-05"
    )
    assert right_day and "event-george-street" in per_venue
    sane(per_venue["event-george-street"], 30)
    _, wrong = event.parse_day(
        {"Data": {"SelectedDate": "2026-12-06T00:00:00", "Movies": []}}, "2026-12-05"
    )
    assert not wrong


def test_small_cinemas():
    sane(small.parse_golden_age_home(page("golden-age-home.html")))
    sessions, days = small.parse_glenbrook_sessions(page("glenbrook-sessions.html"), TODAY)
    sane(sessions, 20)
    assert "2026-12-02" in days and all("(" not in s.title for s in sessions)
    sane(small.parse_starlight(page("starlight-2026-12-04.html")))
    assert "/sessions/the-fox/" in small.parse_mvf_index(page("mvf-home.html"))
    fox = sane(small.parse_mvf_film(page("mvf-the-fox.html")))
    assert fox[0].title == "The Fox"
    sane(small.parse_govindas(page("govindas-movies.html"), TODAY))


def test_reading():
    found = sane(reading.parse_film(json.loads(page("reading-film-10382-rhodes.json"))))
    assert found[0].title == "Disney’s Hexed" and found[0].day == "2026-12-02"


def test_polite_never_asks_for_a_booking_page():
    polite = Polite()
    for url in (
        "https://www.hoyts.com.au/orders/tickets?cinemaId=BROADW",
        "https://www.ritzcinemas.com.au/tickets?c=1&s=2",
        "https://ticketing.oz.veezi.com/purchase/123",
    ):
        with pytest.raises(Refused):
            polite.get(url)
    assert polite.count == 0  # refused before any request
