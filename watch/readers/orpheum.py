"""Hayden Orpheum (B89). The scraper reads /api/movie/playing-now (every film with
its sessions). The site has no server-rendered page with times (the browser builds
them), so the check reads each film's own record, /api/movie/{url}, for films taken
from the sitemap (not from playing-now), a different stretch each night. Same
Orpheum system: catches our mistakes and a playing-now list that drops films or
sessions, not the Orpheum's own.
"""

import re
from datetime import date, timedelta

from watch.compare import Session, Theirs
from watch.readers import Polite, clock, rotate

SITE = "https://www.orpheum.com.au"
VENUE = "orpheum"
FILMS_A_NIGHT = 8


def parse_sitemap(xml: str) -> list[str]:
    return sorted(set(re.findall(r"<loc>[^<]*/movie/([^<]+?)/?</loc>", xml)))


def parse_film(record: dict) -> list[Session]:
    title = (record.get("movieData") or {}).get("title") or ""
    out = []
    for day, items in (record.get("timesList") or {}).items():
        for item in items or []:
            if item.get("time"):
                out.append(Session(day[:10], clock(item["time"]), title))
    return out


def read(polite: Polite, today: date) -> list[Theirs]:
    films = parse_sitemap(polite.get(f"{SITE}/sitemap.xml").text)
    week = {(today + timedelta(days=i)).isoformat() for i in range(7)}
    sessions, titles, tried = [], set(), 0
    for slug in rotate(films, today, len(films)):
        if len(titles) >= FILMS_A_NIGHT or tried >= FILMS_A_NIGHT * 4:
            break
        tried += 1
        found = parse_film(polite.get(f"{SITE}/api/movie/{slug}").json())
        upcoming = [s for s in found if s.day in week]
        if upcoming:  # the sitemap also lists old films: count only films on this week
            sessions += upcoming
            titles.add(upcoming[0].title)
    return [
        Theirs(
            VENUE, sessions, week, films=titles, source=f"{SITE}/api/movie/… ({len(titles)} films)"
        )
    ]
