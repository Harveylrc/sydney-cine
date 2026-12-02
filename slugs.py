"""Film addresses (B91; DECISIONS 2026-12-02 v3.5): /film/<slug>.

A film's slug is its title and year in plain lower-case words ("Wild Horse Nine"
(2026) -> "wild-horse-nine-2026"). It is the same every night: a film keeps last
night's slug (export.py reads last night's data.json). Only a film arriving for the
first time gets a new one, and when that one is already taken it gets the film's
TMDB number on the end ("dune-2021-438631"), so no two films ever share an address.
"""

import re
import unicodedata


def base_slug(title: str, year: int | None) -> str:
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ").replace("'", "").replace("’", "")
    words = re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "film"
    return f"{words}-{year}" if year else words


def suffix(film_id: str) -> str:
    number = film_id.split(":", 1)[-1]
    return (
        number if number.isdigit() else re.sub(r"[^a-z0-9]+", "-", number.lower()).strip("-")[:12]
    )


def assign(films: list[dict], previous: list[dict] | None = None) -> None:
    """Give each film in films a "slug": last night's where it had one, else a new one."""
    before = {f["id"]: f["slug"] for f in previous or [] if f.get("slug")}
    taken: set[str] = set()
    for film in films:  # keep last night's first, so a newcomer never takes one
        slug = before.get(film["id"])
        if slug and slug not in taken:
            film["slug"] = slug
            taken.add(slug)
        else:
            film.pop("slug", None)
    for film in sorted(films, key=lambda f: f["id"]):
        if film.get("slug"):
            continue
        slug = base_slug(film["title"], film.get("year"))
        if slug in taken:
            slug = f"{slug}-{suffix(film['id'])}"
        n = 2
        while slug in taken:  # never in practice: the id is unique
            slug, n = f"{slug}-{n}", n + 1
        film["slug"] = slug
        taken.add(slug)
