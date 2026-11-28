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


def window(today, days):
    start = date.fromisoformat(today)
    return [(start + timedelta(days=n)).isoformat() for n in range(days)]


def shown(view, today, partial=True):
    """The note under the title when every day of the view is unpublished (or none)."""
    html = PAGE.read_text()
    block = html[html.index("// note:start") : html.index("// note:end")]
    unpublished = window(today, 7 if view == "week" else 14) if partial else []
    args = json.dumps([unpublished, today])
    script = block + f"\nconsole.log(JSON.stringify(showListNote(...{args})));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize("day", WEEK)
def test_next_7_days_follows_the_dot_rule(day):
    # Mon-Wed: yes. Thursday: the next unpublished Thursday is 7 days on, outside the
    # view. Friday to Sunday: next week's Thursday falls inside the next 7 days.
    assert shown("week", WEEK[day]) is (day != "Thursday")


@pytest.mark.parametrize("day", WEEK)
def test_all_showings_every_day(day):
    assert shown("all", WEEK[day]) is True


def test_next_7_days_not_for_days_already_out():
    # Saturday 28 Nov: only Mon 30 to Wed 2 unpublished -> they are out (last Wednesday).
    html = PAGE.read_text()
    block = html[html.index("// note:start") : html.index("// note:end")]
    args = json.dumps([["2026-11-30", "2026-12-01", "2026-12-02"], "2026-11-28"])
    script = block + f"\nconsole.log(JSON.stringify(showListNote(...{args})));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) is False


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


# Today -> the first day shown with the dot and sentence; None = every day.
FIRST_UNPUBLISHED = {
    "Monday": None,
    "Tuesday": None,
    "Wednesday": None,
    "Thursday": "2026-12-10",  # Thu 3 Dec: next week's Thursday
    "Friday": "2026-12-10",
    "Saturday": "2026-12-10",
    "Sunday": "2026-12-10",  # Sun 6 Dec: the Thursday after it
}


@pytest.mark.parametrize("today", WEEK)
def test_day_note_follows_the_wednesday_publishing(today):
    start = date.fromisoformat(WEEK[today])
    first = FIRST_UNPUBLISHED[today]
    for offset in range(14):
        day = (start + timedelta(days=offset)).isoformat()
        expected = first is None or day >= first
        assert day_note(day, WEEK[today]) is expected, (today, day)


def test_harveys_example_saturday_28_november():
    # Next Thursday (3 Dec) is inside the next 7 days but not out until Wed 2 Dec.
    assert day_note("2026-12-03", "2026-11-28") is True
    assert day_note("2026-12-02", "2026-11-28") is False
    assert day_note("2026-11-30", "2026-11-28") is False
