"""The cinemas' own pages, read for the nightly comparison (B89).

Each module here reads, for one venue group, a page other than the one its scraper
reads where the rules allow (DECISIONS 2026-12-02 v3.4, the table "What the check
reads"), and returns watch.compare.Theirs per cinema. Every request goes through
Polite: robots.txt read first and obeyed, one request a second per host (as the
scrapers), our User-Agent, nothing that looks like a booking page, and no second
try after a refusal.

Each module has parse functions that take page text (tested offline from saved
pages in tests/fixtures/watch/) and read(polite, today) that fetches.
"""

import re
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlsplit

import requests

USER_AGENT = "sydney-cine/0.1 (+contact in README)"
MIN_INTERVAL = 1.0
BOOKING = re.compile(r"/(orders?|tickets?|booking|purchase|checkout|seats?)(/|\?|$)", re.I)


class Refused(Exception):
    """robots.txt forbids it, it looks like a booking page, or the site said no."""


class Polite:
    def __init__(self, save_to: Path | None = None):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self.last: dict[str, float] = {}
        self.save_to = save_to
        self.count = 0

    def _wait(self, host: str) -> None:
        if host in self.last:
            remaining = MIN_INTERVAL - (time.monotonic() - self.last[host])
            if remaining > 0:
                time.sleep(remaining)
        self.last[host] = time.monotonic()

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        host = parts.netloc
        if host not in self.robots:
            robots = urllib.robotparser.RobotFileParser()
            self._wait(host)
            response = self.session.get(f"{parts.scheme}://{host}/robots.txt", timeout=30)
            self.count += 1
            if response.status_code >= 500:
                robots.disallow_all = True  # can't tell: stay away
            elif response.status_code >= 400:
                robots.allow_all = True  # no robots.txt: everything allowed
            else:
                robots.parse(response.text.splitlines())
            self.robots[host] = robots
        return self.robots[host].can_fetch(USER_AGENT, url)

    def get(self, url: str, save: bool = True, **kwargs) -> requests.Response:
        if BOOKING.search(urlsplit(url).path):
            raise Refused(f"looks like a booking page: {url}")
        if not self.allowed(url):
            raise Refused(f"robots.txt disallows {url}")
        host = urlsplit(url).netloc
        kwargs.setdefault("timeout", 60)
        for attempt in (1, 2):  # one more try after a hiccup; never after a refusal
            self._wait(host)
            try:
                response = self.session.get(url, **kwargs)
            except (requests.ConnectionError, requests.Timeout):
                self.count += 1
                if attempt == 2:
                    raise
                time.sleep(5)
                continue
            self.count += 1
            if response.status_code in (401, 403, 429):
                raise Refused(f"{host} answered {response.status_code}")
            if response.status_code >= 500 and attempt == 1:
                time.sleep(5)
                continue
            break
        response.raise_for_status()
        if self.save_to is not None and save:
            import hashlib

            short = hashlib.sha256(url.encode()).hexdigest()[:8]
            name = re.sub(r"[^A-Za-z0-9.-]+", "_", url.split("://", 1)[1])[:100] + "-" + short
            self.save_to.mkdir(parents=True, exist_ok=True)
            (self.save_to / name).write_bytes(response.content)
        return response


def clock(text: str) -> str:
    """'8:20 pm', '3:40pm', '10:30am', '19:30' -> '20:20', '15:40', '10:30', '19:30'."""
    found = re.search(r"(\d{1,2})[:.](\d{2})\s*([ap])?\.?m?", text.strip().lower())
    if not found:
        raise ValueError(f"not a time: {text!r}")
    hour, minute, half = int(found.group(1)), found.group(2), found.group(3)
    if half == "p" and hour != 12:
        hour += 12
    if half == "a" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute}"


def rotate(items: list, today, n: int) -> list:
    """n of items, a different stretch each night (so every film is read in turn)."""
    if len(items) <= n:
        return list(items)
    start = today.toordinal() * n % len(items)
    return (items[start:] + items[:start])[:n]
