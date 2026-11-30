import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import requests

from enrich import (
    OVERRIDES_PATH,
    Cache,
    ClaudeChooser,
    Match,
    TMDBClient,
    claude_chooser,
    enrich,
    film_details,
    load_overrides,
    load_superhero_overrides,
    lookup_key,
    search_terms,
    superhero_flags,
)
from models import Showing

SYDNEY = ZoneInfo("Australia/Sydney")

LEON = {
    "id": 101,
    "title": "Léon: The Professional",
    "original_title": "Léon",
    "release_date": "1994-09-14",
    "vote_average": 8.3,
    "vote_count": 15000,
    "credits": {
        "crew": [
            {"job": "Director", "name": "Luc Besson"},
            {"job": "Producer", "name": "Patrice Ledoux"},
        ]
    },
}
FANTASTIC_BEASTS = {
    "id": 259316,
    "title": "Fantastic Beasts and Where to Find Them",
    "original_title": "Fantastic Beasts and Where to Find Them",
    "release_date": "2016-11-16",
}
WHERE_TO = {
    "id": 1342322,
    "title": "Where To?",
    "original_title": "Where To?",
    "release_date": "2024-05-01",
    "vote_average": 0.0,
    "vote_count": 0,
    "credits": {"crew": []},
}
PRODUCERS_2005 = {"id": 9899, "title": "The Producers", "release_date": "2005-12-16"}
PRODUCERS_1968 = {
    "id": 30197,
    "title": "The Producers",
    "original_title": "The Producers",
    "release_date": "1968-03-18",
    "vote_average": 7.2,
    "vote_count": 943,
    "credits": {"crew": [{"job": "Director", "name": "Mel Brooks"}]},
}
CO_DIRECTED = {
    "id": 202,
    "title": "La Bola Negra",
    "original_title": "La bola negra",
    "release_date": "2026-09-01",
    "vote_average": 7.1,
    "vote_count": 40,
    "credits": {
        "crew": [
            {"job": "Director", "name": "Anna One"},
            {"job": "Director", "name": "Ben Two"},
        ]
    },
}


class FakeResponse:
    def __init__(self, data, status=200, headers=None):
        self.data, self.status_code, self.headers = data, status, headers or {}

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeTMDB:
    """Stands in for requests.Session: answers TMDB paths from canned data."""

    def __init__(self, search=None, movies=None):
        self.headers = {}
        self.search = search or {}  # query -> list of search results (dicts)
        self.movies = movies or {}  # id -> movie details
        self.calls = []
        self.throttle_next = False

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.throttle_next:
            self.throttle_next = False
            return FakeResponse({}, status=429, headers={"Retry-After": "0"})
        path = url.removeprefix("https://api.themoviedb.org/3")
        if path == "/search/movie":
            return FakeResponse({"results": self.search.get(params["query"], [])})
        return FakeResponse(self.movies[int(path.removeprefix("/movie/"))])

    def searches(self):
        return [params for url, params in self.calls if url.endswith("/search/movie")]


@pytest.fixture
def tmdb():
    return FakeTMDB(
        search={
            "Léon: The Professional": [LEON],
            "La Bola Negra": [CO_DIRECTED],
            "Where To?": [FANTASTIC_BEASTS, WHERE_TO],
            "The Producers": [PRODUCERS_2005, PRODUCERS_1968],
        },
        movies={m["id"]: m for m in (LEON, CO_DIRECTED, WHERE_TO, PRODUCERS_1968)},
    )


@pytest.fixture
def cache(tmp_path):
    return Cache(tmp_path / "tmdb.sqlite")


def run(showings, tmdb, cache, overrides=None, today=None):
    client = TMDBClient("token", session=tmdb, this_year=2026)
    return enrich(showings, client, cache, overrides, today=today)


def showing(title, vista_movie_id=None, hour=19, film_type=None, venue="ritz-randwick"):
    return Showing(
        venue_slug=venue,
        venue_name=venue.replace("-", " ").title(),
        film_title=title,
        start=datetime(2026, 10, 16, hour, 0, tzinfo=SYDNEY),
        vista_movie_id=vista_movie_id,
        film_type=film_type,
    )


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("35mm Léon: The Professional (1994)", ("Léon: The Professional", 1994)),
        ("JIFF: The Producers (1967)", ("The Producers", 1967)),
        ("35mm La Bola Negra", ("La Bola Negra", None)),
        ("The Odyssey - Digital", ("The Odyssey", None)),
        ("Paris, Texas", ("Paris, Texas", None)),
        ("Ranabaali (Telugu, Eng Sub)", ("Ranabaali", None)),
        ("Godzilla Minus Zero  (Japanese, Eng Sub)", ("Godzilla Minus Zero", None)),
        ("(LFF) Liste De Marriage", ("Liste De Marriage", None)),
        ("BFF26 The Man Who Fell to Earth", ("The Man Who Fell to Earth", None)),
        ("JFF26 1ST KISS", ("1ST KISS", None)),
        ("Hitchcock Retro - Psycho 4K Restoration", ("Psycho", None)),
        ("Hitchcok Retro - Rebecca 4K Restoration", ("Rebecca", None)),
        ("JFF 2026 - Pitfall on 35mm Film", ("Pitfall", None)),
        ("Casino Royale - 20th Anniversary 4K Restoration", ("Casino Royale", None)),
        ("La La Land 10th Anniversary + Live Performance", ("La La Land", None)),
        ("GIANT – The Play Preview Event", ("GIANT – The Play", None)),
        (
            "George Michael - The Faith Tour Special Event",
            ("George Michael - The Faith Tour", None),
        ),
        ("Pressure - Preview Event", ("Pressure", None)),
        ("Super Nature - First Films Opening Night Film", ("Super Nature", None)),
        ("JIFF 26: The Sea", ("The Sea", None)),
        ("HYBE Cheering Party 3D", ("HYBE Cheering Party", None)),
        ("3D A Beautiful Planet", ("A Beautiful Planet", None)),
        ("Jailer 2 (Tamil)", ("Jailer 2", None)),
        ("Jailer 2 - Telugu", ("Jailer 2", None)),
        ("3D", ("3D", None)),
        ("EXHIBITION ON SCREEN: Monet, 90'", ("EXHIBITION ON SCREEN: Monet", None)),
        ("Paris, Texas", ("Paris, Texas", None)),
        ("Highlander - Christopher Lambert Live Q&A", ("Highlander", None)),
        (
            "Two of Us - The Songs of Simon & Garfunkel Live",
            ("Two of Us - The Songs of Simon & Garfunkel Live", None),
        ),
        (
            "Ozzy & Black Sabbath - Back to the Beginning",
            ("Ozzy & Black Sabbath - Back to the Beginning", None),
        ),
        ("Avengers Endgame: Encore", ("Avengers Endgame", None)),
        (
            "Stray Kids World Tour <Run It> Live Viewing (Encore)",
            ("Stray Kids World Tour <Run It> Live Viewing", None),
        ),
        ("Rocky (1976) - 50th Anniversary", ("Rocky", 1976)),
        ("Always Yours, Never Mine (Tagalog, Eng Sub)", ("Always Yours, Never Mine", None)),
        # B69b: event and festival wrappers around a known film.
        ("Polish Film Festival - The Altar Boys", ("The Altar Boys", None)),
        ("Disney's Hexed", ("Hexed", None)),
        ("Dune: Part Two - Re-issue", ("Dune: Part Two", None)),
        ("Die Hard - Christmas Event", ("Die Hard", None)),
        ("It's A Wonderful Life - Christmas Screening", ("It's A Wonderful Life", None)),
        ("Home Alone Christmas Event + Choir Performance", ("Home Alone", None)),
        ("Behemoth! Sydney Gala Screening", ("Behemoth!", None)),
        ("Festive Fun with Peppa Cinema Experience", ("Festive Fun with Peppa", None)),
        ("Hadoota  (Arabic)", ("Hadoota", None)),
        ("Ramayana (Hindi with English subs)", ("Ramayana", None)),
        ("Ramayana (Hindi with English subs) (2026)", ("Ramayana", 2026)),
        ("Avengers: Doomsday [Chinese Simplifed Subtitled]", ("Avengers: Doomsday", None)),
        ("Breakfast At Tiffany's - Valentine's Day Event", ("Breakfast At Tiffany's", None)),
        # Not one film: left as it is, so it stays unmatched.
        ("Dune - Double Feature", ("Dune - Double Feature", None)),
        ("Heated Rivalry: Season 1 Marathon", ("Heated Rivalry: Season 1 Marathon", None)),
    ],
)
def test_search_terms(raw, expected):
    assert search_terms(raw) == expected


def test_title_match_fills_fields(tmdb, cache):
    [s] = run([showing("35mm Léon: The Professional (1994)")], tmdb, cache)
    assert (s.tmdb_id, s.year, s.director, s.rating) == (101, 1994, "Luc Besson", 8.3)
    assert s.film_title == "35mm Léon: The Professional (1994)"  # venue title kept
    assert tmdb.searches() == [{"query": "Léon: The Professional", "include_adult": "false"}]


def test_bearer_token_sent(tmdb, cache):
    run([showing("La Bola Negra")], tmdb, cache)
    assert tmdb.headers["Authorization"] == "Bearer token"


def test_multiple_directors_joined(tmdb, cache):
    [s] = run([showing("La Bola Negra")], tmdb, cache)
    assert s.director == "Anna One, Ben Two"


def test_each_title_queried_once_per_run(tmdb, cache):
    out = run([showing("La Bola Negra", hour=h) for h in (13, 16, 19)], tmdb, cache)
    assert [s.tmdb_id for s in out] == [202, 202, 202]
    assert len(tmdb.searches()) == 1


def test_cache_persists_across_runs(tmdb, tmp_path):
    run([showing("La Bola Negra")], tmdb, Cache(tmp_path / "db.sqlite"))
    tmdb.calls.clear()
    [s] = run([showing("35mm La Bola Negra")], tmdb, Cache(tmp_path / "db.sqlite"))
    assert s.tmdb_id == 202
    assert tmdb.calls == []


def test_vista_id_shared_across_venue_titles(tmdb, cache):
    out = run(
        [
            showing("Léon: The Professional", vista_movie_id="HO00001234"),
            showing("LEON - THE PROFESSIONAL (MA15+)", vista_movie_id="HO00001234"),
        ],
        tmdb,
        cache,
    )
    assert [s.tmdb_id for s in out] == [101, 101]
    assert len(tmdb.searches()) == 1


def test_vista_ids_are_per_chain(tmdb, cache):
    out = run(
        [
            showing("Léon: The Professional", vista_movie_id="HO00001234", venue="hoyts-broadway"),
            showing("La Bola Negra", vista_movie_id="HO00001234", venue="palace-central"),
        ],
        tmdb,
        cache,
    )
    assert [s.tmdb_id for s in out] == [101, 202]
    assert cache.get("vista:hoyts:HO00001234").tmdb_id == 101


def test_unmatched_logged_and_kept(tmdb, cache, caplog):
    labyrinth = showing("Labyrinth – 40th Anniversary Live Show & Screening")
    with caplog.at_level(logging.WARNING, logger="enrich"):
        out = run([labyrinth, showing("La Bola Negra")], tmdb, cache)
    assert out[0] == labyrinth
    assert out[1].tmdb_id == 202
    assert "Labyrinth – 40th Anniversary" in caplog.text


def test_misses_cached_too(tmdb, cache):
    run([showing("Unknown Film")], tmdb, cache)
    run([showing("Unknown Film")], tmdb, cache)
    assert len(tmdb.searches()) == 1
    assert cache.get("title:unknown film|") == Match(tmdb_id=None)


def test_a_miss_is_looked_up_again_after_three_days(tmdb, cache):
    """B69b: a film TMDB lacked when it was first listed is found later."""
    first = date(2026, 11, 1)
    run([showing("La Bola Negra", vista_movie_id="HO1")], FakeTMDB(), cache, today=first)
    assert (
        run(
            [showing("La Bola Negra", vista_movie_id="HO1")],
            tmdb,
            cache,
            today=first + timedelta(days=3),
        )[0].tmdb_id
        is None
    )
    assert tmdb.searches() == []
    [s] = run(
        [showing("La Bola Negra", vista_movie_id="HO1")],
        tmdb,
        cache,
        today=first + timedelta(days=4),
    )
    assert s.tmdb_id == 202


def test_not_a_film_is_not_asked_again(tmdb, cache):
    cache.put("title:a tribute band live|", Match(tmdb_id=None, is_film=False), date(2026, 1, 1))
    run([showing("A Tribute Band Live")], tmdb, cache, today=date(2026, 11, 1))
    assert tmdb.searches() == []


def test_retries_after_429(tmdb, cache):
    tmdb.throttle_next = True
    [s] = run([showing("La Bola Negra")], tmdb, cache)
    assert s.tmdb_id == 202
    assert len(tmdb.searches()) == 2


def test_popular_but_different_title_rejected(tmdb, cache):
    # TMDB ranks Fantastic Beasts first for "Where To?"; only the exact title counts.
    [s] = run([showing("JIFF: Where To?")], tmdb, cache)
    assert s.tmdb_id == 1342322


def test_venue_year_within_one_of_tmdb(tmdb, cache):
    # The Ritz says 1967 (premiere); TMDB dates it 1968. The 2005 remake must not win.
    [s] = run([showing("JIFF: The Producers (1967)")], tmdb, cache)
    assert (s.tmdb_id, s.year, s.director) == (30197, 1968, "Mel Brooks")


def test_year_too_far_rejected(tmdb, cache):
    [s] = run([showing("The Producers (1990)")], tmdb, cache)
    assert s.tmdb_id is None


def test_no_title_match_is_a_miss():
    tmdb = FakeTMDB(search={"The Sea": [FANTASTIC_BEASTS]})
    assert TMDBClient("token", session=tmdb).find("The Sea", None) == Match(tmdb_id=None)


def test_unrated_film_has_no_rating(tmdb, cache):
    [s] = run([showing("JIFF: Where To?")], tmdb, cache)
    assert s.rating is None


def test_accents_ignored_in_title_match():
    resistance = {
        "id": 1165366,
        "title": "De Gaulle: Résistance",
        "release_date": "2026-06-01",
        "vote_average": 7.8,
        "vote_count": 12,
        "credits": {"crew": [{"job": "Director", "name": "Antonin Baudry"}]},
    }
    tmdb = FakeTMDB(search={"De Gaulle: Resistance": [resistance]}, movies={1165366: resistance})
    assert TMDBClient("token", session=tmdb).find("De Gaulle: Resistance", None).tmdb_id == 1165366


# --- B3b: no-year tiebreak and overrides --------------------------------------

BARBARA_WALTERS = {
    "id": 1309019,
    "title": "Barbara Walters: Tell Me Everything",
    "release_date": "2025-03-21",
}
TELL_ME_UNDATED = {
    "id": 1485945,
    "title": "Tell Me Everything",
    "original_title": "Tell Me Everything",
    "release_date": "",
    "vote_count": 0,
    "credits": {"crew": [{"job": "Director", "name": "Jeremy Chevillotte"}]},
}
TELL_ME_2026 = {
    "id": 1404400,
    "title": "Tell Me Everything",
    "original_title": "עצמאות",
    "release_date": "2026-02-01",
    "vote_average": 7.0,
    "vote_count": 3,
    "credits": {"crew": [{"job": "Director", "name": "Israeli Director"}]},
}
SEA_1978 = {
    "id": 1749174,
    "title": "The Sea",
    "release_date": "1978-01-01",
    "vote_count": 0,
    "credits": {"crew": [{"job": "Director", "name": "Jane Howell"}]},
}
THREE_COLORS_WHITE = {
    "id": 109,
    "title": "Three Colors: White",
    "release_date": "1994-01-26",
    "vote_average": 7.4,
    "vote_count": 1800,
    "credits": {"crew": [{"job": "Director", "name": "Krzysztof Kieślowski"}]},
}


@pytest.fixture
def tmdb_b3b():
    return FakeTMDB(
        search={
            "Tell Me Everything": [BARBARA_WALTERS, TELL_ME_UNDATED, TELL_ME_2026],
            "The Sea": [SEA_1978],
        },
        movies={m["id"]: m for m in (TELL_ME_UNDATED, TELL_ME_2026, SEA_1978, THREE_COLORS_WHITE)},
    )


def test_festival_showing_prefers_recent_exact_match(tmdb_b3b, cache):
    [s] = run([showing("JIFF: Tell Me Everything", film_type="festival")], tmdb_b3b, cache)
    assert (s.tmdb_id, s.year) == (1404400, 2026)


def test_new_release_showing_prefers_recent_exact_match(tmdb_b3b, cache):
    [s] = run([showing("Tell Me Everything", film_type="new_release")], tmdb_b3b, cache)
    assert s.tmdb_id == 1404400


def test_retrospective_showing_keeps_first_exact_match(tmdb_b3b, cache):
    [s] = run([showing("Tell Me Everything", film_type="retrospective")], tmdb_b3b, cache)
    assert s.tmdb_id == 1485945


def test_untyped_showing_keeps_first_exact_match(tmdb_b3b, cache):
    [s] = run([showing("Tell Me Everything")], tmdb_b3b, cache)
    assert s.tmdb_id == 1485945


def test_festival_and_retrospective_same_title_resolved_separately(tmdb_b3b, cache):
    out = run(
        [
            showing("JIFF: Tell Me Everything", film_type="festival"),
            showing("Tell Me Everything", film_type="retrospective"),
        ],
        tmdb_b3b,
        cache,
    )
    assert [s.tmdb_id for s in out] == [1404400, 1485945]


def test_no_recent_candidate_falls_back_to_first_exact(tmdb_b3b, cache):
    [s] = run([showing("JIFF: The Sea", film_type="festival")], tmdb_b3b, cache)
    assert s.tmdb_id == 1749174


def test_recent_cutoff_is_three_years():
    old = {"id": 1, "title": "Same", "release_date": "2022-12-31"}
    edge = {"id": 2, "title": "Same", "release_date": "2023-01-01", "credits": {"crew": []}}
    tmdb = FakeTMDB(search={"Same": [old, edge]}, movies={2: edge})
    client = TMDBClient("token", session=tmdb, this_year=2026)
    assert client.find("Same", None, prefer_recent=True).tmdb_id == 2


def test_venue_year_beats_recent_preference(tmdb, cache):
    # A year in the title governs; the recent tiebreak only applies without one.
    [s] = run([showing("JIFF: The Producers (1967)", film_type="festival")], tmdb, cache)
    assert s.tmdb_id == 30197


def test_override_id_wins_over_search(tmdb_b3b, cache):
    title = "Three Colours: White (1994)"
    [s] = run([showing(title)], tmdb_b3b, cache, overrides={title: 109})
    assert (s.tmdb_id, s.year, s.director) == (109, 1994, "Krzysztof Kieślowski")
    assert tmdb_b3b.searches() == []


def test_override_lookup_cached(tmdb_b3b, cache):
    title = "Three Colours: White (1994)"
    run([showing(title)], tmdb_b3b, cache, overrides={title: 109})
    tmdb_b3b.calls.clear()
    run([showing(title)], tmdb_b3b, cache, overrides={title: 109})
    assert tmdb_b3b.calls == []


def test_override_none_is_unmatched_and_not_logged(tmdb_b3b, cache, caplog):
    sea = showing("JIFF: The Sea", film_type="festival")
    with caplog.at_level(logging.WARNING, logger="enrich"):
        [s] = run([sea], tmdb_b3b, cache, overrides={"JIFF: The Sea": None})
    assert s == sea
    assert tmdb_b3b.calls == []
    assert caplog.text == ""


def test_override_matches_exact_venue_title_only(tmdb_b3b, cache):
    out = run(
        [showing("JIFF: The Sea"), showing("The Sea")],
        tmdb_b3b,
        cache,
        overrides={"JIFF: The Sea": None},
    )
    assert [s.tmdb_id for s in out] == [None, 1749174]


@pytest.mark.parametrize(
    "venue_title",
    [
        "Three Colours: White (1994)",  # exact
        "Three Colours: White (1994) - Preview Event",  # cleaned title = the row
        "THREE COLOURS: WHITE (1994) - 30th Anniversary in 4K",
    ],
)
def test_override_covers_cleaned_title(tmdb_b3b, cache, venue_title):
    [s] = run(
        [showing(venue_title)], tmdb_b3b, cache, overrides={"Three Colours: White (1994)": 109}
    )
    assert s.tmdb_id == 109
    assert tmdb_b3b.searches() == []


def test_override_spelling_differences_ignored(tmdb_b3b, cache):
    overrides = {"Exhibition on Screen - Renoir & Love": None}
    [s] = run(
        [showing("EXHIBITION ON SCREEN: Renoir & Love")], tmdb_b3b, cache, overrides=overrides
    )
    assert s.tmdb_id is None and tmdb_b3b.searches() == []


def test_load_overrides(tmp_path):
    path = tmp_path / "overrides.csv"
    path.write_text(
        'venue_title,tmdb_id\nThree Colours: White (1994),109\n"Paris, Texas",655\nThe Sea,none\n',
        encoding="utf-8",
    )
    assert load_overrides(path) == {
        "Three Colours: White (1994)": 109,
        "Paris, Texas": 655,
        "The Sea": None,
    }


def test_load_overrides_missing_file(tmp_path):
    assert load_overrides(tmp_path / "nope.csv") == {}


def test_seeded_overrides_file():
    assert load_overrides(OVERRIDES_PATH) == {
        "Three Colours: White (1994)": 109,
        "JIFF: For The Love of a Woman": 1143204,
        "JIFF: Dust Bowls and Jewish Souls": 1660550,
        "JIFF: The Wedding Entertainer (The Tale of Moishe Badhan)": 1573783,
        "JIFF: The Sea": None,
        "Labyrinth – 40th Anniversary Live Show & Screening": 13597,
        "Fallen Angels by Noël Coward": 1702350,
        "JIFF: The Heroes of the Louvre": 1208117,
        "JIFF: Sapiro v. Ford: The Jew Who Sued Henry Ford": 1552128,
        "JIFF: Lansky: The Jewish Godfather": None,
        "JIFF: Who Are We: The Story of the Ajax Football Club": None,
        "Black Christmas": 16938,  # 1974, not the 2019 remake
        "BFF26 The Match": 1666712,
        "IFF26 Separate Beds": 1397055,
        "GFF26 Female": 1566262,
        "GFF26 The River": 1376339,
        "GFF26 Electra": None,  # filmed stage production, not on TMDB
        "Peter Jackson's The Frighteners": 10779,
        "Exhibition on Screen - Renoir & Love": 1747216,
        "Met Opera - Cosi Fan Tutte": 1703620,
        "Met Opera - La Fanciulla Del West": 1703629,
        "Met Opera - Macbeth": 1703622,
        "Met Opera - Manon": 1703631,
        "Met Opera - Otello": 1703634,
        "Met Opera - Parsifal": 1703636,
        "Met Opera - Samson Et Dalila": 1703624,
        "Met Opera - Silent Night": 1707867,
        "Met Opera 2026-27: Così fan tutte": 1703620,
        "Met Opera 2026-27: La Fanciulla del West": 1703629,
        "Met Opera 2026-27: Macbeth": 1703622,
        "Met Opera 2026-27: Manon": 1703631,
        "Met Opera 2026-27: Samson et Dalila": 1703624,
        "Met Opera 2026-27: Silent Night": 1707867,
        "Love (Sex, Dreams)": 1228685,  # Kjærlighet (2024); quoted in the CSV for its comma
        "Panda": 1616810,  # Zhang Xinyang, 2026
        # B5e: Roseville's JIFF 26 spellings, and Cancelled (Danny Ben-Moshe, 2026)
        "JIFF 26: Sapiro v. Ford": 1552128,
        "JIFF 26: The Heroes of the Louvre": 1208117,
        "JIFF 26: The Sea": None,
        "JIFF 26: Cancelled": 1760107,
        "JIFF: Cancelled": 1760107,
        "ANDRÉ RIEU’S 26 CHRISTMAS CONCERT: LET IT SNOW": 1707785,
        # Royal Ballet & Opera 2026/27 season, Roseville and Palace spellings
        "ROYAL BALLET MacMillan’s MANON": 1702757,
        "ROYAL BALLET Macmillan’s ROMEO AND JULIET": 1702789,
        "ROYAL BALLET Petipa’s SWAN LAKE": 1702782,
        "ROYAL BALLET Wheeldon’s ALICE’S ADVENTURES IN WOND": 1702778,
        "ROYAL BALLET Wright’s THE NUTCRACKER": 1702761,
        "ROYAL OPERA Bizet’s CARMEN": 1702759,
        "ROYAL OPERA Mozart’s COSÌ FAN TUTTE": 1702775,
        "ROYAL OPERA Puccini’s TOSCA": 1702784,
        "Royal Ballet: Alice's Adventures In Wonderland": 1702778,
        "Royal Ballet: Manon": 1702757,
        "Royal Ballet: Romeo and Juliet": 1702789,
        "Royal Ballet: Swan Lake": 1702782,
        "Royal Ballet: The Nutcracker": 1702761,
        "Royal Opera: Carmen": 1702759,
        "Royal Opera: Cosí Fan Tutte": 1702775,
        "Royal Opera: Götterdämmerung": 1702769,
        "Royal Opera: Tosca": 1702784,
        "TxT World Tour 'Act : Tomorrow'": 1688795,  # Event's name for Hoyts' TXT tour film
        "Stanley Kubrick's masterpiece Barry Lyndon (1975)": 3175,  # Govinda's billing
    }


# --- B4b: vote_count -----------------------------------------------------------


def test_vote_count_filled(tmdb, cache):
    [s] = run([showing("35mm Léon: The Professional (1994)")], tmdb, cache)
    assert s.vote_count == 15000


def test_unrated_film_has_zero_votes_and_no_rating(tmdb, cache):
    [s] = run([showing("JIFF: Where To?")], tmdb, cache)
    assert (s.vote_count, s.rating) == (0, None)


def test_vote_count_survives_cache(tmdb, tmp_path):
    run([showing("La Bola Negra")], tmdb, Cache(tmp_path / "db.sqlite"))
    tmdb.calls.clear()
    [s] = run([showing("La Bola Negra")], tmdb, Cache(tmp_path / "db.sqlite"))
    assert s.vote_count == 40
    assert tmdb.calls == []


# --- Claude-assisted matching (B3c) -------------------------------------------

BLACK_XMAS_2019 = {
    "id": 551808,
    "title": "Black Christmas",
    "original_title": "Black Christmas",
    "release_date": "2019-12-11",
    "overview": "Sorority pledges are stalked over the Christmas break.",
    "vote_average": 5.0,
    "vote_count": 900,
    "credits": {"crew": [{"job": "Director", "name": "Sophia Takal"}]},
}
BLACK_XMAS_1974 = BLACK_XMAS_2019 | {
    "id": 16938,
    "release_date": "1974-10-11",
    "overview": "Sorority sisters receive strange phone calls.",
    "credits": {"crew": [{"job": "Director", "name": "Bob Clark"}]},
}
EL_PARTIDO = CO_DIRECTED | {
    "id": 1666712,
    "title": "The Match",
    "original_title": "El Partido",
    "overview": "Argentina vs England, 1986.",
}


class FakeClaude:
    """Stands in for anthropic.Anthropic(): replies from a list, records prompts."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []
        self.messages = self

    def create(self, **kwargs):
        self.prompts.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if not reply.lower().startswith(("answer", "thinking")) and "answer:" not in reply.lower():
            reply = f"Answer: {reply}"  # shorthand: FakeClaude("16938")

        class Block:
            def __init__(self, kind, text):
                self.type, self.text = kind, text

        class Response:
            content = [Block("thinking", "Let me compare the candidates."), Block("text", reply)]

        return Response()


@pytest.fixture
def tmdb_b3c():
    films = [BLACK_XMAS_2019, BLACK_XMAS_1974, EL_PARTIDO, LEON]
    return FakeTMDB(
        search={
            "Black Christmas": [BLACK_XMAS_2019, BLACK_XMAS_1974],
            "The Match": [EL_PARTIDO],
            "Léon: The Professional": [LEON],
            "Nothing Here": [],
        },
        movies={m["id"]: m for m in films},
    )


def run_claude(showings, tmdb, cache, claude, max_calls=200, overrides=None):
    client = TMDBClient("token", session=tmdb, this_year=2026)
    chooser = ClaudeChooser(claude, max_calls=max_calls)
    return enrich(showings, client, cache, overrides, chooser), chooser


def test_several_exact_candidates_go_to_claude(tmdb_b3c, cache):
    retro = showing("Black Christmas", film_type="retrospective")
    [s], chooser = run_claude([retro], tmdb_b3c, cache, FakeClaude("16938"))
    assert (s.tmdb_id, s.year, s.director) == (16938, 1974, "Bob Clark")
    assert chooser.calls == 1 and chooser.answers == {"matched": 1, "none": 0, "not_film": 0}


def test_prompt_carries_venue_and_candidates(tmdb_b3c, cache):
    claude = FakeClaude("16938")
    retro = showing("Black Christmas", film_type="retrospective")
    retro = Showing(**{**retro.__dict__, "attributes": ["35mm", "Q&A"]})
    run_claude([retro], tmdb_b3c, cache, claude)
    [call] = claude.prompts
    text = call["messages"][0]["content"]
    assert call["model"] == "claude-sonnet-5-5"
    assert "Title: Black Christmas" in text and "Type: retrospective" in text
    assert "Tags: 35mm, Q&A" in text
    assert "tmdb_id 551808: Black Christmas, 2019, directed by Sophia Takal" in text
    assert "tmdb_id 16938: Black Christmas, 1974, directed by Bob Clark" in text


def test_no_exact_candidate_goes_to_claude_with_all_results(tmdb_b3c, cache):
    tmdb_b3c.search["The Match"] = [EL_PARTIDO | {"title": "El Partido"}]
    claude = FakeClaude("1666712")
    [s], _ = run_claude([showing("BFF26 The Match", film_type="festival")], tmdb_b3c, cache, claude)
    assert s.tmdb_id == 1666712
    assert (
        "The Match (original title: El Partido), 2026"
        in claude.prompts[0]["messages"][0]["content"]
    )


def test_single_exact_candidate_skips_claude(tmdb_b3c, cache):
    claude = FakeClaude()
    [s], chooser = run_claude([showing("Léon: The Professional")], tmdb_b3c, cache, claude)
    assert s.tmdb_id == 101 and chooser.calls == 0


def test_no_search_results_asks_only_whether_its_a_film(tmdb_b3c, cache):
    claude = FakeClaude("Answer: none\nFilm: yes")
    [s], chooser = run_claude([showing("Nothing Here")], tmdb_b3c, cache, claude)
    assert s.tmdb_id is None and s.is_film is None and chooser.calls == 1
    assert "TMDB found no entries for this title." in claude.prompts[0]["messages"][0]["content"]


def test_override_skips_claude(tmdb_b3c, cache):
    overrides = {"Black Christmas": 16938}
    [s], chooser = run_claude(
        [showing("Black Christmas")], tmdb_b3c, cache, FakeClaude(), overrides=overrides
    )
    assert s.tmdb_id == 16938 and chooser.calls == 0


def test_claude_none_is_unmatched_and_cached(tmdb_b3c, cache):
    [s], _ = run_claude([showing("Black Christmas")], tmdb_b3c, cache, FakeClaude("none"))
    assert s.tmdb_id is None
    [s], chooser = run_claude([showing("Black Christmas")], tmdb_b3c, cache, FakeClaude())
    assert s.tmdb_id is None and chooser.calls == 0


def test_claude_answer_cached_across_runs(tmdb_b3c, cache):
    run_claude([showing("Black Christmas")], tmdb_b3c, cache, FakeClaude("16938"))
    [s], chooser = run_claude([showing("Black Christmas")], tmdb_b3c, cache, FakeClaude())
    assert s.tmdb_id == 16938 and chooser.calls == 0


def test_budget_exhausted_falls_back_to_rules_uncached(tmdb_b3c, cache, caplog):
    films = [showing("Black Christmas", film_type="retrospective"), showing("BFF26 The Match")]
    tmdb_b3c.search["The Match"] = [EL_PARTIDO | {"title": "El Partido"}]
    with caplog.at_level(logging.WARNING, logger="enrich"):
        (first, second), chooser = run_claude(
            films, tmdb_b3c, cache, FakeClaude("16938"), max_calls=1
        )
    assert first.tmdb_id == 16938
    assert second.tmdb_id is None  # rules: no exact title
    assert chooser.calls == 1 and "budget of 1 calls used" in caplog.text
    # Next run, with budget, Claude gets the one it missed.
    [s], chooser = run_claude([films[1]], tmdb_b3c, cache, FakeClaude("1666712"))
    assert s.tmdb_id == 1666712 and chooser.calls == 1


def test_answer_line_after_reasoning(tmdb_b3c, cache):
    reply = "BFF26 is a festival code. The 1974 film fits a retrospective.\n\n**Answer: 16938**"
    retro = showing("Black Christmas", film_type="retrospective")
    [s], _ = run_claude([retro], tmdb_b3c, cache, FakeClaude(reply))
    assert s.tmdb_id == 16938


@pytest.mark.parametrize(
    "reply",
    [RuntimeError("overloaded"), "thinking: the second one probably", "Answer: 999"],
)
def test_unusable_reply_falls_back_to_rules_uncached(tmdb_b3c, cache, reply):
    retro = showing("Black Christmas", film_type="retrospective")
    [s], _ = run_claude([retro], tmdb_b3c, cache, FakeClaude(reply))
    assert s.tmdb_id == 551808  # rules: TMDB's first exact match
    assert cache.get(lookup_key(retro)) is None


def test_no_api_key_means_no_chooser(tmp_path, monkeypatch, caplog):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("TMDB_API_KEY=abc\n")
    with caplog.at_level(logging.INFO, logger="enrich"):
        assert claude_chooser(env) is None
    assert caplog.text.count("ANTHROPIC_API_KEY not set") == 1


def test_api_key_read_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("TMDB_API_KEY=abc\nANTHROPIC_API_KEY=sk-test\n")
    assert isinstance(claude_chooser(env), ClaudeChooser)


def test_prompt_carries_venue_evidence_and_rules_choice(tmdb_b3c, cache):
    claude = FakeClaude("16938")
    retro = showing("Black Christmas", film_type="retrospective")
    retro = Showing(
        **{
            **retro.__dict__,
            "venue_synopsis": "Sorority sisters,\n  strange calls.",
            "runtime_min": 98,
        }
    )
    run_claude([retro], tmdb_b3c, cache, claude)
    text = claude.prompts[0]["messages"][0]["content"]
    assert "Running time: 98 min" in text
    assert "Venue's description: Sorority sisters, strange calls." in text
    assert "The title rules' choice: tmdb_id 551808." in text  # TMDB's first exact match
    assert "keep it unless" in claude.prompts[0]["system"]


def test_prompt_without_evidence_or_rules_choice(tmdb_b3c, cache):
    tmdb_b3c.search["The Match"] = [EL_PARTIDO | {"title": "El Partido"}]
    claude = FakeClaude("1666712")
    run_claude([showing("BFF26 The Match")], tmdb_b3c, cache, claude)
    text = claude.prompts[0]["messages"][0]["content"]
    assert "Running time" not in text and "Venue's description" not in text
    assert "The title rules' choice: no choice." in text


def test_candidate_runtime_in_prompt(tmdb_b3c, cache):
    tmdb_b3c.movies[16938] = BLACK_XMAS_1974 | {"runtime": 98}
    claude = FakeClaude("16938")
    run_claude([showing("Black Christmas")], tmdb_b3c, cache, claude)
    assert (
        "Black Christmas, 1974, 98 min, directed by Bob Clark"
        in claude.prompts[0]["messages"][0]["content"]
    )


def test_prompt_carries_venue_director(tmdb_b3c, cache):
    claude = FakeClaude("16938")
    retro = showing("Black Christmas", film_type="retrospective")
    retro = Showing(**{**retro.__dict__, "venue_director": "Bob Clark"})
    run_claude([retro], tmdb_b3c, cache, claude)
    assert "Director (per the venue): Bob Clark" in claude.prompts[0]["messages"][0]["content"]
    assert "director, year or running time" in claude.prompts[0]["system"]


# --- is it a film? (B3e) ------------------------------------------------------


def test_not_a_film_when_rules_find_nothing(tmdb_b3c, cache, caplog):
    show = showing("Nothing Here", film_type="special")
    with caplog.at_level(logging.INFO, logger="enrich"):
        [s], chooser = run_claude([show], tmdb_b3c, cache, FakeClaude("Answer: none\nFilm: no"))
    assert s.is_film is False and s.tmdb_id is None
    assert chooser.answers == {"matched": 0, "none": 1, "not_film": 1}
    assert "Not a film: 'Nothing Here'" in caplog.text
    # Cached: the next run doesn't ask again.
    [s], chooser = run_claude([show], tmdb_b3c, cache, FakeClaude())
    assert s.is_film is False and chooser.calls == 0


def test_not_a_film_ignored_when_rules_found_candidates(tmdb_b3c, cache):
    retro = showing("Black Christmas", film_type="retrospective")
    [s], _ = run_claude([retro], tmdb_b3c, cache, FakeClaude("Answer: none\nFilm: no"))
    assert s.is_film is None and s.tmdb_id is None


def test_old_cached_miss_is_asked_once_more(tmdb_b3c, cache):
    show = showing("Nothing Here")
    cache.put(lookup_key(show), Match(tmdb_id=None))  # as cached before B3e
    [s], chooser = run_claude([show], tmdb_b3c, cache, FakeClaude("Answer: none\nFilm: no"))
    assert s.is_film is False and chooser.calls == 1
    assert cache.get(lookup_key(show)).is_film is False


def test_drop_override(tmdb_b3c, cache):
    overrides = {"An Evening With Someone": "drop"}
    [s], chooser = run_claude(
        [showing("An Evening With Someone")], tmdb_b3c, cache, FakeClaude(), overrides=overrides
    )
    assert s.is_film is False and chooser.calls == 0


def test_load_overrides_accepts_drop(tmp_path):
    path = tmp_path / "o.csv"
    path.write_text("venue_title,tmdb_id\nA,12\nB,none\nC,drop\n", encoding="utf-8")
    assert load_overrides(path) == {"A": 12, "B": None, "C": "drop"}


def test_cache_from_before_b3e_gains_column(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE lookups (key TEXT PRIMARY KEY, tmdb_id INTEGER, year INTEGER,"
        " director TEXT, rating REAL, vote_count INTEGER)"
    )
    db.execute("INSERT INTO lookups VALUES ('title:x|', 7, 1999, 'D', 7.0, 10)")
    db.commit()
    assert Cache(path).get("title:x|") == Match(7, 1999, "D", 7.0, 10, is_film=None)


# --- rating refresh (B6) ------------------------------------------------------


def test_old_rating_refreshed_keeping_identity(tmdb, cache, caplog):
    leon = showing("Léon: The Professional")
    key = lookup_key(leon)
    cache.put(key, Match(101, 1994, "Someone Else", 6.0, 10), today=date(2026, 9, 1))
    client = TMDBClient("token", session=tmdb, this_year=2026)
    with caplog.at_level(logging.INFO, logger="enrich"):
        [s] = enrich([leon], client, cache, today=date(2026, 10, 19))
    # rating and votes from TMDB now; id, year and director as cached
    assert (s.tmdb_id, s.year, s.director) == (101, 1994, "Someone Else")
    assert (s.rating, s.vote_count) == (8.3, 15000)
    assert tmdb.searches() == []  # details only, no new search
    assert not cache.stale(key, date(2026, 10, 19))
    assert "Refreshed TMDB ratings older than 30 days for 1 films" in caplog.text


def test_recent_rating_not_refreshed(tmdb, cache):
    leon = showing("Léon: The Professional")
    cache.put(lookup_key(leon), Match(101, 1994, "Luc Besson", 6.0, 10), today=date(2026, 10, 1))
    client = TMDBClient("token", session=tmdb, this_year=2026)
    [s] = enrich([leon], client, cache, today=date(2026, 10, 19))
    assert s.rating == 6.0 and tmdb.calls == []


def test_misses_are_not_refreshed_within_three_days(tmdb, cache):
    """A miss waits MISS_MAX_AGE before it is looked up again (B69b)."""
    show = showing("Unknown Film")
    cache.put(lookup_key(show), Match(tmdb_id=None), today=date(2026, 10, 16))
    client = TMDBClient("token", session=tmdb, this_year=2026)
    [s] = enrich([show], client, cache, today=date(2026, 10, 19))
    assert s.tmdb_id is None and tmdb.calls == []


def test_undated_rows_count_as_stale(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE lookups (key TEXT PRIMARY KEY, tmdb_id INTEGER, year INTEGER,"
        " director TEXT, rating REAL, vote_count INTEGER, is_film INTEGER)"
    )
    db.execute("INSERT INTO lookups VALUES ('title:x|', 7, 1999, 'D', 7.0, 10, NULL)")
    db.commit()
    cache = Cache(path)
    assert cache.stale("title:x|", date(2026, 10, 19))
    assert cache.get("title:x|").tmdb_id == 7


# --- film panel details (B10) ---------------------------------------------------


def test_film_details_fetched_once_and_cached(tmdb, cache):
    leon = dict(LEON, poster_path="/leon.jpg", overview="A hitman.", runtime=110)
    tmdb.movies[101] = leon
    client = TMDBClient("token", session=tmdb, this_year=2026)
    found = film_details([101, 101], client, cache, date(2026, 10, 19))
    assert found == {
        101: {
            "poster_path": "/leon.jpg",
            "overview": "A hitman.",
            "runtime": 110,
            "release_date": "1994-09-14",
        }
    }
    fresh = TMDBClient("token", session=FakeTMDB(), this_year=2026)  # would fail if asked
    assert film_details([101], fresh, cache, date(2026, 11, 1)) == found


def test_film_details_refetched_after_30_days(tmdb, cache):
    tmdb.movies[101] = dict(LEON, poster_path="/old.jpg")
    film_details([101], TMDBClient("token", session=tmdb), cache, date(2026, 9, 1))
    tmdb.movies[101] = dict(LEON, poster_path="/new.jpg")
    later = film_details([101], TMDBClient("token", session=tmdb), cache, date(2026, 10, 19))
    assert later[101]["poster_path"] == "/new.jpg"


def test_film_details_missing_fields_are_none(tmdb, cache):
    tmdb.movies[101] = dict(LEON, release_date="")
    [details] = film_details([101], TMDBClient("token", session=tmdb), cache).values()
    assert details == {"poster_path": None, "overview": None, "runtime": None, "release_date": None}
    # No date is remembered as such, so it is not fetched again every night.
    again = film_details([101], TMDBClient("token", session=FakeTMDB()), cache)
    assert again[101]["release_date"] is None


def test_details_cached_before_release_dates_are_fetched_once_more(tmdb, cache):
    """B69d: rows from before release dates were kept have none; fetch them again."""
    cache.db.execute(
        "INSERT INTO details (tmdb_id, poster_path, overview, runtime, fetched)"
        " VALUES (101, '/p.jpg', NULL, 110, ?)",
        (date.today().isoformat(),),
    )
    [details] = film_details([101], TMDBClient("token", session=tmdb), cache).values()
    assert details["release_date"] == "1994-09-14"


# --- superhero films (B39) -------------------------------------------------------

CAPED = dict(LEON, id=301, keywords={"keywords": [{"id": 9715, "name": "superhero"}]})
STUDIO = dict(LEON, id=302, production_companies=[{"id": 420, "name": "Marvel Studios"}])
PLAIN = dict(LEON, id=303, keywords={"keywords": [{"id": 1, "name": "hitman"}]})


def flags(tmdb, cache, overrides=None, today=date(2026, 11, 16)):
    for movie in (CAPED, STUDIO, PLAIN):
        tmdb.movies[movie["id"]] = movie
    client = TMDBClient("token", session=tmdb, this_year=2026)
    return superhero_flags([301, 302, 303], client, cache, overrides, today)


def test_superhero_keyword_flags_a_film(tmdb, cache):
    assert flags(tmdb, cache)[301] is True
    assert flags(tmdb, cache)[303] is False


def test_superhero_studio_flags_a_film(tmdb, cache):
    assert flags(tmdb, cache)[302] is True


def test_superhero_override_no_beats_the_keyword(tmdb, cache):
    assert flags(tmdb, cache, {301: False})[301] is False


def test_superhero_override_yes_flags_a_film_with_neither(tmdb, cache):
    assert flags(tmdb, cache, {303: True})[303] is True


def test_superhero_traits_cached_then_refetched_after_30_days(tmdb, cache):
    flags(tmdb, cache, today=date(2026, 10, 1))
    fresh = TMDBClient("token", session=FakeTMDB(), this_year=2026)  # would fail if asked
    assert superhero_flags([301], fresh, cache, today=date(2026, 10, 20)) == {301: True}
    tmdb.movies[301] = dict(CAPED, keywords={"keywords": []})
    client = TMDBClient("token", session=tmdb, this_year=2026)
    assert superhero_flags([301], client, cache, today=date(2026, 11, 16)) == {301: False}


def test_superhero_check_skips_a_film_tmdb_cannot_find(tmdb, cache):
    def not_found(*args, **kwargs):
        raise requests.HTTPError("404 Client Error: Not Found")

    client = TMDBClient("token", session=tmdb, this_year=2026)
    client._get = not_found
    assert superhero_flags([999], client, cache) == {999: False}
    assert cache.get_traits(999) is None


def test_superhero_overrides_file(tmp_path):
    path = tmp_path / "superhero_overrides.csv"
    path.write_text("tmdb_id,superhero,note\n1,yes,missed\n2,no,false hit\n")
    assert load_superhero_overrides(path) == {1: True, 2: False}
    assert load_superhero_overrides(tmp_path / "missing.csv") == {}
