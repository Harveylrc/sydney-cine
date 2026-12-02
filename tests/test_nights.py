"""B89 every night kept: nights saved on their own branch, never overwritten, read back.
Offline: a local bare repository stands in for GitHub."""

import json
import subprocess
from pathlib import Path

import pytest

from watch import nights


def run(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    origin = tmp_path / "origin.git"
    run("git", "init", "--quiet", "--bare", str(origin), cwd=tmp_path)
    work = tmp_path / "work"
    run("git", "init", "--quiet", "-b", "main", str(work), cwd=tmp_path)
    run("git", "remote", "add", "origin", str(origin), cwd=work)
    (work / "README.md").write_text("main\n")
    run("git", "add", ".", cwd=work)
    run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "main", cwd=work)
    run("git", "push", "-q", "origin", "main", cwd=work)
    return work


def night(tmp_path: Path, made: str, sessions: int) -> Path:
    folder = tmp_path / f"night-{made}-{sessions}"
    folder.mkdir()
    rows = [[0, 0, "2026-12-03T10:00", 0, 0, 0, None]] * sessions
    data = {
        "generated_at": made,
        "today": made[:10],
        "venues": {"ritz-randwick": {"name": "Ritz Randwick", "regions": ["East"]}},
        "films": [{"id": "tmdb:1", "title": "Film"}],
        "sessions": {
            "columns": [],
            "venues": ["ritz-randwick"],
            "links": {},
            "rows": rows,
        },
    }
    (folder / "data.json").write_text(json.dumps(data))
    (folder / "films.json").write_text("{}")
    (folder / "seen.json").write_text("{}")
    (folder / "check.json").write_text(json.dumps({"problems": [{"title": "Ritz: test"}]}))
    return folder


def test_saved_by_sydney_date_never_overwritten_and_read_back(repo, tmp_path):
    # 3:05 am Sydney on 3 Dec is 16:05 UTC on 2 Dec: kept as 2026-12-03.
    first = nights.save(night(tmp_path, "2026-12-02T16:05:00+00:00", 2), cwd=repo)
    second = nights.save(night(tmp_path, "2026-12-03T11:00:00+11:00", 3), cwd=repo)
    third = nights.save(night(tmp_path, "2026-12-04T03:05:00+11:00", 1), cwd=repo)
    assert (first, second, third) == ("2026-12-03", "2026-12-03.2", "2026-12-04")
    assert nights.nights(cwd=repo) == ["2026-12-03", "2026-12-03.2", "2026-12-04"]
    assert json.loads(nights.get("2026-12-03", "data.json", cwd=repo))["sessions"]["rows"]
    assert (
        len(json.loads(nights.get("2026-12-03.2", "data.json", cwd=repo))["sessions"]["rows"]) == 3
    )
    shown = nights.show("2026-12-03", cwd=repo)
    assert "2 sessions" in shown and "ritz-randwick: 2" in shown and "Ritz: test" in shown
    # main is untouched: the nights branch shares no history with it.
    log = subprocess.run(
        ["git", "log", "--format=%s", "origin/nights"], cwd=repo, capture_output=True, text=True
    ).stdout
    assert "main" not in log.split("\n") and log.count("Night ") == 3


def test_folder_names():
    assert nights.folder_for("2026-12-03", set()) == "2026-12-03"
    assert nights.folder_for("2026-12-03", {"2026-12-03", "2026-12-03.2"}) == "2026-12-03.3"
