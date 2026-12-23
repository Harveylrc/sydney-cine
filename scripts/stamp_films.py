"""Write the first rows of the film list into public/index.html (B76).

Run after the data files are in public/ (the nightly job and Publish do this):
    python -m scripts.stamp_films

The rows are not drawn here: the page itself is opened in headless Chrome, from a
small local server, with its own data.json, and draws its default list (Next 7 days,
Our picks, page 1) with its own code. What it drew, between the films:start and
films:end markers, is copied into the page. The page takes those rows over when its
data arrives (see takeOver() in index.html). If anything here fails, the page is
left as it was and still draws its list from the data.
"""

import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
REGION = re.compile(r"(<!-- films:start[^>]*-->\n).*?(\s*<!-- films:end -->)", re.DOTALL)
UNSTAMPED = '    <h2 id="films-title">Next 7 days</h2>\n    <p class="empty">Loading showings…</p>'


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def unstamped(html: str) -> str:
    """The page as committed: the region holds only the title and "Loading showings…"."""
    new, n = REGION.subn(lambda m: m.group(1) + UNSTAMPED + m.group(2), html)
    if n != 1:
        raise RuntimeError("index.html has no films:start/films:end region")
    return new


def unmarked(markup: str) -> str:
    """The drawn list without the page's mark for a poster that didn't arrive (B93):
    none can arrive while the list is being written, but they will for a visitor."""
    return markup.replace('class="poster failed"', 'class="poster"')


def draw(public: Path, timeout_ms: int = 30000) -> str:
    """The list's markup as the page draws it from public/data.json."""
    from playwright.sync_api import sync_playwright

    page_html = unstamped((public / "index.html").read_text())
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(public)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome")  # GitHub's runners and Macs have it
            except Exception:
                browser = p.chromium.launch()  # Playwright's own, if installed
            page = browser.new_page()
            # Always the committed page, never a previous stamp; nothing from outside.
            page.route(
                f"{base}/", lambda route: route.fulfill(body=page_html, content_type="text/html")
            )
            page.route(lambda url: not url.startswith(base), lambda route: route.abort())
            page.goto(f"{base}/")
            page.wait_for_function("() => window.sydneyShowingsLive === true", timeout=timeout_ms)
            markup = page.evaluate("() => document.getElementById('listings').innerHTML")
            browser.close()
    finally:
        server.shutdown()
    if 'class="film"' not in markup:
        raise RuntimeError("the page drew no films")
    return unmarked(markup).strip()


def stamp(public: Path = PUBLIC) -> int:
    """Write the drawn list into public/index.html; returns the number of rows."""
    markup = draw(public)
    page = public / "index.html"
    html = page.read_text()
    new, n = REGION.subn(lambda m: m.group(1) + "    " + markup + m.group(2), html)
    if n != 1:
        raise RuntimeError("index.html has no films:start/films:end region")
    page.write_text(new)
    return markup.count('class="film"')


if __name__ == "__main__":
    try:
        rows = stamp()
    except Exception as error:  # the page still works unstamped
        print(f"::warning::First films not written into the page: {error}", file=sys.stderr)
        sys.exit(1)
    print(f"{rows} films written into index.html")
