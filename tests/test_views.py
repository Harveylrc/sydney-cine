"""Three addresses, one page (B86; DECISIONS v3.3).

- public/map.html and public/about.html are public/index.html written out by
  scripts/views.py, and differ from it only where they should.
- The page's route() (between route:start and route:end) sends every spelling to its
  true address, run in node.
- The forwarding pages, 404 page and sitemap are there.
"""

import difflib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import views

PUBLIC = Path(__file__).parent.parent / "public"
INDEX = PUBLIC / "index.html"


def test_copies_are_current():
    html = INDEX.read_text()
    assert views.page_for(html, "showings") == html, "index.html: run make stamp"
    for view in ("map", "about"):
        page = PUBLIC / views.PAGES[view]["file"]
        assert page.read_text() == views.page_for(html, view), f"{page.name}: run make stamp"


@pytest.mark.parametrize("view", ["map", "about"])
def test_copies_differ_only_in_head_and_first_view(view):
    a = INDEX.read_text().splitlines()
    b = (PUBLIC / views.PAGES[view]["file"]).read_text().splitlines()
    changed = [
        line[1:]
        for line in difflib.unified_diff(a, b, lineterm="", n=0)
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]
    allowed = re.compile(
        r"<title>|<meta name=\"description\"|<link rel=\"canonical\"|<meta property=\"og:"
        r"|<body |<div class=\"view\" id=\"view-|<a href=\"[^\"]*\" data-view="
    )
    assert changed and all(allowed.match(line) for line in changed), changed


def test_each_page_names_itself():
    for view, page in views.PAGES.items():
        html = (PUBLIC / page["file"]).read_text()
        url = "https://sydneycinema.com" + page["path"]
        assert f"<title>{page['title']}</title>" in html
        assert f'<link rel="canonical" href="{url}">' in html
        assert f'<meta property="og:url" content="{url}">' in html
        assert f'<meta property="og:title" content="{page["title"]}">' in html
        assert html.count(page["description"]) == 2
        assert f'data-view="{view}">' in html
        # Only its own view is shown first.
        for name in views.VIEWS:
            shown = f'<div class="view" id="view-{name}">' in html
            assert shown == (name == view)
        assert f'href="{page["path"]}" data-view="{view}" aria-current="page"' in html
    # The map's tiles come before its program (B95), so no page asks for it in the head.
    assert 'rel="modulepreload"' not in (PUBLIC / "map.html").read_text()
    assert 'rel="modulepreload"' not in INDEX.read_text()


def test_posters_behind_the_map_wait():
    """B94: only on /map are the stamped posters left until the map is drawn."""
    poster = '<img class="poster" src="a.jpg" loading="eager" decoding="async">'
    html = INDEX.read_text().replace("</main>", poster + "</main>", 1)
    assert poster.replace("eager", "lazy") in views.page_for(html, "map")
    for view in ("about", "showings"):
        assert poster in views.page_for(html, view)
    assert 'map.once("idle"' in html


def test_forwarding_pages_404_and_sitemap():
    for name, to in (("maps", "/map"), ("showings", "/")):
        html = (PUBLIC / f"{name}.html").read_text()
        assert '<meta name="robots" content="noindex">' in html
        assert f'location.replace("{to}" + location.search + location.hash)' in html
    page = (PUBLIC / "404.html").read_text()
    assert "That page doesn't exist." in page and '<a href="/">' in page
    sitemap = (PUBLIC / "sitemap.xml").read_text()
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    assert locs == [
        "https://sydneycinema.com/",
        "https://sydneycinema.com/map",
        "https://sydneycinema.com/about",
    ]


CASES = [
    # (path, hash) -> (view, true address)
    ("/", "", "showings", "/"),
    ("/index.html", "", "showings", "/"),
    ("/map", "", "map", "/map"),
    ("/map.html", "", "map", "/map"),
    ("/map/", "", "map", "/map"),
    ("/maps", "", "map", "/map"),
    ("/about", "", "about", "/about"),
    ("/about/", "", "about", "/about"),
    ("/showings", "", "showings", "/"),
    ("/", "#map", "map", "/map"),
    ("/", "#maps", "map", "/map"),
    ("/", "#about", "about", "/about"),
    ("/", "#showings", "showings", "/"),
    ("/", "#film=tmdb-1", "showings", "/#film=tmdb-1"),
    ("/", "#cinema=ritz&film=tmdb-1", "showings", "/cinema/ritz"),
    ("/map", "#cinema=ritz", "showings", "/cinema/ritz"),
    ("/cinema/ritz-randwick", "", "showings", "/cinema/ritz-randwick"),
    ("/cinema/ritz-randwick/", "", "showings", "/cinema/ritz-randwick"),
    ("/cinema/ritz-randwick.html", "", "showings", "/cinema/ritz-randwick"),
    ("/cinema/ritz-randwick", "#film=tmdb-1", "showings", "/cinema/ritz-randwick"),
    ("/film/wild-horse-nine-2026", "", "showings", "/film/wild-horse-nine-2026"),
    ("/film/wild-horse-nine-2026", "#map", "showings", "/film/wild-horse-nine-2026"),
    ("/about", "#film=tmdb-1", "showings", "/#film=tmdb-1"),
    ("/about", "#map", "map", "/map"),
    ("/map", "#nothing", "map", "/map"),
    ("/nothing", "", "showings", "/"),
]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_route_sends_every_spelling_to_its_true_address():
    html = INDEX.read_text()
    block = html[html.index("// route:start") : html.index("// route:end")]
    script = (
        block
        + f"\nconst cases = {json.dumps([c[:2] for c in CASES])};"
        + "\nconsole.log(JSON.stringify(cases.map(([p, h]) => route(p, h))));"
    )
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True)
    got = json.loads(out.stdout)
    for (path, hash_, view, url), result in zip(CASES, got, strict=True):
        assert (result["view"], result["url"]) == (view, url), (path, hash_)
    pages = {(c[0], c[1]): r["page"] for c, r in zip(CASES, got, strict=True)}
    assert pages[("/cinema/ritz-randwick", "#film=tmdb-1")] == {
        "cinema": "ritz-randwick",
        "open": "tmdb-1",
    }
    assert pages[("/film/wild-horse-nine-2026", "")] == {"film": "wild-horse-nine-2026"}
    assert pages[("/", "#film=tmdb-1")] == {"filmId": "tmdb-1"}
    assert pages[("/map", "")] is None
