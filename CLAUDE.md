# sydney-cine — working agreement for Claude Code

## What this is
Every showtime at every Sydney cinema (chains and independents) on one site of
three pages: About, Showings (the filterable list) and Map. See SPEC.md. If it is
not in SPEC.md, do not build it.

## Stack (confirmed 2026-10-15)
- Python 3.12 for scrapers and enrichment; `requests` + `beautifulsoup4` for HTML,
  plain `requests` for JSON sources; SQLite as the store.
- Nightly GitHub Actions job runs the scrapers and enrichment, writes
  `public/data.json`, and deploys `public/` to GitHub Pages; the Publish workflow
  does the same without scraping after a push (B83). Hosting stays on GitHub Pages
  (DECISIONS 2026-12-01 v3.2 (2)).
- Speed is a feature (DECISIONS 2026-11-30 v3.2): any change that makes a number
  in `design/perf-2026-12.md` worse needs saying before it is merged.
- Frontend (v3, DECISIONS 2026-11-28 v3 (10)): one page, `public/index.html`, with
  three views (Showings at `/`, Map at `/map`, About at `/about`; `scripts/views.py`
  writes the page out as `map.html` and `about.html`, never edit those, B86), plus a page per cinema and per film at `/cinema/<slug>` and `/film/<slug>`, written at publish time by `scripts/pages.py` (never kept in git, B91) and `public/site.css` (copied into the page by
  `make stamp`, B74). Vanilla JS that loads `data.json` and filters client-side. No
  framework, no build step beyond that copy and the nightly stamping of the first
  ten films (B76).
- The Map uses the MapLibre library and small map tile files, both kept in the
  repo (`public/vendor/`, `public/map-data/tiles/`; source `map/sydney.pmtiles`, B77). No font files: the visitor's system font (B92).
  Nothing is loaded from an outside service except TMDB poster images and, for
  the watchlist filter, our own Cloudflare Worker in `worker/` (it keeps nothing;
  the only server-side piece a visitor reaches).
- Design reference: `design/v10/` (start with BRIEF.md; `screens/` are the pictures, `built/` the site beside them); `design/v11/` is the same look in dark (B93): the visitor's device decides, colours only, both lists at the top of `site.css`, no colour anywhere else. `design/v3/` is the older look; its favicon artwork is still used.
- Enrichment via TMDB API (year, director, ratings). Keys in .env locally and in
  GitHub Actions secrets; never committed.
- Keeping it right (B89; SPEC "Keeping it right"): `watch/` holds the nightly checks
  (comparison with each cinema's own site, the run report, messages as GitHub
  issues, proposed fixes, the `nights` archive); `watchman/` is a second Cloudflare
  Worker (a timer that starts the run and raises the 6 am alarm). A new or changed
  scraper needs its reader in `watch/readers/` kept in step, and the check's table
  in DECISIONS v3.4 B89 (4). Never run anything that sends a message while testing:
  `WATCH_DRY_RUN=1`.

## Conventions
- One scraper per venue group under `scrapers/`, each exposing `fetch() -> list[Showing]`
  using the dataclass in `models.py`. Respect robots.txt; cache raw responses in `cache/`.
- Every scraper: User-Agent `sydney-cine/0.1 (+contact in README)`, ≤1 req/s per host,
  all times converted to Australia/Sydney before leaving the scraper.
- Tests in `tests/`, run with `pytest`. Every scraper ships with a fixture of the saved
  HTML or JSON it parses, so tests run offline.
- Branch per task from TASKS.md: `task/<id>-<slug>`. Small diffs; one task per PR.
- Run `make check` (lint + tests) before declaring a task done.

## How to work
1. Read SPEC.md, DECISIONS.md and TASKS.md. Pick the task you were told to do; do only that.
2. DECISIONS.md holds the per-venue access details (URLs, keys, gotchas). Use them;
   do not re-discover them.
3. If the task needs a decision the spec doesn't make, stop and write the question
   into DECISIONS.md under "Open" — do not improvise.
4. On finish: tick the task in TASKS.md, append one line to LOG.md (what you did,
   what you were unsure about).
5. The person you work with is new to programming. Explain what you did and why in
   plain language at the end of each task, and name the exact commands they should
   run next.

## Do not
- Add venues, features or integrations not in SPEC.md
- Fetch any URL that robots.txt disallows, or any purchase/ticketing page
- Store anything personal; no analytics beyond a page-view count
