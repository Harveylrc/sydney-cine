"""B89 the fix is proposed: the cause comes from the run itself. Replays the Ritz
failure of 2 Nov 2026 (B32) against the scraper as it was then
(tests/fixtures/replay/scrapers/ritz.py, from commit 818ecdd^) and the page that
broke it; the message must name the cause: a session link with no href (a sold-out
session). Also the proposer's rules (watch/propose.py), offline."""

import importlib.util
import json
from datetime import date
from pathlib import Path

from watch import propose
from watch.check import scraper_problem
from watch.diagnose import describe

FIXTURES = Path(__file__).parent / "fixtures"


def replay() -> dict:
    spec = importlib.util.spec_from_file_location(
        "ritz_then", FIXTURES / "replay" / "scrapers" / "ritz.py"
    )
    then = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(then)
    try:
        then.parse_day((FIXTURES / "ritz_2026-11-06.html").read_text(), date(2026, 11, 6))
    except Exception as error:
        return describe(error)
    raise AssertionError("the old scraper no longer fails on that page")


def test_the_ritz_failure_of_2_november_names_its_cause():
    found = replay()
    assert found["error"] == "KeyError: 'href'"
    assert found["where"].endswith("scrapers/ritz.py:70 (parse_day)")
    assert 'link["href"]' in found["line"]
    assert "has no 'href'" in found["cause"] and "Sold Out" in found["cause"]
    message = scraper_problem(
        "ritz", found, ["ritz-randwick"], {"ritz-randwick": "Ritz Randwick"}, {}
    )
    assert message.title == "Ritz Randwick: the scraper failed"
    assert "has no 'href'" in message.cause and "Sold Out" in message.cause


def test_the_prompt_marks_the_page_as_untrusted():
    text = propose.prompt("ritz", replay(), FIXTURES / "replay")
    assert "untrusted" in text and "<page>" in text and "Sold Out" in text


def test_only_failed_scrapers_with_code_are_asked_about():
    report = {
        "scrapers": {
            "ritz": {"error": "KeyError: 'href'"},
            "manual": {"error": "x"},
            "hoyts": {"count": 10},
        }
    }
    assert [n for n, _ in propose.failed_scrapers(report)] == ["ritz"]


def test_a_patch_touching_other_files_is_never_tried(tmp_path):
    night = tmp_path / "night"
    (night / "proposals").mkdir(parents=True)
    (night / "proposals" / "asked.json").write_text(json.dumps({"ritz": {"summary": "s"}}))
    (night / "proposals" / "ritz.diff").write_text(
        "--- a/.github/workflows/nightly.yml\n+++ b/.github/workflows/nightly.yml\n"
        "@@ -1 +1 @@\n-a\n+b\n"
    )
    propose.try_patches(night, root=tmp_path)
    tried = json.loads((night / "proposals" / "tried.json").read_text())
    assert tried["ritz"]["passed"] is False and "nightly.yml" in tried["ritz"]["why"]


def test_extract_diff():
    text = "Skips links without href.\n\n```diff\n--- a/x\n+++ b/x\n```\n"
    assert propose.extract_diff(text) == "--- a/x\n+++ b/x\n"
    assert propose.extract_diff("no diff") is None
