"""Ritz Randwick (B89). The scraper reads the dated listing pages
(/now-showing/YYYY-MM-DD). The check reads film pages (/movies/{slug}, another
template), for a few of the films linked from the home page, a different stretch
each night. Same Ritz system underneath: catches our mistakes (dropped films, days
or times mixed up), not the Ritz's own.
"""

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from watch.compare import Session, Theirs
from watch.readers import Polite, clock, rotate

SITE = "https://www.ritzcinemas.com.au"
VENUE = "ritz-randwick"
FILMS_A_NIGHT = 6
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def tab_day(label: str, today: date) -> date | None:
    """'Today', 'Tomorrow', 'Friday', 'Wed 9 Dec' -> a date (the page's own words)."""
    text = label.strip().lower()
    if text == "today":
        return today
    if text == "tomorrow":
        return today + timedelta(days=1)
    if text in WEEKDAYS:
        for ahead in range(2, 8):
            day = today + timedelta(days=ahead)
            if day.weekday() == WEEKDAYS.index(text):
                return day
    found = re.search(r"(\d{1,2})\s+([a-z]{3})", text)
    if found and found.group(2) in MONTHS:
        month, number = MONTHS.index(found.group(2)) + 1, int(found.group(1))
        year = today.year + (1 if month < today.month else 0)
        return date(year, month, number)
    return None


def parse_home(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    return sorted({a["href"].split("?")[0] for a in soup.select('a[href^="/movies/"]')})


def parse_film_page(html: str, today: date) -> tuple[list[Session], set[str], str]:
    soup = BeautifulSoup(html, "html.parser")
    name = soup.select_one("h1.movie-name")
    title = name.get_text(" ", strip=True) if name else ""
    tabs = soup.select(".Tickets .Days .swiper-slide a.btn-primary")
    lists = soup.select(".Tickets ul.Sessions") or soup.select("ul.Sessions")
    sessions, days = [], set()
    for tab, items in zip(tabs, lists, strict=False):
        day = tab_day(tab.get_text(" ", strip=True), today)
        if day is None:
            continue
        days.add(day.isoformat())
        for link in items.select("a.sessions-link"):
            when = link.select_one(".Time")
            if when is not None:
                sessions.append(Session(day.isoformat(), clock(when.get_text(strip=True)), title))
    return sessions, days, title


def read(polite: Polite, today: date) -> list[Theirs]:
    films = parse_home(polite.get(SITE + "/").text)
    sessions, titles = [], set()
    for path in rotate(films, today, FILMS_A_NIGHT):
        found, _days, title = parse_film_page(polite.get(SITE + path).text, today)
        sessions += found
        if title:
            titles.add(title)
    week = {(today + timedelta(days=i)).isoformat() for i in range(7)}
    return [
        Theirs(VENUE, sessions, week, films=titles, source=f"{SITE}/movies/… ({len(titles)} films)")
    ]
