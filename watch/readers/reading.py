"""Reading Cinemas (B89). The scraper reads the API's film list per cinema
(/films?status=nowShowing, sessions inside). The site itself is an app with no
sessions in its pages and no other source, so the check reads the same API's
per-film record (/films/{slug}?cinemaId=…, one session per row, with its own date
and time), for a few films a night. Not independent: it catches our mistakes
(title cleaning, time zones, sessions dropped on the way), not Reading's. The
bearer token is used and never saved (save=False), as in the scraper.
"""

from datetime import date, timedelta

from watch.compare import Session, Theirs
from watch.readers import Polite, rotate

API = "https://prod-api.readingcinemas.com.au"
CINEMAS = {"rhodes": "rhodes", "auburn": "auburn", "rouse-hill": "Rousehill"}
FILMS_A_NIGHT = 4


def parse_film(rows: list[dict]) -> list[Session]:
    return [
        Session(r["showDateTime"][:10], r["showDateTime"][11:16], r.get("movieName") or "")
        for r in rows
        if r.get("showDateTime")
    ]


def read(polite: Polite, today: date) -> list[Theirs]:
    token = polite.get(f"{API}/settings/1", save=False).json()["data"]["settings"]["token"]
    auth = {"Authorization": token}
    week = {(today + timedelta(days=i)).isoformat() for i in range(7)}
    out = []
    for venue, cinema_id in CINEMAS.items():
        listing = polite.get(
            f"{API}/films",
            params={"countryId": 1, "cinemaId": cinema_id, "status": "nowShowing", "flag": ""},
            headers=auth,
            save=False,
        ).json()["data"]
        films = sorted((str(f["slug"]), f["name"]) for f in listing if f.get("slug"))
        sessions, titles = [], set()
        for slug, name in rotate(films, today, FILMS_A_NIGHT):
            rows = polite.get(
                f"{API}/films/{slug}",
                params={"countryId": 1, "cinemaId": cinema_id},
                headers=auth,
                save=False,
            ).json()
            rows = rows.get("data", rows) if isinstance(rows, dict) else rows
            found = parse_film(rows or [])
            sessions += found
            titles.add(found[0].title if found else name)
        out.append(
            Theirs(f"reading-{venue}", sessions, week, films=titles, source=f"{API}/films/{{slug}}")
        )
    return out
