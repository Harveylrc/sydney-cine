"""`make stamp`: copy public/site.css into public/index.html (B74).

The styles travel inside the page, so nothing has to be fetched before the first
paint. site.css stays the one file to edit; this copies it, as written, between
<style id="site-css"> and </style>. tests/test_site_foundations.py checks the copy
is current.

The header (wordmark, links, phone menu, icons) is also copied, between header:start
and header:end, into public/404.html, the one page that is not index.html written out;
there no page is the current one.

The dark --page colour is copied into both pages' theme-color, the bar a phone's
browser draws around the page (B93), so site.css stays the one list of colours.
"""

import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
HEADER = re.compile(r"<!-- header:start.*?<!-- header:end -->", re.DOTALL)
BLOCK = re.compile(r'(<style id="site-css">\n).*?(</style>)', re.DOTALL)


THEME = re.compile(r'(<meta name="theme-color" media="[^"]*dark[^"]*" content=")[^"]*(">)')


def dark_page(css: str) -> str:
    """--page in site.css's list of dark colours."""
    dark = css[css.index("@media (prefers-color-scheme: dark)") :]
    return re.search(r"--page: ([^;]+);", dark).group(1)


def with_theme(html: str, css: str) -> str:
    new, n = THEME.subn(lambda m: m.group(1) + dark_page(css) + m.group(2), html)
    if n != 1:
        raise SystemExit("a page needs exactly one dark theme-color tag")
    return new


def stamp(public: Path = PUBLIC) -> int:
    css = (public / "site.css").read_text()
    page = public / "index.html"
    html = page.read_text()
    new, n = BLOCK.subn(lambda m: m.group(1) + css + m.group(2), html)
    if n != 1:
        raise SystemExit('index.html needs exactly one <style id="site-css"> block')
    new = with_theme(new, css)
    page.write_text(new)
    missing = public / "404.html"
    if missing.exists():
        text = HEADER.sub(lambda _: header(new), missing.read_text())
        missing.write_text(with_theme(text, css))
    return len(css)


def header(html: str) -> str:
    """The page's header as 404.html carries it."""
    return HEADER.search(html).group(0).replace(' aria-current="page"', "")


if __name__ == "__main__":
    print(f"site.css copied into index.html ({stamp()} characters)")
