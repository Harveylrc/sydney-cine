"""Why did a scraper fail? (B89: the fix is proposed)

When a scraper raises, export.py hands the exception here. The cause is taken from
the run itself, not guessed: the error, the scraper's own line that failed, and
what that line was reading at the time (the piece of the saved page it held), so
the message can say, for example: "KeyError 'href' at scrapers/ritz.py line 73
(parse_day): link["href"]; the element it read has no href:
<a class="sessions-link" data-id="…">7:00 pm</a>".
"""

import json
import linecache
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNIPPET = 400


def _show(value) -> str | None:
    """A short, readable form of a local value worth showing; None to skip it."""
    try:
        from bs4 import Tag
    except ImportError:  # pragma: no cover
        Tag = ()
    if isinstance(value, Tag):
        text = str(value)
    elif isinstance(value, dict | list):
        text = json.dumps(value, ensure_ascii=False, default=str)
    elif isinstance(value, str) and value.strip():
        text = repr(value)
    else:
        return None
    return text if len(text) <= SNIPPET else text[:SNIPPET] + "…"


def describe(error: BaseException) -> dict:
    """The failing scraper line and what it was reading."""
    frames = traceback.extract_tb(error.__traceback__)
    tb = error.__traceback__
    ours = None
    while tb is not None:  # the innermost frame inside scrapers/
        if "/scrapers/" in tb.tb_frame.f_code.co_filename:
            ours = tb
        tb = tb.tb_next
    out = {
        "error": f"{type(error).__name__}: {error}",
        "traceback": "".join(traceback.format_exception(error))[-3000:],
    }
    if ours is None:
        last = frames[-1] if frames else None
        if last:
            out["where"] = f"{last.filename}:{last.lineno} ({last.name})"
        return out
    code = ours.tb_frame.f_code
    path = Path(code.co_filename)
    try:
        rel = path.relative_to(ROOT).as_posix()
    except ValueError:
        rel = path.name
    line = linecache.getline(code.co_filename, ours.tb_lineno).strip()
    reading = {}
    for name, value in ours.tb_frame.f_locals.items():
        if name.startswith("_") or name in ("self",):
            continue
        shown = _show(value)
        if shown and name in line:  # only what the failing line itself was using
            reading[name] = shown
            if hasattr(value, "get_text") and hasattr(value, "attrs"):
                words = value.get_text(" ", strip=True)
                label = value.attrs.get("data-name") or value.attrs.get("title") or ""
                out.setdefault("element_text", f"{words} ({label})" if label else words)
    out.update(
        {"where": f"{rel}:{ours.tb_lineno} ({code.co_name})", "line": line, "reading": reading}
    )
    out["cause"] = plain_cause(error, out)
    return out


def plain_cause(error: BaseException, found: dict) -> str:
    """One sentence a person can read."""
    where, line = found.get("where", "?"), found.get("line", "")
    text = f"{type(error).__name__} {error} at {where}: `{line}`"
    reading = found.get("reading") or {}
    if isinstance(error, KeyError) and error.args:
        missing = error.args[0]
        for shown in reading.values():
            if shown.startswith("<"):  # an HTML element
                element = " ".join(shown.split())
                visible = found.get("element_text", "")
                return (
                    f"On the cinema's page, an element the scraper reads has no {missing!r}"
                    + (f" (on the page it reads “{visible}”)" if visible else "")
                    + f". The scraper stops there: {where}, `{line}`. The element: `{element}`"
                )
    if isinstance(error, AttributeError) and "NoneType" in str(error):
        return f"Something the scraper looks for on the page is not there any more ({text})."
    if reading:
        name, shown = next(iter(reading.items()))
        return f"{text}. It was reading {name} = {shown}"
    return text
