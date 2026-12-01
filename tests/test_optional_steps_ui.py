"""Optional steps in the window: the Set up tab, the Off row, and an older study on open.

Run:  python tests/test_optional_steps_ui.py
"""
import json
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
OUT = os.path.join(TMP, "out")
# An older study: it ran 04g and 04j, not yet 04f, and its file says nothing.
# It was set up before the switches, so 04f stays on too (ls_steps.older_study_measured).
for rel in ("artifacts/artifact_summary.csv", "reformatted/AF568_analysis_set.csv"):
    os.makedirs(os.path.dirname(os.path.join(OUT, rel)), exist_ok=True)
    open(os.path.join(OUT, rel), "w").close()
with open(PATH, encoding="utf-8") as fh:
    cfg = json.load(fh)
cfg.pop("steps", None)
with open(PATH, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2)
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
import stages as S                                              # noqa: E402
import workflow as W                                            # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


def on_disk():
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh).get("steps") or {}


# The question is answered by the test, not by a person: first "ask me later".
asked = []
SCR.SetupScreen._steps_answer = lambda self, dlg: (asked.append(sorted(dlg.boxes)), None)[1]
win = MW.MainWindow(REPO, config_path=PATH)
app.processEvents()
s = win.setup

print("--- an older study, opened ---")
check("it is asked about the measured three (it ran two, was set up to run all)",
      asked[:1], [["censor_clipped", "mask_artifacts", "propose_exclusions"]])
steps = on_disk()
check("'ask me later' leaves those unwritten",
      ("mask_artifacts" in steps, "censor_clipped" in steps, "propose_exclusions" in steps),
      (False, False, False))
check("the checks are written on", steps.get("contact_sheets"), True)
study = win.study()
check("masking is still on (from its files)", W.ST.enabled(study.cfg, "mask_artifacts", OUT), True)
check("04g is a stage of the study", W.state(S.BY_ID["artifact_perk"], study) != "off", True)
check("04f, not reached yet, stays a stage of the study",
      W.state(S.BY_ID["exclusion"], study) != "off", True)

print("--- Set up > Optional steps ---")
check("the tab is there", "steps" in s.forms, True)
form = s.forms["steps"][0]
check("its switches show what the study does",
      (form.widgets["steps.mask_artifacts"].isChecked(),
       form.widgets["steps.propose_exclusions"].isChecked(),
       form.widgets["steps.contact_sheets"].isChecked()), (True, True, True))
check("each says On or Off", (form.widgets["steps.mask_artifacts"].text(),
                              form.widgets["steps.propose_exclusions"].text()), ("On", "On"))
check("the row's button goes to the switch",
      SCR.row_action(S.BY_ID["exclusion"], "off", {}), ("Turn on…", "setup:steps"))
win.goto("setup:steps")
check("...and lands on the tab", s.tabs.tabText(s.tabs.currentIndex()).endswith("Optional steps"),
      True)
no_f = W.Study(study.out_root, study.names,
              dict(study.cfg, steps=dict(study.cfg.get("steps") or {}, propose_exclusions=False)))
check("an Off row says so",
      SCR.stage_status(S.BY_ID["exclusion"], no_f, {})[1].startswith("Off"), True)

print("--- answered: switch masking off ---")
SCR.SetupScreen._steps_answer = lambda self, dlg: {"mask_artifacts": False,
                                                   "censor_clipped": True,
                                                   "propose_exclusions": False}
check("the file's steps change", s.offer_steps(win.study()), True)
app.processEvents()
steps = on_disk()
check("the answer is in the file", (steps.get("mask_artifacts"), steps.get("censor_clipped")),
      (False, True))
study = win.study()
check("04g is now Off", W.state(S.BY_ID["artifact_perk"], study), "off")
check("04j stays", W.state(S.BY_ID["censor_perk"], study) != "off", True)
asked.clear()
SCR.SetupScreen._steps_answer = lambda self, dlg: (asked.append(1), None)[1]
check("opened again, nothing is asked or written", (s.offer_steps(win.study()), asked),
      (False, []))

print("--- the switch in Set up ---")
form = s.forms["steps"][0]
form.widgets["steps.contact_sheets"].setChecked(False)
check("Apply takes it", s.apply("steps"), True)
win.session.save(win)
check("saved, contact sheets are Off", W.state(S.BY_ID["contactsheets"], win.study()), "off")

print()
print("ALL PASS" if not FAILED else f"{FAILED} FAILED")
sys.exit(1 if FAILED else 0)
