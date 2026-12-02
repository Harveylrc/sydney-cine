"""Does this nightly run need to go ahead? (B89: on time)

The run is started three ways:
- by hand ("Run workflow" on the Actions tab): always goes ahead;
- by GitHub's timer (several times between 3 and 5 am Sydney, because GitHub
  starts scheduled runs late, or not at all, when it is busy);
- by our Cloudflare Worker (watchman/), with started_by "timer".
A timed run goes ahead only when it is 3 am or later in Sydney and today's data
is not live yet, so the first one that arrives does the work and the rest stop at
once. A run that arrives very late (GitHub has been up to 14 hours late) still goes
ahead if nothing else has run today: late data beats no data.

    python -m watch.when    # on GitHub: writes run=true|false to GITHUB_OUTPUT
"""

import os
from datetime import datetime

from watch.live import SYDNEY, is_fresh, read_generated_at

START_HOUR = 3


def decide(event: str, started_by: str, now: datetime, made: datetime | None) -> tuple[bool, str]:
    if event == "workflow_dispatch" and started_by != "timer":
        return True, "started by hand"
    local = now.astimezone(SYDNEY)
    if local.hour < START_HOUR:
        return False, f"{local:%H:%M} in Sydney: before 3 am"
    if is_fresh(made, now):
        return False, f"today's data is already live (made {made.astimezone(SYDNEY):%H:%M})"
    when = f"{made.astimezone(SYDNEY):%a %d %b %H:%M}" if made else "unknown"
    return True, f"live data not made today (made {when})"


def main() -> None:
    event = os.environ.get("GITHUB_EVENT_NAME", "workflow_dispatch")
    started_by = os.environ.get("STARTED_BY", "")
    try:
        made = read_generated_at()
    except Exception as error:  # the site unreachable: run rather than miss a night
        print(f"Couldn't read the live data.json ({error})")
        made = None
    run, why = decide(event, started_by, datetime.now(SYDNEY), made)
    print(f"{'Go ahead' if run else 'Nothing to do'}: {why}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"run={'true' if run else 'false'}\n")


if __name__ == "__main__":
    main()
