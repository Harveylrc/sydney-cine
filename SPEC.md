# SPEC — Sydney Cinema Guide (v4.1, 2026-12-23)

## Problem
Finding what's on in Sydney means visiting every cinema's site in turn. Paris has
a single page for this (Paris Ciné Info); Sydney does not.

## Product (v4)
One page with three views, each at its own address, swapped from one shared header (the drawn wordmark, then `Showings  Map  About`; on phones the links are in a menu) without loading a new page, in a light, quiet, almost monochrome look: the visitor's own system font in one weight, ink on soft white and pale grey, blue only for "selected", yellow only for "a cinema". The look is `design/v10/` (its BRIEF.md has the rules; DECISIONS 2026-12-22 v4); what the site does is in DECISIONS 2026-11-28 (v3) onwards. Icons turn into each other, unless the visitor's device asks for less motion.

**Dark mode (v4.1, B93; `design/v11/`):** a visitor whose device is set to dark sees every page dark, the Map included; one set to light, or not set, sees the light look. The device decides: no switch on the site, nothing stored, and the open page changes with the device without a reload or losing anything. Colours only; layout, type and icons are the same. Blue, yellow, posters, the favicon and the sharing picture are the same in both.

- **Showings** (what a visitor sees first): every session on one page. Three buttons: **View** (Next 7 days, the default; or All showings, the 14-day horizon), **Filters** (film, director, cinema, type, one or several dates, region, minimum rating, my Letterboxd watchlist; the button reads `Filters | 2` when filters are on) and **Sort** (Our picks, the default; Popular; A–Z; Newest; Oldest; Best rated; no reverse). One row per film: poster, title, `year · director · ★ rating`, "N sessions · M cinemas". Tapping a row opens it in place, one at a time, and shows runtime, day tabs and each session as `time · cinema · tag`, time and cinema linking to the cinema's booking page; a long day scrolls inside its box, which ends half-way through a line to show there is more. Tags say only how a session is shown (screen, format, language, captions). A note under the box title says when most cinemas have not published some of the days yet. 5 / 10 / 20 films per page (default 10).
- **Map**: a real map of Sydney drawn from OpenStreetMap data in the site's colours, covering every cinema, opening on inner and eastern Sydney; visitors drag and zoom. One yellow dot per cinema; tapping one opens a card with the films showing there in the next 7 days, each leading to Showings for that cinema and film. Cinemas we cannot list, and cinemas that are temporarily closed, still get a dot and a link to their own site.
- **About**: three short paragraphs on why the site exists.

Ratings are out of 5: Letterboxd's average where the nightly job could read it, otherwise TMDB's halved. The watchlist filter uses a visitor's public Letterboxd watchlist, read through one small Cloudflare Worker; their username stays in their own browser.
Addresses and memory (DECISIONS 2026-12-01 v3.3; B86, B87): `/` is Showings, `/map` the Map, `/about` About; still one page with instant switching, and a refresh stays where you were. Other spellings (`/maps`, `/showings`, `#map`…) forward to those. `/#film=<id>`, `/#cinema=<slug>` or both open Showings. Remembered on the device: films per page and the Letterboxd connection, nothing else. View, sort, filters and page number last only while the page is open: a refresh or a new visit starts from the defaults (DECISIONS 2026-12-02 v3.3 (4)).
Pages per cinema and per film (B91; DECISIONS 2026-12-02 v3.5): every cinema has its own address, `/cinema/<slug>` (the slug in venues.yaml), and every film with a session in the 14 days has one, `/film/<title-and-year>` (plain lower-case words, the same every night). Each is Showings in that state and nothing else: a cinema's page is Showings with that one cinema chosen in Filters (`Filters | 1`); a film's page is Showings with that film in the Film field and its row already open, all of the day's times shown (no scrolling inside the times box). No heading or name is added. Arriving sets the page, and a refresh returns to that starting state; filtering by hand never changes the address, and removing the page's own cinema or film turns it into `/`. Old links (`/#cinema=…`, `/#film=…`) and the Map card's "All showings at this cinema" go to these addresses. A cinema we can't list shows what its Map card says; a film that has finished shows a plain "not showing in Sydney right now" page with a way back. The published files carry, readable without running the page, each page's own title, description, canonical address and sharing tags and its first rows; `sitemap.xml` lists every address (rebuilt nightly) and `robots.txt` points to it. Same one page: the header switches without a reload.
Speed is a feature: measurements in `design/perf-2026-12.md`, targets and the agreed fixes in DECISIONS 2026-11-30 v3.2 (first ten films written into the page each night; map as small kept files). Hosted on GitHub Pages (DECISIONS v3.2 (2)).
Known gaps: no OpenStreetMap, TMDB or Letterboxd credit yet; Letterboxd ratings are gathered outside Letterboxd's terms by Harvey's decision (DECISIONS v3.1 (5)); in light mode, small blue text and the yellow dots are below 4.5:1 contrast by choice (in dark mode all text reaches it).

## Keeping it right (Brief 1, B89; DECISIONS 2026-12-02 v3.4)
Every morning the page holds last night's sessions for every cinema we cover, and they
match what the cinemas themselves show. Behind the page, and changing nothing a visitor
downloads:
- **On time:** fresh data is live by 5:00 am Sydney. The run is started by GitHub's
  timer and, independently, by a small scheduled Cloudflare Worker; a run that finds
  today's data already live does nothing.
- **Watched from outside:** at 6:00 am Sydney the Worker checks the live data's date;
  data not made today raises the alarm, whatever happened to the run.
- **Compared with the cinemas:** after each run, every cinema's sessions are compared
  both ways (ours on theirs, theirs in ours; film, day, time) with what the cinema's own
  site shows, on a different page from the one the scraper reads where the rules allow.
  Also checked: a cinema at zero or well down, the saved Reading copy getting old, a
  hand-entered programme with under seven days left.
- **One plain message, only when needed:** a GitHub issue, which emails Harvey: which
  cinema, since when, what visitors see meanwhile, the likely cause and the proposed fix.
  One issue per problem, updated each night, closed by itself when the problem is gone.
  Small decisions that can wait (unknown tags) sit in one standing issue. A fault in the
  checker is a message too. Nothing on a good night.
- **The fix is proposed, never applied:** for a broken scraper the message gives the
  cause from that run's log and saved page and, where a fix is safe and its tests pass,
  a branch Harvey can merge. Nothing merges itself.
- **Every night kept:** each night's data.json, films.json, seen.json and the check's
  results are stored for good on the `nights` branch, dated by Sydney date, never
  overwritten; one command reads any night back.
- A failure in any of this never stops the listings publishing.

## Not in v3
Accounts, saved lists, notifications, reviews, non-Sydney cities, mobile app.
Dendy Newtown (its only data path is robots-disallowed — see DECISIONS.md).
Outdoor/seasonal cinemas (Moonlight, Westpac OpenAir, Mov'in Bed) until a season is live.

## Users
Harvey first. Then Sydney cinephiles. Revenue via ticket referral links where a
venue or ticketing platform offers one; otherwise none in v1.

## Data sources (confirmed 2026-10-15 — details and keys in DECISIONS.md)
| Venue | Method | Status |
|---|---|---|
| Hoyts (~12 Sydney sites) | JSON API | in v1 |
| Palace Central, Norton St, Moore Park | JSON embedded in cinema page (`__NEXT_DATA__`) | in v1 |
| Hayden Orpheum | JSON API | in v1 |
| Ritz Randwick | HTML, dated pages | in v1 (first scraper) |
| Golden Age | HTML | in v1 |
| Roseville | Veezi sessions page (HTML) | in v1 |
| Event (all Sydney sites) | HTML, printable week view | in v1 |
| Reading (Rhodes, Auburn, Rouse Hill…) | unknown — site blank from non-AU IP | retest from AU; else uncovered |
| Dendy Newtown | GraphQL only, robots-disallowed | not in v1 |
| Moonlight (seasonal) | WPGraphQL, off-season | deferred to summer |
| TMDB | REST API, read-access token | enrichment |

Venues removed since v0: Chauvel (closed Jan 2026), Palace Verona (closed Feb 2024),
Cinema Paris (now Palace Moore Park). Dendy is one entity (Newtown only).

Each showing carries: venue, film title, start time (Australia/Sydney), session id,
booking URL, venue-reported attributes (format, captions, NFT, event), and once
enriched: TMDB id, year, director, rating. Hoyts, Palace and Orpheum also share a
Vista movie id (`HO000…`) — stored, used for matching before TMDB lookup.

## Rules for scrapers
Respect robots.txt. Identify with a descriptive User-Agent and contact address.
At most 1 request/second per host. Never fetch purchase/ticketing pages; link out only.

## The one number
Coverage: % of Sydney screens whose showtimes appear on the page, measured weekly.
v1 target: ≥ 80% of screens; 100% of independents that are scrapeable within the
rules above (Dendy excluded and reported as uncovered).

## Success for v3
Harvey uses it instead of venue sites for two consecutive weeks; one other person does too.
