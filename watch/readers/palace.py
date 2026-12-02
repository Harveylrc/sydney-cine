"""Palace (B89). The scraper reads each cinema's page (/cinemas/{slug}). The check
reads film pages (/movies/{slug}, each with that film's sessions at every Palace),
for a few films from /movies/now-showing, a different stretch of the list each
night. Same Vista data underneath, so it cannot catch Palace's own mistakes; it
catches ours (dropped films or sessions, wrong times, mixed-up cinemas). Palace
writes Sydney times with a trailing Z (DECISIONS P1): read as Sydney time.
"""

import json
import re
from datetime import date, timedelta

import requests

from watch.compare import Session, Theirs
from watch.readers import Polite, rotate

SITE = "https://www.palacecinemas.com.au"
CINEMAS = {"200": "palace-central", "129": "palace-norton-street", "210": "palace-moore-park"}
FILMS_A_NIGHT = 4
ENOUGH = 8  # sessions per cinema in the week before stopping early


def next_data(html: str) -> dict:
    found = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not found:
        raise ValueError("no __NEXT_DATA__ on the page")
    return json.loads(found.group(1))["props"]["pageProps"]


def parse_now_showing(html: str) -> list[tuple[str, str]]:
    movies = next_data(html).get("movies") or []
    movies = sorted(
        movies, key=lambda m: (m.get("nowShowingOrder") is None, m.get("nowShowingOrder"))
    )
    return [(m["slug"], m["title"]) for m in movies if m.get("slug")]


def parse_film_page(html: str) -> dict[str, list[Session]]:
    out: dict[str, list[Session]] = {}
    for film in next_data(html).get("sessions") or []:
        title = film.get("title") or film.get("movieTitle") or ""
        for s in film.get("sessions") or []:
            venue = CINEMAS.get(str(s.get("cinemaId")))
            if venue and s.get("date"):
                when = s["date"].rstrip("Z")
                out.setdefault(venue, []).append(Session(when[:10], when[11:16], title))
    return out


def read(polite: Polite, today: date) -> list[Theirs]:
    films = parse_now_showing(polite.get(f"{SITE}/movies/now-showing").text)
    found: dict[str, list[Session]] = {v: [] for v in CINEMAS.values()}
    read_titles: set[str] = set()
    week = {(today + timedelta(days=i)).isoformat() for i in range(7)}
    for slug, title in rotate(films, today, len(films)):
        if len(read_titles) >= FILMS_A_NIGHT and all(
            sum(s.day in week for s in v) >= ENOUGH for v in found.values()
        ):
            break
        if len(read_titles) >= FILMS_A_NIGHT * 3:
            break
        try:
            page = polite.get(f"{SITE}/movies/{slug}").text
        except requests.HTTPError:  # a film listed but without a page: skip it
            continue
        for venue, sessions in parse_film_page(page).items():
            found[venue] += sessions
        read_titles.add(title)
    return [
        Theirs(
            venue,
            sessions,
            week,
            films=read_titles,
            source=f"{SITE}/movies/… ({len(read_titles)} films)",
        )
        for venue, sessions in found.items()
    ]
