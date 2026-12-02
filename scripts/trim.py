"""Leave our explanatory notes out of the published page (B88; DECISIONS v3.3 (4)).

public/index.html is full of comments that explain it to us: about 11 KB of the
41 KB a visitor downloads (compressed). Visitors don't need them. trim() takes them
out of a copy of the page: `<!-- … -->` in the markup, `/* … */` in the styles and
`// …` and `/* … */` in the scripts. Nothing else changes: a line that held only a
note goes, a note at the end of a line goes with the spaces before it, and every
other character stays as it was.

Only the published copies are trimmed (the Publish and nightly jobs run
`python -m scripts.views --trim` as their last step). The source files keep their
notes, and the tests read their marked blocks from the source.
tests/test_trim.py checks that only notes are removed and that the page behaves
the same.
"""

import re

MARK = "\x00"  # where a note was, until the line is tidied
BLOCK = re.compile(r"(<script\b[^>]*>|<style\b[^>]*>)(.*?)(</script>|</style>)", re.DOTALL)
HTML_NOTE = re.compile(r"<!--.*?-->", re.DOTALL)

# After one of these a "/" starts a regular expression, not a division.
REGEX_AFTER_WORDS = {
    "return", "typeof", "instanceof", "in", "of", "new", "delete", "void",
    "throw", "case", "do", "else", "yield", "await",
}  # fmt: skip


def _js(src: str) -> tuple[str, list[str]]:
    """A script with its notes replaced by MARK; and the notes removed."""
    out: list[str] = []
    notes: list[str] = []
    i, n = 0, len(src)
    braces: list[int] = []  # for each open `${`, the depth of { inside it
    last = ""  # the last thing that was not a space or a note: a word or a symbol

    def string_end(i: int, quote: str) -> int:
        while i < n:
            c = src[i]
            if c == "\\":
                i += 2
                continue
            if c == quote:
                return i + 1
            if quote == "`" and src.startswith("${", i):
                return i  # a ${ inside a template: back to code
            i += 1
        raise ValueError("script: a string is never closed")

    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            notes.append(src[i:j])
            out.append(MARK)
            i = j
        elif src.startswith("/*", i):
            j = src.index("*/", i + 2) + 2
            notes.append(src[i:j])
            out.append(MARK)
            i = j
        elif c in "'\"`":
            j = string_end(i + 1, c)
            out.append(src[i:j])
            if c == "`" and src.startswith("${", j):
                out.append("${")
                braces.append(0)
                j += 2
            i = j
            last = "a"  # a string ends like a word: "/" after it divides
        elif c == "}" and braces and braces[-1] == 0:
            # Back into the template the ${ opened.
            braces.pop()
            j = string_end(i + 1, "`")
            out.append(src[i:j])
            if src.startswith("${", j):
                out.append("${")
                braces.append(0)
                j += 2
            i = j
            last = "a"
        elif c == "/":
            word = re.search(r"[A-Za-z_$][\w$]*$", "".join(out[-3:]))
            regex = last in ("", "symbol") or (word and word.group(0) in REGEX_AFTER_WORDS)
            if regex:
                j, in_class = i + 1, False
                while src[j] != "/" or in_class:
                    if src[j] == "\\":
                        j += 1
                    elif src[j] == "[":
                        in_class = True
                    elif src[j] == "]":
                        in_class = False
                    elif src[j] == "\n":
                        raise ValueError(f"script: a regular expression runs off its line at {i}")
                    j += 1
                j += 1
                while j < n and (src[j].isalnum()):
                    j += 1  # its flags
                out.append(src[i:j])
                last = "a"
                i = j
            else:
                out.append(c)
                last = "symbol"
                i += 1
        else:
            if c == "{" and braces:
                braces[-1] += 1
            elif c == "}" and braces:
                braces[-1] -= 1
            out.append(c)
            if c.isspace():
                pass
            elif c.isalnum() or c in "_$":
                last = "a"
            elif c in ")]}":
                last = "a"  # "/" after these divides
            else:
                last = "symbol"
            i += 1
    if braces:
        raise ValueError("script: a ${ in a template is never closed")
    return "".join(out), notes


def _css(src: str) -> tuple[str, list[str]]:
    out: list[str] = []
    notes: list[str] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("/*", i):
            j = src.index("*/", i + 2) + 2
            notes.append(src[i:j])
            out.append(MARK)
            i = j
        elif c in "'\"":
            j = i + 1
            while src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i : j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), notes


def _tidy(text: str) -> str:
    """Lines that held only a note go; a note's line loses the spaces before it."""
    lines = []
    for line in text.split("\n"):
        if MARK not in line:
            lines.append(line)
            continue
        parts = line.split(MARK)
        kept = parts[0]
        for part in parts[1:]:
            # A note between two words becomes one space, so they stay apart.
            joins_words = kept[-1:].isalnum() and part[:1].isalnum()
            kept = kept.rstrip() + (" " if joins_words else "") + part if part.strip() else kept
        kept = kept.rstrip()
        if kept.strip():
            lines.append(kept)
    return "\n".join(lines)


def trim_with_notes(html: str) -> tuple[str, list[str]]:
    """The page without its notes; and the notes taken out, in order."""
    out: list[str] = []
    notes: list[str] = []
    at = 0
    for m in BLOCK.finditer(html):
        markup = html[at : m.start()]
        notes += HTML_NOTE.findall(markup)
        out.append(HTML_NOTE.sub(MARK, markup))
        body, found = (_js if m.group(1).startswith("<script") else _css)(m.group(2))
        notes += found
        out.append(m.group(1) + body + m.group(3))
        at = m.end()
    markup = html[at:]
    notes += HTML_NOTE.findall(markup)
    out.append(HTML_NOTE.sub(MARK, markup))
    return _tidy("".join(out)), notes


def trim(html: str) -> str:
    return trim_with_notes(html)[0]
