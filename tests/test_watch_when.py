"""B89 on time: a timed run goes ahead only when today's data is not live yet."""

from datetime import datetime

from watch.live import SYDNEY, generated_at, is_fresh
from watch.when import decide


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=SYDNEY)


def test_generated_at_is_read_from_the_start_of_the_file():
    head = '{"generated_at":"2026-12-02T03:04:05+11:00","today":"2026-12-02","venues":{'
    assert generated_at(head) == datetime.fromisoformat("2026-12-02T03:04:05+11:00")
    assert generated_at('{"today":') is None


def test_fresh_means_made_today_from_2_am():
    now = at("2026-12-02T06:00")
    assert is_fresh(at("2026-12-02T03:05"), now)
    assert not is_fresh(at("2026-12-01T17:29"), now)  # Tuesday afternoon, the planner's case
    assert not is_fresh(at("2026-12-02T01:30"), now)  # a run by hand after midnight
    assert not is_fresh(None, now)
    # Made at 16:05 UTC is 3:05 am Sydney (AEDT): fresh at 6 am Sydney.
    assert is_fresh(datetime.fromisoformat("2026-12-01T16:05:00+00:00"), now)


def test_by_hand_always_goes_ahead():
    assert decide("workflow_dispatch", "", at("2026-12-02T13:00"), at("2026-12-02T03:05"))[0]


def test_timed_runs():
    fresh, stale = at("2026-12-02T03:05"), at("2026-12-01T03:05")
    for event, by in (("schedule", ""), ("workflow_dispatch", "timer")):
        assert decide(event, by, at("2026-12-02T03:07"), stale)[0]
        assert not decide(event, by, at("2026-12-02T03:37"), fresh)[0]
        # GitHub 14 hours late, after a good 3 am run: nothing to do (keeps 3 am data).
        assert not decide(event, by, at("2026-12-02T17:26"), fresh)[0]
        # Very late, and nothing ran today: late data beats none.
        assert decide(event, by, at("2026-12-02T17:26"), stale)[0]
        # Before 3 am (the summer cron in winter): wait for the next one.
        assert not decide(event, by, at("2026-07-02T02:07"), stale)[0]
        # The live file can't be read: run.
        assert decide(event, by, at("2026-12-02T03:07"), None)[0]


def test_a_second_timer_while_a_run_is_going_does_nothing():
    stale = at("2026-12-01T03:05")
    assert not decide("schedule", "", at("2026-12-02T03:07"), stale, others=1)[0]
    assert not decide("workflow_dispatch", "timer", at("2026-12-02T03:07"), stale, others=1)[0]
    assert decide("workflow_dispatch", "", at("2026-12-02T03:07"), stale, others=1)[0]  # by hand
