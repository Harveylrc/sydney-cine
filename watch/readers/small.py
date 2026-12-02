"""The independent cinemas with one page each (B89): Golden Age, Glenbrook,
Roseville, Mount Vic Flicks, Govinda's. Each reads a page other than its scraper's
where there is one (DECISIONS v3.4, "What the check reads").
"""

import json
import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from watch.compare import Session, Theirs
from watch.readers import Polite, clock

MONTHS = (
    "january february march april may june july august september october november december".split()
)


def week_of(today: date) -> set[str]:
    return {(today + timedelta(days=i)).isoformat() for i in range(7)}


def year_for(month: int, day: int, today: date) -> date:
    """A day and month with no year: the one nearest ahead of today."""
    year = today.year + (1 if month < today.month - 1 else 0)
    return date(year, month, day)


# Golden Age: the home page (server-rendered stream of each film and its events);
# the scraper reads /films/now-showing. The home page shows only the films in its
# carousel, so only those films are compared.
GOLDEN_AGE = "https://www.ourgoldenage.com.au/"


def parse_golden_age_home(html: str) -> list[Session]:
    chunks = re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", html, re.S)
    parts = []
    for chunk in chunks:
        try:
            value = json.loads(chunk)
        except ValueError:
            continue
        if len(value) > 1 and isinstance(value[1], str):
            parts.append(value[1])
    stream = "".join(parts)
    decoder = json.JSONDecoder()
    seen: dict[str, Session] = {}
    for found in re.finditer(r'"film":\{"uid"', stream):
        try:
            film, _ = decoder.raw_decode(stream, found.start() + 7)
        except ValueError:
            continue
        for event in film.get("events") or []:
            when = event.get("date")
            key = str(event.get("ferveId") or when)
            if when and key not in seen:
                seen[key] = Session(when[:10], when[11:16], film.get("title") or "")
    return list(seen.values())


def read_golden_age(polite: Polite, today: date) -> list[Theirs]:
    sessions = parse_golden_age_home(polite.get(GOLDEN_AGE).text)
    titles = {s.title for s in sessions}
    return [Theirs("golden-age", sessions, week_of(today), films=titles, source=GOLDEN_AGE)]


# Glenbrook: /sessions/ lists every session on one page; the scraper reads /movies/
# and each film's page.
GLENBROOK = "https://www.glenbrookcinema.com.au/sessions/"


def parse_glenbrook_sessions(html: str, today: date) -> tuple[list[Session], set[str]]:
    soup = BeautifulSoup(html, "html.parser")
    day, out, days = None, [], set()
    for node in soup.select("div.date, div.movie"):
        if "date" in node.get("class", []):
            text = node.find(string=True, recursive=False) or node.get_text(" ", strip=True)
            found = re.search(r"(\d{1,2})\s+([A-Za-z]+)", text)
            day = None
            if found and found.group(2).lower() in MONTHS:
                day = year_for(MONTHS.index(found.group(2).lower()) + 1, int(found.group(1)), today)
                days.add(day.isoformat())
            continue
        if day is None:
            continue
        time_div = node.select_one("div.time")
        title_link = node.select_one("div.title > a")
        if time_div is None or title_link is None:
            continue
        first = time_div.find(string=True, recursive=False) or time_div.get_text(" ", strip=True)
        title = "".join(title_link.find_all(string=True, recursive=False)).strip()
        try:
            out.append(Session(day.isoformat(), clock(first), title))
        except ValueError:
            continue
    return out, days


def read_glenbrook(polite: Polite, today: date) -> list[Theirs]:
    sessions, days = parse_glenbrook_sessions(polite.get(GLENBROOK).text, today)
    return [
        Theirs(
            "glenbrook-cinema", sessions, days & week_of(today) or week_of(today), source=GLENBROOK
        )
    ]


# Roseville: Starlight Cinemas' own pages (the cinema's site, run by Starlight), one
# per date; the scraper reads Veezi's ticketing list. Same Veezi data underneath.
ROSEVILLE = "https://starlightcinemas.com.au/roseville/session-times?date={day}"


def parse_starlight(html: str) -> list[Session]:
    out = []
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items = data.get("@graph", [data]) if isinstance(data, dict) else data
        for item in items:
            if (
                isinstance(item, dict)
                and item.get("@type") == "ScreeningEvent"
                and item.get("startDate")
            ):
                when = item["startDate"]
                out.append(Session(when[:10], when[11:16], item.get("name") or ""))
    return out


def read_roseville(polite: Polite, today: date) -> list[Theirs]:
    sessions, days = [], set()
    for day in sorted(week_of(today)):
        found = parse_starlight(polite.get(ROSEVILLE.format(day=day)).text)
        sessions += found
        days.add(day)
    return [
        Theirs("roseville", list(dict.fromkeys(sessions)), days, source=ROSEVILLE.format(day="…"))
    ]


# Mount Vic Flicks: the home page's films and the events index, then each film's
# own page; the scraper reads /sessions/ (every session on one page).
MVF = "https://mountvicflicks.com.au"


def parse_mvf_index(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select(".postergrid .poster h2 a, h3 a")
    return sorted({a["href"] for a in links if a.get("href", "").startswith("/sessions/")})


def parse_mvf_film(html: str) -> list[Session]:
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.select_one(".movie-intro h1")
    if heading is None:
        return []
    title = "".join(heading.find_all(string=True, recursive=False)).strip()
    out = []
    for line in soup.select(".session-times p"):
        day = line.select_one("span.session_date")
        when = line.select_one("span.session_time")
        if day is None or when is None:
            continue
        try:
            d = datetime.strptime(day.get_text(strip=True).rstrip(": "), "%A, %d %B %Y").date()
            out.append(
                Session(d.isoformat(), clock(when.get_text(strip=True).split("(")[0]), title)
            )
        except ValueError:
            continue
    return out


def read_mvf(polite: Polite, today: date) -> list[Theirs]:
    films = parse_mvf_index(polite.get(MVF + "/").text)
    films += parse_mvf_index(polite.get(MVF + "/sessions/event/").text)
    sessions = []
    for path in sorted(set(films))[:12]:
        if path.rstrip("/").count("/") == 2:  # /sessions/<slug>/ only
            sessions += parse_mvf_film(polite.get(MVF + path).text)
    return [Theirs("mount-vic-flicks", sessions, week_of(today), source=MVF + "/sessions/<film>/")]


# Govinda's: no other page lists sessions (film pages carry no dates or times), so
# the check reads the same /movies page as the scraper, with its own reading of it:
# it catches our parser going wrong, not a fault in the page.
GOVINDAS = "https://www.govindas.com.au/movies"


def parse_govindas(html: str, today: date) -> list[Session]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for block in soup.select("div.movieDay"):
        heading = block.select_one("h2")
        found = re.search(
            r"([A-Za-z]+)\s+(\d{1,2})", heading.get_text(" ", strip=True) if heading else ""
        )
        if not found or found.group(1).lower() not in MONTHS:
            continue
        day = year_for(MONTHS.index(found.group(1).lower()) + 1, int(found.group(2)), today)
        for link in block.select("ul.movieList li > a"):
            name = link.select_one("h3")
            text = link.get_text(" ", strip=True)
            times = re.findall(r"\d{1,2}:\d{2}\s*[ap]m", text, re.I)
            if name is not None and times:
                out.append(
                    Session(day.isoformat(), clock(times[-1]), name.get_text(" ", strip=True))
                )
    return out


def read_govindas(polite: Polite, today: date) -> list[Theirs]:
    page = polite.get(GOVINDAS).content.decode("latin-1")
    return [
        Theirs(
            "govindas",
            parse_govindas(page, today),
            week_of(today),
            source=GOVINDAS + " (the scraper's own page)",
        )
    ]
