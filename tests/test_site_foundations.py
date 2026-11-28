"""B43: v3 foundations. Tokens live only in site.css :root; three preview pages share the header."""

import hashlib
import re
from pathlib import Path

import pytest

PUBLIC = Path(__file__).resolve().parent.parent / "public"
CSS = (PUBLIC / "site.css").read_text()
PAGES = {
    "about": ("page-surface", "Sydney Cinema Guide"),
    "showings": ("page-surface", "Showings · Sydney Cinema Guide"),
    "map": ("page-surface", "Map · Sydney Cinema Guide"),
    "v3": ("page-surface", "Sydney Cinema Guide"),  # B62: the one page, opens on About
}

COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
FONT_DECL = re.compile(r"font-family\s*:\s*([^;]+);")


def _root_block(css: str) -> str:
    m = re.search(r":root\s*\{(.*?)\n\}", css, re.S)
    assert m, "site.css has no :root block"
    return m.group(1)


def _outside_root(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r":root\s*\{.*?\n\}", "", css, count=1, flags=re.S)
    # @font-face names the family; that is the font's definition, not a use.
    css = re.sub(r"@font-face\s*\{.*?\}", "", css, flags=re.S)
    return css


def test_tokens_defined():
    root = _root_block(CSS)
    for name, value in {
        "--ink": "#181d16",
        "--ink-62": "rgba(24, 29, 22, 0.62)",
        "--line": "rgba(24, 29, 22, 0.13)",
        "--outline": "rgba(24, 29, 22, 0.08)",
        "--surface": "#f5f5f4",
        "--white": "#ffffff",
        "--blue": "#3f8ef7",
        "--yellow": "#f8d748",
    }.items():
        assert re.search(rf"{name}:\s*{re.escape(value)};", root, re.I), name


def test_no_colour_or_font_outside_variables():
    rest = _outside_root(CSS)
    assert not COLOUR.findall(rest)
    for value in FONT_DECL.findall(rest):
        assert value.strip().startswith("var(") or value.strip() == "inherit", value


@pytest.mark.parametrize("page", PAGES)
def test_page_has_no_inline_colour_or_font(page):
    html = (PUBLIC / page / "index.html").read_text()
    assert not COLOUR.findall(html)
    assert "font-family" not in html
    assert "style=" not in html and "<style" not in html


@pytest.mark.parametrize("page", PAGES)
def test_page_header_and_meta(page):
    body_class, title = PAGES[page]
    html = (PUBLIC / page / "index.html").read_text()
    assert '<meta name="robots" content="noindex">' in html
    assert f"<title>{title}</title>" in html
    assert re.search(rf'<body class="{body_class}( [\w-]+)*"( data-view="\w+")?>', html)
    # The link carries a fingerprint of site.css, so a phone that saved an older copy
    # fetches the new one (GitHub Pages lets browsers reuse files for 10 minutes).
    # After editing site.css, set ?v= on every page to the first 8 hex of its md5.
    v = hashlib.md5((PUBLIC / "site.css").read_bytes()).hexdigest()[:8]
    assert f'<link rel="stylesheet" href="/site.css?v={v}">' in html
    links = re.findall(r'<a href="([^"]+)"([^>]*)>(\w+)</a>', html)
    if page == "v3":  # one page: the header swaps views (B62)
        assert [(h, t) for h, _, t in links] == [
            ("#about", "About"),
            ("#showings", "Showings"),
            ("#map", "Map"),
        ]
        assert [h for h, attrs, _ in links if 'aria-current="page"' in attrs] == ["#about"]
        return
    assert [(h, t) for h, _, t in links] == [
        ("/about/", "About"),
        ("/showings/", "Showings"),
        ("/map/", "Map"),
    ]
    current = [h for h, attrs, _ in links if 'aria-current="page"' in attrs]
    assert current == [f"/{page}/"]


def test_fonts_present():
    fonts = PUBLIC / "fonts"
    for subset in ("latin", "latin-ext", "vietnamese"):
        f = fonts / f"inter-400-{subset}.woff2"
        assert f.read_bytes()[:4] == b"wOF2", f
        assert f"/fonts/inter-400-{subset}.woff2" in CSS
    assert "SIL Open Font License" in (fonts / "LICENSE.txt").read_text()
    assert CSS.count("font-display: swap") == 3


def test_showings_has_no_released_filter_or_chips():
    """B47: the Released from/to filter and the filter chips are gone."""
    html = (PUBLIC / "v3" / "index.html").read_text()
    assert "Released" not in html
    assert "chip" not in html.lower()


def test_about_copy_is_word_for_word_from_decisions():
    """B49: the three About paragraphs equal DECISIONS v3 (4) (a)–(c) exactly."""
    decisions = (PUBLIC.parent / "DECISIONS.md").read_text()
    entry = next(line for line in decisions.splitlines() if "v3 (4) About and favicon" in line)
    copy = re.findall(r'\(([abc])\) "([^"]+)"', entry)
    assert [k for k, _ in copy] == ["a", "b", "c"]
    html = (PUBLIC / "v3" / "index.html").read_text()
    paragraphs = re.findall(r"<p>([^<]+)</p>", html)
    assert paragraphs == [text for _, text in copy]
    assert 'href="#showings">See showings' in html
    assert 'href="#map">Open the map' in html
    assert "Updated every night at 3 am, Sydney time" in html


def test_favicon_is_the_yellow_dot_on_every_page():
    """B50: favicon.svg is a #F8D748 circle, half the square, on #F5F5F4; the three
    PNGs (renders of it) are linked with ?v=6 on every page, the old home page too."""
    import struct

    svg = (PUBLIC / "favicon.svg").read_text()
    assert '<rect width="512" height="512" fill="#F5F5F4"/>' in svg
    assert '<circle cx="256" cy="256" r="128" fill="#F8D748"/>' in svg
    for n in (32, 180, 512):
        png = (PUBLIC / f"favicon-{n}.png").read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", png[16:24]) == (n, n)
    for page in [PUBLIC / "index.html", *(PUBLIC / p / "index.html" for p in PAGES)]:
        html = page.read_text()
        assert html.count("png?v=6") == 3, page
        assert "png?v=5" not in html
