"""The screens leave room for the work on a small laptop screen.

A laptop at 1366 x 768 with Windows at 125 % gives the window about 1093 x 614
pixels. Before these checks the Curate screen gave the ROI curator no height at
all there, Set up > Slides squeezed its buttons on top of each other, and every
screen spent a third of its height on text people read once. This suite checks
the parts that make the room:

  - a screen's introduction sits behind its (i) unless View > Screen
    introductions is on (a saved setting), and the (i) still says it;
  - a finished stage row folds to its name and status; clicking it opens it;
  - a stage row's own Run is never the screen's solid blue button (design
    guide 2.4: Run all remaining is); only "Open curator" keeps it;
  - Curate's coverage tables sit behind a button that says how many cells are
    under the target, and the foot note moved into the curator's (i);
  - Set up > Slides scrolls instead of squeezing its buttons;
  - the Shotgun window says, in the amber notice, that the study then counts as
    unblinded, and its button says so too.

Run:  python tests/test_screen_space_ui.py
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "tests"))

from _fixture import write_study                                # noqa: E402

TMP = tempfile.mkdtemp()
PATH = write_study(TMP)
os.environ["LS_CONFIG"] = PATH
os.environ["LS_HOME"] = os.path.join(TMP, "home")
os.environ.pop("LS_CONFIG_STRICT", None)

try:
    from PySide6.QtCore import QPoint, Qt                      # noqa: E402
    from PySide6.QtTest import QTest                            # noqa: E402
    from PySide6.QtWidgets import QApplication, QScrollArea     # noqa: E402
    import main_window as MW                                    # noqa: E402
except ImportError as exc:
    print("SKIP the window (%s)" % exc)
    sys.exit(0)

app = QApplication.instance() or QApplication([])

import screens as SCR                                           # noqa: E402
import stages as S                                              # noqa: E402
import widgets as WG                                            # noqa: E402
import workflow as W                                            # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


def kind(btn):
    return btn.property("kind") or ""


# ---- screen introductions -----------------------------------------------------
print("--- screen introductions ---")
head = WG.ScreenHeader(W.PREPARE)
head.resize(900, 300)
head.show()
app.processEvents()
check("the introduction is folded away by default", head.intro.isVisible(), False)
check("...and the (i) still says it", W.PREPARE.intro.split(".")[0] in head.info.body(), True)
check("Your part stays on screen", head.role.isVisible(), True)
WG.ScreenHeader.show_intros(True)
app.processEvents()
check("View > Screen introductions brings it back", head.intro.isVisible(), True)
import ls_config as LC                                          # noqa: E402
check("...and is remembered", bool(LC.read_settings().get("screen_intros")), True)
later = WG.ScreenHeader(W.MEASURE)
later.show()
app.processEvents()
check("a header made later follows the setting", later.intro.isVisible(), True)
WG.ScreenHeader.show_intros(False)
app.processEvents()
check("turning it off folds them all again",
      (head.intro.isVisible(), later.intro.isVisible()), (False, False))
head.close()
later.close()

# ---- stage rows ---------------------------------------------------------------
print("--- stage rows ---")
st = next(s for s in S.STAGES if not s.curator)
row = WG.StageRow(st)
row.resize(900, 200)
row.show()
base = dict(title=st.title, code="", plain="What the stage does, in plain words.",
            info_html="", took="Last run took 2 min")
row.refresh(status="Not run yet", state="ready", **base)
app.processEvents()
check("a row's Run is plain, not solid blue", kind(row.run_btn), "")
check("a row that is not done shows its plain words", row.plain.isVisible(), True)
row.refresh(status="Done", state="done", **base)
app.processEvents()
check("a done row folds its plain words away", row.plain.isVisible(), False)
check("...and keeps the run time on its status line",
      ("2 min" in row.status.text(), row.took.isVisible()), (True, False))
check("...and says them on hover", row.toolTip().startswith("What the stage does"), True)
QTest.mouseClick(row, Qt.LeftButton, pos=QPoint(40, 12))
app.processEvents()
check("clicking a folded row opens it", row.plain.isVisible(), True)
row.refresh(status="Done", state="done", **base)
app.processEvents()
check("...and it stays open on the next refresh", row.plain.isVisible(), True)
QTest.mouseClick(row, Qt.LeftButton, pos=QPoint(40, 12))
app.processEvents()
check("clicking again folds it", row.plain.isVisible(), False)
row.refresh(status="Waiting for you", state="ready", action="Open curator", goto="curate",
            **base)
check("Open curator keeps the solid blue: it is the way on", kind(row.run_btn), "primary")
row.close()

# ---- the window ---------------------------------------------------------------
SCR.SetupScreen._steps_answer = lambda self, dlg: None
win = MW.MainWindow(REPO, config_path=PATH)
app.processEvents()

print("--- View menu ---")
names = [a.text() for a in win._view_menu.actions()]
check("View has Screen introductions", "Screen introductions" in names, True)
act = next(a for a in win._view_menu.actions() if a.text() == "Screen introductions")
check("...as a tick, off to start with", (act.isCheckable(), act.isChecked()), (True, False))

print("--- Curate ---")
c = win.curate
check("the coverage tables start folded", c.coverage_area.isVisible(), False)
check("the curator page has a floor it is never squeezed under",
      c.curator.minimumHeight() >= 300, True)
check("the foot note is gone from the screen", hasattr(c, "foot"), False)
c.coverage_btn.setVisible(True)
c.coverage.setText("<b>pERK coverage</b>")
c._cov_has = True
c.coverage_btn.setChecked(True)
app.processEvents()
check("the Coverage button opens the tables", c.coverage_area.isHidden(), False)
c.coverage_btn.setChecked(False)
check("...and folds them", c.coverage_area.isHidden(), True)
check("the button says how many cells are under the target",
      SCR.coverage_words([{"under": [("AN01", "19"), ("AN02", "23")]}, {"under": []}]),
      "Coverage: 2 animal/level cells under target")
check("...or that none are", SCR.coverage_words([{"under": []}]),
      "Coverage: every cell at target")

print("--- Set up > Slides ---")
slides = win.setup.tabs.widget(0)
check("the Slides tab scrolls rather than squeezing", isinstance(slides, QScrollArea), True)
check("...and its inside is the old Slides page",
      slides.widget() is win.setup._slides_tab, True)

print("--- Shotgun ---")
import shotgun_dialog as SD                                     # noqa: E402
dlg = SD.ShotgunDialog({"treatment": {"a": 3, "b": 3}})
check("the unblinding sentence is in the amber notice",
      "counts as unblinded" in dlg.warning.text()
      and dlg.warning.parentWidget().objectName() == "notice", True)
check("the button names the consequence", "unblinded" in dlg.use_btn.text(), True)
check("...and is the window's one solid button", kind(dlg.use_btn), "primary")
dlg.decline()

print()
print("ALL OK" if not FAILED else f"{FAILED} FAILED")
sys.exit(1 if FAILED else 0)
