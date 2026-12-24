"""Write the one page out once per address (B86; DECISIONS v3.3).

GitHub Pages serves only files, so the page in public/index.html (Showings, at /) is
copied to public/map.html (served at /map) and public/about.html (at /about). The
copies are the same page; they differ only in:
- which view shows first (so /map never flashes the Showings list);
- the title, description, canonical address and sharing tags;
- on /map, the map program asked for in the head, so it is fetched at once, and the
  posters of the list behind the map left until the map is drawn (B94).

Run after anything that changes public/index.html: `make stamp` does, and the
Publish and nightly jobs run it again after the first films are written in
(scripts/stamp_films.py). tests/test_views.py fails if the copies drift.

    python -m scripts.views          # the copies, notes and all (make stamp)
    python -m scripts.views --trim   # the published copies: notes left out (B88)

`--trim` also trims index.html, so it is run only as the last step of the Publish
and nightly jobs, on the copy they publish, never on the source (scripts/trim.py).
"""

import re
import sys
from pathlib import Path

from scripts.trim import trim

PUBLIC = Path(__file__).resolve().parent.parent / "public"
SITE = "https://sydneycinema.com"

PAGES = {
    "showings": {
        "file": "index.html",
        "path": "/",
        "title": "Showings | Sydney Cinema Guide",
        "description": "Every film showing at every Sydney cinema, with times, on one page. "
        "Updated every night.",
        "body": "",
    },
    "map": {
        "file": "map.html",
        "path": "/map",
        "title": "Map | Sydney Cinema Guide",
        "description": "A map of every cinema in Sydney and what each one is showing this week.",
        "body": "map-page",
    },
    "about": {
        "file": "about.html",
        "path": "/about",
        "title": "About | Sydney Cinema Guide",
        "description": "Why Sydney Cinema Guide exists: one page for every session at every "
        "Sydney cinema.",
        "body": "",
    },
}
VIEWS = list(PAGES)
MAPLIBRE_JS = re.compile(r'const MAPLIBRE_JS = "([^"]+)";')
POSTER = re.compile(r'<img class="poster"[^>]*>')
MAPLIBRE_CSS = re.compile(r'const MAPLIBRE_CSS = "([^"]+)";')


def _sub(pattern: str, repl: str, html: str) -> str:
    new, n = re.subn(pattern, lambda _: repl, html)
    if n != 1:
        raise ValueError(f"index.html: expected one match for {pattern!r}, found {n}")
    return new


def page_for(html: str, view: str) -> str:
    """public/index.html as the page for one view."""
    page = PAGES[view]
    url = SITE + page["path"]
    html = _sub(r"<title>[^<]*</title>", f"<title>{page['title']}</title>", html)
    html = _sub(
        r'<meta name="description" content="[^"]*">',
        f'<meta name="description" content="{page["description"]}">',
        html,
    )
    html = _sub(
        r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">', html
    )
    html = _sub(
        r'<meta property="og:title" content="[^"]*">',
        f'<meta property="og:title" content="{page["title"]}">',
        html,
    )
    html = _sub(
        r'<meta property="og:description" content="[^"]*">',
        f'<meta property="og:description" content="{page["description"]}">',
        html,
    )
    html = _sub(
        r'<meta property="og:url" content="[^"]*">',
        f'<meta property="og:url" content="{url}">',
        html,
    )
    html = _sub(
        r'<body class="[^"]*" data-view="[a-z]+">',
        f'<body class="{page["body"]}" data-view="{view}">',
        html,
    )
    for name in VIEWS:
        hidden = "" if name == view else " hidden"
        html = _sub(
            rf'<div class="view" id="view-{name}"( hidden)?>',
            f'<div class="view" id="view-{name}"{hidden}>',
            html,
        )
        current = ' aria-current="page"' if name == view else ""
        html = _sub(
            rf'<a href="([^"]+)" data-view="{name}"( aria-current="page")?>',
            f'<a href="{PAGES[name]["path"]}" data-view="{name}"{current}>',
            html,
        )
    if view == "map":
        # Arriving straight at /map: the map program is asked for with the page.
        js = MAPLIBRE_JS.search(html).group(1)
        css = MAPLIBRE_CSS.search(html).group(1)
        html = _sub(
            r'(<link rel="preconnect" href="https://image.tmdb.org">)',
            f'<link rel="modulepreload" href="{js}">\n'
            f'<link rel="preload" href="{css}" as="style">\n'
            '<link rel="preconnect" href="https://image.tmdb.org">',
            html,
        )
        html = POSTER.sub(lambda m: m.group(0).replace('loading="eager"', 'loading="lazy"'), html)
    return html


def write(public: Path = PUBLIC, trimmed: bool = False) -> list[str]:
    """Write map.html and about.html from index.html; index.html is set as Showings.
    trimmed: all three without our notes, for publishing (B88)."""
    index = public / "index.html"
    html = index.read_text()
    written = []
    for view, page in PAGES.items():
        out = page_for(html, view)
        if trimmed:
            out = trim(out)
        target = public / page["file"]
        if not target.exists() or target.read_text() != out:
            target.write_text(out)
            written.append(page["file"])
    return written


if __name__ == "__main__":
    trimmed = "--trim" in sys.argv[1:]
    changed = write(trimmed=trimmed)
    note = " (notes left out)" if trimmed else ""
    print("pages written" + note + ": " + (", ".join(changed) if changed else "none changed"))
