"""B92: icons that turn into each other (public/index.html, between icons:start and
icons:end), run in node with a stand-in page (design/v10/BRIEF.md, part 10)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).parent.parent / "public" / "index.html"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

STAND_IN = """
let clock = 0, frames = [], calmNow = false;
const performance = { now: () => clock };
const requestAnimationFrame = (f) => frames.push(f);
const matchMedia = () => ({ matches: calmNow });
const window = {};
const tick = (ms) => { clock += ms; const f = frames; frames = []; f.forEach((g) => g(clock)); };
function icon(name) {
  const a = {};
  const path = { setAttribute: (k, v) => { a[k] = v; }, removeAttribute: (k) => { delete a[k]; } };
  return { dataset: { icon: name }, firstChild: path, a, getClientRects: () => [1] };
}
const out = [];
"""


def run(script):
    block = PAGE.read_text().split("// icons:start", 1)[1].split("// icons:end", 1)[0]
    code = STAND_IN + "//" + block + script + "\nconsole.log(JSON.stringify(out));"
    done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def test_turns_in_300_ms_slow_at_both_ends():
    down, early, middle, up, left = run("""
const s = icon("down"); window.sydneyIcons.set(s, "up"); tick(0); out.push({ ...s.a });
tick(30); out.push({ ...s.a }); tick(120); out.push({ ...s.a }); tick(150);
out.push({ ...s.a }); out.push(frames.length);""")
    assert down == {"d": "M3.3 5.2L7 8.9M7 8.9L10.7 5.2"}
    assert early["transform"] == "rotate(0.72 7 7)"  # 4p^3 at a tenth of the way
    assert middle["transform"] == "rotate(90 7 7)"
    assert up["transform"] == "rotate(180 7 7)"
    assert left == 0  # nothing keeps running


def test_pressed_again_turns_back_from_where_it_is():
    before, after, end = run("""
const s = icon("down"); window.sydneyIcons.set(s, "up"); tick(150); out.push(s.a.transform);
window.sydneyIcons.set(s, "down"); tick(0); out.push(s.a.transform); tick(300);
out.push(s.a.transform ?? null);""")
    assert before == after == "rotate(90 7 7)"
    assert end is None


def test_at_once_with_reduced_motion():
    shape, frames = run("""
calmNow = true; const s = icon("arrow"); window.sydneyIcons.set(s, "check");
out.push(s.a.d); out.push(frames.length);""")
    assert shape == "M5.6 10.4L11.4 3.8M2.6 7.4L5.6 10.4"
    assert frames == 0


def test_icons_written_in_the_page_are_the_shapes_the_script_draws():
    html = PAGE.read_text()
    found = re.findall(r'<svg class="icon" data-icon="(\w+)"[^>]*><path d="([^"]*)"/>', html)
    assert {name for name, _ in found} == {"menu", "down", "check", "none"}
    for name, drawn in set(found):
        script = (
            'const s = icon("none"); window.sydneyIcons.set(s, "%s", true); out.push(s.a.d ?? "");'
        )
        assert run(script % name) == [drawn], name
