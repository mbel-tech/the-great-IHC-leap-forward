"""The workshop materials (docs/workshop) still say what the tutorial says.

The deck and the run sheet name the tutorial's steps. When a step is renamed,
added or removed in app/tutorial_steps.py these fail, so the workshop is not
taught from slides that no longer match the screen.
"""

import importlib.util
import os
import re

from app.tutorial_steps import STEPS

WORKSHOP = os.path.join(os.path.dirname(__file__), "..", "docs", "workshop")
TITLES = [s.title for s in STEPS]


def _deck():
    spec = importlib.util.spec_from_file_location(
        "workshop_build_deck", os.path.join(WORKSHOP, "build_deck.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_deck_has_27_slides_with_notes():
    slides = _deck().SLIDES
    assert len(slides) == 27
    for i, s in enumerate(slides, 1):
        assert s["title"].strip(), "slide %d has no title" % i
        assert not s["title"].endswith("."), "slide %d title ends with a period" % i
        assert len(s["notes"].strip()) > 40, "slide %d has no speaker notes" % i


def test_deck_steps_match_tutorial():
    used = [t for s in _deck().SLIDES for t in s.get("steps", ())]
    unknown = [t for t in used if t not in TITLES]
    assert not unknown, "the deck names tutorial steps the app no longer has: %s" % unknown
    assert used == TITLES, "the hands-on slides must cover every tutorial step, in order"


def test_run_sheet_steps_match_tutorial():
    with open(os.path.join(WORKSHOP, "run-sheet.md"), encoding="utf-8") as f:
        text = f.read()
    table = text.split("## Timetable", 1)[1].split("\n## ", 1)[0]
    quoted = re.findall(r"\*([^*|]+)\*", table)
    assert quoted, "the run sheet's timetable names no tutorial steps"
    unknown = [t for t in quoted if t not in TITLES]
    assert not unknown, "the run sheet names tutorial steps the app no longer has: %s" % unknown
    assert quoted == TITLES, "the timetable must list every tutorial step, in order"
