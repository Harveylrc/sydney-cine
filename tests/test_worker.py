"""B71: the watchlist Worker (worker/src), run in node with Letterboxd stood in for.
The fixture is Harvey's own public watchlist, first page, saved with his consent."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "letterboxd_watchlist_tdore_2026-12-01.html"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

ROBOTS = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /*/by/*\n"


def node(body: str):
    """Run body (an async function body) with the Worker's modules imported."""
    script = (
        f'import * as lb from "{ROOT}/worker/src/letterboxd.js";\n'
        f'import {{ handle }} from "{ROOT}/worker/src/index.js";\n'
        f"const FIXTURE = {json.dumps(FIXTURE.read_text())};\n"
        f"const ROBOTS = {json.dumps(ROBOTS)};\n"
        """
// Letterboxd stood in for: path -> [status, body, headers]; every path asked is kept.
function site(pages) {
  const asked = [];
  const fetchImpl = async (url, init) => {
    const path = url.replace("https://letterboxd.com", "");
    asked.push([path, init.headers["User-Agent"], init.redirect]);
    const [status, body, headers] = pages[path] || [404, "<title>Not found</title>", {}];
    return new Response(body, { status, headers });
  };
  return { asked, fetchImpl };
}
function memoryCache() {
  const store = new Map();
  return { store, match: async (r) => store.get(r.url)?.clone(), put: async (r, res) => store.set(r.url, res) };
}
const ask = (query, origin = "https://sydneycinema.com") =>
  new Request("https://watchlist.sydneycinema.com/" + query, origin ? { headers: { Origin: origin } } : {});
"""
        f"console.log(JSON.stringify(await (async () => {{ {body} }})()));"
    )
    # Through standard input: the saved page is bigger than Linux allows in one
    # command-line argument (128 KB), which is how GitHub's runner first failed (B83).
    out = subprocess.run(
        ["node", "--input-type=module"], input=script, capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


def test_parses_harveys_first_page():
    parsed = node("return lb.parseWatchlist(FIXTURE);")
    assert len(parsed["films"]) == 28
    assert parsed["films"][:3] == ["japon", "silent-light", "post-tenebras-lux"]
    assert parsed["next"] is True
    # B84: where the counts come from: the foot's page links (… 43) and the
    # watchlist block's data-num-entries="1179" ("1,179 titles" in the heading).
    assert parsed["pages"] == 43 and parsed["total"] == 1179


def test_counts_from_other_pages():
    out = node(
        """return [
  lb.pageCount('<li class="paginate-page"><a href="/u/watchlist/">1</a></li><li class="paginate-current"><span>7</span></li>'),
  lb.pageCount('<div class="poster-grid"></div>'),
  lb.pageCount('<a class="next" href="/u/watchlist/page/2/">'),
  lb.filmCount('<span class="js-watchlist-count">2,040&nbsp;titles</span>'),
  lb.filmCount('<p>nothing</p>'),
];"""
    )
    assert out == [7, 1, None, 2040, None]


def test_last_page_has_no_next():
    parsed = node(
        'return lb.parseWatchlist(\'<div class="poster-grid"><li data-item-slug="a"></li></div>\');'
    )
    assert parsed == {"films": ["a"], "next": False, "pages": 1, "total": None, "isWatchlist": True}


def test_robots_rules_allow_watchlists_not_sorted_ones():
    out = node(
        "const r = lb.robotsRules(ROBOTS);"
        'return [lb.allowed(r, "/tdore/watchlist/"), lb.allowed(r, "/tdore/watchlist/page/2/"),'
        ' lb.allowed(r, "/tdore/watchlist/by/release/")];'
    )
    assert out == [True, True, False]


def test_answers_with_films_and_caches_ten_minutes():
    out = node(
        """
const { asked, fetchImpl } = site({ "/robots.txt": [200, ROBOTS, {}], "/tdore/watchlist/": [200, FIXTURE, {}] });
const cache = memoryCache();
const first = await handle(ask("?user=TDore&page=1"), { fetchImpl, cache });
const again = await handle(ask("?user=tdore&page=1"), { fetchImpl, cache });
const body = await first.json();
return { status: first.status, films: body.films.length, next: body.next, pages: body.pages, total: body.total, asked,
  cors: first.headers.get("Access-Control-Allow-Origin"), cacheControl: first.headers.get("Cache-Control"),
  kept: [...cache.store.values()][0].headers.get("Cache-Control"),
  againStatus: again.status, againFilms: (await again.json()).films.length, againCors: again.headers.get("Access-Control-Allow-Origin") };
"""
    )
    assert out["status"] == 200 and out["films"] == 28 and out["next"] is True
    assert (out["pages"], out["total"]) == (43, 1179)
    assert out["cors"] == "https://sydneycinema.com"
    # Browsers keep nothing; Cloudflare's cache keeps the answer for ten minutes.
    assert out["cacheControl"] == "no-store"
    assert out["kept"] == "public, max-age=600"
    # The second ask came from the cache: Letterboxd was asked once, with our User-Agent,
    # one page, redirects not followed.
    assert out["asked"] == [
        ["/robots.txt", "sydney-cine/0.1 (+contact in README)", "manual"],
        ["/tdore/watchlist/", "sydney-cine/0.1 (+contact in README)", "manual"],
    ]
    assert (out["againStatus"], out["againFilms"], out["againCors"]) == (
        200,
        28,
        "https://sydneycinema.com",
    )


def test_page_two_address():
    out = node(
        """
const { asked, fetchImpl } = site({ "/robots.txt": [200, ROBOTS, {}], "/tdore/watchlist/page/2/": [200, FIXTURE, {}] });
await handle(ask("?user=tdore&page=2"), { fetchImpl, cache: memoryCache() });
return asked.map((a) => a[0]);
"""
    )
    assert out == ["/robots.txt", "/tdore/watchlist/page/2/"]


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "https://example.com",
        "http://sydneycinema.com",
        "https://sydneycinema.com.evil.io",
        "https://e2270a10.sydneycinema.pages.dev",  # a branch preview
        "https://sydneycinema.pages.dev.evil.io",
    ],
)
def test_only_sydneycinema_com(origin):
    out = node(
        f"""
const {{ asked, fetchImpl }} = site({{}});
const r = await handle(ask("?user=tdore", {json.dumps(origin)}), {{ fetchImpl, cache: memoryCache() }});
return [r.status, asked.length];
"""
    )
    assert out == [403, 0]


@pytest.mark.parametrize(
    "query", ["?user=", "?user=a/b", "?user=tdore&page=0", "?user=tdore&page=x"]
)
def test_bad_requests_ask_nothing(query):
    out = node(
        f"""
const {{ asked, fetchImpl }} = site({{}});
const r = await handle(ask({json.dumps(query)}), {{ fetchImpl, cache: memoryCache() }});
return [r.status, (await r.json()).error, asked.length];
"""
    )
    assert out == [400, "bad-request", 0]


@pytest.mark.parametrize(
    "page",
    [
        [403, "Forbidden", {}],
        [429, "Slow down", {}],
        [200, "<title>Just a moment...</title>", {}],
        [200, "<title>x</title>", {"cf-mitigated": "challenge"}],
    ],
)
def test_refused_is_said_and_not_cached_or_retried(page):
    out = node(
        f"""
const {{ asked, fetchImpl }} = site({{ "/robots.txt": [200, ROBOTS, {{}}], "/tdore/watchlist/": {json.dumps(page)} }});
const cache = memoryCache();
const r = await handle(ask("?user=tdore"), {{ fetchImpl, cache }});
return [r.status, (await r.json()).error, asked.length, cache.store.size];
"""
    )
    assert out == [503, "refused", 2, 0]


def test_robots_disallow_is_respected():
    out = node(
        """
const { asked, fetchImpl } = site({ "/robots.txt": [200, "User-agent: *\\nDisallow: /tdore/\\n", {}] });
const r = await handle(ask("?user=tdore"), { fetchImpl, cache: memoryCache() });
return [r.status, (await r.json()).error, asked.map((a) => a[0])];
"""
    )
    assert out == [503, "refused", ["/robots.txt"]]


def test_unknown_member():
    out = node(
        """
const { fetchImpl } = site({ "/robots.txt": [200, ROBOTS, {}] });
const r = await handle(ask("?user=nobody_here"), { fetchImpl, cache: memoryCache() });
return [r.status, (await r.json()).error];
"""
    )
    assert out == [404, "not-found"]


def test_worker_logs_nothing():
    for f in (ROOT / "worker" / "src").glob("*.js"):
        assert "console." not in f.read_text(), f
    assert "enabled = false" in (ROOT / "worker" / "wrangler.toml").read_text()


def test_cloudflare_pages_address_is_let_in():
    """B79: the Cloudflare Pages copy of the site may use the watchlist too."""
    out = node(
        """
const { fetchImpl } = site({ "/robots.txt": [200, ROBOTS, {}], "/tdore/watchlist/": [200, FIXTURE, {}] });
const r = await handle(ask("?user=tdore", "https://sydneycinema.pages.dev"), { fetchImpl, cache: memoryCache() });
return [r.status, r.headers.get("Access-Control-Allow-Origin")];
"""
    )
    assert out == [200, "https://sydneycinema.pages.dev"]
