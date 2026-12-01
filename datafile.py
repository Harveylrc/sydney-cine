"""The lean data.json (B81): sessions as rows of values, nothing the page can work out.

export.py builds full session rows (film, title, venue, regions, start, day, time,
late, type, attributes, booking_url, and stale for a kept night) and works with
those. Only when data.json is written are they made lean, and when last night's
data.json is read back they are made full again:

    "sessions": {
      "columns": ["film", "venue", "start", "title", "type", "attributes", "link"],
      "venues": ["hoyts-broadway", ...],          # a row's venue is a place in this list
      "links": {"hoyts-broadway": ["https://…sessionId=", ""], ...},  # links: start, end
      "rows": [[0, 3, "2026-12-01T09:30", 0, "new_release", 0, "88132"], ...]
    }

- film: the film's place in data["films"]; venue: its place in sessions.venues.
- start: Sydney time to the minute ("2026-12-01T09:30"); the day (a session before
  5 am belongs to the day before), the "9:30 am" label and "late" follow from it.
- title: 0 when it is the film's own title. type: 0 for none. attributes: 0 for none.
- link: the booking link between its cinema's common start and end; null for none.
- An eighth value, 1, marks a session kept from last night for a broken venue.
- A row's regions are its cinema's (data["venues"][slug]["regions"]).
The first-seen history ("seen") is not in data.json any more: the page never used
it; export.py keeps it in seen.json.
The page turns rows back into full sessions as data.json arrives (expandSessions()
in public/index.html); tests check both sides agree.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SYDNEY = ZoneInfo("Australia/Sydney")
COLUMNS = ["film", "venue", "start", "title", "type", "attributes", "link"]
LATE_NIGHT_END = time(5, 0)  # as export.py


def _common_link(urls: list[str]) -> list[str]:
    """[start, end] shared by every booking link of one cinema."""
    start = urls[0]
    for url in urls:
        while not url.startswith(start):
            start = start[:-1]
    rests = [url[len(start) :] for url in urls]
    end = rests[0]
    for rest in rests:
        while not rest.endswith(end):
            end = end[1:]
    return [start, end]


def compact(data: dict) -> dict:
    """data with full session rows -> the lean data.json (without "seen")."""
    out = {k: v for k, v in data.items() if k not in ("showings", "seen")}
    films = {film["id"]: i for i, film in enumerate(data["films"])}
    titles = {film["id"]: film["title"] for film in data["films"]}
    venues = sorted({row["venue"] for row in data["showings"]})
    place = {slug: i for i, slug in enumerate(venues)}
    by_venue: dict[str, list[str]] = {}
    for row in data["showings"]:
        if row.get("booking_url"):
            by_venue.setdefault(row["venue"], []).append(row["booking_url"])
    links = {slug: _common_link(urls) for slug, urls in by_venue.items()}
    rows = []
    for row in data["showings"]:
        url = row.get("booking_url")
        link = None
        if url:
            start, end = links[row["venue"]]
            link = url[len(start) : len(url) - len(end)]
        values = [
            films[row["film"]],
            place[row["venue"]],
            datetime.fromisoformat(row["start"]).strftime("%Y-%m-%dT%H:%M"),
            0 if row["title"] == titles[row["film"]] else row["title"],
            row.get("type") or 0,
            row.get("attributes") or 0,
            link,
        ]
        if row.get("stale"):
            values.append(1)
        rows.append(values)
    out["sessions"] = {"columns": COLUMNS, "venues": venues, "links": links, "rows": rows}
    return out


def time_label(start: datetime) -> str:
    return f"{start.hour % 12 or 12}:{start.minute:02d} {'am' if start.hour < 12 else 'pm'}"


def expand(data: dict | None) -> dict | None:
    """A data.json, lean or from before B81 -> data with full session rows."""
    if not data or "sessions" not in data:
        return data
    s = data["sessions"]
    out = {k: v for k, v in data.items() if k != "sessions"}
    films = data["films"]
    rows = []
    for values in s["rows"]:
        film, venue, start, title, kind, attributes, link = values[:7]
        slug = s["venues"][venue]
        when = datetime.fromisoformat(start).replace(tzinfo=SYDNEY)
        day: date = when.date() - timedelta(days=1) if when.time() < LATE_NIGHT_END else when.date()
        url = None
        if link is not None:
            head, tail = s["links"][slug]
            url = head + link + tail
        row = {
            "film": films[film]["id"],
            "title": films[film]["title"] if title == 0 else title,
            "venue": slug,
            "regions": data["venues"].get(slug, {}).get("regions", []),
            "start": when.isoformat(),
            "day": day.isoformat(),
            "time": time_label(when),
            "late": when.time() < LATE_NIGHT_END,
            "type": kind or None,
            "attributes": attributes or [],
            "booking_url": url,
        }
        if len(values) > 7 and values[7]:
            row["stale"] = True
        rows.append(row)
    out["showings"] = rows
    return out
