"""B89: planted mistakes are caught, each naming the cinema; and the real data of the
build night (2 Dec 2026) raises nothing.

The fixtures are a slice of that night: our data.json for eight cinemas, and what
the check read on those cinemas' own sites (tests/fixtures/watch/). Each test plants
one mistake in a copy of our data and runs the checks offline.
"""

import json
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import datafile
from watch.check import manual_problems, run_checks
from watch.compare import Session, Theirs
from watch.live import SYDNEY

FIXTURES = Path(__file__).parent / "fixtures" / "watch"
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=SYDNEY)  # just after that run


def real():
    data = datafile.expand(json.loads((FIXTURES / "night-2026-12-02-data.json").read_text()))
    raw = json.loads((FIXTURES / "night-2026-12-02-theirs.json").read_text())
    theirs = {
        v: Theirs(
            t["venue"],
            [Session(**s) for s in t["sessions"]],
            set(t["days"]),
            set(t["films"]) if t["films"] is not None else None,
            t["source"],
        )
        for v, t in raw.items()
    }
    return data, theirs


def check(data, theirs, report=None, now=NOW):
    problems, results = run_checks(data, report or {}, theirs, {}, now)
    return problems, results


def shift(row: dict, minutes: int = 0, days: int = 0) -> dict:
    start = datetime.fromisoformat(row["start"]) + timedelta(minutes=minutes, days=days)
    return {**row, "start": start.isoformat()}


def only(problems, key):
    found = [p for p in problems if p.key == key]
    assert found, [p.key for p in problems]
    return found[0]


def test_the_real_night_raises_nothing():
    data, theirs = real()
    problems, results = check(data, theirs)
    assert problems == []
    assert all(r.theirs >= 5 and r.ours >= 5 for r in results.values()), {
        v: (r.theirs, r.ours) for v, r in results.items()
    }


def test_times_an_hour_out():
    data, theirs = real()
    data["showings"] = [
        shift(r, minutes=60) if r["venue"] == "ritz-randwick" else r for r in data["showings"]
    ]
    p = only(check(data, theirs)[0], "venue:ritz-randwick")
    assert "Ritz Randwick" in p.title and "an hour" in p.title and "an hour" in p.wrong


def test_a_day_out():
    data, theirs = real()
    data["showings"] = [
        shift(r, days=1) if r["venue"] == "palace-central" else r for r in data["showings"]
    ]
    p = only(check(data, theirs)[0], "venue:palace-central")
    assert "Palace Central" in p.title and "wrong days" in p.title and "a day" in p.wrong


def test_half_the_sessions_missing():
    data, theirs = real()
    rows = [r for r in data["showings"] if r["venue"] == "event-george-street"]
    gone = {id(r) for r in rows[::2]}
    data["showings"] = [r for r in data["showings"] if id(r) not in gone]
    p = only(check(data, theirs)[0], "venue:event-george-street")
    assert "Event George Street" in p.title and "part of" in p.title and "missing" in p.wrong


def test_a_cinema_at_zero():
    data, theirs = real()
    data["showings"] = [r for r in data["showings"] if r["venue"] != "hoyts-broadway"]
    p = only(check(data, theirs)[0], "venue:hoyts-broadway")
    assert "Hoyts Broadway" in p.title and "no sessions" in p.title


def test_a_film_under_the_wrong_title():
    data, theirs = real()
    rows = [r for r in data["showings"] if r["venue"] == "event-george-street"]
    film = rows[0]["film"]
    data["showings"] = [
        {**r, "title": "Gladiator II"}
        if r["venue"] == "event-george-street" and r["film"] == film
        else r
        for r in data["showings"]
    ]
    p = only(check(data, theirs)[0], "venue:event-george-street")
    assert "Event George Street" in p.title and "wrong title" in p.title
    assert "Gladiator II" in p.wrong


def test_data_a_day_old():
    data, theirs = real()
    p = only(check(data, theirs, now=NOW + timedelta(days=1))[0], "stale")
    assert "not live" in p.title and "Wed 02 Dec" in p.wrong


def test_reading_refusing_and_the_saved_copy_too_old():
    data, theirs = real()
    report = {
        "reading": {
            "source": "none",
            "live_error": "HTTPError: 403 Forbidden",
            "copy_fetched": "2026-10-19T02:10:00+11:00",
        }
    }
    p = only(check(data, theirs, report)[0], "reading:copy")
    assert "Reading" in p.title and "nothing listed" in p.title and "44 days old" in p.wrong
    assert "make reading-refresh" in p.fix
    # Refused but the copy is a day old: no message.
    report["reading"]["copy_fetched"] = "2026-12-01T09:00:00+11:00"
    report["reading"]["source"] = "copy"
    assert not [p for p in check(data, theirs, report)[0] if p.key == "reading:copy"]


def test_hand_entered_programme_with_under_seven_days_left(tmp_path):
    (tmp_path / "sydney-cinematheque.yaml").write_text(
        "venue: sydney-cinematheque\nname: Sydney Cinémathèque\nupdated: 2026-11-01\n"
        "source: https://www.artgallery.nsw.gov.au/whats-on/cinema\n"
        "sessions:\n- {date: 2026-12-04, time: '14:00', title: Speed racer}\n"
    )
    (tmp_path / "united-avalon.yaml").write_text("venue: united-avalon\nsessions: []\n")
    [p] = manual_problems(date(2026, 12, 2), tmp_path)
    assert "Sydney Cinémathèque" in p.title and "ends in 2 days" in p.title
    assert manual_problems(date(2026, 11, 20), tmp_path) == []


def test_a_failed_scraper_names_its_cinema_and_cause():
    data, theirs = real()
    data["showings"] = [r for r in data["showings"] if r["venue"] != "ritz-randwick"]
    report = {
        "scrapers": {
            "ritz": {
                "count": 0,
                "error": "KeyError: 'href'",
                "cause": "KeyError 'href' at scrapers/ritz.py:70 (parse_day). The element "
                "it read has no 'href': <a class=\"Link sessions-link\">…Sold Out…</a>",
            }
        },
        "health": [{"venue": "ritz-randwick", "kept": 40, "second_night": False}],
    }
    problems = check(data, theirs, report)[0]
    p = only(problems, "scraper:ritz")
    assert "Ritz Randwick" in p.title and "has no 'href'" in p.cause and "40" in p.visitors
    assert not [q for q in problems if q.key == "venue:ritz-randwick"]  # one message


@pytest.mark.parametrize("venue", ["golden-age", "roseville"])
def test_next_week_arriving_is_not_a_fault(venue):
    """The cinema has published next week; we scraped before it did (or the other way
    round): only days both cover are compared."""
    data, theirs = real()
    t = deepcopy(theirs[venue])
    last = max(t.days)
    t.days.discard(last)
    t.sessions = [s for s in t.sessions if s.day != last]
    theirs[venue] = t
    assert check(data, theirs)[0] == []


def test_sold_out_and_cancelled_sessions_are_not_a_fault():
    data, theirs = real()
    t = theirs["hoyts-broadway"]
    t.sessions = t.sessions[3:]  # three sessions hidden on the cinema's site
    rows = [r for r in data["showings"] if r["venue"] == "palace-central"]
    data["showings"] = [r for r in data["showings"] if r is not rows[5]]  # one cancelled
    assert check(data, theirs)[0] == []


def test_next_week_published_after_we_read_is_not_a_fault():
    """The cinema's site already shows days we have no sessions for yet."""
    data, theirs = real()
    last = max(r["start"][:10] for r in data["showings"] if r["venue"] == "roseville")
    data["showings"] = [
        r for r in data["showings"] if not (r["venue"] == "roseville" and r["start"][:10] >= last)
    ]
    assert check(data, theirs)[0] == []


@pytest.mark.parametrize(
    ("venue", "name", "keep_days"),
    [("event-george-street", "Event George Street", 2), ("hoyts-broadway", "Hoyts Broadway", 1)],
)
def test_a_scraper_that_loses_its_later_days(venue, name, keep_days):
    """Only today (and tomorrow) left, as when Event's next-week page fails: our
    coverage shrank against last night, so the days we lost are compared."""
    data, theirs = real()
    cut = (date(2026, 12, 2) + timedelta(days=keep_days)).isoformat()
    data["showings"] = [r for r in data["showings"] if r["venue"] != venue or r["start"][:10] < cut]
    tonight = max(r["start"][:10] for r in data["showings"] if r["venue"] == venue)
    report = {"last_day": {venue: {"tonight": tonight, "before": "2026-12-15"}}}
    p = only(check(data, theirs, report)[0], f"venue:{venue}")
    assert name in p.title and "part of" in p.title


def test_a_site_unreadable_one_night_is_not_a_message_two_nights_is():
    data, theirs = real()
    failed = {"palace": "ConnectionError: timed out"}
    problems = run_checks(data, {}, theirs, failed, NOW, failed_last_night=set())[0]
    assert not [p for p in problems if p.key == "reader:palace"]
    problems = run_checks(data, {}, theirs, failed, NOW, failed_last_night={"palace"})[0]
    assert [p for p in problems if p.key == "reader:palace"]


def test_pages_not_all_written_is_a_message():
    data, theirs = real()
    films = len({r["film"] for r in data["showings"]})
    cinemas = len(data["cinemas"])
    fine = {"pages": {"cinemas": cinemas, "films": films, "error": None}}
    assert check(data, theirs, fine)[0] == []
    broken = {"pages": {"error": "TimeoutError: page.goto"}}
    p = only(check(data, theirs, broken)[0], "pages")
    assert "TimeoutError" in p.cause and "pages were written for none" in p.wrong
