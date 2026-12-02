"""Every night kept (B89): each night's files, stored for good on the `nights` branch.

The `nights` branch has no history in common with main and is never merged. Each
night is a folder named by its Sydney date (the date of data.json's generated_at):

    2026-12-03/data.json      the lean data.json, as published
    2026-12-03/films.json     as published
    2026-12-03/seen.json      first-seen history
    2026-12-03/check.json     that night's checks (watch/check.py), when they ran
    2026-12-03/night-report.json  what the run reported (scrapers, causes, Reading…)
    2026-12-03/run.json       which run made it, when, and its scraper results

Nothing is overwritten: a second run on the same Sydney date (a run by hand) is
kept beside the first as 2026-12-03.2, then .3.

    python -m watch.nights list                 # every night kept
    python -m watch.nights show 2026-12-03      # what that night held, in brief
    python -m watch.nights get 2026-12-03 data.json > data.json   # one file back
    python -m watch.nights save night/          # (the nightly job) keep night/
"""

import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from watch.live import SYDNEY

BRANCH = "nights"
ROOT = Path(__file__).resolve().parent.parent
FILES = ("data.json", "films.json", "seen.json", "check.json", "night-report.json", "run.json")


def git(*args: str, cwd: Path = ROOT, check: bool = True) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def night_date(data_json: Path) -> str:
    """The Sydney date data.json was made on."""
    with open(data_json, encoding="utf-8") as f:
        made = datetime.fromisoformat(json.loads(f.read())["generated_at"])
    return made.astimezone(SYDNEY).date().isoformat()


def folder_for(date: str, taken: set[str]) -> str:
    """date, or date.2, date.3… when a night with that date is already kept."""
    if date not in taken:
        return date
    n = 2
    while f"{date}.{n}" in taken:
        n += 1
    return f"{date}.{n}"


def remote_has_branch(cwd: Path = ROOT) -> bool:
    return bool(git("ls-remote", "--heads", "origin", BRANCH, cwd=cwd).strip())


def save(source: Path, cwd: Path = ROOT, push: bool = True) -> str:
    """Commit source's files as one night on the nights branch; returns its folder."""
    files = [source / name for name in FILES if (source / name).exists()]
    if not (source / "data.json").exists():
        raise SystemExit(f"{source}: no data.json, nothing to keep")
    date = night_date(source / "data.json")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "nights"
        if remote_has_branch(cwd):
            git("fetch", "--quiet", "origin", f"{BRANCH}:refs/remotes/origin/{BRANCH}", cwd=cwd)
            git("worktree", "add", "--quiet", "-B", BRANCH, str(work), f"origin/{BRANCH}", cwd=cwd)
        else:
            git("worktree", "add", "--quiet", "--detach", str(work), cwd=cwd)
            git("checkout", "--quiet", "--orphan", BRANCH, cwd=work)
            git("rm", "-r", "--quiet", "--force", "--ignore-unmatch", ".", cwd=work)
            (work / "README.md").write_text(
                "# Nights\n\nEvery night's published data, kept for good (B89). "
                "Read with `python -m watch.nights` on main.\n",
                encoding="utf-8",
            )
        try:
            taken = {p.name for p in work.iterdir() if p.is_dir() and not p.name.startswith(".")}
            folder = folder_for(date, taken)
            (work / folder).mkdir()
            for path in files:
                shutil.copy(path, work / folder / path.name)
            git("add", "--all", ".", cwd=work)
            git(
                "-c",
                "user.name=github-actions[bot]",
                "-c",
                "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit",
                "--quiet",
                "-m",
                f"Night {folder}",
                cwd=work,
            )
            if push:
                try:
                    git("push", "--quiet", "origin", f"{BRANCH}:{BRANCH}", cwd=work)
                except RuntimeError:  # another run kept a night meanwhile: on top of it
                    git("fetch", "--quiet", "origin", BRANCH, cwd=work)
                    git("rebase", "--quiet", f"origin/{BRANCH}", cwd=work)
                    git("push", "--quiet", "origin", f"{BRANCH}:{BRANCH}", cwd=work)
        finally:
            git("worktree", "remove", "--force", str(work), cwd=cwd, check=False)
    return folder


def _ref(cwd: Path = ROOT) -> str:
    git("fetch", "--quiet", "origin", f"{BRANCH}:refs/remotes/origin/{BRANCH}", cwd=cwd)
    return f"origin/{BRANCH}"


def nights(cwd: Path = ROOT) -> list[str]:
    ref = _ref(cwd)
    names = git("ls-tree", "--name-only", ref, cwd=cwd).split()
    return sorted(n for n in names if n[:4].isdigit())


def get(night: str, name: str, cwd: Path = ROOT) -> str:
    return git("show", f"{_ref(cwd)}:{night}/{name}", cwd=cwd)


def show(night: str, cwd: Path = ROOT) -> str:
    import datafile

    data = datafile.expand(json.loads(get(night, "data.json", cwd)))
    per_venue = Counter(row["venue"] for row in data["showings"])
    lines = [
        f"Night {night}: made {data['generated_at']}",
        f"{len(data['showings'])} sessions, {len(data['films'])} films, "
        f"{len(per_venue)} cinemas with sessions",
    ]
    lines += [f"  {venue}: {n}" for venue, n in sorted(per_venue.items())]
    try:
        check = json.loads(get(night, "check.json", cwd))
        lines.append(f"Checks: {len(check.get('problems', []))} problems")
        lines += [f"  {p['title']}" for p in check.get("problems", [])]
    except RuntimeError:
        lines.append("Checks: none kept that night")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("list", "show", "get", "save"):
        print(__doc__)
        return 2
    if argv[0] == "list":
        print("\n".join(nights()))
    elif argv[0] == "show":
        print(show(argv[1]))
    elif argv[0] == "get":
        sys.stdout.write(get(argv[1], argv[2]))
    else:
        print(f"Kept as {save(Path(argv[1]))} on the {BRANCH} branch")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
