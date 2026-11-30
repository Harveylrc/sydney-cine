"""`make stamp`: copy public/site.css into public/index.html (B74).

The styles travel inside the page, so nothing has to be fetched before the first
paint. site.css stays the one file to edit; this copies it, as written, between
<style id="site-css"> and </style>. tests/test_site_foundations.py checks the copy
is current.
"""

import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
BLOCK = re.compile(r'(<style id="site-css">\n).*?(</style>)', re.DOTALL)


def stamp(public: Path = PUBLIC) -> int:
    css = (public / "site.css").read_text()
    page = public / "index.html"
    html = page.read_text()
    new, n = BLOCK.subn(lambda m: m.group(1) + css + m.group(2), html)
    if n != 1:
        raise SystemExit('index.html needs exactly one <style id="site-css"> block')
    page.write_text(new)
    return len(css)


if __name__ == "__main__":
    print(f"site.css copied into index.html ({stamp()} characters)")
