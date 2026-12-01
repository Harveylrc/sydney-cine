"""What the list remembers until the tab is closed (B87; DECISIONS v3.3 (3)): the
restore rule in public/index.html between memory:start and memory:end, run in node."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "public" / "index.html"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

DEFAULTS = {
    "view": "week",
    "sort": "picks",
    "film": "",
    "director": "",
    "cinema": "",
    "days": [],
    "regions": [],
    "rating": None,
    "watchlist": False,
    "pages": {"week": 1, "all": 1},
}


def run(body: str):
    html = PAGE.read_text()
    block = html[html.index("// memory:start") : html.index("// memory:end")]
    script = block + f"\nconsole.log(JSON.stringify((() => {{ {body} }})()));"
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def restore(saved, hash_=""):
    return run(f"return restoreList({json.dumps(saved)}, {json.dumps(hash_)});")


def test_nothing_remembered_is_the_defaults():
    assert restore(None) == DEFAULTS
    assert run("return listChanged(restoreList(null, ''));") is False


def test_sort_and_two_filters_remembered():
    saved = {
        "view": "week",
        "sort": "newest",
        "regions": ["East"],
        "cinema": "Ritz Randwick",
        "pages": {"week": 2, "all": 1},
        "at": "",
    }
    got = restore(saved)
    assert got == {
        **DEFAULTS,
        "sort": "newest",
        "regions": ["East"],
        "cinema": "Ritz Randwick",
        "pages": {"week": 2, "all": 1},
    }
    assert run(f"return listChanged(restoreList({json.dumps(saved)}, ''));") is True


def test_every_kind_of_filter_comes_back():
    saved = {
        "view": "all",
        "sort": "best",
        "film": "dune",
        "director": "Villeneuve",
        "cinema": "Palace Central",
        "days": ["2026-12-05", "2026-12-06"],
        "regions": ["City", "Inner West"],
        "rating": 3.5,
        "watchlist": True,
        "pages": {"week": 3, "all": 4},
    }
    got = restore(saved)
    assert got == {k: saved[k] for k in DEFAULTS}


def test_a_link_overrides_the_remembered_filters():
    saved = {
        "view": "all",
        "sort": "az",
        "film": "dune",
        "regions": ["East"],
        "rating": 4,
        "watchlist": True,
        "pages": {"week": 2, "all": 3},
        "at": "",
    }
    for link in ("#cinema=ritz-randwick", "#film=tmdb:1", "#cinema=ritz-randwick&film=tmdb:1"):
        got = restore(saved, link)
        assert got == {**DEFAULTS, "view": "all", "sort": "az"}, link


def test_a_refresh_with_the_pages_own_film_is_not_a_link():
    saved = {"sort": "newest", "regions": ["East"], "pages": {"week": 2}, "at": "#film=tmdb:1"}
    got = restore(saved, "#film=tmdb:1")
    assert got["regions"] == ["East"] and got["pages"]["week"] == 2
    assert restore(saved, "#film=tmdb:2")["regions"] == []


def test_a_stale_date_is_dropped():
    s = {**DEFAULTS, "days": ["2026-11-30", "2026-12-02"], "regions": ["East", "Gone"]}
    offered = {"days": ["2026-12-01", "2026-12-02", "2026-12-03"], "regions": ["City", "East"]}
    got = run(f"return keepOffered({json.dumps(s)}, {json.dumps(offered)});")
    assert got["days"] == ["2026-12-02"] and got["regions"] == ["East"]


def test_storage_unavailable_is_nothing_remembered():
    # Private mode or blocked storage: reading throws; a spoiled value does not parse.
    assert run("return readMemory({ getItem() { throw new Error('SecurityError'); } });") is None
    assert run("return readMemory({ getItem: () => '{not json' });") is None
    assert run("return restoreList(readMemory({ getItem: () => null }), '');") == DEFAULTS


def test_bad_values_are_ignored():
    saved = {
        "view": "map",
        "sort": "random",
        "film": 5,
        "days": ["soon", 3],
        "rating": 7,
        "watchlist": "yes",
        "pages": {"week": -1, "all": "x"},
    }
    assert restore(saved) == DEFAULTS
