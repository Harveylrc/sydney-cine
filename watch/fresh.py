"""Is the live data today's? (B89: lateness noticed)

Run by watch.yml, which our Cloudflare Worker (watchman/) starts at 6:00 am Sydney
when the live data.json was not made today, and again at the end of every nightly
run (which closes the message once fresh data is live). It reads the live file
itself, so it never trusts the Worker's word or the nightly run's.

    python -m watch.fresh                     # the live site
    DATA_URL=path/or/url python -m watch.fresh  # any data.json (for tests)
"""

import os
from datetime import datetime

import requests

from watch.issues import Problem, sync
from watch.live import SITE, SYDNEY, is_fresh, read_generated_at

ACTIONS = "https://github.com/Harveylrc/sydney-cine/actions/workflows/nightly.yml"


def runs_today(now: datetime) -> list[dict]:
    """Nightly runs created since 2 am Sydney today (needs GITHUB_TOKEN)."""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return []
    since = now.astimezone(SYDNEY).replace(hour=2, minute=0, second=0)
    response = requests.get(
        "https://api.github.com/repos/Harveylrc/sydney-cine/actions/workflows/nightly.yml/runs",
        params={"per_page": 20, "created": f">={since.isoformat()}"},
        headers={"Authorization": f"Bearer {token}", "User-Agent": "sydney-cine-watch"},
        timeout=30,
    )
    response.raise_for_status()
    return response.json().get("workflow_runs", [])


def cause_from(runs: list[dict]) -> str:
    if not runs:
        return (
            "No nightly run has started since 2 am. GitHub's timer did not start one "
            "(it is often hours late) and the Worker's start did not arrive either."
        )
    latest = runs[0]
    n, url = latest.get("run_number"), latest.get("html_url")
    if latest.get("status") != "completed":
        return f"Run #{n} is still going ({latest.get('status')}): {url}"
    if latest.get("conclusion") == "failure":
        return f"Run #{n} failed; its page says at which step: {url}"
    return f"Run #{n} ended '{latest.get('conclusion')}' without publishing: {url}"


def check(made: datetime | None, now: datetime, runs: list[dict]) -> list[Problem]:
    if is_fresh(made, now):
        return []
    when = f"{made.astimezone(SYDNEY):%a %d %b, %-I:%M %p}" if made else "unknown (unreadable)"
    return [
        Problem(
            key="stale",
            family="fresh",
            title="All cinemas: tonight's listings are not live",
            wrong=f"The live listings were made {when}, not this morning. The page says "
            '"Updated every night at 3 am".',
            visitors="Yesterday's listings: sessions added or changed since then are "
            "missing, and nothing else is wrong on the page.",
            cause=cause_from(runs),
            fix=f'Press "Run workflow" on {ACTIONS} (about 5 minutes). '
            "This message closes itself once fresh listings are live.",
            details=f"Checked {now.astimezone(SYDNEY):%a %d %b %-I:%M %p} Sydney "
            f"against {os.environ.get('DATA_URL') or SITE + '/data.json'}.",
        )
    ]


def main() -> None:
    now = datetime.now(SYDNEY)
    url = os.environ.get("DATA_URL") or f"{SITE}/data.json"
    made = read_generated_at(url)
    try:
        runs = runs_today(now)
    except Exception as error:  # the cause is a nice-to-have; the alarm is not
        print(f"Couldn't list today's runs ({error})")
        runs = []
    problems = check(made, now, runs)
    print(f"Live data made {made}; {'stale' if problems else 'fresh'}")
    sync(problems, {"fresh"}, now.date().isoformat())


if __name__ == "__main__":
    main()
