"""B91: a page per cinema and per film (scripts/pages.py; DECISIONS v3.5).

Built once from a small fixed data file (24 films, 20 cinemas, 2026-12-01) into a
temporary copy of public/, in headless Chrome as at publish time (skipped where
Playwright is not installed). Then the files are read as a search engine reads
them, with no browser: each names its cinema or film, carries its first rows (a
cinema's films with their session counts; a film's title, year, director and first
day's times with each cinema's name), and the sitemap lists every address. Last,
two pages are opened in Chrome: the rows written in are kept, not drawn again.
"""

import html
import json
import re
import shutil
from pathlib import Path

import pytest

import datafile
from scripts import pages
from scripts.stamp_films import REGION

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
PUBLIC = ROOT / "public"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("playwright.sync_api")
    public = tmp_path_factory.mktemp("site") / "public"
    shutil.copytree(
        PUBLIC, public, ignore=shutil.ignore_patterns("cinema", "film", "map-data", "vendor")
    )
    full = json.loads((FIXTURES / "stamp_data_2026-12-01.json").read_text())
    (public / "data.json").write_text(json.dumps(datafile.compact(full)))  # no slugs yet
    shutil.copy(FIXTURES / "stamp_films_2026-12-01.json", public / "films.json")
    try:
        done = pages.build(public)
    except Exception as error:
        if "xecutable" in str(error):
            pytest.skip(f"no browser: {error}")
        raise
    data = datafile.expand(json.loads((public / "data.json").read_text()))
    return public, data, done


def text_of(markup: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def head(page: str, pattern: str) -> str:
    return html.unescape(re.search(pattern, page).group(1))


def test_every_cinema_and_film_has_its_page(built):
    public, data, done = built
    films = {r["film"] for r in data["showings"]}
    assert done["cinemas"] == len(data["cinemas"]) == len(list((public / "cinema").glob("*.html")))
    assert done["films"] == len(films) == len(list((public / "film").glob("*.html")))
    # data.json from before B91 got its addresses here, once each.
    slugs = [f["slug"] for f in data["films"]]
    assert len(set(slugs)) == len(slugs) and all(re.fullmatch(r"[a-z0-9-]+", s) for s in slugs)


def test_a_search_engine_reads_a_cinema_page(built):
    public, data, _ = built
    counts = {}
    for row in data["showings"]:
        counts[row["venue"]] = counts.get(row["venue"], 0) + 1
    slug = max(counts, key=counts.get)
    name = data["venues"][slug]["name"]
    page = (public / "cinema" / f"{slug}.html").read_text()
    assert head(page, r"<title>([^<]*)</title>") == f"{name} session times | Sydney Cinema Guide"
    assert name in head(page, r'<meta name="description" content="([^"]*)">')
    assert f'<link rel="canonical" href="https://sydneycinema.com/cinema/{slug}">' in page
    assert f'<meta property="og:url" content="https://sydneycinema.com/cinema/{slug}">' in page
    rows = REGION.search(page).group(0)
    films = re.findall(r'class="film" data-film="([^"]+)"', rows)
    assert 1 <= len(films) <= 10
    words = text_of(rows)
    assert re.search(r"\d+ sessions? · 1 cinema", words)
    titles = {f["id"]: f["title"] for f in data["films"]}
    assert all(titles[f] in words for f in films)


def test_a_search_engine_reads_a_film_page(built):
    public, data, _ = built
    by_film = {}
    for row in data["showings"]:
        by_film.setdefault(row["film"], []).append(row)
    film = next(
        f for f in data["films"] if f["id"] in by_film and f.get("director") and f.get("year")
    )
    page = (public / "film" / f"{film['slug']}.html").read_text()
    title = head(page, r"<title>([^<]*)</title>")
    assert title.startswith(f"{film['title']} ({film['year']}) session times in Sydney")
    description = head(page, r'<meta name="description" content="([^"]*)">')
    assert film["title"] in description and film["director"] in description
    rows = REGION.search(page).group(0)
    assert re.findall(r'class="film open" data-film="([^"]+)"', rows) == [film["id"]]
    words = text_of(rows)
    assert film["title"] in words and str(film["year"]) in words and film["director"] in words
    # The first day's times, each with its cinema's name; only the first day is carried.
    first = sorted(r["day"] for r in by_film[film["id"]] if r["day"] <= "2026-12-07")
    day = first[0] if first else min(r["day"] for r in by_film[film["id"]])
    for row in (r for r in by_film[film["id"]] if r["day"] == day):
        assert row["time"] in words and data["venues"][row["venue"]]["name"] in words
    assert len(re.findall(r'<ul class="sessions">', rows)) == 1


def test_titles_are_unique_and_the_sitemap_lists_every_address(built):
    public, data, done = built
    titles = [
        head(p.read_text(), r"<title>([^<]*)</title>")
        for p in [*(public / "cinema").glob("*.html"), *(public / "film").glob("*.html")]
    ]
    assert len(set(titles)) == len(titles)
    sitemap = (public / "sitemap.xml").read_text()
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    assert len(locs) == 3 + done["cinemas"] + done["films"] == len(set(locs))
    assert sitemap.count(f"<lastmod>{data['today']}</lastmod>") == len(locs)
    assert (
        "https://sydneycinema.com/cinema/" in sitemap
        and "https://sydneycinema.com/film/" in sitemap
    )


def test_a_cinema_we_cannot_list(built):
    public, data, _ = built
    quiet = [c for c in data["cinemas"] if not c.get("has_sessions") and not c.get("closed")]
    if not quiet:
        pytest.skip("every cinema in the fixture has sessions")
    page = (public / "cinema" / f"{quiet[0]['slug']}.html").read_text()
    assert "can't list its sessions yet" in head(
        page, r'<meta name="description" content="([^"]*)">'
    )


def test_the_written_rows_are_kept_on_arrival(built):
    """B76 for the new pages: the rows the page draws on arrival are the rows written
    in, so the page takes them over (posters stay, nothing is drawn again)."""
    from playwright.sync_api import sync_playwright

    from scripts.pages import BLOCKED, Quiet, ThreadingHTTPServer, partial, threading

    public, data, _ = built
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(public)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    posters = json.loads((public / "films.json").read_text())
    film = next(f for f in data["films"] if (posters.get(f["id"]) or {}).get("poster_path"))
    cinema = next(c for c in data["cinemas"] if c.get("has_sessions"))
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome")
            except Exception:
                browser = p.chromium.launch()
            context = browser.new_context()
            context.route(
                lambda url: not url.startswith(base) or any(b in url for b in BLOCKED),
                lambda route: route.abort(),
            )
            context.add_init_script(
                "document.addEventListener('DOMContentLoaded', () => {"
                " for (const i of document.querySelectorAll('#listings img.poster'))"
                " i.__written = 1; });"
            )
            page = context.new_page()
            for path in (f"/cinema/{cinema['slug']}.html", f"/film/{film['slug']}.html"):
                page.goto(base + path)
                page.wait_for_function("() => window.sydneyShowingsLive === true")
                posters = page.evaluate(
                    "() => [...document.querySelectorAll('#listings img.poster')]"
                    ".map((i) => Boolean(i.__written))"
                )
                assert posters and all(posters), (path, posters)  # the written-in posters, kept
                label = page.evaluate("() => document.getElementById('filters-label').textContent")
                assert label == "Filters|1", path
                # The tab's title, set by the page, is the one written into the file.
                written = head((public / path.lstrip("/")).read_text(), r"<title>([^<]*)</title>")
                assert page.title() == written, path
            browser.close()
    finally:
        server.shutdown()


def test_robots_and_the_page_for_a_finished_film():
    robots = (PUBLIC / "robots.txt").read_text()
    assert "Sitemap: https://sydneycinema.com/sitemap.xml" in robots and "Disallow" not in robots
    page = (PUBLIC / "404.html").read_text()
    assert "This isn't showing in Sydney right now." in page and '<a href="/">' in page
