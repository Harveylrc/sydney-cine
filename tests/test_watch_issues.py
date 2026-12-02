"""B89 messages: one issue per problem, edited while it lasts, closed when gone;
and the 6 am check of the live data's date (watch/fresh.py). Offline: a stand-in
for GitHub's API."""

from datetime import datetime

from watch import issues
from watch.fresh import check
from watch.issues import Problem, sync
from watch.live import SYDNEY


class FakeGitHub:
    def __init__(self):
        self.issues, self.calls, self.next = {}, [], 1

    def open_issues(self):
        return [
            {"number": n, "title": i["title"], "body": i["body"]}
            for n, i in self.issues.items()
            if i["state"] == "open"
        ]

    def call(self, method, path, json=None, **kwargs):
        self.calls.append((method, path))
        if path == "/issues" and method == "POST":
            self.issues[self.next] = {**json, "state": "open"}
            self.next += 1
        elif path.startswith("/issues/") and method == "PATCH":
            self.issues[int(path.split("/")[2])].update(json)
        return {}


def problem(key="venue:ritz-randwick:compare", family="night", title="Ritz Randwick: an hour out"):
    return Problem(
        key,
        family,
        title,
        "Every time is an hour late.",
        "Wrong times.",
        "Daylight saving.",
        "Merge the fix.",
    )


def test_open_update_close():
    gh = FakeGitHub()
    sync([problem()], {"night"}, "2026-12-03", gh, dry_run=False)
    assert len(gh.issues) == 1 and "**Since:** 2026-12-03" in gh.issues[1]["body"]
    emails = len(gh.calls)
    # Next night, same problem: the text is edited (no new issue, no comment).
    sync([problem()], {"night"}, "2026-12-04", gh, dry_run=False)
    assert len(gh.issues) == 1
    assert "2026-12-03 (still so on 2026-12-04)" in gh.issues[1]["body"]
    assert all(c[0] != "POST" for c in gh.calls[emails:] if c[1] != "/labels")
    # A run of another family leaves it open; the night check closing it, with a comment.
    sync([], {"fresh"}, "2026-12-05", gh, dry_run=False)
    assert gh.issues[1]["state"] == "open"
    sync([], {"night"}, "2026-12-05", gh, dry_run=False)
    assert gh.issues[1]["state"] == "closed"
    assert ("POST", "/issues/1/comments") in gh.calls


def test_one_issue_per_problem():
    gh = FakeGitHub()
    two = [problem(), problem("venue:palace-central:missing", title="Palace Central: half missing")]
    sync(two, {"night"}, "2026-12-03", gh, dry_run=False)
    sync(two, {"night"}, "2026-12-04", gh, dry_run=False)
    assert len(gh.issues) == 2


def test_dry_run_sends_nothing(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    done = sync([problem()], {"night"}, "2026-12-03")
    assert done == ["(not sent) open: Ritz Randwick: an hour out"]


def test_body_reads_in_twenty_seconds():
    text = issues.body(
        Problem("k", "f", "t", "W.", "V.", "C.", "F.", since="2026-12-03"), "2026-12-03"
    )
    lines = [line.split(":**")[0] for line in text.split("\n\n")]
    assert lines[:5] == [
        "**What's wrong",
        "**Since",
        "**What visitors see meanwhile",
        "**Likely cause",
        "**What to do",
    ]


def test_stale_data_raises_the_alarm():
    now = datetime(2026, 12, 2, 6, 0, tzinfo=SYDNEY)
    old = datetime.fromisoformat("2026-12-01T17:29:56+11:00")
    [p] = check(old, now, [])
    assert p.key == "stale" and "Tue 01 Dec, 5:29 PM" in p.wrong
    assert "No nightly run has started since 2 am" in p.cause
    late = [{"run_number": 180, "status": "in_progress", "html_url": "u"}]
    assert "still going" in check(old, now, late)[0].cause
    assert check(datetime.fromisoformat("2026-12-02T03:05:00+11:00"), now, []) == []
