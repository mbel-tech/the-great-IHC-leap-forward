"""The Shotgun question: what is stored, what the deck reads, and a window that takes an answer.

The deck's groups live in the study's `shotgun` block, apart from `groups.*`:
`groups.by_animal` is each animal's treatment to 06c and 05c and has to stay the
whole key, while the deck compares by one treatment column and the groups the
person picked. A study from before the question has no block and keeps working
from `groups.*`.

Run:  python tests/test_shotgun_groups.py
"""

import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import ls_bundle as LB                                          # noqa: E402
import ls_sampling as S                                         # noqa: E402

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(72) + " " + repr(got)[:80])
    if not ok:
        print("     want " + repr(want)[:200])
        failures.append(label)


print("--- where a study stands ---")
chk("no block: never asked", S.shotgun_state({}), "unasked")
chk("an empty block is not an answer either", S.shotgun_state({"shotgun": {}}), "unasked")
chk("use false: asked, not used", S.shotgun_state({"shotgun": {"use": False}}), "off")
chk("use true with no groups: a blinded copy",
    S.shotgun_state({"shotgun": {"use": True, "column": None, "order": [], "by_animal": {}}}),
    "empty")
ON = {"use": True, "column": "Diet", "order": ["low", "high"],
      "by_animal": {"LS1": "high", "LS2": "low", "LS3": "mid", "_note": "x", "LS4": ""}}
chk("use true with groups", S.shotgun_state({"shotgun": ON}), "on")

print("--- what the deck is laid out by ---")
OLD = {"groups": {"order": ["control", "exercise"],
                  "by_animal": {"LS1": "control", "LS2": "exercise", "_n": "x", "LS3": ""}}}
chk("a study from before the question keeps its groups", S.deck_groups(OLD),
    {"order": ["control", "exercise"], "by_animal": {"LS1": "control", "LS2": "exercise"},
     "off": False})
chk("the choice wins over the study's key", S.deck_groups(dict(OLD, shotgun=ON)),
    {"order": ["low", "high"], "by_animal": {"LS1": "high", "LS2": "low"}, "off": False})
chk("...in the order chosen, not alphabetical",
    S.deck_groups(dict(OLD, shotgun=ON))["order"], ["low", "high"])
chk("not used: nothing, and said as off", S.deck_groups(dict(OLD, shotgun={"use": False})),
    {"order": [], "by_animal": {}, "off": True})
chk("a blinded copy falls back to the key it has (none)",
    S.deck_groups({"groups": {"order": [], "by_animal": {}},
                   "shotgun": {"use": True, "order": [], "by_animal": {}}}),
    {"order": [], "by_animal": {}, "off": False})
chk("nothing at all", S.deck_groups({}), {"order": [], "by_animal": {}, "off": False})

print("--- the block a choice gives ---")
rep = {"by_animal": {"LS1": "high", "LS2": "low", "LS3": "mid"}}
chk("only the picked groups' animals are in it", S.shotgun_block("Diet", ["low", "high"], rep),
    {"use": True, "column": "Diet", "order": ["low", "high"],
     "by_animal": {"LS1": "high", "LS2": "low"}})

print("--- a copy shared as blinded ---")
SECRET = "TREATMENT-X-SECRET"
cfg = {"groups": {"order": [SECRET], "by_animal": {"LS1": SECRET}},
       "shotgun": {"use": True, "column": SECRET + "-col", "order": [SECRET],
                   "by_animal": {"LS1": SECRET}}}
blind = LB._blank_project(cfg, True)
chk("no group label or column name is left anywhere", SECRET in repr(blind), False)
chk("...the answer travels, so the receiver is asked for groups only",
    blind["shotgun"], {"use": True, "column": None, "order": [], "by_animal": {}})
chk("...and arrives as wanting Shotgun with no groups", S.shotgun_state(blind), "empty")
chk("an unblinded copy keeps it", LB._blank_project(cfg, False)["shotgun"], cfg["shotgun"])
chk("'not used' travels as it is",
    LB._blank_project({"shotgun": {"use": False}}, True)["shotgun"], {"use": False})

print("--- the page 04l builds ---")
import json                                                     # noqa: E402
import subprocess                                               # noqa: E402
from _curator_study import write_curator_study                 # noqa: E402


def page_groups(extra):
    tmp = tempfile.mkdtemp()
    cfg_path = write_curator_study(tmp)
    with open(cfg_path, encoding="utf-8") as fh:
        c = json.load(fh)
    c.update(extra)
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(c, fh)
    out = os.path.join(tmp, "page.html")
    # _fixture turns the shipped atlas off for the Python suites; 04l needs it
    # here, as it does when tests/run.sh builds the pages.
    env = dict(os.environ, LS_CONFIG=cfg_path)
    env.pop("LS_ATLAS_BUNDLE", None)
    r = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "04l_roi_curator.py"),
                        "--worklist", "--rgb", "--no-seed", "--out", out],
                       env=env, capture_output=True, text=True)
    if r.returncode:
        return "04l failed: " + r.stderr[-300:], r.stdout
    with open(out, encoding="utf-8") as fh:
        html = fh.read()
    line = [ln for ln in html.splitlines() if ln.startswith("const GROUPS = ")][0]
    return json.loads(line[len("const GROUPS = "):].rstrip(";")), r.stdout


g, said = page_groups({"groups": {"order": ["a", "b"], "by_animal": {"LS101": "a", "LS102": "b"}},
                       "shotgun": {"use": True, "column": "Diet", "order": ["low", "high", "mid"],
                                   "by_animal": {"LS101": "high", "LS102": "low", "LS103": "mid"}}})
chk("the page carries the deck's choice, not the study's key", g,
    {"order": ["low", "high", "mid"],
     "by_animal": {"LS101": "high", "LS102": "low", "LS103": "mid"}, "off": False})
chk("...and 04l says the page is not blind", "UNBLINDED" in said, True)
g, said = page_groups({"groups": {"order": ["a", "b"], "by_animal": {"LS101": "a"}},
                       "shotgun": {"use": False}})
chk("not used: the page has no key at all, and knows why",
    g, {"order": [], "by_animal": {}, "off": True})
chk("...and 04l says so", "not using Shotgun" in said, True)
g, _ = page_groups({"groups": {"order": ["a", "b"], "by_animal": {"LS101": "a", "LS102": "b"}}})
chk("a study from before the question: its groups, as before",
    g, {"order": ["a", "b"], "by_animal": {"LS101": "a", "LS102": "b"}, "off": False})

print("--- the window ---")
try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QApplication
except ImportError:
    print("SKIP PySide6 is not installed - the stages do not need it")
    print("\n%s" % ("FAILED: %s" % failures if failures else "all passed"))
    sys.exit(1 if failures else 0)

import shotgun_dialog as SD                                     # noqa: E402

app = QApplication.instance() or QApplication([])
COLS = {"Diet": {"high": 3, "low": 3, "mid": 2}, "Tank": {"303": 4, "305": 4}}
d = SD.ShotgunDialog(COLS)
chk("it starts on the first treatment column", d.column.currentText(), "Diet")
chk("...with every group ticked, alphabetical", d.order(), ["high", "low", "mid"])
chk("...showing how many animals, and nothing about which",
    d.groups.item(0).text(), "high  (3 animals)")
chk("three groups: it can be used", d.use_btn.isEnabled(), True)
chk("...with a warning that the slide may look cramped",
    "cramped" in d.note.text() and "3 panels" in d.note.text(), True)
d.groups.item(2).setCheckState(Qt.Unchecked)
chk("two groups: no warning", d.note.text(), "")
d.groups.setCurrentRow(1)
d._move(-1)
chk("Move left reorders the slide", d.order(), ["low", "high"])
d.groups.item(0).setCheckState(Qt.Unchecked)
chk("one group is allowed, and said to stand alone",
    (d.use_btn.isEnabled(), "alone" in d.note.text()), (True, True))
d.groups.item(1).setCheckState(Qt.Unchecked)
chk("no group ticked: Use is off", d.use_btn.isEnabled(), False)
d.column.setCurrentText("Tank")
chk("another column offers its own groups", d.order(), ["303", "305"])

# It takes no close for an answer.
d.reject()
chk("Escape does not close it", d.result(), 0)
chk("...and gives no answer", d.choice(), None)
ev = QCloseEvent()
d.closeEvent(ev)
chk("the close box does not close it", ev.isAccepted(), False)
chk("...and there is no Cancel", d.cancel_btn.isHidden(), True)
d.use()
chk("Use answers with the column and the order", d.choice(),
    {"use": True, "column": "Tank", "order": ["303", "305"]})
chk("...and closes", d.result(), 1)

d = SD.ShotgunDialog(COLS)
d.decline()
chk("Not using Shotgun is an answer", (d.choice(), d.result()), ({"use": False}, 1))

d = SD.ShotgunDialog(COLS, saved={"use": True, "column": "Diet", "order": ["mid", "high"]},
                     may_cancel=True)
chk("a study that answered starts from its answer", d.order(), ["mid", "high"])
chk("...with the group it left out still offered, unticked",
    [d.groups.item(i).data(Qt.UserRole) for i in range(d.groups.count())],
    ["mid", "high", "low"])
d.reject()
chk("...and may cancel, changing nothing", (d.choice(), d.result()), (None, 0))

many = SD.ShotgunDialog({"T": {str(i): 1 for i in range(8)}})
chk("more groups than fit on a slide cannot be used",
    (many.use_btn.isEnabled(), "at most 6" in many.note.text()), (False, True))
none = SD.ShotgunDialog({})
chk("no groups at all: only 'not using' is left", none.use_btn.isEnabled(), False)
chk("the crowding text is silent for two", SD.crowding(2), "")

print("\n%s" % ("FAILED: %s" % failures if failures else "all passed"))
sys.exit(1 if failures else 0)
