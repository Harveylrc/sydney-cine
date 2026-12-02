"""B91 film addresses: plain words and year, unique, the same night to night."""

from slugs import assign, base_slug


def test_plain_words_and_year():
    assert base_slug("Wild Horse Nine", 2026) == "wild-horse-nine-2026"
    assert base_slug("Amélie", 2001) == "amelie-2001"
    assert base_slug("Mission: Impossible – The Final Reckoning", 2025) == (
        "mission-impossible-the-final-reckoning-2025"
    )
    assert base_slug("Hocus Pocus & Friends", None) == "hocus-pocus-and-friends"
    assert base_slug("Disney’s Hexed", 2026) == "disneys-hexed-2026"


def test_unique_and_kept_from_last_night():
    tonight = [
        {"id": "tmdb:2", "title": "Dune", "year": 2021},
        {"id": "tmdb:1", "title": "Dune", "year": 2021},
        {"id": "tmdb:3", "title": "Heat", "year": 1995},
    ]
    assign(tonight)
    slugs = {f["id"]: f["slug"] for f in tonight}
    assert slugs == {"tmdb:1": "dune-2021", "tmdb:2": "dune-2021-2", "tmdb:3": "heat-1995"}
    # Next night tmdb:1 has gone: tmdb:2 keeps its address (it does not take tmdb:1's).
    next_night = [
        {"id": "tmdb:2", "title": "Dune", "year": 2021},
        {"id": "tmdb:3", "title": "Heat (4K)", "year": 1995},
    ]
    assign(next_night, tonight)
    assert {f["id"]: f["slug"] for f in next_night} == {
        "tmdb:2": "dune-2021-2",
        "tmdb:3": "heat-1995",
    }
    # A newcomer whose plain slug is taken gets its number.
    later = [*next_night, {"id": "tmdb:9", "title": "Heat", "year": 1995}]
    assign(later, next_night)
    assert later[-1]["slug"] == "heat-1995-9"
    assert len({f["slug"] for f in later}) == len(later)
