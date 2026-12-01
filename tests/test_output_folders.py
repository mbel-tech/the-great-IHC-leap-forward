"""Where a study writes, recorded in its file; and paths on a settings import.

Two asks of the person's (2026-12-01):

  * every folder the app writes into is logged in the study config - kept in the
    `project` block (`output_folders`), a record the stages never read and a
    settings export never carries, so a study whose drive letter changes keeps
    working from out_root exactly as before; written when a study is opened, so
    older studies get it too;
  * a settings import whose file carries different folder or file paths asks
    first: the study settings only, or the paths too.

Run:  python tests/test_output_folders.py
"""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TMP = tempfile.mkdtemp()
os.environ["LS_HOME"] = os.path.join(TMP, "home")             # never the real one

from _fixture import use_temp_study, write_study               # noqa: E402

STUDY = use_temp_study()

import ls_config as LC                                          # noqa: E402
import ls_project as P                                          # noqa: E402
import ls_settings_io as SI                                     # noqa: E402
import workflow as W                                            # noqa: E402

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + label.ljust(66) + " " + repr(got)[:100]
          + ("" if ok else "\n     want " + repr(want)[:200]))


def study(name, **over):
    d = os.path.join(TMP, name)
    os.makedirs(d, exist_ok=True)
    p = P.Project.open(write_study(d, **over))
    p.save()
    return p, d


print("--- the folders a study writes into ---")
p, d = study("a")
out_root = p.cfg["out_root"]
p.cfg.setdefault("scene_render", {})["out_dir"] = None     # as a study made in the app has it
chk("a placeholder path is not listed as a folder",
    "scene_render.out_dir" in W.output_folders(
        dict(p.cfg, scene_render={"out_dir": "<ABSOLUTE PATH FOR SCENE PICTURES, OR EMPTY>"})),
    False)
folders = W.output_folders(p.cfg)
chk("the output folder", folders.get("out_root"), out_root)
chk("the exports folder, resolved", folders.get("export_dir"), LC.export_dir(p.cfg))
chk("the scene pictures folder, resolved", folders.get("scene_render.out_dir"),
    LC.scene_render_dir(p.cfg))
chk("the curation folder", folders.get("curation"), os.path.join(out_root, "curation"))
chk("the stages' own folders (reformatted)", folders.get("reformatted"),
    os.path.join(out_root, "reformatted"))
chk("...every one under out_root or a named setting",
    sorted(k for k, v in folders.items()
           if not v.startswith(out_root) and k not in ("export_dir", "scene_render.out_dir")),
    [])
chk("no out_root: nothing", W.output_folders({}), {})
outside = dict(p.cfg, scene_render={"out_dir": os.path.join(TMP, "elsewhere", "pics")})
chk("a folder set outside the study is listed where it is",
    W.output_folders(outside).get("scene_render.out_dir"), os.path.join(TMP, "elsewhere", "pics"))

print("--- recorded in the project block ---")
chk("recording changes the study", p.note_output_folders(folders), True)
chk("...once", p.note_output_folders(folders), False)
p.save()
with open(p.path, encoding="utf-8") as fh:
    on_disk = json.load(fh)
chk("saved under project.output_folders", on_disk["project"]["output_folders"]["out_root"],
    out_root)
chk("...not a setting: the study validates with no new warning",
    [w for w in LC.validate(on_disk, p.path)[1] if "output_folders" in w], [])
chk("...and a settings export never carries it",
    "output_folders" in json.dumps(SI.build_export(p, include_paths=True)["study"]), False)

print("--- paths on a settings import ---")
b, db = study("b")
same = SI.build_export(b, include_paths=False)
chk("a file without paths: nothing to ask", SI.path_differences(p, same), [])
moved = SI.build_export(b, include_paths=True)
diffs = SI.path_differences(p, moved)
chk("the same settings from another folder: the paths are asked about",
    sorted(k for k, _o, _n in diffs) and "out_root" in [k for k, _o, _n in diffs], True)
own = SI.build_export(p, include_paths=True)
chk("its own paths: nothing to ask", SI.path_differences(p, own), [])

plan = SI.plan_import(p, moved, use_paths=False)
chk("settings only: this study keeps its out_root", plan.cfg["out_root"], out_root)
plan = SI.plan_import(p, moved, use_paths=True)
chk("settings and paths: the file's out_root", plan.cfg["out_root"], b.cfg["out_root"])

# ---- the windows -----------------------------------------------------------------
try:
    from PySide6.QtWidgets import QApplication, QMessageBox      # noqa: E402
    import settings_transfer as ST                               # noqa: E402
except ImportError as exc:
    print(f"skip the window checks: {exc}")
    ST = None

if ST is not None:
    print("--- the pop-up ---")
    app = QApplication.instance() or QApplication([])
    seen = {}

    def run(answer_label, diffs_in):
        """ask_paths with the box answered by pressing the button labelled answer_label."""
        real_exec = QMessageBox.exec

        def fake_exec(box):
            seen["text"] = box.text()
            seen["buttons"] = [b.text() for b in box.buttons()]
            for b in box.buttons():
                if b.text() == answer_label:
                    b.click()
                    return 0
            box.reject()
            return 0
        QMessageBox.exec = fake_exec
        try:
            return ST.ask_paths(None, diffs_in)
        finally:
            QMessageBox.exec = real_exec

    chk("Study settings only", run("Study settings only", diffs), ST.SETTINGS_ONLY)
    chk("...offers both, and Cancel", [t for t in seen["buttons"] if "&" not in t][:2],
        ["Study settings only", "Settings and file paths"])
    chk("...naming what differs", "out_root" in seen["text"], True)
    chk("Settings and file paths", run("Settings and file paths", diffs), ST.WITH_PATHS)
    chk("Cancel", run("no such button", diffs), None)

    print("--- the import asks only when the paths differ ---")

    class Session:
        def __init__(self, project):
            self.project, self.touched = project, 0

        def touch(self):
            self.touched += 1

    path_file = os.path.join(TMP, "moved.json")
    SI.write_export(path_file, moved)
    asked, built = [], []
    real = (ST.ask_paths, ST.QFileDialog.getOpenFileName, ST.ImportPreviewDialog,
            ST.BTN.information)

    class Preview:
        def __init__(self, project, data, path, parent=None, use_paths=False):
            built.append(use_paths)

        def exec(self):
            return False                         # looked at the preview, then cancelled

    ST.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path_file, ""))
    ST.ImportPreviewDialog = Preview
    ST.BTN.information = staticmethod(lambda *a, **k: None)
    try:
        ST.ask_paths = lambda parent, d: (asked.append(len(d)), ST.WITH_PATHS)[1]
        ST.import_settings(Session(p))
        chk("paths differ: asked, and the answer reaches the preview",
            (bool(asked), built), (True, [True]))
        asked.clear(), built.clear()
        ST.ask_paths = lambda parent, d: (asked.append(len(d)), None)[1]
        chk("Cancel on the question: nothing is imported", ST.import_settings(Session(p)), False)
        chk("...and no preview", built, [])
        asked.clear(), built.clear()
        SI.write_export(path_file, SI.build_export(b, include_paths=False))
        ST.import_settings(Session(p))
        chk("no paths in the file: not asked, settings only", (asked, built), ([], [False]))
    finally:
        (ST.ask_paths, ST.QFileDialog.getOpenFileName, ST.ImportPreviewDialog,
         ST.BTN.information) = real

print()
print("FAILED: %d" % fails if fails else "all ok")
sys.exit(1 if fails else 0)
