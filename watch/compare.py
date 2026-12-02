"""Ours against theirs, for one cinema (B89: compared with the cinemas).

A session is (day, time, title): the Sydney calendar date and "HH:MM" it starts,
and the film's title as written. "Ours" is tonight's data.json; "theirs" is what a
reader (watch/readers/) found on the cinema's own site, with the days it actually
covered (and, when it only read some films' pages, which films).

Both directions are counted on the days both sides cover, within the next 7 days:
- theirs in ours: each of their sessions has one of ours at that day and time with
  the same film;
- ours on theirs: each of ours has one of theirs.
Comparing only the days both cover is what keeps next week's sessions (which some
cinemas publish on Tuesday or Wednesday) from looking like a fault, and a few
misses either way (a session sold out and hidden, one cancelled since the scrape)
are allowed: a cinema is a problem only below MATCH of either direction. When it
is, the misses are explained where they can be: every time an hour out, every day
one out, half their sessions missing, nothing at all, or a film under another title.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher

MATCH = 0.8  # below this share either way, the cinema is a problem
MIN_SAMPLE = 5  # sessions each way needed to judge the shares
WINDOW = 7  # days, from today


@dataclass(frozen=True)
class Session:
    day: str  # "2026-12-03", Sydney
    time: str  # "19:30", Sydney
    title: str


@dataclass
class Theirs:
    venue: str
    sessions: list[Session]
    days: set[str]  # the days the page(s) covered
    films: set[str] | None = None  # only these films were read (None: all films)
    source: str = ""  # the page(s) read, for the message


@dataclass
class Result:
    venue: str
    days: list[str]
    theirs: int
    theirs_found: int
    ours: int
    ours_found: int
    missing: list[Session] = field(default_factory=list)  # theirs, not in ours
    extra: list[Session] = field(default_factory=list)  # ours, not on theirs
    renamed: list[tuple[str, str, int]] = field(default_factory=list)  # (ours, theirs, n)
    pattern: str = ""  # "hour", "day", "half", "zero", "title", "" (fine)
    shift: int = 0  # minutes or days, for "hour"/"day"
    problem: bool = False
    note: str = ""

    def share(self, found: int, total: int) -> float:
        return found / total if total else 1.0


DROP_WORDS = {
    "the", "a", "an", "and", "of", "advance", "screening", "screenings", "preview",
    "previews", "sneak", "peek", "special", "event", "q", "qa", "with", "plus",
    "35mm", "70mm", "4k", "imax", "3d", "2d", "re", "release", "rerelease",
    "anniversary", "restoration", "restored", "remastered", "sensory", "friendly",
    "session", "presents", "film", "festival", "encore", "live", "subtitled", "nft",
    "cc", "ad", "open", "captions", "captioned", "director's", "directors", "cut",
}  # fmt: skip


def words(title: str) -> list[str]:
    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"\(.*?\)|\[.*?\]", " ", text)  # (M), (2026), [CC]
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return [w for w in text.split() if w not in DROP_WORDS and not re.fullmatch(r"(19|20)\d\d", w)]


def same_film(a: str, b: str) -> bool:
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return a.strip().lower() == b.strip().lower()
    sa, sb = set(wa), set(wb)
    if sa <= sb or sb <= sa:
        return True
    return SequenceMatcher(None, " ".join(wa), " ".join(wb)).ratio() >= 0.85


def ours_from_rows(rows: list[dict], venue: str) -> list[Session]:
    """Tonight's sessions at venue, from data.json rows (datafile.expand)."""
    return [
        Session(row["start"][:10], row["start"][11:16], row["title"])
        for row in rows
        if row["venue"] == venue and not row.get("stale")
    ]


def _shifted(s: Session, minutes: int = 0, days: int = 0) -> tuple[str, str]:
    at = datetime.fromisoformat(f"{s.day}T{s.time}") + timedelta(minutes=minutes, days=days)
    return at.date().isoformat(), at.strftime("%H:%M")


def compare(ours: list[Session], theirs: Theirs, today: date, shrank: bool = False) -> Result:
    window = {(today + timedelta(days=i)).isoformat() for i in range(WINDOW)}
    days = sorted(window & theirs.days)
    # Next week arriving: days after our last session there, which the cinema has
    # published since (or we read before it did), are not compared. Unless our own
    # coverage shrank against last night (shrank): then those days are exactly what
    # a broken scraper lost, and they are compared.
    ours_days = [s.day for s in ours if s.day in window]
    if ours_days and not shrank:
        days = [d for d in days if d <= max(ours_days)]
    their_w = [s for s in theirs.sessions if s.day in days]

    def in_scope(s: Session) -> bool:
        return theirs.films is None or any(same_film(s.title, f) for f in theirs.films)

    our_w = [s for s in ours if s.day in days and in_scope(s)]
    ours_at: dict[tuple[str, str], list[Session]] = {}
    for s in our_w:
        ours_at.setdefault((s.day, s.time), []).append(s)
    theirs_at: dict[tuple[str, str], list[Session]] = {}
    for s in their_w:
        theirs_at.setdefault((s.day, s.time), []).append(s)

    def found_in(s: Session, index: dict) -> bool:
        return any(same_film(s.title, o.title) for o in index.get((s.day, s.time), []))

    missing = [s for s in their_w if not found_in(s, ours_at)]
    extra = [s for s in our_w if not found_in(s, theirs_at)]
    result = Result(
        venue=theirs.venue,
        days=days,
        theirs=len(their_w),
        theirs_found=len(their_w) - len(missing),
        ours=len(our_w),
        ours_found=len(our_w) - len(extra),
        missing=missing,
        extra=extra,
    )
    # A film under another title: same day and time, the only film there, title differs.
    renamed = Counter()
    for s in extra:
        others = theirs_at.get((s.day, s.time), [])
        if len(others) == 1 and not same_film(s.title, others[0].title):
            renamed[(s.title, others[0].title)] += 1
    result.renamed = [(a, b, n) for (a, b), n in renamed.most_common() if n >= 2]
    judge(result, theirs_at)
    return result


def judge(r: Result, theirs_at: dict) -> None:
    """Is it a problem, and what kind?"""
    their_share = r.share(r.theirs_found, r.theirs)
    our_share = r.share(r.ours_found, r.ours)
    if r.theirs >= MIN_SAMPLE // 2 + 1 and r.ours == 0:
        r.problem, r.pattern = True, "zero"
        r.note = f"none of our sessions on {len(r.days)} days the cinema lists {r.theirs}"
        return
    if r.theirs < MIN_SAMPLE and r.ours < MIN_SAMPLE:
        r.note = "too few sessions on the days both cover to judge"
        if r.renamed:
            r.problem, r.pattern = True, "title"
        return
    if r.renamed:
        r.problem, r.pattern = True, "title"
    if their_share >= MATCH and our_share >= MATCH:
        return
    r.problem = True
    # Explain the misses: shifted by an hour or a day?
    for minutes in (60, -60):
        hits = sum(_hit(s, theirs_at, minutes=minutes) for s in r.extra)
        if r.extra and hits >= 0.6 * len(r.extra):
            r.pattern, r.shift = "hour", minutes
            return
    for days in (1, -1):
        hits = sum(_hit(s, theirs_at, days=days) for s in r.extra)
        if r.extra and hits >= 0.6 * len(r.extra):
            r.pattern, r.shift = "day", days
            return
    if our_share >= MATCH and their_share < MATCH:
        r.pattern = "half"  # ours are right, but many of theirs are missing
        return
    if not r.pattern:
        r.pattern = "mismatch"


def _hit(s: Session, theirs_at: dict, minutes: int = 0, days: int = 0) -> bool:
    key = _shifted(s, minutes=minutes, days=days)
    return any(same_film(s.title, t.title) for t in theirs_at.get(key, []))


def describe(r: Result, name: str) -> str:
    """One plain sentence about the result."""
    both = f"on {len(r.days)} days both list"
    counts = (
        f"{r.theirs_found} of the cinema's {r.theirs} sessions are in ours; "
        f"{r.ours_found} of our {r.ours} are on the cinema's site ({both})"
    )
    if r.pattern == "zero":
        return f"We list no sessions at {name}, but its own site lists {r.theirs} {both}."
    if r.pattern == "hour":
        way = "later" if r.shift < 0 else "earlier"
        # ours + shift = theirs: ours are |shift| minutes away from theirs
        return f"Our times at {name} are an hour {way} than the cinema's own: {counts}."
    if r.pattern == "day":
        way = "a day early" if r.shift > 0 else "a day late"
        return f"Our sessions at {name} are {way} against the cinema's own: {counts}."
    if r.pattern == "half":
        share = 100 - round(100 * r.theirs_found / max(r.theirs, 1))
        return f"We are missing {share}% of {name}'s sessions: {counts}."
    if r.pattern == "title":
        pairs = "; ".join(
            f"we say “{a}”, the cinema says “{b}” ({n} sessions)" for a, b, n in r.renamed
        )
        return f"A film at {name} is under the wrong title: {pairs}."
    if r.problem:
        return f"Our sessions at {name} don't match the cinema's own: {counts}."
    return f"{name}: {counts}."
