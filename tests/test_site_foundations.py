"""B43, B56, B92: the look's foundations. Tokens live only in site.css :root; one page,
public/index.html, with three views under one header."""

import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"
CSS = (PUBLIC / "site.css").read_text()
PAGE = PUBLIC / "index.html"  # B56: the one page; opens on Showings (B66)
HTML_WITH_CSS = PAGE.read_text()
# B74: site.css travels inside the page; the page's own markup and script are the rest.
STYLE_BLOCK = re.compile(r'<style id="site-css">\n(.*?)</style>', re.DOTALL)
HTML = STYLE_BLOCK.sub("", HTML_WITH_CSS)

COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
FONT_DECL = re.compile(r"font-family\s*:\s*([^;]+);")


def _root_block(css: str) -> str:
    m = re.search(r":root\s*\{(.*?)\n\}", css, re.S)
    assert m, "site.css has no :root block"
    return m.group(1)


def _outside_root(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r":root\s*\{.*?\n\}", "", css, count=1, flags=re.S)
    # B93: the one list of dark colours, right after it.
    css = re.sub(rf"{DARK}\s*:root\s*\{{.*?\n  \}}", "", css, count=1, flags=re.S)
    return css


DARK = r"@media \(prefers-color-scheme: dark\) \{"
TOKEN = re.compile(r"^\s*(--[\w-]+):\s*([^;]+);[ \t]*(/\*.*?\*/)?", re.M | re.S)


def _dark_block(css: str) -> str:
    m = re.search(rf"{DARK}\s*:root\s*\{{(.*?)\n  \}}", css, re.S)
    assert m, "site.css has no list of dark colours"
    return m.group(1)


def test_every_colour_has_its_dark_value():
    """B93: a colour in the light list has a dark value, or its note says "same in
    dark"; the dark list has colours only, all of them in the light list."""
    light = {n: (v, note) for n, v, note in TOKEN.findall(_root_block(CSS)) if COLOUR.search(v)}
    dark = {n: v for n, v, _ in TOKEN.findall(_dark_block(CSS))}
    assert len(light) == 17
    for name, (_, note) in light.items():
        assert (name in dark) != ("same in dark" in note), name
    assert set(dark) <= set(light)
    assert len(re.findall(DARK, CSS)) == 1


def test_dark_values_are_the_briefs():
    ink = "rgba(236, 236, 234, {})".format
    assert {n: v for n, v, _ in TOKEN.findall(_dark_block(CSS))} == {
        "--page": "#10120f",
        "--box": "#191b18",
        "--ink": "#ececea",
        "--ink-62": ink("0.62"),
        "--ink-30": ink("0.3"),
        "--line": ink("0.15"),
        "--field-line": ink("0.12"),
        "--card-line": ink("0.12"),
        "--dim": "rgba(0, 0, 0, 0.5)",
        "--map-land": "#10120f",
        "--map-sea": "#191b18",
        "--map-road-10": "#262825",
        "--map-road-5": "#1b1d1a",
        "--map-region": ink("0.3"),
        "--shadow": f"0 0 0 1px {ink('0.12')}, 0 8px 32px rgba(0, 0, 0, 0.5)",
    }


def test_no_page_is_written_with_a_poster_marked_failed():
    """B93: posters can't load while the lists are written in; marked, they would stay
    blank in dark mode."""
    from scripts.stamp_films import unmarked

    assert unmarked('<img class="poster failed" src="a">') == '<img class="poster" src="a">'
    for script in ("stamp_films.py", "pages.py"):
        text = (PUBLIC.parent / "scripts" / script).read_text()
        assert "unmarked(" in text.replace("def unmarked(", ""), script


def test_the_map_repaints_every_layer():
    """B93: each layer with a colour is repainted when the device turns light or dark."""
    layers = re.search(r"\n      layers: \[(.*?)\n      \],", HTML, re.S).group(1)
    ids = set(re.findall(r'\bid: "(\w+)"|road\("(\w+)"', layers))
    repaint = re.search(r"function repaint\(\) \{(.*?)\n    \}", HTML, re.S).group(1)
    names = {a or b for a, b in ids}
    assert names == {"sea", "land", "water", "minor", "through", "main"}
    for name in names:
        assert f'"{name}"' in repaint, name


def test_pages_tell_the_browser_they_can_be_dark():
    """B93: dark before anything is painted; the bar around the page takes --page, copied
    by `make stamp`; light has no such tag, as before."""
    for name in ("index.html", "map.html", "about.html", "404.html", "maps.html", "showings.html"):
        head = (PUBLIC / name).read_text().split("</head>")[0]
        scheme = '<meta name="color-scheme" content="light dark">'
        assert scheme in head and head.index(scheme) < head.index("<script>"), name
        if name not in ("maps.html", "showings.html"):
            assert re.findall(r'<meta name="theme-color"[^>]*>', head) == [
                '<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#10120f">'
            ], f"{name}: run `make stamp`"


def test_tokens_defined():
    root = _root_block(CSS)
    for name, value in {
        "--ink": "#181d16",
        "--ink-62": "rgba(24, 29, 22, 0.62)",
        "--line": "rgba(24, 29, 22, 0.13)",
        "--card-line": "rgba(24, 29, 22, 0.08)",
        "--field-line": "rgba(24, 29, 22, 0.1)",
        "--page": "#fcfcfb",
        "--box": "#f3f3f1",
        "--map-land": "#fcfcfb",
        "--map-sea": "#f3f3f1",
        "--blue": "#3f8ef7",
        "--yellow": "#f8d748",
    }.items():
        assert re.search(rf"{name}:\s*{re.escape(value)};", root, re.I), name


def test_no_colour_or_font_outside_variables():
    rest = _outside_root(CSS)
    assert not COLOUR.findall(rest)
    for value in FONT_DECL.findall(rest):
        assert value.strip().startswith("var(") or value.strip() == "inherit", value


def test_page_has_no_inline_colour_or_font():
    # B93: but for the dark theme-color, which `make stamp` copies from site.css
    page = re.sub(r'<meta name="theme-color"[^>]*>', "", HTML)
    assert not COLOUR.findall(page)
    assert "font-family" not in HTML
    assert "style=" not in HTML and "<style" not in HTML


def test_page_header_and_meta():
    assert "noindex" not in HTML  # B56: the site is live
    # B66: the site opens on Showings; tab titles use a bar.
    assert "<title>Showings | Sydney Cinema Guide</title>" in HTML
    assert '<body class="" data-view="showings">' in HTML
    assert '<div class="view" id="view-showings">' in HTML
    assert '<div class="view" id="view-about" hidden>' in HTML
    assert '<div class="view" id="view-map" hidden>' in HTML
    for view in ("Showings", "Map", "About"):
        assert f'"{view} | Sydney Cinema Guide"' in HTML, view
    assert " · Sydney Cinema Guide" not in HTML
    # B74: the styles are inside the page, exactly as site.css has them (after
    # editing site.css, run `make stamp`); no stylesheet is fetched before first paint.
    blocks = STYLE_BLOCK.findall(HTML_WITH_CSS)
    assert blocks == [CSS], "run `make stamp`: the page's copy of site.css is out of date"
    head = HTML_WITH_CSS[: HTML_WITH_CSS.index("</head>")]
    assert '<style id="site-css">' in head
    assert 'rel="stylesheet"' not in HTML_WITH_CSS
    links = re.findall(r'<a href="([^"]+)"([^>]*)>(\w+)</a>', HTML)
    # B86: each view has its own address.
    assert [(h, t) for h, _, t in links] == [
        ("/", "Showings"),
        ("/map", "Map"),
        ("/about", "About"),
    ]
    assert [h for h, attrs, _ in links if 'aria-current="page"' in attrs] == ["/"]


def test_description_and_sharing_tags():
    assert re.search(r'<meta name="description" content="[^"]{60,}">', HTML)
    assert '<link rel="canonical" href="https://sydneycinema.com/">' in HTML
    for prop in ("og:title", "og:description", "og:url", "og:image", "og:type"):
        assert f'<meta property="{prop}" content="' in HTML, prop
    assert '<meta property="og:url" content="https://sydneycinema.com/">' in HTML
    assert '<meta property="og:title" content="Showings | Sydney Cinema Guide">' in HTML


def test_switch_over_left_nothing_behind():
    """B56: only the one page (written out per address, B86, plus forwarding and 404
    pages); no navy or gold value and no deleted file referred to."""
    assert sorted(p.relative_to(PUBLIC).as_posix() for p in PUBLIC.rglob("*.html")) == [
        "404.html",
        "about.html",
        "index.html",
        "map.html",
        "maps.html",
        "showings.html",
    ]
    navy_gold = re.compile(
        r"181d3b|131934|0e1227|f2eaf1|cad0e5|4d5884|e8b86d|f3cd8c|9aa3c7|c99a52|a87b3f|0e2245",
        re.I,
    )
    for f in PUBLIC.rglob("*"):
        if f.suffix in {".html", ".css", ".svg", ".js", ".json"} and "vendor" not in f.parts:
            text = f.read_text(errors="ignore")
            assert not navy_gold.search(text), f
            for gone in ("regions-map.svg", "logo-s.svg", "/v3/", "/showings/", "/about/"):
                assert gone not in text, (f, gone)


def test_nothing_of_the_old_look_is_left():
    """B92: the system font only, no font file; no pure white or the old grey; three
    type sizes; no leftovers of the old header, the day tabs' dot or the Updated line."""
    assert not (PUBLIC / "fonts").exists()
    pages = [PUBLIC / name for name in ("site.css", "index.html", "404.html")]
    for page in pages:
        text = page.read_text()
        for old in ("@font-face", ".woff", "/fonts/", "#ffffff", "#fff;", "#f5f5f4", "nav-link"):
            assert old not in text.lower(), (page.name, old)
        assert not re.search(r"\bInter\b(?! West)", text), page.name
    assert re.findall(r"--(?:large|text|small): (\d+)px", CSS) == ["18", "16", "14"]
    assert set(re.findall(r"font-size: ([^;]+);", CSS)) == {
        "var(--large)", "var(--text)", "var(--small)"
    }  # fmt: skip
    assert "font-weight: var(--weight)" in CSS and "--weight: 400;" in CSS
    for gone in ("dotted", "isPartial", "PLANNED_AHEAD", "Updated every night at"):
        assert gone not in HTML, gone


def test_every_style_is_used():
    """B92: every class and id in site.css is in the page's markup or script."""
    css = re.sub(r"/\*.*?\*/", "", _outside_root(CSS), flags=re.S)
    selectors = " ".join(re.findall(r"([^{}]+)\{", css))
    used = HTML + (PUBLIC / "404.html").read_text()
    for name in sorted(set(re.findall(r"[.#]([a-z][a-z-]+)", selectors))):
        assert re.search(rf"(?<![\w-]){name}(?![\w-])", used), name


def test_header_is_the_same_on_the_missing_page():
    """B92: `make stamp` copies the header into 404.html; its wordmark is Harvey's
    drawing, exactly."""
    from scripts.stamp import HEADER, header

    missing = (PUBLIC / "404.html").read_text()
    assert HEADER.findall(missing) == [header(HTML_WITH_CSS)], "run `make stamp`"
    assert "aria-current=" not in HEADER.search(missing).group(0).split("<script>")[0]
    drawing = (PUBLIC.parent / "design" / "v10" / "wordmark.svg").read_text()
    shape = re.search(r' d="([^"]+)"', drawing).group(1)
    assert HTML.count(f' d="{shape}"') == 1


def test_showings_has_no_released_filter_or_chips():
    """B47: the Released from/to filter and the filter chips are gone."""
    html = HTML
    assert "Released" not in html
    assert "chip" not in html.lower()


def test_about_copy_is_word_for_word_from_the_brief():
    """B49, B92: the About paragraphs equal the brief's (DECISIONS v4) exactly."""
    brief = (PUBLIC.parent / "design" / "v10" / "BRIEF.md").read_text()
    copy = re.findall(r"^> (.+)$", brief[brief.index("**9. About.**") :], re.M)[:3]
    assert len(copy) == 3
    html = HTML
    paragraphs = re.findall(r"<p>([^<]+)</p>", html)
    assert paragraphs == copy
    # B66: the two buttons are gone; the header does their job.
    assert "See showings" not in html and "Open the map" not in html
    assert "about-link" not in html and "about-link" not in CSS


def png_pixels(data: bytes) -> tuple[int, list[bytes]]:
    """Width and RGB(A) rows of an 8-bit, non-interlaced PNG, with the standard
    library only (enough for the favicon renders)."""
    import struct
    import zlib

    pos, idat, width, channels = 8, b"", 0, 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            width, _, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and interlace == 0 and colour in (2, 6)
            channels = 3 if colour == 2 else 4
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw, stride, rows, prev = zlib.decompress(idat), width * channels, [], bytes(width * channels)
    for r in range(len(raw) // (stride + 1)):
        kind, line = (
            raw[r * (stride + 1)],
            bytearray(raw[r * (stride + 1) + 1 : (r + 1) * (stride + 1)]),
        )
        for x in range(stride):
            a = line[x - channels] if x >= channels else 0
            b, c = prev[x], prev[x - channels] if x >= channels else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    return channels, rows


def test_favicon_is_the_projected_screen():
    """B65, B90 (DECISIONS v3 (14)): favicon.svg is design/v3/favicon-screen.svg
    exactly, a white #FFFFFF screen at an angle on a #F8D748 square; the three PNGs are
    renders of it, linked with ?v=8."""
    import struct

    svg = (PUBLIC / "favicon.svg").read_bytes()
    assert svg == (PUBLIC.parent / "design" / "v3" / "favicon-screen.svg").read_bytes()
    assert svg == (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        b'<rect width="32" height="32" fill="#F8D748"/>'
        b'<path d="M4 12Q16 5.8 28 2L28 29Q16 28.1 4 24Z" fill="#FFFFFF"/></svg>'
    )
    yellow, white = (0xF8, 0xD7, 0x48), (0xFF, 0xFF, 0xFF)
    # Points in the SVG's 32-unit square, and the colour each must be (the B65 probes:
    # yellow where it was grey, white where it was yellow).
    probes = {
        (0.5, 0.5): yellow, (16, 16): white, (5, 10): yellow, (27.5, 3): white, (30, 16): yellow
    }  # fmt: skip
    for n in (32, 180, 512):
        png = (PUBLIC / f"favicon-{n}.png").read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", png[16:24]) == (n, n)
        channels, rows = png_pixels(png)
        for (x, y), colour in probes.items():
            px, py = min(n - 1, int(x * n / 32)), min(n - 1, int(y * n / 32))
            assert tuple(rows[py][px * channels : px * channels + 3]) == colour, (n, x, y)
    assert HTML.count("png?v=8") == 3
    assert "png?v=7" not in HTML
    for n in (32, 180, 512):
        assert (PUBLIC / f"favicon-{n}.png").stat().st_size < 6000
    instagram = PUBLIC.parent / "design" / "social" / "instagram-profile.svg"
    assert instagram.read_bytes() == (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        b'<rect width="32" height="32" fill="#F8D748"/>'
        b'<path d="M7.36 13.48Q16 9.02 24.64 6.28L24.64 25.72Q16 25.07 7.36 22.12Z" '
        b'fill="#FFFFFF"/></svg>'
    )
    for page in PUBLIC.rglob("*.html"):
        assert "instagram" not in page.read_text(), page


def test_filters_fields_and_drop_downs():
    """B67: no built-in pickers left; every drop-down is the one form. B68: the
    fields run two to a row on phones (Film | Director, Cinema | Date, Region | Rating),
    and Region is a drop-down there."""
    assert "<select" not in HTML
    form = HTML[HTML.index('<form id="filters"') : HTML.index("</form>")]
    ids = re.findall(r'<(?:input|button) [^>]*id="(f-[a-z-]+)"', form)
    # Phones: Film | Director, Cinema | Date, Region | Rating (Type removed 2026-12-01).
    assert ids[:5] == [
        "f-film",
        "f-director",
        "f-cinema",
        "f-day",
        "f-region-pick",
    ]
    assert "f-type" not in HTML and "Any type" not in HTML  # Type removed (Harvey, 2026-12-01)
    # Rating is five stars, not a drop-down (Harvey, 2026-12-01).
    assert 'class="stars" id="f-rating" role="slider"' in HTML and "rating-menu" not in HTML
    assert HTML.count('<svg class="star"') == 5
    for menu in ("day-menu", "region-menu"):
        assert f'class="menu menu-fixed" id="{menu}" role="menu"' in HTML, menu
    assert 'id="day-menu" role="menu" aria-label="Date" aria-multiselectable="true"' in HTML
    assert '.menu [role^="menuitem"] + ' not in CSS  # no lines between options


def test_data_asked_for_first_and_once():
    """B74: data.json (and films.json) are requested by the first script in the page,
    before the styles, and nowhere else, so neither is ever downloaded twice."""
    head = HTML_WITH_CSS[: HTML_WITH_CSS.index("</head>")]
    first_script = head.index("<script>")
    assert first_script < head.index("<title>") < head.index('<style id="site-css">')
    assert head.index('fetch("/data.json"') < head.index("</script>")
    for name in ("data.json", "films.json"):
        assert HTML_WITH_CSS.count(f'fetch("/{name}"') == 1, name
        assert f'rel="preload" href="/{name}"' not in HTML_WITH_CSS, name


def test_tmdb_connection_opened_early_and_posters_sized():
    """B74: preconnect to TMDB's image server; posters pick w92/w154/w185 by screen."""
    head = HTML_WITH_CSS[: HTML_WITH_CSS.index("</head>")]
    assert '<link rel="preconnect" href="https://image.tmdb.org">' in head
    for width in ("w92", "w154", "w185"):
        assert f'"{width} {width[1:]}w"' in HTML, width
    assert 'sizes: "60px"' in HTML and 'width: "60"' in HTML and 'height: "90"' in HTML
    assert 'attrs.fetchpriority = "high"' in HTML
