"""B89: the watchman Worker (watchman/src/index.js) starts the run at 3-5 am Sydney
and raises the alarm at 6 am, only when the live data is not today's. Run in node
with a stand-in for the network."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WORKER = Path(__file__).resolve().parent.parent / "watchman" / "src" / "index.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

SCRIPT = """
import { tick } from %(worker)s;
const cases = %(cases)s;
const out = [];
for (const [now, made, token] of cases) {
  const calls = [];
  const fetcher = async (url, init = {}) => {
    calls.push([url.split("?")[0], init.method || "GET", init.body ? JSON.parse(init.body) : null]);
    if (url.startsWith("https://sydneycinema.com/data.json")) {
      if (made === "down") return new Response("", { status: 503 });
      const head = '{"generated_at":"' + made + '","today":"x","venues":{';
      return new Response(head + "x".repeat(5000));
    }
    return new Response(null, { status: 204 });
  };
  const result = await tick(new Date(now), token ? { GITHUB_TOKEN: "t" } : {}, fetcher);
  out.push({ action: result.action, posts: calls.filter((c) => c[1] === "POST") });
}
console.log(JSON.stringify(out));
"""


def run(cases):
    script = SCRIPT % {"worker": json.dumps(str(WORKER)), "cases": json.dumps(cases)}
    done = subprocess.run(
        ["node", "--input-type=module"], input=script, capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


NIGHTLY = (
    "https://api.github.com/repos/Harveylrc/sydney-cine/actions/workflows/nightly.yml/dispatches"
)
WATCH = "https://api.github.com/repos/Harveylrc/sydney-cine/actions/workflows/watch.yml/dispatches"
TUESDAY_EVENING = "2026-12-01T17:29:56+11:00"  # the planner's stale file
THIS_MORNING = "2026-12-02T03:05:00+11:00"


def test_starts_the_run_only_when_needed():
    got = run(
        [
            ["2026-12-01T16:00:00Z", TUESDAY_EVENING, True],  # 3 am AEDT, stale
            ["2026-12-01T16:00:00Z", THIS_MORNING, True],  # 3 am, already fresh (impossible, but)
            ["2026-12-01T17:00:00Z", THIS_MORNING, True],  # 4 am, fresh
            ["2026-12-01T18:00:00Z", TUESDAY_EVENING, True],  # 5 am, still stale
        ]
    )
    assert [g["action"] for g in got] == ["start", "nothing", "nothing", "start"]
    assert got[0]["posts"] == [
        [NIGHTLY, "POST", {"ref": "main", "inputs": {"started_by": "timer"}}]
    ]
    assert got[1]["posts"] == [] and got[2]["posts"] == []


def test_alarm_at_6_am_with_an_old_data_file():
    got = run(
        [
            ["2026-12-01T19:00:00Z", TUESDAY_EVENING, True],  # 6 am AEDT, stale: alarm
            ["2026-12-01T19:00:00Z", THIS_MORNING, True],  # 6 am, fresh: quiet
            ["2026-12-01T19:00:00Z", "down", True],  # 6 am, site unreadable: alarm
            ["2026-12-01T20:00:00Z", TUESDAY_EVENING, True],  # 7 am: already raised
        ]
    )
    assert [g["action"] for g in got] == ["alarm", "nothing", "alarm", "nothing"]
    assert got[0]["posts"] == [[WATCH, "POST", {"ref": "main", "inputs": {}}]]


def test_winter_hours_and_no_token():
    got = run(
        [
            ["2026-07-01T16:00:00Z", "2026-06-30T03:05:00+10:00", True],  # 2 am AEST: wait
            ["2026-07-01T17:00:00Z", "2026-06-30T03:05:00+10:00", True],  # 3 am AEST: start
            ["2026-07-01T20:00:00Z", "2026-06-30T03:05:00+10:00", False],  # 6 am, no token
        ]
    )
    assert [g["action"] for g in got] == ["nothing", "start", "alarm"]
    assert got[2]["posts"] == []  # nothing sent without the token
