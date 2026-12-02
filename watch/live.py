"""When the live data.json was made: its first key, "generated_at" (export.py).

Only the start of the file is read, so this is quick even on a slow connection.
"""

import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

SYDNEY = ZoneInfo("Australia/Sydney")
SITE = "https://sydneycinema.com"
USER_AGENT = "sydney-cine/0.1 (+contact in README)"
STAMP = re.compile(r'"generated_at"\s*:\s*"([^"]+)"')
FRESH_FROM_HOUR = 2  # data made today from 02:00 Sydney on counts as tonight's


def generated_at(text: str) -> datetime | None:
    found = STAMP.search(text)
    return datetime.fromisoformat(found.group(1)) if found else None


def read_generated_at(url: str = f"{SITE}/data.json") -> datetime | None:
    """generated_at of the data.json at url (the live one by default)."""
    if not url.startswith("http"):
        with open(url, encoding="utf-8") as f:
            return generated_at(f.read(4096))
    with requests.get(
        url,
        params={"t": int(time.time())},  # past any cache
        headers={"User-Agent": USER_AGENT},
        stream=True,
        timeout=30,
    ) as response:
        response.raise_for_status()
        head = next(response.iter_content(4096, decode_unicode=False), b"")
    return generated_at(head.decode("utf-8", "replace"))


def is_fresh(made: datetime | None, now: datetime) -> bool:
    """True when made is today (Sydney) from 02:00 on."""
    if made is None:
        return False
    made = made.astimezone(SYDNEY)
    today: date = now.astimezone(SYDNEY).date()
    return made.date() == today and made.hour >= FRESH_FROM_HOUR
