"""The published page leaves out our notes and nothing else (B88; scripts/trim.py).

- Only notes and the spaces around them are removed; every other character stays.
- Every script still parses (node).
- The page behaves the same: the source page and its trimmed copy are opened in
  headless Chrome with the same data and put through the same steps, and draw the
  same thing (Playwright; skipped where it is not installed).
"""

import json
import re
import shutil
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from scripts import views
from scripts.trim import trim, trim_with_notes

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
FIXTURES = ROOT / "tests" / "fixtures"


def pages():
    html = (PUBLIC / "index.html").read_text()
    return {view: views.page_for(html, view) for view in views.PAGES}


def test_only_notes_are_removed():
    for view, html in pages().items():
        out, notes = trim_with_notes(html)
        assert len(notes) > 100, view
        assert all(note.startswith(("<!--", "/*", "//")) for note in notes)
        # The source with each note cut out, in order, is the trimmed page, but for spaces.
        rest, spans, at = [], [], 0
        for note in notes:
            found = html.index(note, at)
            rest.append(html[at:found])
            at = found + len(note)
            spans.append((found, at))
        rest.append(html[at:])
        assert re.sub(r"\s+", "", "".join(rest)) == re.sub(r"\s+", "", out), view
        # Lines that hold no part of a note are untouched, in order.
        untouched, start = [], 0
        for line in html.split("\n"):
            end = start + len(line)
            if line.strip() and not any(a <= end and b >= start for a, b in spans):
                untouched.append(line)
            start = end + 1
        it = iter(out.split("\n"))
        assert all(line in it for line in untouched), view


def test_small_cases():
    js = (
        "<script>\n"
        "// a note\n"
        "const a = 1; // after code\n"
        "const url = 'http://x'; const re = /\\/\\//g, b = 4 / 2 / 1;\n"
        "const t = `${a /* in */}//not a note ${`${'/*'}`}`;\n"
        "if (x) return /a[/]b/.test(s);\n"
        "f(a/*x*/b);\n"
        "</script>"
    )
    assert trim(js) == (
        "<script>\n"
        "const a = 1;\n"
        "const url = 'http://x'; const re = /\\/\\//g, b = 4 / 2 / 1;\n"
        "const t = `${a}//not a note ${`${'/*'}`}`;\n"
        "if (x) return /a[/]b/.test(s);\n"
        "f(a b);\n"
        "</script>"
    )
    css = (
        '<style>\n/* Colours */\n:root {\n  --a: red; /* why */\n  content: "/* x */";\n}\n</style>'
    )
    assert trim(css) == '<style>\n:root {\n  --a: red;\n  content: "/* x */";\n}\n</style>'
    assert trim("<p>a</p>\n  <!-- note\n  two lines -->\n<p>b</p>") == "<p>a</p>\n<p>b</p>"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_every_script_still_parses():
    for view, html in pages().items():
        for script in re.findall(r"<script\b[^>]*>(.*?)</script>", trim(html), re.DOTALL):
            done = subprocess.run(
                ["node", "--check", "--input-type=module"],
                input=script,
                capture_output=True,
                text=True,
            )
            assert done.returncode == 0, (view, done.stderr[:500])


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(body: str):
    return lambda route: route.fulfill(body=body, content_type="text/html")


STEPS = """async () => {
  const wait = (test) => new Promise((done) => {
    const check = () => (test() ? done() : setTimeout(check, 20));
    check();
  });
  await wait(() => window.sydneyShowingsLive === true);
  // Posters are refused here, at a moment of their own: their mark (B93) is left out.
  const list = () =>
    document.getElementById("listings").innerHTML.replaceAll("poster failed", "poster");
  const seen = [list()];
  const click = (selector) => document.querySelector(selector).click();
  click("#sort-button");
  click('#sort-menu [data-value="newest"]');
  seen.push(list());
  click("#region-buttons button");
  seen.push(list());
  click('.site-nav a[data-view="about"]');
  seen.push(document.body.dataset.view, location.pathname);
  seen.push(document.getElementById("view-about").innerText);
  click('.site-nav a[data-view="showings"]');
  seen.push(document.body.dataset.view, location.pathname, list());
  return seen;
}"""


def test_the_page_behaves_the_same(tmp_path):
    sync_api = pytest.importorskip("playwright.sync_api")
    import datafile

    public = tmp_path / "public"
    public.mkdir()
    full = json.loads((FIXTURES / "stamp_data_2026-12-01.json").read_text())
    (public / "data.json").write_text(json.dumps(datafile.compact(full)))
    shutil.copy(FIXTURES / "stamp_films_2026-12-01.json", public / "films.json")
    source = (PUBLIC / "index.html").read_text()
    (public / "index.html").write_text(source)
    (public / "trimmed.html").write_text(trim(source))
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(public)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    seen = {}
    try:
        with sync_api.sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome")
            except Exception:
                try:
                    browser = p.chromium.launch()
                except Exception as error:
                    pytest.skip(f"no browser: {error}")
            for name in ("index.html", "trimmed.html"):
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
                page.route(lambda url: not url.startswith(base), lambda route: route.abort())
                # Both are served at /, as the page expects.
                body = (public / name).read_text()
                page.route(f"{base}/", serve(body))
                page.goto(f"{base}/")
                seen[name] = page.evaluate(STEPS)
                assert errors == [], (name, errors)
                page.close()
            browser.close()
    finally:
        server.shutdown()
    source_seen, trimmed_seen = seen["index.html"], seen["trimmed.html"]
    assert 'class="film"' in source_seen[0]
    assert source_seen[1] != source_seen[0] and source_seen[2] != source_seen[1]
    assert source_seen[3:5] == ["about", "/about"]
    assert trimmed_seen == source_seen
