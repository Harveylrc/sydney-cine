"""The Wednesday note under the box title (public/v3/index.html, between the
note:start and note:end markers), run in node for every day of the week in both
views (B59; DECISIONS v3 (10f))."""

import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "public" / "v3" / "index.html"  # B62: the one page

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

# A week of Sydney dates, Monday 30 November to Sunday 6 December 2026.
WEEK = {
    "Monday": "2026-11-30",
    "Tuesday": "2026-12-01",
    "Wednesday": "2026-12-02",
    "Thursday": "2026-12-03",
    "Friday": "2026-12-04",
    "Saturday": "2026-12-05",
    "Sunday": "2026-12-06",
}


def shown(view, today, partial=True):
    html = PAGE.read_text()
    block = html[html.index("// note:start") : html.index("// note:end")]
    args = json.dumps([view, today, partial])
    script = block + f"\nconsole.log(JSON.stringify(showListNote(...{args})));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize("day", WEEK)
def test_next_7_days_only_monday_to_wednesday(day):
    assert shown("week", WEEK[day]) is (day in ("Monday", "Tuesday", "Wednesday"))


@pytest.mark.parametrize("day", WEEK)
def test_all_showings_every_day(day):
    assert shown("all", WEEK[day]) is True


@pytest.mark.parametrize("view", ["week", "all"])
def test_never_when_every_day_is_published(view):
    assert shown(view, WEEK["Monday"], partial=False) is False


def day_note(day, today):
    html = PAGE.read_text()
    block = html[html.index("// note:start") : html.index("// note:end")]
    script = (
        block
        + f"\nconsole.log(JSON.stringify(showDayNote({json.dumps(day)}, {json.dumps(today)})));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize("today", WEEK)
def test_day_note_inside_the_next_7_days_only_monday_to_wednesday(today):
    # Today's 7th day is the last one in the next 7 days.
    start = WEEK[today]
    for offset in range(7):
        day = (date.fromisoformat(start) + timedelta(days=offset)).isoformat()
        assert day_note(day, start) is (today in ("Monday", "Tuesday", "Wednesday")), day


@pytest.mark.parametrize("today", WEEK)
def test_day_note_beyond_the_next_7_days_every_day(today):
    start = date.fromisoformat(WEEK[today])
    for offset in (7, 10, 13):
        assert day_note((start + timedelta(days=offset)).isoformat(), WEEK[today]) is True
