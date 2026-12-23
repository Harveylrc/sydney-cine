"""A page per cinema and per film (B91; DECISIONS 2026-12-02 v3.5).

Run at publish time, after the first films are written into public/index.html
(scripts/stamp_films.py) and before the page is trimmed:

    python -m scripts.pages           # writes public/cinema/*.html, public/film/*.html
    python -m scripts.pages --trim    # the same, notes left out (the published copies)

Each page is public/index.html (Showings) with its own title, description, canonical
address and sharing tags, and its own first rows written in: the page itself is
opened in headless Chrome at the page's address, from a small local server with the
same data, and what it draws there is copied in, exactly as for / (B76). So the
written-in rows are what the page draws on arrival, and a search engine reads the
cinema's first ten films with their session counts, or the film's title, year,
director and first day's times with each cinema's name, without running anything.

Also writes public/sitemap.xml (every address, with tonight's date) and, if
data.json's films have no addresses yet (a data.json from before B91), gives them
theirs (slugs.py) and writes data.json back.

If anything fails, nothing is written and the site publishes as before (the
workflows carry on); the nightly check reports a missing page count.
"""

import html
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import datafile
import slugs
from scripts import views
from scripts.stamp_films import REGION, Quiet, unmarked, unstamped
from scripts.trim import trim

PUBLIC = Path(__file__).resolve().parent.parent / "public"
SITE = "https://sydneycinema.com"
SUFFIX = " | Sydney Cinema Guide"
BLOCKED = ("/vendor/", "/map-data/")


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def cinema_head(c: dict, count: int) -> tuple[str, str]:
    """(title, description) for a cinema's page."""
    name, suburb = c["name"], c.get("suburb") or "Sydney"
    if c.get("closed"):
        return f"{name}{SUFFIX}", f"{name}, {suburb}, is temporarily closed."
    if not count:
        return (
            f"{name}{SUFFIX}",
            f"{name}, {suburb}: we can't list its sessions yet. Its own website has them.",
        )
    return (
        f"{name} session times{SUFFIX}",
        f"Every film and session time at {name}, {suburb}, for the next two weeks. "
        "Updated every night.",
    )


def film_head(film: dict, sessions: int, cinemas: int) -> tuple[str, str]:
    year = f" ({film['year']})" if film.get("year") else ""
    by = f", directed by {film['director']}," if film.get("director") else ""
    return (
        f"{film['title']}{year} session times in Sydney{SUFFIX}",
        f"Where and when to see {film['title']}{year}{by} in Sydney: "
        f"{plural(sessions, 'session')} at {plural(cinemas, 'cinema')} in the next two weeks. "
        "Updated every night.",
    )


def plan(data: dict) -> list[dict]:
    """Every page: {"path", "title", "description"}; titles made unique."""
    per_venue: dict[str, int] = {}
    per_film: dict[str, list[dict]] = {}
    for row in data["showings"]:
        per_venue[row["venue"]] = per_venue.get(row["venue"], 0) + 1
        per_film.setdefault(row["film"], []).append(row)
    pages = []
    for c in data.get("cinemas", []):
        title, description = cinema_head(c, per_venue.get(c["slug"], 0))
        pages.append({"path": f"/cinema/{c['slug']}", "title": title, "description": description})
    for film in data["films"]:
        rows = per_film.get(film["id"])
        if not rows or not film.get("slug"):
            continue
        title, description = film_head(film, len(rows), len({r["venue"] for r in rows}))
        pages.append({"path": f"/film/{film['slug']}", "title": title, "description": description})
    seen: dict[str, int] = {}
    for page in pages:  # two films of one title and year: the address tells them apart
        seen[page["title"]] = seen.get(page["title"], 0) + 1
    for page in pages:
        if seen[page["title"]] > 1:
            page["title"] = page["title"].replace(
                SUFFIX, f" ({page['path'].rsplit('/', 1)[1]}){SUFFIX}"
            )
    return pages


def page_html(template: str, page: dict, rows: str) -> str:
    """Showings (index.html as /), with this page's head and first rows."""
    out = views.page_for(template, "showings")
    title, description = html.escape(page["title"]), html.escape(page["description"], quote=True)
    url = SITE + page["path"]
    for pattern, value in (
        (r"<title>[^<]*</title>", f"<title>{title}</title>"),
        (
            r'<meta name="description" content="[^"]*">',
            f'<meta name="description" content="{description}">',
        ),
        (r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">'),
        (
            r'<meta property="og:title" content="[^"]*">',
            f'<meta property="og:title" content="{title}">',
        ),
        (
            r'<meta property="og:description" content="[^"]*">',
            f'<meta property="og:description" content="{description}">',
        ),
        (r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{url}">'),
    ):
        out, n = re.subn(pattern, lambda _, v=value: v, out)
        if n != 1:
            raise ValueError(f"index.html: expected one {pattern!r}")
    out, n = REGION.subn(lambda m: m.group(1) + "    " + rows + m.group(2), out)
    if n != 1:
        raise ValueError("index.html has no films:start/films:end region")
    return out


def draw_all(public: Path, paths: list[str], timeout_ms: int = 30000) -> dict[str, str]:
    """Each address's list as the page draws it on arrival there."""
    from playwright.sync_api import sync_playwright

    template = unstamped((public / "index.html").read_text())
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(public)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    drawn = {}
    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome")
            except Exception:
                browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            # The page's own addresses get the plain page; nothing from outside, no map.
            context.route(
                lambda url: url.startswith(base + "/cinema/") or url.startswith(base + "/film/"),
                lambda route: route.fulfill(body=template, content_type="text/html"),
            )
            context.route(
                lambda url: not url.startswith(base) or any(b in url for b in BLOCKED),
                lambda route: route.abort(),
            )
            page = context.new_page()
            for path in paths:
                page.goto(base + path)
                page.wait_for_function(
                    "() => window.sydneyShowingsLive === true", timeout=timeout_ms
                )
                markup = page.evaluate("() => document.getElementById('listings').innerHTML")
                drawn[path] = unmarked(markup).strip()
            browser.close()
    finally:
        server.shutdown()
    return drawn


def sitemap(paths: list[str], day: str) -> str:
    urls = ["/", "/map", "/about", *paths]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        *(f"  <url><loc>{SITE}{html.escape(u)}</loc><lastmod>{day}</lastmod></url>" for u in urls),
        "</urlset>",
        "",
    ]
    return "\n".join(lines)


def ensure_slugs(public: Path) -> dict:
    """data.json's films with their addresses (given here if it has none yet)."""
    path = public / "data.json"
    lean = json.loads(path.read_text(encoding="utf-8"))
    if any(not f.get("slug") for f in lean["films"]):
        slugs.assign(lean["films"])
        path.write_text(
            json.dumps(lean, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
    return datafile.expand(lean)


def build(public: Path = PUBLIC, trimmed: bool = False) -> dict:
    started = time.monotonic()
    data = ensure_slugs(public)
    pages = plan(data)
    drawn = draw_all(public, [p["path"] for p in pages])
    template = (public / "index.html").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        for page in pages:
            text = page_html(template, page, drawn[page["path"]])
            if trimmed:
                text = trim(text)
            target = out / (page["path"].lstrip("/") + ".html")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        for folder in ("cinema", "film"):  # all or nothing: only now replace the old
            shutil.rmtree(public / folder, ignore_errors=True)
            if (out / folder).exists():
                shutil.copytree(out / folder, public / folder)
    (public / "sitemap.xml").write_text(sitemap([p["path"] for p in pages], data["today"]))
    cinemas = sum(p["path"].startswith("/cinema/") for p in pages)
    return {
        "cinemas": cinemas,
        "films": len(pages) - cinemas,
        "seconds": round(time.monotonic() - started),
    }


REPORT = Path(__file__).resolve().parent.parent / "cache" / "pages-report.json"


def report(done: dict | None, error: str | None = None, path: Path = REPORT) -> None:
    """cache/pages-report.json, for the nightly check (B89): how many were written."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**(done or {}), "error": error}))
    except OSError:
        pass


if __name__ == "__main__":
    try:
        done = build(trimmed="--trim" in sys.argv[1:])
    except Exception as error:  # the site still publishes, without these pages
        print(f"::warning::Cinema and film pages not written: {error}", file=sys.stderr)
        report(None, f"{type(error).__name__}: {error}")
        sys.exit(1)
    report(done)
    print(
        f"Pages written: {done['cinemas']} cinemas, {done['films']} films "
        f"({done['seconds']} s); sitemap.xml lists {3 + done['cinemas'] + done['films']} addresses"
    )
