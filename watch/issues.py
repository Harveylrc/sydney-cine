"""One message per problem, as a GitHub issue (B89; DECISIONS 2026-12-02 v3.4).

Issues are opened by the workflow's own token (github-actions[bot]), never with
Harvey's: GitHub never emails anyone about their own actions. Each message mentions
him (NOTIFY), so GitHub emails him even if he does not watch the repository. So:
- a new problem opens one issue (one email);
- while it lasts, each night edits that issue's text (no email): "still so on …";
- when it is gone, a short comment says so and the issue closes (one email);
- small decisions that can wait (unknown tags) live in one standing issue, edited
  in place, never a new message each night.

Each issue carries a hidden line with its key, the night it started and its family
(which check found it), so the next run finds it again. A run only closes issues of
the families it checked.

Without GITHUB_TOKEN, or with WATCH_DRY_RUN=1, nothing is sent: what would be sent
is printed (and written to the job summary on GitHub).
"""

import os
import re
from dataclasses import dataclass, field

import requests

LABEL = "watch"
REPO = os.environ.get("GITHUB_REPOSITORY", "Harveylrc/sydney-cine")
API = "https://api.github.com"
MARK = re.compile(r"<!-- watch key=(\S+) since=(\S+) family=(\S+) -->")
# Mentioned in every message, so GitHub emails him whether or not he watches the
# repository (it doesn't email anyone about their own actions, nor watchers only).
NOTIFY = os.environ.get("WATCH_NOTIFY", "Harveylrc")


@dataclass
class Problem:
    key: str  # stable: "venue:ritz-randwick:compare", "stale", "decisions"…
    family: str  # the check that finds it: "fresh", "night", "decisions", "checker"
    title: str  # "Ritz Randwick: every time an hour out"
    wrong: str  # what is wrong, one or two plain sentences
    visitors: str  # what visitors see meanwhile
    cause: str  # the likely cause
    fix: str  # what is proposed / what Harvey is asked to do
    details: str = ""  # evidence, shown folded
    since: str = ""  # Sydney date it started; kept from the open issue
    links: list[str] = field(default_factory=list)


def body(p: Problem, night: str) -> str:
    parts = [
        f"**What's wrong:** {p.wrong}",
        f"**Since:** {p.since} (still so on {night})"
        if p.since != night
        else f"**Since:** {p.since}",
        f"**What visitors see meanwhile:** {p.visitors}",
        f"**Likely cause:** {p.cause}",
        f"**What to do:** {p.fix}",
    ]
    if p.details:
        parts.append(f"<details><summary>Details</summary>\n\n{p.details}\n\n</details>")
    parts += p.links
    if NOTIFY:
        parts.append(f"@{NOTIFY}")
    parts.append(f"<!-- watch key={p.key} since={p.since} family={p.family} -->")
    return "\n\n".join(parts)


class GitHub:
    def __init__(self, token: str, repo: str = REPO):
        self.repo = repo
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "sydney-cine-watch",
            }
        )

    def call(self, method: str, path: str, **kwargs) -> dict | list:
        response = self.session.request(
            method, f"{API}/repos/{self.repo}{path}", timeout=30, **kwargs
        )
        if response.status_code == 422 and path == "/labels":
            return {}  # the label exists already
        response.raise_for_status()
        return response.json() if response.content else {}

    def open_issues(self) -> list[dict]:
        return self.call(
            "GET", "/issues", params={"labels": LABEL, "state": "open", "per_page": 100}
        )


def sync(
    problems: list[Problem],
    families: set[str],
    night: str,
    github: GitHub | None = None,
    dry_run: bool | None = None,
) -> list[str]:
    """Open, update and close issues so they match problems; returns what was done."""
    if dry_run is None:
        dry_run = os.environ.get("WATCH_DRY_RUN") == "1" or not os.environ.get("GITHUB_TOKEN")
    if github is None and not dry_run:
        github = GitHub(os.environ["GITHUB_TOKEN"])
    open_by_key: dict[str, dict] = {}
    if github is not None:
        for issue in github.open_issues():
            found = MARK.search(issue.get("body") or "")
            if found:
                open_by_key[found.group(1)] = {
                    "number": issue["number"],
                    "since": found.group(2),
                    "family": found.group(3),
                    "body": issue["body"],
                    "title": issue["title"],
                }
    done = []
    if github is not None and not dry_run and problems:
        github.call(
            "POST",
            "/labels",
            json={
                "name": LABEL,
                "color": "d93f0b",
                "description": "Found by the nightly checks (B89)",
            },
        )
    for p in problems:
        old = open_by_key.get(p.key)
        p.since = old["since"] if old else (p.since or night)
        text = body(p, night)
        if old:
            if old["body"] != text or old["title"] != p.title:
                done.append(f"update #{old['number']}: {p.title}")
                if not dry_run:
                    github.call(
                        "PATCH", f"/issues/{old['number']}", json={"title": p.title, "body": text}
                    )
            else:
                done.append(f"unchanged #{old['number']}: {p.title}")
        else:
            done.append(f"open: {p.title}")
            if not dry_run:
                github.call(
                    "POST", "/issues", json={"title": p.title, "body": text, "labels": [LABEL]}
                )
    current = {p.key for p in problems}
    for key, old in open_by_key.items():
        if key in current or old["family"] not in families:
            continue
        done.append(f"close #{old['number']}: {old['title']}")
        if not dry_run:
            github.call(
                "POST",
                f"/issues/{old['number']}/comments",
                json={"body": f"Gone on {night}: the nightly checks no longer find this. Closing."},
            )
            github.call("PATCH", f"/issues/{old['number']}", json={"state": "closed"})
    if dry_run:
        done = [f"(not sent) {line}" for line in done]
    for line in done:
        print(f"Messages: {line}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("## Messages to Harvey\n\n")
            out.write("".join(f"- {line}\n" for line in done) or "Nothing to say: a good night.\n")
            if dry_run:
                out.write("\n**Dry run: nothing was sent.** What would have been sent:\n\n")
                for p in problems:
                    out.write(f"### {p.title}\n\n{body(p, night)}\n\n")
    return done
