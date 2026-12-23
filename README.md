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

Every cinema and every film now showing also has its own address (B91):
`/cinema/<slug>` (the slug in `venues.yaml`) and `/film/<title-and-year>` (made by
`slugs.py`, kept from night to night). Each is the same page in that state: a
cinema's page is Showings with that cinema in Filters, a film's page Showings with
that film in Filters and its row open. They are written at publish time by
`python -m scripts.pages` (into `public/cinema/` and `public/film/`, not kept in the
repository), together with `sitemap.xml`; `public/robots.txt` points search engines
to it. To see them locally: `make stamp`, put a `data.json` and `films.json` in
`public/`, run `python -m scripts.stamp_films` and `python -m scripts.pages`.

The page is full of notes that explain it to us (comments). Visitors don't get them:
the last step of the Publish and nightly jobs, `python -m scripts.views --trim`, leaves
them out of the three copies it publishes (B88, `scripts/trim.py`), which makes the
page about a third smaller. The files in the repo keep their notes; never run `--trim`
on your own copy.

- `public/site.css`: the one stylesheet; every colour and size is a variable in
  `:root`. After editing it run `make stamp`, which copies it into the page (B74), writes
  the Map and About copies again and copies the header into `404.html`.
- Dark mode (B93): the site follows the visitor's device. The dark colours are the second
  list in `site.css`, right after the light one. A new colour needs a value in both, or a
  "same in dark" note; a test checks. The map reads the same lists and repaints itself.
- No font is downloaded: the page uses the visitor's own system font. The look is `design/v10/`, its dark colours `design/v11/`.
- Map: MapLibre GL JS and the PMTiles reader in `public/vendor/`, and one map file
  of OpenStreetMap data, `map/sydney.pmtiles` (outside `public/`), cut by `scripts/build_map` and then into small tile files under `public/map-data/tiles/<build id>/` by `scripts/cut_tiles.py` (B77)
  (run by hand). They load only when the Map is first opened. Region names on the
  map are in `public/map-data/labels.json`.
- `public/data.json` (sessions, films, cinemas), `films.json` (posters and running
  times, loaded when a film is opened) and `directors.json` (Director suggestions)
  are written by the nightly job.

## How it runs

Every night from 03:00 Sydney time a GitHub Actions job (`.github/workflows/nightly.yml`)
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

### Keeping it right (B89; SPEC "Keeping it right")

- **On time.** GitHub starts scheduled runs late when it is busy, so the nightly job
  is started several times between 3 and 5 am Sydney: by GitHub's own timer (five
  times, off the hour) and by our Cloudflare Worker `sydney-cine-watchman`
  (`watchman/`). The job's first step (`watch/when.py`) stops at once when today's
  data is already live, so only the first start does the work. "Run workflow" by
  hand always goes ahead. Please don't run it by hand after 5 am on a night the
  planner is checking: it resets the data's time.
- **Lateness noticed.** At 6 am Sydney the Worker checks the live data's date; if
  it is not today's it starts the Watch workflow (`.github/workflows/watch.yml`,
  `watch/fresh.py`), which sends the message.
- **Compared with the cinemas.** After publishing, the job compares every cinema
  with its own site (`watch/check.py`, `watch/readers/`; what each reads is in
  DECISIONS v3.4 B89 (4)) and looks at what the run reported
  (`cache/night-report.json`: failed scrapers and why, cinemas well down on last
  night, Reading's saved copy, hand-entered programmes, unknown tags). The run's
  summary page shows the table. `python -m watch.check night/ --offline` runs it on
  a saved night without reading the cinemas' sites.
- **Messages.** Each problem is one GitHub issue (label `watch`), which GitHub emails
  to you: what's wrong, since when, what visitors see, the likely cause, what to do.
  It is edited each night while it lasts and closes itself when it is gone. Unknown
  tags wait in one standing issue. Set the repository variable `WATCH_DRY_RUN` to `1`
  to stop all sending (Settings → Secrets and variables → Actions → Variables).
- **Proposed fixes.** On a night a scraper fails, Claude is asked for a patch (at
  most twice a night); its tests run with no secrets; a patch that passes is pushed
  as a branch `fix/<scraper>-<date>` and the message links to it. Nothing merges
  itself.
- **Every night kept.** The night's data.json, films.json, seen.json, check.json
  and run.json go on the `nights` branch, in a folder per Sydney date, never
  overwritten. Read them back with `python -m watch.nights list`,
  `python -m watch.nights show 2026-12-03` or
  `python -m watch.nights get 2026-12-03 data.json > data.json`.

**The watchman's token (once).** The Worker needs a GitHub token to start workflows:
1. github.com → your picture → Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token. Name: `sydney-cine watchman`; expiry:
   1 year; Repository access: Only select repositories → `Harveylrc/sydney-cine`;
   Permissions → Repository permissions → Actions: **Read and write** (nothing else).
   Generate, and copy the token.
2. In a terminal: `cd ~/code/sydney-cine/watchman` then
   `../worker/node_modules/.bin/wrangler secret put GITHUB_TOKEN`, and paste the token
   when asked. (Never paste it anywhere else.)
3. Redeploying the Worker after a code change: `../worker/node_modules/.bin/wrangler deploy`
   from `watchman/`.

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
