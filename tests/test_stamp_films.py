"""B76: the first rows written into the page at publish time are exactly what the
page draws from the same data, and the page takes them over without redrawing.
Runs the page in headless Chrome (Playwright); skipped where neither is installed."""

import shutil
from pathlib import Path

import pytest

from scripts.stamp_films import REGION, UNSTAMPED, draw, stamp

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"

playwright = pytest.importorskip("playwright.sync_api")


def site(tmp_path: Path) -> Path:
    """The page with a small fixed data file (24 films, 2026-12-01)."""
    public = tmp_path / "public"
    public.mkdir()
    shutil.copy(ROOT / "public" / "index.html", public / "index.html")
    # B81: written lean, as the nightly job writes it.
    import json

    import datafile

    full = json.loads((FIXTURES / "stamp_data_2026-12-01.json").read_text())
    (public / "data.json").write_text(json.dumps(datafile.compact(full)))
    shutil.copy(FIXTURES / "stamp_films_2026-12-01.json", public / "films.json")
    return public


@pytest.fixture
def stamped(tmp_path):
    public = site(tmp_path)
    try:
        rows = stamp(public)
    except Exception as error:  # no Chrome or Chromium on this machine
        if "Executable" in str(error) or "executable" in str(error):
            pytest.skip(f"no browser: {error}")
        raise
    return public, rows


def test_committed_page_is_not_stamped():
    """A stamp is only ever made at publish time; the repo keeps the plain region."""
    html = (ROOT / "public" / "index.html").read_text()
    region = REGION.search(html)
    assert region and UNSTAMPED in region.group(0)
    assert 'class="film"' not in region.group(0)


def test_stamped_rows_are_what_the_page_draws(stamped):
    public, rows = stamped
    assert rows == 10
    html = (public / "index.html").read_text()
    written = REGION.search(html).group(0)
    # B93: no poster can load while drawing; the page must not say they failed.
    assert 'class="poster"' in written and "failed" not in written
    # Draw again from the same data, from the committed page: identical markup.
    again = draw(public)
    assert again in written
    assert written.count('fetchpriority="high"') == 4
    assert "1–10 of" in written


def test_page_takes_the_rows_over_without_redrawing(stamped):
    """The posters on screen before the data arrives are the same images after."""
    import http.server
    import threading
    from functools import partial

    public, _ = stamped
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(http.server.SimpleHTTPRequestHandler, directory=str(public))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    held = {}
    try:
        with playwright.sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome")
            except Exception:
                browser = p.chromium.launch()
            page = browser.new_page()
            page.route(lambda url: not url.startswith(base), lambda route: route.abort())
            page.route("**/data.json", lambda route: held.setdefault("route", route))
            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_function("() => document.querySelectorAll('#listings .film').length")
            titles = (
                "() => [...document.querySelectorAll('#listings .film .title')]"
                ".map(t => t.textContent)"
            )
            before = page.evaluate(titles)
            posters = page.evaluate(
                "() => { const imgs = document.querySelectorAll('#listings img.poster');"
                " imgs.forEach(i => i.__stamped = 1); return imgs.length; }"
            )
            held["route"].continue_()
            page.wait_for_function("() => window.sydneyShowingsLive === true")
            after = page.evaluate(titles)
            kept = page.evaluate(
                "() => [...document.querySelectorAll('#listings img.poster')]"
                ".filter(i => i.__stamped).length"
            )
            browser.close()
    finally:
        server.shutdown()
    assert len(before) == 10 and after == before
    assert posters and kept == posters  # every stamped poster kept: nothing redrawn
