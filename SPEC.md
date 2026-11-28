# SPEC — Sydney Cinema Guide (v3, 2026-11-28)

## Problem
Finding what's on in Sydney means visiting every cinema's site in turn. Paris has
a single page for this (Paris Ciné Info); Sydney does not.

## Product (v3)
One page at one address with three views, swapped from one shared header (`About  Showings  Map`) without loading a new page, in a light, quiet, almost monochrome look: one typeface in one weight, ink on white or pale grey, blue only for "selected", yellow only for "a cinema". Full rules in DECISIONS 2026-11-28; the design itself is in `design/v3/`.

- **About** (what a visitor sees first): three short paragraphs on why the site exists, two buttons (See showings, Open the map), and "Updated every night at 3 am, Sydney time".
- **Showings**: every session on one page. Three buttons: **View** (Next 7 days, the default: today and the next 6 days, Sydney time; or All showings: the 14-day horizon), **Filters** (film, director, cinema, type, date, region; a floating panel; the button reads `Filters | 2` when filters are on) and **Sort** (Our picks, the default, with superhero films ranked down; Popular: sessions in the view, ties by cinemas, then TMDB votes, then title; A–Z; Release date; no reverse). One row per film: poster, title, `year · director`, "N sessions · M cinemas". Tapping a row opens it in place, one at a time, and shows runtime, day tabs for the days it has sessions and each session as `time · cinema · tag`, the time and cinema name linking to the cinema's booking page; a long day scrolls inside its box. Days most cinemas have not published yet keep their grey dot and the Wednesday note (under the box title in Next 7 days only from Monday to Wednesday). 5 / 10 / 20 films per page (default 10).
- **Map**: a real map of Sydney drawn from OpenStreetMap data in the site's colours (white land, grey sea, grey roads, nothing else), covering every cinema, opening on inner and eastern Sydney; visitors drag and zoom. One yellow dot per open cinema; tapping one opens a card with the films showing there in the next 7 days, each leading to Showings for that cinema and film. Cinemas we cannot list, and cinemas that are temporarily closed, still get a dot and a link to their own site.

Links: `/#showings` and `/#map` open those views; `/#film=<id>`, `/#cinema=<slug>` or both open Showings. Otherwise the address stays `sydneycinema.com` (DECISIONS 2026-11-28 v3 (10)).
Removed in v3: the navy and gold look, the dot background, the header views, the reverse control, the TMDB rating and RETRO / FESTIVAL / SPECIAL tags on rows, the "Released" filter, filter chips, several rows open at once, the site title on the page.
Known gaps: no OpenStreetMap credit and no TMDB credit yet (DECISIONS 2026-11-28 v3 (7)); small blue text and the yellow dots are below 4.5:1 contrast by choice (v3 (6)).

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
