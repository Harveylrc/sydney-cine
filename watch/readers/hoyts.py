"""Hoyts (B89). The scraper reads the API per cinema (sessions/{cinemaId}) and its
movies/ list. The check reads:
- each cinema's page on www.hoyts.com.au (another host and system, server-rendered):
  today's sessions with the titles as the cinema shows them;
- for the rest of the week, the API's all-cinemas list (/sessions, one call; another
  endpoint and cache) with the films' names from movies/now-showing.
"""

from datetime import date, timedelta

from bs4 import BeautifulSoup

from watch.compare import Session, Theirs
from watch.readers import Polite, clock

API = "https://apim-aea.hoyts.com.au/cinemaapi-au-live/api"
SITE = "https://www.hoyts.com.au"
CINEMAS = {
    "BANKTN": "bankstown",
    "WESCIN": "blacktown",
    "BROADW": "broadway",
    "CHWOOD": "chatswood-mandarin",
    "CWFFLD": "chatswood-westfield",
    "CROCIN": "cronulla",
    "EGDENS": "eastgardens",
    "SHOWGR": "entertainment-quarter",
    "MTDRTT": "mt-druitt",
    "PENRTH": "penrith",
    "WGHMAL": "warringah-mall",
    "WETHER": "wetherill-park",
}


def parse_cinema_page(html: str, today: date) -> list[Session]:
    """Today's sessions on www.hoyts.com.au/cinemas/{slug}."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for item in soup.select(".movies-list__item"):
        link = item.select_one("a.movies-list__link")
        if link is None:
            continue
        title = link.get_text(" ", strip=True)
        for session in item.select(".sessions__item a.session"):
            when = session.select_one(".session__time")
            if when is not None:
                out.append(Session(today.isoformat(), clock(when.get_text(strip=True)), title))
    return out


def parse_all_sessions(sessions: list[dict], names: dict[str, str]) -> dict[str, list[Session]]:
    """The API's all-cinemas list -> sessions per Hoyts cinemaId (Sydney only)."""
    out: dict[str, list[Session]] = {}
    for s in sessions:
        if s.get("cinemaId") not in CINEMAS or s.get("movieId") not in names:
            continue
        out.setdefault(s["cinemaId"], []).append(
            Session(s["date"][:10], s["date"][11:16], names[s["movieId"]])
        )
    return out


def read(polite: Polite, today: date) -> list[Theirs]:
    movies = polite.get(f"{API}/movies/").json()
    names = {  # one film can carry several ids: "HO00008129,HO00011223"
        vista.strip(): m["name"].strip()
        for m in movies
        if m.get("name")
        for vista in (m.get("vistaId") or "").split(",")
        if vista.strip()
    }
    week = parse_all_sessions(polite.get(f"{API}/sessions").json(), names)
    later = {(today + timedelta(days=i)).isoformat() for i in range(1, 7)}
    out = []
    for cinema, slug in CINEMAS.items():
        page = parse_cinema_page(polite.get(f"{SITE}/cinemas/{slug}").text, today)
        rest = [s for s in week.get(cinema, []) if s.day in later]
        out.append(
            Theirs(
                venue=f"hoyts-{slug}",
                sessions=page + rest,
                days={today.isoformat(), *later},
                source=f"{SITE}/cinemas/{slug} (today); {API}/sessions (the week)",
            )
        )
    return out
