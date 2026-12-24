"""The watchlist's pace (B96): never more than five pages asked for in any one second."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parent.parent / "public" / "index.html").read_text()
NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_at_most_five_a_second():
    block = HTML[HTML.index("// pace:start") : HTML.index("// pace:end")]
    script = f"""
    const pause = (ms) => new Promise((done) => setTimeout(done, ms));
    {block}
    const asked = [];
    Promise.all(Array.from({{ length: 13 }}, async () => {{ await turn(); asked.push(now()); }}))
      .then(() => console.log(JSON.stringify(asked)));
    """
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout
    asked = json.loads(out)
    assert len(asked) == 13
    assert max(sum(t <= u < t + 1000 for u in asked) for t in asked) == 5
    assert asked[-1] - asked[0] < 2400  # and no slower than that


def test_every_page_waits_its_turn():
    get_page = HTML[HTML.index("async function getPage(") :]
    assert get_page.index("await turn();") < get_page.index("fetch(")
    assert HTML.count("fetch(`${WORKER}") == 1
