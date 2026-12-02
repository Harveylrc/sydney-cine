"""The nightly checks (B89): is tonight's data right, cinema by cinema?

Run by the nightly job after it has published (and never able to stop that):

    python -m watch.check night/      # night/ holds data.json and night-report.json

It reads each cinema's own site (watch/readers/) and compares (watch/compare.py),
then looks at what the run itself reported (cache/night-report.json from export.py):
scrapers that failed and why, cinemas well down on last night, Reading's saved copy
getting old, hand-entered programmes running out, unknown tags. Everything found
becomes a Problem (watch/issues.py): one GitHub issue each, edited while it lasts,
closed when it is gone. It writes night/check.json (kept on the nights branch) and
a table on the run's summary page.

    python -m watch.check night/ --offline   # no reading of the cinemas' sites
"""

import json
import os
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

import datafile
from watch.compare import Result, Theirs, compare, describe, ours_from_rows
from watch.issues import Problem, sync
from watch.live import SYDNEY, is_fresh
from watch.readers import Polite

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "manual"
MANUAL_DAYS_LEFT = 7
READING_COPY_WARN = timedelta(days=6)  # two days before the scraper's 8-day limit
FAMILIES = {"night", "fresh", "decisions", "checker"}
ACTIONS = "https://github.com/Harveylrc/sydney-cine/actions"

# Which scraper lists which venue (venue slug prefix or exact slug).
GROUPS = {
    "ritz": ["ritz-randwick"],
    "orpheum": ["orpheum"],
    "golden_age": ["golden-age"],
    "roseville": ["roseville"],
    "glenbrook": ["glenbrook-cinema"],
    "mount_vic_flicks": ["mount-vic-flicks"],
    "govindas": ["govindas"],
}
PREFIXES = {"hoyts-": "hoyts", "palace-": "palace", "event-": "event", "reading-": "reading"}


def group_of(venue: str) -> str | None:
    for group, venues in GROUPS.items():
        if venue in venues:
            return group
    for prefix, group in PREFIXES.items():
        if venue.startswith(prefix):
            return group
    return None


LIKELY = {
    "hour": "a time-zone or daylight-saving mistake in how the scraper turns the "
    "cinema's times into Sydney time",
    "day": "the scraper working out the date wrongly (a weekday or day heading read "
    "against the wrong week)",
    "half": "the scraper missing part of the cinema's listing (a page, a day or a "
    "group of films it no longer reads)",
    "zero": "the scraper reading nothing from the cinema's site: its pages have probably changed",
    "title": "a title rule or a film match gone wrong (export.py's title tidying, or "
    "tmdb_overrides.csv)",
    "mismatch": "the cinema's site and ours disagree on many sessions; the scraper "
    "may be reading the wrong page or the wrong cinema",
}
SEEN = {
    "hour": "the right films at times an hour off",
    "day": "the right films on the wrong days",
    "half": "only part of the cinema's sessions",
    "zero": "no sessions at this cinema",
    "title": "a film under the wrong title",
    "mismatch": "sessions that don't match the cinema's own",
}


def load(night: Path) -> tuple[dict, dict]:
    data = datafile.expand(json.loads((night / "data.json").read_text(encoding="utf-8")))
    report_path = night / "night-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    return data, report


def read_theirs(groups: list[str], today: date, save_to: Path | None) -> tuple[dict, dict]:
    """Every group's reader, side by side (each reads its own hosts, 1 a second)."""
    from watch.readers.all import READERS

    theirs: dict[str, Theirs] = {}
    failed: dict[str, str] = {}

    def one(group: str):
        polite = Polite(save_to / group if save_to else None)
        return group, READERS[group](polite, today)

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(one, g) for g in groups if g in READERS]
        for future in futures:
            try:
                group, found = future.result()
            except Exception as error:  # one site unreadable: say so, go on
                group = groups[futures.index(future)]
                failed[group] = f"{type(error).__name__}: {error}"
                continue
            for t in found:
                theirs[t.venue] = t
    return theirs, failed


def venue_names(data: dict) -> dict[str, str]:
    return {slug: v.get("name", slug) for slug, v in data.get("venues", {}).items()}


def open_venues(data: dict) -> list[str]:
    """Cinemas we list and that are not closed (from data.json's cinema list)."""
    out = []
    for c in data.get("cinemas", []):
        slug = c.get("slug") or c.get("id")
        if slug and not c.get("closed") and c.get("scraped", True) is not False:
            out.append(slug)
    return out or sorted(data.get("venues", {}))


def compare_all(
    data: dict,
    theirs: dict[str, Theirs],
    today: date,
    now: datetime | None = None,
    last_day: dict | None = None,
) -> dict[str, Result]:
    """Sessions that have already started are left out on both sides (cinema pages
    drop them; at 3 am there are none)."""
    rows = data["showings"]
    after = None
    if now is not None and now.astimezone(SYDNEY).date() == today:
        after = (today.isoformat(), f"{now.astimezone(SYDNEY):%H:%M}")
    out = {}
    for venue, t in theirs.items():
        ours = ours_from_rows(rows, venue)
        if after:
            ours = [s for s in ours if (s.day, s.time) > after]
            t = Theirs(
                t.venue,
                [s for s in t.sessions if (s.day, s.time) > after],
                t.days,
                t.films,
                t.source,
            )
        seen = (last_day or {}).get(venue, {})
        shrank = bool(seen.get("before")) and seen.get("tonight", "") < seen["before"]
        out[venue] = compare(ours, t, today, shrank=shrank)
    return out


def venue_problem(venue: str, name: str, r: Result, kept: int, group: str) -> Problem:
    visitors = f"{SEEN.get(r.pattern, 'sessions that may be wrong')} at {name}"
    if kept:
        visitors += f", plus {kept} of last night's sessions kept so the cinema isn't blank"
    examples = []
    if r.missing:
        examples.append(
            "On the cinema's site, not in ours: "
            + "; ".join(f"{s.day} {s.time} {s.title}" for s in r.missing[:5])
        )
    if r.extra:
        examples.append(
            "In ours, not on the cinema's site: "
            + "; ".join(f"{s.day} {s.time} {s.title}" for s in r.extra[:5])
        )
    return Problem(
        key=f"venue:{venue}",
        family="night",
        title=f"{name}: {SEEN.get(r.pattern, 'sessions do not match the cinema')}",
        wrong=describe(r, name),
        visitors=visitors[0].upper() + visitors[1:] + ".",
        cause=f"Probably {LIKELY.get(r.pattern, LIKELY['mismatch'])} (scrapers/{group}.py).",
        fix=f"Look at scrapers/{group}.py against the cinema's page; "
        f"`python -m scrapers.{group}` prints what it reads now. Nothing changes on "
        "the site until a fix is merged.",
        details="\n\n".join(examples),
    )


def scraper_problem(name: str, info: dict, venues: list[str], names: dict, health: dict) -> Problem:
    shown = ", ".join(names.get(v, v) for v in venues) or name
    kept = sum(health.get(v, {}).get("kept", 0) for v in venues)
    second = any(health.get(v, {}).get("second_night") for v in venues)
    if kept:
        visitors = f"Last night's {kept} sessions at {shown}, kept for one night."
    elif second:
        visitors = f"Nothing at {shown}: last night's sessions were already kept once."
    else:
        visitors = f"Nothing new at {shown}."
    cause = info.get("cause") or info.get("error") or "unknown"
    details = [f"Error: `{info.get('error')}`"]
    if info.get("where"):
        details.append(f"Where: `{info['where']}`: `{info.get('line', '')}`")
    for local, shown_value in (info.get("reading") or {}).items():
        details.append(f"`{local}` was:\n\n```\n{shown_value}\n```")
    fix = (
        f"Fix scrapers/{name}.py so it copes with this; its tests "
        f"(tests/test_{name}.py) should get the saved page as a fixture."
    )
    if info.get("fix_branch"):
        fix = (
            f"A proposed fix is on the branch `{info['fix_branch']}` (its tests pass): "
            f"{info.get('fix_compare', '')}. Read it, then merge it, or don't. " + fix
        )
    return Problem(
        key=f"scraper:{name}",
        family="night",
        title=f"{shown}: the scraper failed",
        wrong=f"The scraper for {shown} (scrapers/{name}.py) failed tonight, so "
        f"{shown} got no new sessions.",
        visitors=visitors,
        cause=cause,
        fix=fix,
        details="\n\n".join(details),
    )


def manual_problems(today: date, directory: Path = MANUAL) -> list[Problem]:
    import yaml

    out = []
    for path in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        days = sorted(str(s["date"]) for s in data.get("sessions") or [])
        if not days:
            continue  # a stub for a cinema we can't list: not a programme
        last = date.fromisoformat(days[-1])
        left = (last - today).days
        if left >= MANUAL_DAYS_LEFT:
            continue
        name = data.get("name", path.stem)
        ended = left < 0
        out.append(
            Problem(
                key=f"manual:{path.stem}",
                family="night",
                title=f"{name}: hand-entered programme "
                + ("has ended" if ended else f"ends in {left} days"),
                wrong=f"The programme typed in for {name} (manual/{path.name}) "
                + (f"ended on {last:%a %d %b}." if ended else f"runs only to {last:%a %d %b}."),
                visitors=f"No sessions at {name} after {last:%a %d %b}.",
                cause=f"The next programme hasn't been copied in yet (last copied "
                f"{data.get('updated', 'unknown')}).",
                fix=f"Copy the next sessions from {data.get('source', 'the cinema')} into "
                f"manual/{path.name} (`python -m scripts.paste_to_manual` helps), then push.",
            )
        )
    return out


def reading_problem(status: dict, now: datetime) -> Problem | None:
    if not status or status.get("source") == "live":
        return None
    saved = status.get("copy_fetched")
    age = now - datetime.fromisoformat(saved) if saved else None
    if status.get("source") == "copy" and age is not None and age < READING_COPY_WARN:
        return None
    days = f"{age.days} days old" if age is not None else "missing"
    blank = status.get("source") == "none"
    return Problem(
        key="reading:copy",
        family="night",
        title="Reading (Rhodes, Auburn, Rouse Hill): "
        + ("nothing listed" if blank else "saved copy about to run out"),
        wrong="Reading's own site refused tonight's run "
        f"({status.get('live_error', 'no answer')}) and our saved copy is {days}.",
        visitors="No Reading sessions at all."
        if blank
        else "Reading sessions from the saved copy; they disappear when it is 8 days old.",
        cause="Reading's API answers Australian addresses only, and GitHub's runners are "
        "in the US.",
        fix="On your Mac with the Australian VPN on, run `make reading-refresh` "
        "(it saves and pushes a fresh copy).",
    )


def pages_problem(data: dict, pages: dict | None) -> Problem | None:
    """The cinema and film pages (B91): written tonight, one for each?"""
    if pages is None:
        return None  # a run from before B91, or an offline check
    films = len({row["film"] for row in data["showings"]})
    cinemas = len(data.get("cinemas", []))
    if not pages.get("error") and (pages.get("cinemas"), pages.get("films")) == (cinemas, films):
        return None
    got = (
        "none"
        if pages.get("error")
        else f"{pages.get('cinemas')} cinemas and {pages.get('films')} films"
    )
    return Problem(
        key="pages",
        family="night",
        title="Cinema and film pages: not all written tonight",
        wrong=f"Tonight's data has {cinemas} cinemas and {films} films; pages were written "
        f"for {got}.",
        visitors="Showings, Map and About as usual. A search result or shared link to a "
        'missing cinema or film page lands on "This isn\'t showing in Sydney right now".',
        cause=pages.get("error") or "Some pages were not drawn (scripts/pages.py).",
        fix='Look at the run\'s "Write the first films into the page" step; '
        "`python -m scripts.pages` runs it locally.",
    )


def decisions_problem(unknown: list[dict], names: dict) -> Problem | None:
    if not unknown:
        return None
    lines = [
        f"- “{u['tag']}” at {names.get(u['venue'], u['venue'])} ({u['sessions']} sessions)"
        for u in unknown
    ]
    return Problem(
        key="decisions",
        family="decisions",
        title="Small decisions waiting (no hurry)",
        wrong=f"{len(unknown)} session tag(s) we haven't decided on are left off the page "
        "(the sessions themselves are listed):\n\n" + "\n".join(lines),
        visitors="Those sessions without that tag.",
        cause="New wording at the cinemas.",
        fix="When you have a minute, say for each one: show it (and how it should read) "
        "or drop it. This message is edited each night, never re-sent.",
    )


def stale_problem(data: dict, now: datetime) -> Problem | None:
    made = datetime.fromisoformat(data["generated_at"])
    if is_fresh(made, now):
        return None
    from watch.fresh import check as fresh_check

    found = fresh_check(made, now, [])
    return found[0] if found else None


def run_checks(
    data: dict,
    report: dict,
    theirs: dict,
    failed_readers: dict,
    now: datetime,
    failed_last_night: set[str] | None = None,
) -> tuple[list[Problem], dict[str, Result]]:
    today = date.fromisoformat(data["today"])
    names = venue_names(data)
    health = {p["venue"]: p for p in report.get("health", [])}
    scrapers = report.get("scrapers", {})
    problems: list[Problem] = []
    stale = stale_problem(data, now)
    if stale:
        problems.append(stale)

    broken_venues: set[str] = set()
    for name, info in scrapers.items():
        if not info.get("error"):
            continue
        venues = sorted(v for v in names if group_of(v) == name)
        broken_venues |= set(venues)
        if name == "manual":
            venues = []
        problems.append(scraper_problem(name, info, venues, names, health))

    results = compare_all(data, theirs, today, now, report.get("last_day"))
    for venue, r in sorted(results.items()):
        if venue in broken_venues or venue not in names:
            continue
        if r.problem:
            kept = health.get(venue, {}).get("kept", 0)
            problems.append(venue_problem(venue, names[venue], r, kept, group_of(venue) or "?"))

    # Cinemas well down on last night that the comparison could not judge.
    for venue, h in health.items():
        if venue in broken_venues or (venue in results and results[venue].theirs):
            continue
        r = Result(venue, [], 0, 0, h["now"], h["now"], pattern="zero" if not h["now"] else "half")
        problem = venue_problem(
            venue, h.get("name", venue), r, h.get("kept", 0), group_of(venue) or "?"
        )
        problem.wrong = (
            f"{h.get('name', venue)} has {h['now']} sessions tonight against {h['before']} "
            "last night, and its own site could not be read to compare."
        )
        problems.append(problem)

    for group, error in sorted(failed_readers.items()):
        # A site that couldn't be read one night is a hiccup; two nights running, a
        # message (when last night is unknown, say so at once).
        if failed_last_night is not None and group not in failed_last_night:
            continue
        problems.append(
            Problem(
                key=f"reader:{group}",
                family="checker",
                title=f"Check: couldn't read the {group} cinemas' own site",
                wrong=f"The nightly comparison couldn't read the {group} site ({error}), "
                "so tonight those cinemas were not compared.",
                visitors="Nothing different: this is about the check, not the listings.",
                cause="The site was down, refused us, or its pages changed.",
                fix=f"If it lasts, look at watch/readers/ for {group}. If the site refuses "
                "us, we stop reading it (DECISIONS rules) and the check says so.",
            )
        )

    pages = pages_problem(data, report.get("pages"))
    if pages:
        problems.append(pages)
    problems += manual_problems(today)
    reading = reading_problem(report.get("reading", {}), now)
    if reading:
        problems.append(reading)
    decisions = decisions_problem(report.get("unknown_tags", []), names)
    if decisions:
        problems.append(decisions)
    return problems, results


def failed_last_night() -> set[str] | None:
    """The sites the last kept night's check couldn't read (the nights branch)."""
    try:
        from watch import nights

        kept = nights.nights()
        return set(json.loads(nights.get(kept[-1], "check.json")).get("readers_failed", {}))
    except Exception:
        return None


def table(results: dict[str, Result], names: dict, failed: dict) -> str:
    lines = [
        "| Cinema | Days compared | Theirs found in ours | Ours found on theirs | Verdict |",
        "|---|---|---|---|---|",
    ]
    for venue, r in sorted(results.items()):
        if venue not in names:  # closed, or not ours: nothing to compare
            continue
        verdict = r.pattern if r.problem else ("thin: " + r.note if r.note else "ok")
        lines.append(
            f"| {names.get(venue, venue)} | {len(r.days)} | {r.theirs_found}/{r.theirs} "
            f"| {r.ours_found}/{r.ours} | {verdict} |"
        )
    for group, error in sorted(failed.items()):
        lines.append(f"| ({group}: not read) | | | | {error[:80]} |")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    night = Path(argv[0]) if argv else ROOT / "night"
    offline = "--offline" in argv
    now = datetime.now(SYDNEY)
    data, report = load(night)
    if (night / "pages-report.json").exists():
        report["pages"] = json.loads((night / "pages-report.json").read_text())
    today = date.fromisoformat(data["today"])
    names = venue_names(data)
    groups = sorted({g for v in names if (g := group_of(v))})
    if offline:
        theirs, failed = {}, {}
    else:
        theirs, failed = read_theirs(groups, today, night / "pages")
    problems, results = run_checks(data, report, theirs, failed, now, failed_last_night())
    if "--save-theirs" in argv:  # for test fixtures
        (night / "theirs.json").write_text(
            json.dumps(
                {v: asdict(t) for v, t in theirs.items()}, default=sorted, ensure_ascii=False
            )
        )
    out = {
        "checked_at": now.isoformat(timespec="seconds"),
        "night": data["today"],
        "data_made": data["generated_at"],
        "results": {v: {**asdict(r), "name": names.get(v, v)} for v, r in results.items()},
        "readers_failed": failed,
        "problems": [asdict(p) for p in problems],
    }
    (night / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    text = table(results, names, failed)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Compared with the cinemas' own sites\n\n" + text + "\n\n")
    sync(problems, FAMILIES if not offline else FAMILIES - {"checker"}, data["today"])
    return 0


def checker_failed(argv: list[str]) -> int:
    """The check itself broke: that is a message too (run by the workflow on failure)."""
    run = os.environ.get("GITHUB_RUN_ID", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "Harveylrc/sydney-cine")
    url = f"https://github.com/{repo}/actions/runs/{run}"
    sync(
        [
            Problem(
                key="checker",
                family="checker",
                title="Check: the nightly check itself failed",
                wrong="Tonight's check stopped with an error, so nothing was compared.",
                visitors="Nothing different: the listings were published as usual.",
                cause=f"See the run's log: {url}",
                fix="Look at the error on that page; the check lives in watch/.",
            )
        ],
        {"checker"},
        datetime.now(SYDNEY).date().isoformat(),
    )
    return 0


def send_test() -> int:
    """One message marked TEST, as a real one would read: the Ritz failure of
    2 Nov 2026 replayed (tests/fixtures/replay/). Harvey closes it himself."""
    import importlib.util

    from watch.diagnose import describe

    fixtures = ROOT / "tests" / "fixtures"
    spec = importlib.util.spec_from_file_location("ritz_then", fixtures / "replay/scrapers/ritz.py")
    then = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(then)
    try:
        then.parse_day((fixtures / "ritz_2026-11-06.html").read_text(), date(2026, 11, 6))
        return 1
    except Exception as error:
        info = describe(error)
    info["where"] = "scrapers/ritz.py:70 (parse_day)"
    info["cause"] = info["cause"].replace("tests/fixtures/replay/scrapers/", "scrapers/")
    problem = scraper_problem(
        "ritz",
        info,
        ["ritz-randwick"],
        {"ritz-randwick": "Ritz Randwick"},
        {"ritz-randwick": {"kept": 276, "second_night": False}},
    )
    problem.key, problem.family = "test", "test"
    problem.title = "TEST (nothing is wrong): " + problem.title
    problem.wrong = (
        "This is a test message, made from the real Ritz failure of 2 Nov. Nothing is "
        "wrong tonight. If it were real it would say: " + problem.wrong
    )
    problem.fix += " For this test: just close this issue."
    sync([problem], {"test"}, datetime.now(SYDNEY).date().isoformat())
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--failed"]:
        sys.exit(checker_failed(sys.argv[2:]))
    if sys.argv[1:2] == ["--test"]:
        sys.exit(send_test())
    try:
        sys.exit(main([a for a in sys.argv[1:]]))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
