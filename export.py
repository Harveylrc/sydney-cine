"""Write public/data.json for the page (films, showings and first-seen history) and
public/films.json for a film's expanded row.

Rules from DECISIONS.md:
- Late night: a session starting before 05:00 is listed under the previous day
  ("day" in data.json); "start" stays the true time.
- Film type fallback: a showing the venue did not type is "retrospective" if its
  TMDB year is two or more years ago, else "new_release" (None if no year).
- New this week: a film first seen in our data within the last 7 days, not on the
  first day we held its venue (so launch day, or adding a venue, is not "new").
  The page shows it under "new this week" for its new_release showings only.
- Horizon: only showings whose display day is within HORIZON_DAYS of today, for
  every venue (Hoyts lists ~10 weeks ahead). A film is first seen when it enters
  the horizon.
- Tags (B63; DECISIONS 2026-11-28 v3 (11)): a session's tag reaches data.json
  only if it is on the keep-list (screen, format, language, captions), tidied to
  one spelling. Dropped tags (tickets, programmes, audience; and Audio
  Description and Closed Captions, which almost every chain session has) and any
  tag on neither list are left out; unknown ones are reported in the job summary.
  Scrapers keep every tag: film type is worked out from them before this.
- Regions (B12): each venue's regions come from venues.yaml (venue -> LGA ->
  one of REGIONS; a venue may list more than one, e.g. Moore Park is City and
  East). Every session carries its venue's "regions" list, and the top-level
  "regions" lists those that have sessions, in REGIONS order, for the filter.
  venues.yaml's region table (region -> its LGAs) is the one source for REGIONS
  and goes into data.json as "region_lgas" for the page's Region popover (B20).
- Partial days (B10d): a day with fewer than half the busiest day's sessions is
  "partial": the chains publish the next Thu–Wed week around Tuesday/Wednesday,
  and until then the days after the current week hold only advance sessions.
- Expanded row (B10c): poster_path and runtime from TMDB; with no TMDB runtime,
  the first venue running time we saw. They go in films.json, which the page
  loads the first time a row is opened, so data.json stays small. No synopsis.
- Venue health (B32): a venue at 0 sessions, or below a quarter of last night's,
  keeps last night's sessions for one night (health.py), flagged "stale".
- Lean data.json (B81): everything here works on full session rows; datafile.py
  makes them lean only as data.json is written (sessions as rows of values, nothing
  the page can work out) and full again when last night's file is read back. The
  first-seen history goes to seen.json.
- Superhero films (B39): each film carries "superhero" (enrich.superhero_flags());
  the page ranks them down in the "Our picks" sort.
- Ratings (B69; DECISIONS v3.1 (5), (6)): "rating" is out of 5 to one decimal:
  Letterboxd's average when the nightly job could read it (letterboxd.py), else
  TMDB's rating halved when TMDB has MIN_TMDB_VOTES or more votes, else null;
  "rating_source" says which ("letterboxd", "tmdb" or null) and "rating_count" how
  many ratings it rests on. "letterboxd" is the film's Letterboxd name (B72).
  TMDB's own score stays as "tmdb_rating" (out of 10) with "vote_count": the
  "Our picks" ranking uses those, unchanged.
First-seen dates are carried forward from the previous data.json.
"""

import json
import logging
import os
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

import health
import slugs
from enrich import normalise, release_year, search_terms
from models import SYDNEY_TZ, Showing

log = logging.getLogger("export")

DATA_PATH = Path(__file__).resolve().parent / "public" / "data.json"
FILMS_PATH = DATA_PATH.with_name("films.json")
SEEN_PATH = DATA_PATH.with_name("seen.json")  # first-seen history (B81: out of data.json)
NIGHT_REPORT = Path(__file__).resolve().parent / "cache" / "night-report.json"  # B89 checks
VENUES_PATH = Path(__file__).resolve().parent / "venues.yaml"


def load_regions(path: Path = VENUES_PATH) -> dict[str, list[str]]:
    """Region -> its LGAs, in the page's order (venues.yaml; DECISIONS 2026-10-18)."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))["regions"]


REGIONS = tuple(load_regions())
SYDNEY = ZoneInfo(SYDNEY_TZ)
LATE_NIGHT_END = time(5, 0)
NEW_DAYS = 7
RETRO_AGE = 2  # years
HORIZON_DAYS = 14

# Tags (B63; DECISIONS 2026-11-28 v3 (11)). Only these reach data.json.
SCREEN_TAGS = frozenset(
    {
        "Gold Class", "Vmax", "Xtremescreen", "Dolby Atmos", "LUX", "Boutique", "ScreenX",
        "TitanLuxe", "Premium", "D-BOX", "4DX", "Gold", "IMAX", "APEX", "3D", "35mm", "70mm",
    }
)  # fmt: skip
CAPTION_TAGS = frozenset({"Subtitled", "Open Captions"})
# "Any other language tag" is kept too: these are the languages a Sydney cinema may
# name, matched whatever the capitals (HINDI, Hindi).
LANGUAGE_TAGS = (
    "Albanian Amharic Arabic Armenian Bengali Bulgarian Burmese Cantonese Chinese Croatian "
    "Czech Danish Dutch Farsi Filipino Finnish French German Greek Gujarati Hebrew Hindi "
    "Hungarian Icelandic Indonesian Irish Italian Japanese Kannada Khmer Korean Lao "
    "Macedonian Malay Malayalam Mandarin Marathi Mongolian Nepali Norwegian Persian Polish "
    "Portuguese Punjabi Romanian Russian Serbian Sinhala Somali Spanish Swahili Swedish "
    "Tagalog Tamil Telugu Thai Turkish Ukrainian Urdu Vietnamese Welsh"
).split()
LANGUAGES = {name.casefold(): name for name in LANGUAGE_TAGS}
TAG_SPELLINGS = {
    "35MM": "35mm",
    "35mm Film Print": "35mm",
    "70MM": "70mm",
    "OCaptions": "Open Captions",
}
DROPPED_TAGS = frozenset(
    {
        "NFT", "Special Event", "JIFF", "RETRO", "Retro", "Golden Years", "Reading Rewind",
        "Limited", "Free", "Movie Club", "MUSICALS", "MATINEES", "Sneak Preview", "Preview",
        "Cinema Event Tickets", "RomCom", "Cronenberg", "DOC", "FFFA", "30th anniversary",
        "Event Junior", "JUNIOR", "Bring Your Baby", "BYOBaby", "Q&A", "Accessible",
        "Audio Description", "Closed Captions",
        # Programme names, not how the film is shown (Harvey, 2026-12-02; issue #1).
        "XMAS", "CULT", "SPECEVENT", "Advance Screening",
    }
)  # fmt: skip


def tag_status(tag: str) -> tuple[str, str]:
    """("kept", its one spelling), ("dropped", tag) or ("unknown", tag)."""
    name = TAG_SPELLINGS.get(tag, tag)
    if name in SCREEN_TAGS or name in CAPTION_TAGS:
        return "kept", name
    if name.casefold() in LANGUAGES:
        return "kept", LANGUAGES[name.casefold()]
    if tag in DROPPED_TAGS:
        return "dropped", tag
    return "unknown", tag


def tidy_tags(tags: list[str], venue: str = "", tally: Counter | None = None) -> list[str]:
    """The tags shown for a session: kept ones only, one spelling, no repeats. With
    a tally, each tag is counted as (status, name, venue) for the job summary."""
    shown = []
    for tag in tags:
        status, name = tag_status(tag)
        if tally is not None:
            tally[(status, name, venue)] += 1
        if status == "kept" and name not in shown:
            shown.append(name)
    return shown


def report_tags(tally: Counter) -> None:
    """Every tag in tonight's data under kept, dropped or unknown: printed, and on
    GitHub in the job summary (unknown ones with their cinema and count)."""
    by_status: dict[str, Counter] = {"kept": Counter(), "dropped": Counter(), "unknown": Counter()}
    for (status, name, _venue), n in tally.items():
        by_status[status][name] += n
    for status, counts in by_status.items():
        listed = ", ".join(
            f"{name} {n}" for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        )
        print(f"Tags {status}: {listed or 'none'}")
    unknown = sorted((n, name, venue) for (s, name, venue), n in tally.items() if s == "unknown")
    for n, name, venue in unknown:
        print(f"Unknown tag, left out: {name!r} at {venue}, {n} sessions")
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    for n, name, venue in unknown:
        note = f"{name!r} at {venue} ({n} sessions): left out until decided"
        print(f"::warning title=Unknown tag::{note}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("## Tags (DECISIONS v3 (11))\n\n")
            for status, counts in by_status.items():
                names = ", ".join(sorted(counts)) or "none"
                out.write(f"- **{status.capitalize()}:** {names}\n")
            if unknown:
                out.write("\n| Unknown tag (left out) | Cinema | Sessions |\n|---|---|---|\n")
                for n, name, venue in unknown:
                    out.write(f"| {name} | {venue} | {n} |\n")
            out.write("\n")


def film_id(s: Showing) -> str:
    if s.tmdb_id is not None:
        return f"tmdb:{s.tmdb_id}"
    return "title:" + normalise(search_terms(s.film_title)[0])


def display_day(start: datetime) -> date:
    return start.date() - timedelta(days=1) if start.time() < LATE_NIGHT_END else start.date()


def time_label(start: datetime) -> str:
    return f"{start.hour % 12 or 12}:{start.minute:02d} {'am' if start.hour < 12 else 'pm'}"


def effective_type(s: Showing, this_year: int) -> str | None:
    if s.film_type is not None:
        return s.film_type
    if s.year is None:
        return None
    return "retrospective" if s.year <= this_year - RETRO_AGE else "new_release"


MIN_TMDB_VOTES = 20  # fewer and TMDB's rating is not shown (DECISIONS v3.1 (6))


def one_decimal(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def rating_fields(film: dict, letterboxd: dict | None) -> dict:
    """The film's shown rating (out of 5), where it came from, how many ratings it
    rests on, and its Letterboxd name. letterboxd: {slug, rating, count} or None."""
    letterboxd = letterboxd or {}
    out = {"letterboxd": letterboxd.get("slug")}
    if letterboxd.get("rating") is not None:
        return out | {
            "rating": one_decimal(letterboxd["rating"]),
            "rating_source": "letterboxd",
            "rating_count": letterboxd.get("count"),
        }
    tmdb, votes = film.get("tmdb_rating"), film.get("vote_count") or 0
    if tmdb and votes >= MIN_TMDB_VOTES:
        return out | {
            "rating": one_decimal(tmdb / 2),
            "rating_source": "tmdb",
            "rating_count": votes,
        }
    return out | {"rating": None, "rating_source": None, "rating_count": None}


def letterboxd_names(tmdb_id: int, films: list[dict], client) -> list[str]:
    """The names Letterboxd may have for a film (B95): from TMDB's own title, its
    original title, then the title we list."""
    import letterboxd

    listed = next(f for f in films if f["tmdb_id"] == tmdb_id)
    try:
        movie = client.movie(tmdb_id)
    except requests.RequestException:
        movie = {}
    titles = [movie.get("title"), movie.get("original_title"), listed["title"]]
    year = release_year(movie) or listed["year"]
    return letterboxd.names_for([t for t in titles if t], year)


def apply_ratings(films: list[dict], letterboxd: dict[int, dict]) -> Counter:
    """Set every film's rating fields; letterboxd: tmdb id -> {slug, rating, count}.
    Returns how many films got each source."""
    sources: Counter = Counter()
    for film in films:
        if "tmdb_rating" not in film:  # a film kept from a data.json made before B69
            film["tmdb_rating"] = film.pop("rating", None)
        film.update(rating_fields(film, letterboxd.get(film.get("tmdb_id"))))
        sources[film["rating_source"] or "none"] += 1
    return sources


def build_data(
    showings: list[Showing],
    previous: dict | None,
    today: date,
    venue_info: dict[str, dict] | None = None,
    superhero: dict[int, bool] | None = None,
    tag_tally: Counter | None = None,
) -> dict:
    """venue_info: slug -> venues.yaml entry (load_venues()); superhero: tmdb id ->
    flag (enrich.superhero_flags())."""
    previous = previous or {}
    superhero = superhero or {}
    venue_info = venue_info or {}
    today_iso = today.isoformat()

    venues = {slug: dict(v) for slug, v in previous.get("venues", {}).items()}
    seen = {fid: dict(by_venue) for fid, by_venue in previous.get("seen", {}).items()}
    films: dict[str, dict] = {}
    rows = []
    for title, venue in sorted(
        {(s.film_title, s.venue_name) for s in showings if s.is_film is False}
    ):
        log.info("Dropped, not a film: %r at %s", title, venue)
    showings = [s for s in showings if s.is_film is not False]
    last_day = today + timedelta(days=HORIZON_DAYS - 1)
    showings = [s for s in showings if today <= display_day(s.start) <= last_day]
    for s in sorted(showings, key=lambda s: (s.start, s.film_title)):
        fid = film_id(s)
        venue = venues.setdefault(s.venue_slug, {"name": s.venue_name, "first_seen": today_iso})
        regions = venue_info.get(s.venue_slug, {}).get("regions", [])
        venue["regions"] = regions
        seen.setdefault(fid, {}).setdefault(s.venue_slug, today_iso)
        films.setdefault(
            fid,
            {
                "id": fid,
                "title": search_terms(s.film_title)[0],
                "tmdb_id": s.tmdb_id,
                "year": s.year,
                "director": s.director,
                "tmdb_rating": s.rating,
                "vote_count": s.vote_count,
                "superhero": superhero.get(s.tmdb_id, False),
            },
        )
        rows.append(
            {
                "film": fid,
                "title": s.film_title,
                "venue": s.venue_slug,
                "regions": regions,
                "start": s.start.isoformat(),
                "day": display_day(s.start).isoformat(),
                "time": time_label(s.start),
                "late": s.start.time() < LATE_NIGHT_END,
                "type": effective_type(s, today.year),
                "attributes": tidy_tags(s.attributes, s.venue_name, tag_tally),
                "booking_url": s.booking_url,
            }
        )

    new_from = (today - timedelta(days=NEW_DAYS - 1)).isoformat()
    for fid, film in films.items():
        first = min(seen[fid].values())
        film["first_seen"] = first
        # New only if first seen at a venue we already held before that day.
        film["new_this_week"] = first >= new_from and any(
            day == first and day > venues[slug]["first_seen"] for slug, day in seen[fid].items()
        )

    return {
        "generated_at": datetime.now(SYDNEY).isoformat(timespec="seconds"),
        "today": today_iso,
        "venues": venues,
        "films": sorted(films.values(), key=lambda f: f["title"].casefold()),
        "showings": rows,
        "days": day_status(rows),
        "regions": [r for r in REGIONS if any(r in row["regions"] for row in rows)],
        "seen": seen,
    }


def load_venues(path: Path = VENUES_PATH) -> dict[str, dict]:
    """slug -> {slug, name, lga, regions, screens, at} from venues.yaml, where
    "region" is one region or a list of them; it comes back as the list "regions".
    A venue's LGA must be in one of its regions' LGAs."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    table = doc["regions"]
    venues = {}
    for entry in doc["venues"]:
        region = entry.pop("region")
        entry["regions"] = region if isinstance(region, list) else [region]
        for name in entry["regions"]:
            if name not in table:
                raise ValueError(f"{path.name}: {entry['slug']} has unknown region {name!r}")
        if not any(entry["lga"] in table[name] for name in entry["regions"]):
            slug, lga = entry["slug"], entry["lga"]
            raise ValueError(f"{path.name}: {slug}'s LGA {lga!r} is in none of its regions")
        venues[entry["slug"]] = entry
    return venues


def cinema_list(venue_info: dict[str, dict], rows: list[dict]) -> list[dict]:
    """Every cinema in venues.yaml, scraped or not, for the map (B51, B60): slug, name,
    suburb, regions, lat, lon, website and whether it has any sessions in this
    data.json. A cinema marked `closed: true` carries `"closed": true`, unless it
    has sessions again, when it counts as open (as the coverage figure does). In
    name order."""
    with_sessions = {row["venue"] for row in rows}
    cinemas = []
    for slug, v in venue_info.items():
        missing = [k for k in ("suburb", "website", "at") if not v.get(k)]
        if missing:
            raise ValueError(f"venues.yaml: {slug} has no {', '.join(missing)}")
        lat, lon = v["at"]
        cinema = {
            "slug": slug,
            "name": v["name"],
            "suburb": v["suburb"],
            "regions": v["regions"],
            "lat": lat,
            "lon": lon,
            "website": v["website"],
            "has_sessions": slug in with_sessions,
        }
        if v.get("closed") and slug not in with_sessions:
            cinema["closed"] = True
        cinemas.append(cinema)
    return sorted(cinemas, key=lambda c: c["name"].casefold())


def unplaced_venues(showings: list[Showing], venue_info: dict[str, dict]) -> list[str]:
    """Venues with sessions but no venues.yaml entry (so no region)."""
    return sorted({s.venue_slug for s in showings} - set(venue_info))


def day_status(rows: list[dict]) -> dict[str, dict]:
    """Display day -> {"sessions": n, "partial": bool}, in day order."""
    counts = Counter(row["day"] for row in rows)
    busiest = max(counts.values(), default=0)
    return {day: {"sessions": n, "partial": n < busiest / 2} for day, n in sorted(counts.items())}


def build_film_details(showings: list[Showing], data: dict, details: dict[int, dict]) -> dict:
    """films.json: film id -> {poster_path, runtime} for data's films, with empty
    fields left out. details: tmdb id -> enrich.film_details() fields."""
    wanted = {film["id"] for film in data["films"]}
    panel: dict[str, dict] = {}
    for s in sorted(showings, key=lambda s: (s.start, s.film_title)):
        fid = film_id(s)
        if fid not in wanted:
            continue
        found = details.get(s.tmdb_id, {})
        entry = panel.setdefault(fid, {k: found.get(k) for k in ("poster_path", "runtime")})
        if not entry.get("runtime") and s.runtime_min:
            entry["runtime"] = s.runtime_min
    cleaned = {fid: {k: v for k, v in entry.items() if v} for fid, entry in panel.items()}
    return {fid: entry for fid, entry in cleaned.items() if entry}


def scrape_all(scrapers, report: dict | None = None) -> list[Showing]:
    """Run each scraper module's fetch(); one venue failing (site down, markup
    changed) is logged and skipped so the rest still publish. All failing is fatal.
    report, if given, gets each scraper's count, or its error and why (B89)."""
    showings, failed = [], []
    for scraper in scrapers:
        name = scraper.__name__.rsplit(".", 1)[-1]
        try:
            found = scraper.fetch()
        except Exception as error:
            log.exception("Scraper %s failed; its venues are missing tonight", name)
            failed.append(name)
            if report is not None:
                report[name] = {"count": 0, **_diagnosis(error)}
            continue
        log.info("Scraper %s: %d showings", name, len(found))
        showings.extend(found)
        if report is not None:
            report[name] = {
                "count": len(found),
                "venues": dict(Counter(s.venue_slug for s in found)),
            }
    if failed and os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning::Scrapers failed: {', '.join(failed)}")  # shown on the run page
    if len(failed) == len(scrapers):
        raise SystemExit("Every scraper failed; not writing data.json")
    return showings


def _diagnosis(error: Exception) -> dict:
    """Why a scraper failed, for the nightly checks (watch/diagnose.py); never raises."""
    try:
        from watch.diagnose import describe

        return describe(error)
    except Exception as failed:  # the report must not stop the run
        return {"error": f"{type(error).__name__}: {error}", "diagnosis_failed": str(failed)}


def last_days(data: dict, previous: dict | None) -> dict:
    """Each venue's last session day tonight and last night (B89: a scraper that
    loses its later days shows as tonight's coverage shrinking)."""
    out: dict = {}
    for key, source in (("tonight", data), ("before", previous or {})):
        for row in source.get("showings", []):
            if row.get("stale"):
                continue
            entry = out.setdefault(row["venue"], {})
            if row["day"] > entry.get(key, ""):
                entry[key] = row["day"]
    return out


def write_night_report(report: dict, path: Path = NIGHT_REPORT) -> None:
    """cache/night-report.json: what the nightly checks need from this run (B89).
    Not published; a failure here never stops the run."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, default=str, indent=1))
    except Exception:
        log.exception("Night report not written")


def load_previous(path: Path = DATA_PATH) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write(data: dict, path: Path = DATA_PATH) -> None:
    """data.json, or films.json with path=FILMS_PATH."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    import datafile
    import letterboxd
    from coverage import coverage
    from enrich import (
        Cache,
        TMDBClient,
        claude_chooser,
        enrich,
        film_details,
        load_overrides,
        load_superhero_overrides,
        load_token,
        report,
        superhero_flags,
    )
    from scrapers import (
        event,
        glenbrook,
        golden_age,
        govindas,
        hoyts,
        manual,
        mount_vic_flicks,
        orpheum,
        palace,
        reading,
        ritz,
        roseville,
    )

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    scrapers = (
        ritz,
        hoyts,
        palace,
        orpheum,
        golden_age,
        roseville,
        event,
        glenbrook,
        mount_vic_flicks,
        govindas,
        reading,
        manual,
    )
    night_report: dict = {"scrapers": {}}  # for the nightly checks (B89; watch/)
    scraped = scrape_all(scrapers, night_report["scrapers"])
    night_report["reading"] = dict(reading.STATUS)
    chooser = claude_chooser()
    client, cache = TMDBClient(load_token()), Cache()
    showings = enrich(scraped, client, cache, load_overrides(), chooser)
    report(chooser)
    details = film_details((s.tmdb_id for s in showings if s.tmdb_id), client, cache)
    tmdb_ids = {s.tmdb_id for s in showings if s.tmdb_id}
    superhero = superhero_flags(tmdb_ids, client, cache, load_superhero_overrides())
    venue_info = load_venues()
    for slug in unplaced_venues(showings, venue_info):
        log.warning("Venue %s is not in venues.yaml: no region", slug)
    # Last night's data.json, lean or not, back to full rows (B81); its first-seen
    # history from seen.json, or from inside a data.json made before B81.
    previous = datafile.expand(load_previous())
    if previous is not None and (seen_before := load_previous(SEEN_PATH)) is not None:
        previous["seen"] = seen_before
    if previous is not None and "seen" not in previous:
        log.warning("No first-seen history (seen.json): every film is first seen today")
    previous_details = load_previous(FILMS_PATH) or {}  # last night's films.json, if downloaded
    today = datetime.now(SYDNEY).date()
    tag_tally: Counter = Counter()
    data = build_data(showings, previous, today, venue_info, superhero, tag_tally)
    # Coverage counts tonight's sessions only: a broken venue is uncovered (B7).
    data["coverage"] = coverage(venue_info, data["showings"])
    last_day = (today + timedelta(days=HORIZON_DAYS - 1)).isoformat()
    problems = health.apply(data, previous, last_day)
    if problems:  # last night's sessions kept for a broken venue (B32)
        data["days"] = day_status(data["showings"])
        rows = data["showings"]
        data["regions"] = [r for r in REGIONS if any(r in row["regions"] for row in rows)]
    health.report(problems)
    night_report["health"] = problems
    # Last night's kept rows (health) go through the same keep-list as tonight's.
    for row in data["showings"]:
        row["attributes"] = tidy_tags(row["attributes"])
    report_tags(tag_tally)
    night_report["unknown_tags"] = [
        {"tag": name, "venue": venue, "sessions": n}
        for (s, name, venue), n in sorted(tag_tally.items())
        if s == "unknown"
    ]
    # Letterboxd ratings (B69): listed films, the most sessions first.
    sessions_per_film = Counter(row["film"] for row in data["showings"])
    listed = [
        f["tmdb_id"] for f in sorted(data["films"], key=lambda f: -sessions_per_film[f["id"]])
    ]
    limit = int(os.environ.get("LETTERBOXD_LIMIT") or letterboxd.MAX_REQUESTS)
    found, lb_report = letterboxd.gather(
        [i for i in dict.fromkeys(listed) if i],
        letterboxd.Store(cache.db),
        letterboxd.Letterboxd(max_requests=limit),
        today,
        {
            i: date.fromisoformat(d["release_date"]) if d.get("release_date") else None
            for i, d in details.items()
        },
        lambda i: letterboxd_names(i, data["films"], client),
    )
    letterboxd.log_report(lb_report)
    sources = apply_ratings(
        data["films"],
        {i: {"slug": f.slug, "rating": f.rating, "count": f.count} for i, f in found.items()},
    )
    data["region_lgas"] = load_regions()
    # Film addresses (B91): last night's slug kept, a newcomer's made once.
    slugs.assign(data["films"], (previous or {}).get("films"))
    data["cinemas"] = cinema_list(venue_info, data["showings"])
    write(datafile.compact(data))  # the lean data.json (B81; datafile.py)
    night_report["generated_at"] = data["generated_at"]
    night_report["last_day"] = last_days(data, previous)
    write_night_report(night_report)
    write(data["seen"], SEEN_PATH)
    film_details_out = build_film_details(showings, data, details)
    for film in data["films"]:
        if film["id"] not in film_details_out and film["id"] in previous_details:
            film_details_out[film["id"]] = previous_details[film["id"]]
    write(film_details_out, FILMS_PATH)
    new = sum(f["new_this_week"] for f in data["films"])
    print(
        f"Wrote {DATA_PATH}: {len(data['showings'])} showings, "
        f"{len(data['films'])} films, {new} new this week"
    )
    print(
        f"Ratings: Letterboxd {sources['letterboxd']}, TMDB fallback {sources['tmdb']}, "
        f"none {sources['none']}; Letterboxd "
        + (
            f"refused us ({lb_report.refused})"
            if lb_report.refused
            else "reachable"
            if lb_report.reachable
            else "not asked (nothing due)"
        )
        + f", {lb_report.read} read in {lb_report.requests} requests, {lb_report.left} still due"
    )
    flagged = sorted(f"{f['title']} ({f['year']})" for f in data["films"] if f.get("superhero"))
    print(f"Superhero films, ranked down in Our picks: {', '.join(flagged) or 'none'}")
    closed = [c["name"] for c in data["cinemas"] if c.get("closed")]
    quiet = [c["name"] for c in data["cinemas"] if not c["has_sessions"] and not c.get("closed")]
    count = len(data["cinemas"])
    print(
        f"Cinemas on the map: {count}; temporarily closed: {', '.join(closed) or 'none'}; "
        f"open without sessions: {', '.join(quiet) or 'none'}"
    )
    by_venue = Counter(row["venue"] for row in data["showings"] if not row.get("stale"))
    print("Sessions per venue: " + ", ".join(f"{v} {n}" for v, n in sorted(by_venue.items())))
