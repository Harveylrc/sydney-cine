"""Event Cinemas (B89). The scraper reads the printable week view
(/Cinema/Print/{slug}, weekday and time per film for the Thu-Wed week). The check
reads the sessions list the cinema pages themselves load, /Cinemas/GetSessions, one
date at a time for all our cinemas at once, with full dates and times. Same Event
system: catches our mistakes (weekday-to-date, the week boundary, dropped or
misread films), not Event's own.
"""

from datetime import date, timedelta

from watch.compare import Session, Theirs
from watch.readers import Polite

SITE = "https://www.eventcinemas.com.au"
IDS = {
    "bondi": 64, "burwood": 58, "campbelltown": 65, "castle-hill": 53,
    "drive-in-blacktown": 5, "ed-square": 94, "george-street": 15, "hornsby": 62,
    "hurstville": 7, "imax-sydney": 96, "liverpool": 19, "macquarie": 55,
    "miranda": 82, "parramatta": 66, "top-ryde-city": 69,
}  # fmt: skip
SLUGS = {str(v): k for k, v in IDS.items()}


def parse_day(payload: dict, asked: str) -> tuple[dict[str, list[Session]], bool]:
    """GetSessions for one date -> sessions per our venue; and whether the answer was
    for the date asked (the site may answer with another day)."""
    data = payload.get("Data") or {}
    right_day = str(data.get("SelectedDate", ""))[:10] in ("", asked)
    out: dict[str, list[Session]] = {}
    for movie in data.get("Movies") or []:
        title = movie.get("Name") or ""
        for cinema in movie.get("CinemaModels") or []:
            slug = cinema.get("Url") or SLUGS.get(str(cinema.get("Id")))
            slug = SLUGS.get(str(cinema.get("Id")), slug)
            for s in cinema.get("Sessions") or []:
                when = s.get("StartTime") or ""
                if len(when) >= 16:
                    out.setdefault(f"event-{slug}", []).append(
                        Session(when[:10], when[11:16], title)
                    )
    return out, right_day


def read(polite: Polite, today: date) -> list[Theirs]:
    found: dict[str, list[Session]] = {f"event-{slug}": [] for slug in IDS}
    days: set[str] = set()
    query = "&".join(f"cinemaIds={i}" for i in IDS.values())
    for ahead in range(7):
        day = (today + timedelta(days=ahead)).isoformat()
        payload = polite.get(f"{SITE}/Cinemas/GetSessions?{query}&date={day}", timeout=90).json()
        per_venue, right_day = parse_day(payload, day)
        if not right_day:
            continue  # not that day's list: leave the day out rather than guess
        days.add(day)
        for venue, sessions in per_venue.items():
            found.setdefault(venue, []).extend(sessions)
    # A late session can come with either date's list: keep each once.
    return [
        Theirs(v, list(dict.fromkeys(s)), days, source=f"{SITE}/Cinemas/GetSessions")
        for v, s in found.items()
    ]
