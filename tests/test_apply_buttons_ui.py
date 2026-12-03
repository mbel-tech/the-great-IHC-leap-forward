"""Set up's Apply buttons and Use these slides say when there is nothing to apply.

A commit button greys out with a past-tense label ("Applied", "Slides in use")
while there are no changes, and comes back as soon as something is edited.

Run:  python tests/test_apply_buttons_ui.py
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
    from PySide6.QtWidgets import QApplication                  # noqa: E402
    import main_window as MW                                    # noqa: E402
except ImportError as exc:
    print("SKIP the window (%s)" % exc)
    sys.exit(0)

app = QApplication.instance() or QApplication([])

import screens as SCR                                           # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


def state(btn):
    return btn.text(), btn.isEnabled()


SCR.SetupScreen._steps_answer = lambda self, dlg: None
win = MW.MainWindow(REPO, config_path=PATH)
app.processEvents()
s = win.setup

print("--- Set up, opened ---")
check("every card's Apply starts as Applied, greyed out",
      {sid: state(b) for sid, b in s.apply_btns.items()},
      {sid: ("Applied", False) for sid in s.apply_btns})

print("--- an edit brings Apply back ---")
form, status, _ = s.forms["steps"]
btn = s.apply_btns["steps"]
box = form.widgets["steps.contact_sheets"]
was = box.isChecked()
box.setChecked(not was)
check("ticking a switch", state(btn), ("Apply", True))
check("the other cards stay Applied", state(s.apply_btns["folders"]), ("Applied", False))
box.setChecked(was)
check("putting it back greys it out again", state(btn), ("Applied", False))

print("--- Apply ---")
box.setChecked(not was)
check("Apply takes it", s.apply("steps"), True)
check("then it says Applied, greyed out", state(btn), ("Applied", False))
check("and the line under it says so", status.text().startswith("Applied"), True)
box.setChecked(was)
check("the next edit brings it back", state(btn), ("Apply", True))
check("and clears the Applied line", status.text(), "")

print("--- a text setting ---")
form = s.forms["imaging"][0]
btn = s.apply_btns["imaging"]
edit = form.widgets["section_thickness_um"]
old = edit.text()
edit.setText(old + "5")
check("typing brings Apply back", state(btn), ("Apply", True))
edit.setText(old)
check("typing it back greys it out", state(btn), ("Applied", False))

print("--- Use these slides ---")
import import_slides as IS                                      # noqa: E402
import slides as SL                                             # noqa: E402


class _Quiet:
    Yes, No = 1, 0

    @staticmethod
    def information(*_a, **_k):
        return None

    warning = question = information


IS.QMessageBox = _Quiet
SL.apply_import = lambda files, mode, target, progress=None: (0, [])
imp = win.importer
imp.files = [object()]
imp.plan = (SL.LINK, os.path.join(TMP, "slides"), "", [])
imp.apply_btn.setEnabled(True)
imp._apply()
check("after using them it says Slides in use, greyed out",
      state(imp.apply_btn), ("Slides in use", False))

print()
print("FAILED: %d" % FAILED if FAILED else "all ok")
sys.exit(1 if FAILED else 0)
