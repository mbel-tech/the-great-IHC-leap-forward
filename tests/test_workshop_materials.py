"""The workshop materials (docs/workshop) still say what the tutorial says.

The deck and the run sheet name the tutorial's steps. When a step is renamed,
added or removed in app/tutorial_steps.py these fail, so the workshop is not
taught from slides that no longer match the screen.

    python tests/test_workshop_materials.py
"""

import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app")]
WORKSHOP = os.path.join(REPO, "docs", "workshop")

from tutorial_steps import STEPS                                # noqa: E402

TITLES = [s.title for s in STEPS]
failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<60} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


spec = importlib.util.spec_from_file_location(
    "workshop_build_deck", os.path.join(WORKSHOP, "build_deck.py"))
deck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deck)
slides = deck.SLIDES

print("--- the deck ---")
chk("27 slides", len(slides), 27)
chk("every slide has a title", [i for i, s in enumerate(slides, 1) if not s["title"].strip()], [])
chk("no title ends with a period", [s["title"] for s in slides if s["title"].endswith(".")], [])
chk("every slide has speaker notes",
    [i for i, s in enumerate(slides, 1) if len(s["notes"].strip()) <= 40], [])
used = [t for s in slides for t in s.get("steps", ())]
chk("the deck names no step the app does not have", [t for t in used if t not in TITLES], [])
chk("the hands-on slides cover every tutorial step, in order", used == TITLES)

print("--- the run sheet ---")
with open(os.path.join(WORKSHOP, "run-sheet.md"), encoding="utf-8") as f:
    sheet = f.read()
table = sheet.split("## Timetable", 1)[1].split("\n## ", 1)[0]
quoted = re.findall(r"\*([^*|]+)\*", table)
chk("the timetable names no step the app does not have",
    [t for t in quoted if t not in TITLES], [])
chk("the timetable lists every tutorial step, in order", quoted == TITLES)

print(f"\n{len(failures)} failure(s)")
sys.exit(1 if failures else 0)
