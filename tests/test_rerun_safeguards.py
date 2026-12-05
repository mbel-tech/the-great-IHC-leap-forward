"""Running one study more than once: a copied study folder, and two runs at once.

1. A study folder copied to rerun it kept writing into the ORIGINAL output folder,
   because its settings still named it and `reanchor` leaves a path that exists alone.
   On open the app now asks: use this copy, or keep the original.
2. Nothing warned when the same study was already running in another window or on
   another computer. A note in the output folder (run_marker) now does.

Run:  python tests/test_rerun_safeguards.py
"""
import json
import os
import shutil
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "tests"))

TMP = tempfile.mkdtemp()
os.environ["LS_HOME"] = os.path.join(TMP, "home")
os.environ.pop("LS_CONFIG_STRICT", None)

import ls_project as LP                                         # noqa: E402
import run_marker as RM                                         # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


def norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p))) if p else p


def made_study(root):
    """A study as New study makes it: study.json inside its output folder."""
    slides, out = os.path.join(root, "slides"), os.path.join(root, "A")
    os.makedirs(slides, exist_ok=True)
    os.makedirs(os.path.join(out, "exports"), exist_ok=True)
    p = LP.Project.new("study")
    p.set("source_dir", slides, by="test")
    p.set("out_root", out, by="test")
    p.set("export_dir", os.path.join(out, "exports"), by="test")
    p.save_as(os.path.join(out, "study.json"))
    return slides, out


print("--- a copied study folder ---")
root = os.path.join(TMP, "copy")
slides, A = made_study(root)
B = os.path.join(root, "B")
shutil.copytree(A, B)
q = LP.Project.open(os.path.join(B, "study.json"))
check("the copy still names the original output folder", norm(q.get("out_root")), norm(A))
check("copied_from spots it", norm(q.copied_from()), norm(A))
check("the original itself is not flagged",
      LP.Project.open(os.path.join(A, "study.json")).copied_from(), None)
moved = dict((k, new) for k, _old, new in q.follow_copy())
check("follow_copy points out_root at the copy", norm(moved.get("out_root")), norm(B))
check("...and export_dir, which was inside it", norm(moved.get("export_dir")),
      norm(os.path.join(B, "exports")))
check("...and leaves the slides alone", norm(q.get("source_dir")), norm(slides))
q.save()
again = LP.Project.open(os.path.join(B, "study.json"))
check("saved, the copy writes into itself", norm(again.get("out_root")), norm(B))
check("and is not asked about again", again.copied_from(), None)

print("--- keep the original ---")
root = os.path.join(TMP, "keep")
_, A = made_study(root)
B = os.path.join(root, "B")
shutil.copytree(A, B)
import project_session as PS                                    # noqa: E402
q = LP.Project.open(os.path.join(B, "study.json"))
check("closing the box changes nothing", PS.resolve_copy(q, ask=lambda t, x: None), None)
check("...so it is asked next time", bool(LP.Project.open(os.path.join(B, "study.json")).copied_from()))
q = LP.Project.open(os.path.join(B, "study.json"))
check("Keep the original", PS.resolve_copy(q, ask=lambda t, x: "original"), "original")
again = LP.Project.open(os.path.join(B, "study.json"))
check("still writes into the original", norm(again.get("out_root")), norm(A))
check("and is not asked again", again.copied_from(), None)
q = LP.Project.open(os.path.join(A, "study.json"))
check("the question names both folders",
      all(norm(f) in norm(PS.copy_question(LP.Project.open(os.path.join(B, "study.json")), A)[1])
          or f in PS.copy_question(LP.Project.open(os.path.join(B, "study.json")), A)[1]
          for f in (A, B)))

print("--- Use this copy, through the session helper ---")
root = os.path.join(TMP, "use")
_, A = made_study(root)
B = os.path.join(root, "B")
shutil.copytree(A, B)
q = LP.Project.open(os.path.join(B, "study.json"))
check("Use this copy", PS.resolve_copy(q, ask=lambda t, x: "copy"), "copy")
with open(os.path.join(B, "study.json"), encoding="utf-8") as fh:
    check("saved to disk at once", norm(json.load(fh)["out_root"]), norm(B))
with open(os.path.join(A, "study.json"), encoding="utf-8") as fh:
    check("the original's file is untouched", norm(json.load(fh)["out_root"]), norm(A))

print("--- not a copy: no question ---")
root = os.path.join(TMP, "moved")
_, A = made_study(root)
M = os.path.join(root, "M")
shutil.move(A, M)
q = LP.Project.open(os.path.join(M, "study.json"))
check("a moved folder is re-anchored as before", norm(q.get("out_root")), norm(M))
check("and not asked about", q.copied_from(), None)

root = os.path.join(TMP, "older")
os.makedirs(os.path.join(root, "out"))
os.makedirs(os.path.join(root, "studies"))
p = LP.Project.new("older")
p.set("out_root", os.path.join(root, "out"), by="test")
p.save_as(os.path.join(root, "studies", "older.json"))
shutil.copy(os.path.join(root, "studies", "older.json"), os.path.join(root, "studies", "copy.json"))
check("a study file kept apart from its output folder is never flagged",
      LP.Project.open(os.path.join(root, "studies", "copy.json")).copied_from(), None)

root = os.path.join(TMP, "repointed")
_, A = made_study(root)
other = os.path.join(root, "elsewhere")
os.makedirs(other)
p = LP.Project.open(os.path.join(A, "study.json"))
p.set("out_root", other, by="test")
p.save()
check("a study pointed at another output folder on purpose is not flagged",
      LP.Project.open(os.path.join(A, "study.json")).copied_from(), None)

print("--- a run going on elsewhere ---")
out = os.path.join(TMP, "busy")
os.makedirs(out)
check("no note: nothing running", RM.elsewhere(out), None)
check("this window's claim is written", RM.claim(out, "Measure"), True)
check("its own note is not 'elsewhere'", RM.elsewhere(out), None)
check("another window's claim", RM.claim(out, "Detect cells", owner="other"), True)
note = RM.elsewhere(out)
check("is seen", (note or {}).get("step"), "Detect cells")
check("the warning names the step", "Detect cells" in RM.warning_text(note))
check("a note untouched for longer than STALE is ignored",
      RM.elsewhere(out, now=time.time() + RM.STALE + 5), None)
RM.release(out)
check("releasing does not remove another window's note", os.path.exists(RM.path(out)))
RM.release(out, owner="other")
check("its owner's release removes it", os.path.exists(RM.path(out)), False)
with open(RM.path(out), "w") as fh:
    fh.write("{half a no")
check("a broken note is ignored", RM.elsewhere(out), None)
check("a folder that is gone: claim fails quietly",
      RM.claim(os.path.join(TMP, "no", "such"), "x"), False)
check("...and nothing is seen there", RM.elsewhere(os.path.join(TMP, "no", "such")), None)

print("--- the window asks before running over it ---")
try:
    from PySide6.QtWidgets import QApplication, QMessageBox      # noqa: E402
    from _fixture import write_study                            # noqa: E402
except ImportError as exc:
    print("SKIP the window (%s)" % exc)
else:
    app = QApplication.instance() or QApplication([])
    path = write_study(os.path.join(TMP, "win"))
    os.environ["LS_CONFIG"] = path
    import main_window as MW                                    # noqa: E402
    import screens as SCR                                       # noqa: E402
    SCR.SetupScreen._steps_answer = lambda self, dlg: None
    win = MW.MainWindow(REPO, config_path=path)
    app.processEvents()
    asked = []
    QMessageBox.exec = lambda box: asked.append(box.text()) or 0
    RM.claim(win.out_root, "Detect cells", owner="other")
    check("a run is refused unless Run anyway is pressed", win._confirm_not_busy(), False)
    check("the box said what is running", bool(asked) and "Detect cells" in asked[-1])
    os.remove(RM.path(win.out_root))
    asked.clear()
    check("with no note, no box", (win._confirm_not_busy(), asked), (True, []))

print("\n%s" % ("all passed" if not FAILED else "%d FAILED" % FAILED))
sys.exit(1 if FAILED else 0)
