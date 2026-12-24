"""Letterboxd ratings, gathered each night (B69; DECISIONS 2026-11-30 v3.1 (5)).

Harvey's decision, against Fable's advice: Letterboxd's terms say content must not
be exported from the service without permission, and its API is not open to
projects like this one. So the rules below are all kept, every night:

- robots.txt is read at the start of every run and only pages it allows are
  fetched (its rules use * wildcards, which Python's own robots reader ignores,
  so they are matched here);
- our usual User-Agent, and at most one request a second;
- a film is read again at most once every MAX_AGE (14 days); answers live in the
  lookup cache (cache/tmdb.sqlite, table `letterboxd`). Except (Harvey, 2026-12-01):
  a film released within RECENT (about 3 months), or not released yet, for which
  Letterboxd shows no rating, is read again after MAX_AGE_NO_RATING (2 days), so a
  new film's rating appears soon after Letterboxd releases it;
- at most MAX_REQUESTS requests in one night, films never read before first;
- **if Letterboxd refuses us (403 or 429, a challenge or block page) the run stops
  reading at once and keeps what it has.** Nothing here works around a refusal:
  no other addresses, no browser disguise, no retries. Any other unexpected answer
  stops the run too.

Finding a film (B95): Letterboxd's shortcut from a TMDB id (/tmdb/<id>/) has asked
robots for a browser check since mid-December 2026, so it is never asked. Its film
pages answer us as before. A film's page is found from its TMDB titles and year
(names_for: "dune-part-three", then "dune-part-three-2026") and believed only when
the page itself names the same TMDB id; no match means "not found", never a guess.
The name is the film's Letterboxd name (B72 needs it) and is kept, so a re-read
takes one request. The
average rating (out of 5) and the number of ratings come from the page's JSON-LD
block; Letterboxd shows no average for a film with too few ratings.
"""

import json
import logging
import re
import sqlite3
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial
from urllib.parse import urlsplit

import requests

from scrapers import USER_AGENT

log = logging.getLogger("letterboxd")

BASE = "https://letterboxd.com"
AGENT = "sydney-cine"  # our User-Agent's product token, as robots.txt names agents
MAX_AGE = timedelta(days=14)
MAX_AGE_NO_RATING = timedelta(days=2)  # recent films with no rating yet
RECENT = timedelta(days=92)  # "released within the last 3 months"
MAX_AGE_NOT_FOUND = timedelta(days=7)  # no page found under its names
MAX_NAMES = 4  # names tried for one film
MAX_REQUESTS = 150  # a night, robots.txt included
MIN_INTERVAL = 1.0  # seconds between requests
REDIRECTS = {301, 302, 303, 307, 308}
# Cloudflare's challenge and block pages. (Ordinary pages load Cloudflare's
# "challenge-platform" script too, so that alone means nothing.)
BLOCK_PAGE = re.compile(
    r"<title>\s*(?:Just a moment|Attention Required|Access denied)", re.IGNORECASE
)
LD_JSON = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.DOTALL)
FILM_PATH = re.compile(r"/film/([^/]+)/")
TMDB_LINK = re.compile(r"themoviedb\.org/movie/(\d+)")  # the film page's own TMDB link


@dataclass(frozen=True)
class Film:
    """One film's Letterboxd answer. slug None: not on Letterboxd. rating None:
    Letterboxd shows no average (too few ratings)."""

    slug: str | None
    rating: float | None = None
    count: int | None = None


class Refused(Exception):
    """Letterboxd said no (or answered in a way we don't understand): stop."""


class OutOfRequests(Exception):
    """Tonight's MAX_REQUESTS are used up."""


# ---- robots.txt ----


def robots_rules(text: str, agent: str = AGENT) -> list[tuple[bool, str]]:
    """(allow, path pattern) rules of the group that names our agent, else of the
    `*` group."""
    groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[bool, str]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        field, value = (part.strip() for part in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if rules:  # a new group starts
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
        elif field in ("allow", "disallow") and agents:
            if value:  # an empty Disallow allows everything
                rules.append((field == "allow", value))
    if agents:
        groups.append((agents, rules))
    for wanted in (agent.lower(), "*"):
        found = [r for names, group in groups if wanted in names for r in group]
        if found or any(wanted in names for names, _ in groups):
            return found
    return []


def _pattern(rule: str) -> re.Pattern:
    body = re.escape(rule.rstrip("$")).replace(r"\*", ".*")
    return re.compile(body + ("$" if rule.endswith("$") else ""))


def allowed(rules: list[tuple[bool, str]], path: str) -> bool:
    """The longest matching rule decides; Allow wins a tie; no match allows."""
    best: tuple[int, bool] | None = None
    for allow, rule in rules:
        if _pattern(rule).match(path):
            key = (len(rule), allow)
            if best is None or key > best:
                best = key
    return True if best is None else best[1]


# ---- one film page ----


def parse_film(html: str) -> Film | None:
    """The film's name, average rating and number of ratings from its page's JSON-LD,
    or None when the page has no film in it."""
    for block in LD_JSON.findall(html):
        text = re.sub(r"/\*.*?\*/", "", block, flags=re.DOTALL).strip()  # CDATA comments
        try:
            data = json.loads(text)
        except ValueError:
            continue
        if data.get("@type") != "Movie":
            continue
        found = FILM_PATH.search(data.get("url") or "")
        aggregate = data.get("aggregateRating") or {}
        value, count = aggregate.get("ratingValue"), aggregate.get("ratingCount")
        return Film(
            found.group(1) if found else None,
            None if value is None else float(value),
            None if count is None else int(count),
        )
    return None


def names_for(titles: list[str], year: int | None) -> list[str]:
    """The names Letterboxd would give a film with these titles, best first: each title,
    then with its year (used when an earlier film has the plain name). At most
    MAX_NAMES: each is a request."""
    names = []
    for title in titles:
        if name := _name(title):
            names += [name] + ([f"{name}-{year}"] if year else [])
    return list(dict.fromkeys(names))[:MAX_NAMES]


def _name(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['`]", "", plain)).strip("-")


def refused(response: requests.Response) -> str | None:
    """Why the answer is a refusal, or None."""
    if response.status_code in (403, 429):
        return f"HTTP {response.status_code}"
    if response.headers.get("cf-mitigated"):
        return f"Cloudflare {response.headers['cf-mitigated']}"
    if response.status_code == 200 or response.status_code >= 500:
        if BLOCK_PAGE.search(response.text[:5000]):
            return f"a block or challenge page (HTTP {response.status_code})"
    return None


class Letterboxd:
    def __init__(
        self,
        session: requests.Session | None = None,
        max_requests: int = MAX_REQUESTS,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.max_requests = max_requests
        self.requests = 0
        self.rules: list[tuple[bool, str]] | None = None
        self._sleep, self._clock, self._last = sleep, clock, None

    def _get(self, path: str) -> requests.Response:
        if self.requests >= self.max_requests:
            raise OutOfRequests
        if self.rules is not None and not allowed(self.rules, path):
            raise Refused(f"robots.txt does not allow {path}")
        if self._last is not None:
            wait = MIN_INTERVAL - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self.requests += 1
        try:
            response = self.session.get(BASE + path, timeout=30, allow_redirects=False)
        except requests.RequestException as error:
            raise Refused(f"no answer for {path} ({error.__class__.__name__})") from error
        finally:
            self._last = self._clock()
        if reason := refused(response):
            raise Refused(f"{reason} for {path}")
        return response

    def read_robots(self) -> None:
        response = self._get("/robots.txt")
        if response.status_code != 200:
            raise Refused(f"robots.txt answered HTTP {response.status_code}")
        self.rules = robots_rules(response.text)

    def _page(self, slug: str) -> tuple[Film, set[str]] | None:
        """One film page and the TMDB ids it names; None when there is no such page.
        A film renamed on Letterboxd redirects to its new name: followed once."""
        for _ in range(2):
            response = self._get(f"/film/{slug}/")
            if response.status_code not in REDIRECTS:
                break
            found = FILM_PATH.fullmatch(urlsplit(response.headers.get("Location", "")).path)
            if not found:
                break
            slug = found.group(1)
        if response.status_code == 404 or response.status_code in REDIRECTS:
            return None
        if response.status_code != 200:
            raise Refused(f"/film/{slug}/ answered HTTP {response.status_code}")
        film = parse_film(response.text)
        if film is None:  # a 200 with no film in it: treat it as a block page
            raise Refused(f"/film/{slug}/ had no film in it")
        ids = set(TMDB_LINK.findall(response.text))
        return Film(film.slug or slug, film.rating, film.count), ids

    def film(
        self, tmdb_id: int, slug: str | None = None, names: Callable[[], list[str]] = list
    ) -> Film:
        """Read one film: by its Letterboxd name when we know it, else by the likely
        names (names_for), believing only a page that names this TMDB id."""
        if slug and (page := self._page(slug)):
            return page[0]
        for name in names():
            if name != slug and (page := self._page(name)) and str(tmdb_id) in page[1]:
                return page[0]
        return Film(None)


# ---- the cache and the night's run ----


class Store:
    """Letterboxd answers in the lookup cache, per TMDB id."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.execute(
            """CREATE TABLE IF NOT EXISTS letterboxd (  -- B69
                tmdb_id INTEGER PRIMARY KEY,
                slug TEXT, rating REAL, rating_count INTEGER,
                fetched TEXT  -- ISO date it was read
            )"""
        )

    def all(self) -> dict[int, tuple[Film, date]]:
        rows = self.db.execute(
            "SELECT tmdb_id, slug, rating, rating_count, fetched FROM letterboxd"
        )
        return {r[0]: (Film(r[1], r[2], r[3]), date.fromisoformat(r[4])) for r in rows}

    def put(self, tmdb_id: int, film: Film, today: date) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO letterboxd VALUES (?, ?, ?, ?, ?)",
            (tmdb_id, film.slug, film.rating, film.count, today.isoformat()),
        )
        self.db.commit()


@dataclass
class Report:
    reachable: bool | None = None  # None: nothing was due, so nothing was asked
    refused: str | None = None
    requests: int = 0
    read: int = 0
    left: int = 0  # due but not read tonight


def recent(release: date | None, today: date) -> bool:
    """Released within RECENT, or not released yet. No date: not recent."""
    return release is not None and release >= today - RECENT


def gather(
    tmdb_ids: list[int],
    store: Store,
    client: Letterboxd,
    today: date,
    released: dict[int, date | None] | None = None,
    names: Callable[[int], list[str]] = lambda tmdb_id: [],
) -> tuple[dict[int, Film], Report]:
    """Read the films that are due, in the order given, films never read first; then
    tmdb id -> Film for every listed film we have an answer for, however old.
    released: tmdb id -> TMDB release date, for the two-day re-read of recent films
    with no rating. names: tmdb id -> its likely names, asked only for a film to be found.
    Stops at once when Letterboxd refuses us, and at the night's
    request limit."""
    released = released or {}
    known = store.all()

    def due(i: int) -> bool:
        film, fetched = known[i]
        if film.rating is None and recent(released.get(i), today):
            return fetched <= today - MAX_AGE_NO_RATING
        if film.slug is None:
            return fetched <= today - MAX_AGE_NOT_FOUND
        return fetched <= today - MAX_AGE

    new = [i for i in tmdb_ids if i not in known]
    stale = sorted((i for i in tmdb_ids if i in known and due(i)), key=lambda i: known[i][1])
    due = new + stale
    report = Report(left=len(due))
    if due:
        try:
            client.read_robots()
            report.reachable = True
            for tmdb_id in due:
                slug = known[tmdb_id][0].slug if tmdb_id in known else None
                film = client.film(tmdb_id, slug, partial(names, tmdb_id))
                store.put(tmdb_id, film, today)
                known[tmdb_id] = (film, today)
                report.read += 1
        except OutOfRequests:
            pass
        except Refused as reason:
            report.refused = str(reason)
            report.reachable = False
            log.warning("Letterboxd refused us (%s): stopped reading for tonight", reason)
        report.left = len(due) - report.read
    report.requests = client.requests
    return {i: known[i][0] for i in tmdb_ids if i in known}, report


def log_report(report: Report) -> None:
    if report.reachable is None and not report.refused:
        log.info("Letterboxd: nothing due tonight")
        return
    log.info(
        "Letterboxd: %s; %d films read in %d requests; %d still due",
        f"refused ({report.refused})" if report.refused else "reachable",
        report.read,
        report.requests,
        report.left,
    )
