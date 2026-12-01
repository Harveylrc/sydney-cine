# sydney-cine

Sydney Cinema Guide (https://sydneycinema.com/): every session at Sydney's cinemas,
chains and independents alike, on one page, enriched with year, director and ratings
from TMDB, so you can search by film, director, cinema, region, type and date instead of
visiting every cinema's site. The scrapers identify themselves as `sydney-cine/0.1`,
make at most one request per second per site, respect robots.txt, and never touch
ticket-purchase pages. If you run a cinema and want your listings handled differently
or removed, contact harveylrc@proton.me.

## The page

One static page, `public/index.html`, with three views under one header:
**Showings** (the filterable list, with each film's sessions by day; the site opens
here), **Map** (a dot per cinema; tap one for what it is showing in the next 7 days) and
**About**. Each view has its own address (B86; DECISIONS v3.3): `/` is Showings, `/map`
the Map, `/about` About. The header swaps the view without loading a page and puts its
address in the bar, so Refresh, Back, bookmarks and shared links all work. Because
GitHub Pages serves only files, `make stamp` (and the Publish and nightly jobs) write
the page out again as `public/map.html` and `public/about.html` with `scripts/views.py`:
the same page, with its own title, description and sharing tags and its own view shown
first. Never edit those two by hand. Other spellings forward to the true address:
`/maps` and `/showings` (tiny pages, `maps.html` and `showings.html`), `/#map`,
`/#maps`, `/#about`, `/#showings` (in the page), and `/map/` or `/about/` (from
`404.html`). Film and cinema links are unchanged: `/#film=<id>`, `/#cinema=<slug>` or
`/#cinema=<slug>&film=<id>` open Showings at `/`. `public/sitemap.xml` lists the three
addresses. Plain JavaScript, no framework; it reads `data.json` once.

What the page remembers (B87): on the device (localStorage), films per page and the
Letterboxd connection; until the tab is closed (sessionStorage, `sydney-cine.list`),
View, Sort, every filter and each view's page; never the view itself (the address
decides), scroll or the map's position. The rule is `restoreList()` in the page's
memory block, tested by `tests/test_memory.py`.

- `public/site.css`: the one stylesheet; every colour and size is a variable in
  `:root`. After editing it run `make stamp`, which copies it into the page (B74) and writes
  on the page's link so phones fetch the new copy.
- `public/fonts/`: Inter, served from the site.
- Map: MapLibre GL JS and the PMTiles reader in `public/vendor/`, and one map file
  of OpenStreetMap data, `map/sydney.pmtiles` (outside `public/`), cut by `scripts/build_map` and then into small tile files under `public/map-data/tiles/<build id>/` by `scripts/cut_tiles.py` (B77)
  (run by hand). They load only when the Map is first opened. Region names on the
  map are in `public/map-data/labels.json`.
- `public/data.json` (sessions, films, cinemas), `films.json` (posters and running
  times, loaded when a film is opened) and `directors.json` (Director suggestions)
  are written by the nightly job.

## How it runs

Every night at 03:00 Sydney time a GitHub Actions job (`.github/workflows/nightly.yml`)
scrapes each cinema, matches the films on TMDB (asking Claude when the rules are
unsure), writes `public/data.json` (and `films.json`, the posters and running times a film row loads when first opened) and publishes `public/` to GitHub Pages at
https://sydneycinema.com/ (the old https://harveylrc.github.io/sydney-cine/ address
redirects there). It reads the published `data.json` first so
"new this week" dates carry over, and keeps its TMDB lookup cache between runs.
On the 1st of each month it also rebuilds `directors.json`, the ~2,000 directors the
Director field suggests (`python -m scripts.build_directors`, about 10 minutes).
"Run workflow" on the repository's Actions tab runs it immediately.

It needs two repository secrets, `TMDB_API_KEY` and `ANTHROPIC_API_KEY` (Settings →
Secrets and variables → Actions), and Settings → Pages → Source set to "GitHub
Actions", with Custom domain `sydneycinema.com` and Enforce HTTPS ticked (`public/CNAME`
records the domain, but GitHub only reads it for sites it builds itself, so the
Settings entry is what counts). DNS for the domain (at Cloudflare): A records for
`sydneycinema.com` to 185.199.108.153, 185.199.109.153, 185.199.110.153 and
185.199.111.153, and a CNAME for `www` to `harveylrc.github.io`, all "DNS only".
Reading's API answers Australian addresses only, so the nightly job (in the US)
uses `cache/reading-latest.json`, a saved copy refreshed from an Australian
connection with `make reading-refresh` about once a week (it commits and pushes
the file); a copy over 8 days old is ignored and Reading shows nothing.
Locally, the same keys go in `.env` (see `.env.example`); `make check` runs
the linter and tests, and `python export.py` builds `public/data.json`.

## The watchlist helper (worker/)

One small Cloudflare Worker at `watchlist.sydneycinema.com` reads one page of a
member's public Letterboxd watchlist for the site (B71). It keeps nothing and
logs nothing. To change it: edit `worker/src/`, run `make check`, then
`cd worker && npx wrangler deploy` (signed in once with `npx wrangler login`).

## Publishing

Two GitHub Actions workflows put `public/` live. **Nightly** scrapes every cinema,
writes the data and publishes. **Publish** (B83) publishes a change to the page in a
couple of minutes without scraping: it runs by itself on every push to main that
touches `public/`, `scripts/` or the workflows, takes the data files from the live
site as they are, and stamps the page. They share one queue, so they never publish
at once. Run Nightly by hand only when a change affects the data.
