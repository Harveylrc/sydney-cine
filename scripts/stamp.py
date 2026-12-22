"""`make stamp`: copy public/site.css into public/index.html (B74).

The styles travel inside the page, so nothing has to be fetched before the first
paint. site.css stays the one file to edit; this copies it, as written, between
<style id="site-css"> and </style>. tests/test_site_foundations.py checks the copy
is current.

The header (wordmark, links, phone menu, icons) is also copied, between header:start
and header:end, into public/404.html, the one page that is not index.html written out;
there no page is the current one.
"""

import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
HEADER = re.compile(r"<!-- header:start.*?<!-- header:end -->", re.DOTALL)
BLOCK = re.compile(r'(<style id="site-css">\n).*?(</style>)', re.DOTALL)


def stamp(public: Path = PUBLIC) -> int:
    css = (public / "site.css").read_text()
    page = public / "index.html"
    html = page.read_text()
    new, n = BLOCK.subn(lambda m: m.group(1) + css + m.group(2), html)
    if n != 1:
        raise SystemExit('index.html needs exactly one <style id="site-css"> block')
    page.write_text(new)
    missing = public / "404.html"
    if missing.exists():
        missing.write_text(HEADER.sub(lambda _: header(new), missing.read_text()))
    return len(css)


def header(html: str) -> str:
    """The page's header as 404.html carries it."""
    return HEADER.search(html).group(0).replace(' aria-current="page"', "")


if __name__ == "__main__":
    print(f"site.css copied into index.html ({stamp()} characters)")
