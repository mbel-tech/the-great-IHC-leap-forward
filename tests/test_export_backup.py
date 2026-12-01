"""Curator exports saved on this computer when the output folder cannot be written.

The red NOT SAVED warning above the curator means the output folder is failing
(most often an external drive). "Save exports on this computer" beside it sends
the exports to a local folder and records it; Import curation (04q), Measure
(05a) and the Curate status then find the export there. These checks cover:

  * the folder offered is on the computer, and a writable one;
  * the record survives a study file that cannot be saved (settings.json), and a
    drive letter that changed (matched by the study's name);
  * 04q takes the newest COMPLETE export, from wherever it is, and says when it
    came from the backup folder - and never mixes files of two exports;
  * the button shows for a failing disk only, and exports go to the folder while
    saves fail and back to the usual place once they reach disk again;
  * an older study gets the key written when it is opened.

Run:  python tests/test_export_backup.py
"""

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPTS = os.path.join(REPO, "scripts")
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, SCRIPTS)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# settings.json must never be the operator's.
os.environ["LS_HOME"] = tempfile.mkdtemp(prefix="lshome_")

from _fixture import use_temp_study, private_home              # noqa: E402

STUDY = use_temp_study()
private_home()

import ls_config as LC                                          # noqa: E402
import export_backup as EB                                      # noqa: E402

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + label.ljust(64) + f" {got!r}"
          + ("" if ok else f"   want {want!r}"))


def write_set(folder, stamp="", when=None, parts=("plates", "landmarks", "regions")):
    os.makedirs(folder, exist_ok=True)
    out = {}
    for p in parts:
        name = f"roi_{p}_{stamp}.csv" if stamp else f"roi_{p}.csv"
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("scene_uid\n")
        if when is not None:
            os.utime(path, (when, when))
        out[p] = path
    return out


tmp = tempfile.mkdtemp()

# ------------------------------------------------------------------ the folder offered
print("--- the folder offered ---")
home = os.path.join(tmp, "home")
os.makedirs(os.path.join(home, "Documents"))
out_root = os.path.join(tmp, "outputs")
got = EB.suggest(out_root, "CD/CO study", home=home)
chk("Documents / app folder / Curator exports / study", got,
    os.path.join(home, "Documents", EB.APP_FOLDER, EB.SUBFOLDER, "CD-CO-study"))
chk("two studies of one name get folders of their own",
    os.path.basename(EB.suggest(out_root, "CD/CO study", home=home, token="abcdef123")),
    "CD-CO-study-abcdef")
chk("no Documents: the home folder", EB.suggest(out_root, "x", home=os.path.join(tmp, "bare")),
    os.path.join(tmp, "bare", EB.APP_FOLDER, EB.SUBFOLDER, "x"))
chk("a folder on one device is on the same drive", EB.same_drive(home, out_root), True)
chk("...but that is the computer's own, so no warning",
    EB.on_outputs_drive(home, out_root, home=home), False)
chk("a writable folder (made on demand) says nothing",
    EB.writable(os.path.join(tmp, "new", "deeper")), None)
blocker = os.path.join(tmp, "a_file")
open(blocker, "w").close()
chk("a folder that cannot be made says why", isinstance(EB.writable(os.path.join(blocker, "x")), str), True)

# ------------------------------------------------------------------ the record
print("--- where it is recorded ---")
import ls_curation as CU                                       # noqa: E402
drive_e = os.path.join(tmp, "E", "Demo study", "out")
CU.study_token(drive_e, create=True)
cfg = {"out_root": drive_e, "study": {"name": "Demo study"}}
chk("nothing recorded: None", LC.backup_dir(cfg), None)
LC.remember_backup_dir(drive_e, os.path.join(tmp, "bk"))
chk("settings.json answers for the output folder", LC.backup_dir(cfg), os.path.join(tmp, "bk"))
# The same folder under another drive letter: its mark came with it.
drive_f = os.path.join(tmp, "F", "Demo study", "out")
os.makedirs(os.path.dirname(drive_f))
import shutil                                                    # noqa: E402
shutil.copytree(drive_e, drive_f)
chk("...and for the same study on another drive letter",
    LC.backup_dir({"out_root": drive_f, "study": {"name": "Demo study"}}), os.path.join(tmp, "bk"))
copy_root = os.path.join(tmp, "copy", "out")
CU.study_token(copy_root, create=True)
chk("...not for another study of the same name",
    LC.backup_dir({"out_root": copy_root, "study": {"name": "Demo study"}}), None)
own = dict(cfg, curator_backup_dir=os.path.join(tmp, "own"))
chk("the study's own key wins", LC.backup_dir(own), os.path.join(tmp, "own"))
chk("an empty key falls through to settings.json",
    LC.backup_dir(dict(cfg, curator_backup_dir=None)), os.path.join(tmp, "bk"))
errs, warns = LC.validate(dict(STUDY.config, curator_backup_dir=None), "t")
chk("an empty key validates, with no warning",
    [e for e in errs + warns if "curator_backup_dir" in e], [])

# ------------------------------------------------------------------ 04q
print("--- Import curation finds the export ---")
_spec = importlib.util.spec_from_file_location(
    "q4b", os.path.join(SCRIPTS, "04q_import_curation.py"))
Q = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Q)

root = os.path.join(tmp, "q")
reformat = os.path.join(root, "reformatted")
exports = os.path.join(root, "exports")
backup = os.path.join(root, "backup")
qcfg = {"out_root": root, "export_dir": exports, "curator_backup_dir": backup}
places = Q.export_places(qcfg, reformat)
chk("three places, the backup last", [p[1] for p in places], [reformat, exports, backup])

now = time.time()
write_set(reformat, when=now - 3000)
write_set(os.path.join(exports, "01.12.2026_10.00"), "01.12.2026_10.00", when=now - 2000)
hit = Q.find_export(places)
chk("the stamped export beats the old flat copy", (hit[0], hit[2]),
    ("the exports folder", "01.12.2026_10.00"))

# An incomplete newer set must not be taken, nor completed from another export.
write_set(os.path.join(exports, "01.12.2026_11.00"), "01.12.2026_11.00", when=now - 500,
          parts=("plates", "regions"))
hit = Q.find_export(places)
chk("an export missing a file is passed by", hit[2], "01.12.2026_10.00")
chk("...and no file of it is borrowed", os.path.dirname(hit[3]["plates"]),
    os.path.join(exports, "01.12.2026_10.00"))

write_set(os.path.join(backup, "01.12.2026_12.00"), "01.12.2026_12.00", when=now - 100)
hit = Q.find_export(places)
chk("the newer export in the backup folder wins", (hit[0], hit[2]),
    ("the backup folder on this computer", "01.12.2026_12.00"))


class Args:
    plates = landmarks = regions = None
    reformat_dir = reformat


buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    files = Q.resolve_inputs(Args(), qcfg)
said = buf.getvalue()
chk("resolve_inputs takes it", os.path.basename(files["regions"]),
    "roi_regions_01.12.2026_12.00.csv")
chk("...and says it came from the backup folder", "backup folder on this computer" in said
    and backup in said, True)

part = Args()
part.plates = os.path.join(reformat, "roi_plates.csv")
try:
    with contextlib.redirect_stdout(io.StringIO()):
        Q.resolve_inputs(part, qcfg)
    code = None
except SystemExit as e:
    code = e.code
chk("one file named alone is refused, not mixed with another export", code, 2)
a = Args()
a.plates = os.path.join(reformat, "roi_plates.csv")
a.landmarks = os.path.join(reformat, "roi_landmarks.csv")
a.regions = os.path.join(reformat, "roi_regions.csv")
with contextlib.redirect_stdout(io.StringIO()):
    chk("three files that exist are used as given", Q.resolve_inputs(a, qcfg)["plates"], a.plates)
a.plates = os.path.join(root, "gone.csv")
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        Q.resolve_inputs(a, qcfg)
    code = None
except SystemExit as e:
    code = e.code
chk("a named file that is missing stops, not another export", code, 1)
chk("...saying which was not found", "not found: " + a.plates in buf.getvalue(), True)

empty = {"out_root": os.path.join(tmp, "none"), "export_dir": os.path.join(tmp, "none2"),
         "curator_backup_dir": None, "study": {"name": "nobody"}}
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        nowhere = Args()
        nowhere.reformat_dir = os.path.join(tmp, "none", "reformatted")
        Q.resolve_inputs(nowhere, empty)
    code = None
except SystemExit as e:
    code = e.code
chk("no export anywhere: stops", code, 1)
chk("...naming the button that saves on this computer",
    "Save exports on this computer" in buf.getvalue(), True)

# ------------------------------------------------------------------ the status
print("--- Curate sees an export in the backup folder ---")
import workflow as W                                            # noqa: E402
wroot = os.path.join(tmp, "w")
wbackup = os.path.join(tmp, "wbackup")
st = W.Study(wroot, cfg={"out_root": wroot, "curator_backup_dir": wbackup})
chk("nothing exported: not decided", W.decided("roi_curator", st), False)
write_set(os.path.join(wbackup, "01.12.2026_12.00"), "01.12.2026_12.00")
chk("an export in the backup folder: decided", W.decided("roi_curator", st), True)

# ------------------------------------------------------------------ the curator view
try:
    from PySide6.QtWidgets import QApplication, QMessageBox      # noqa: E402
    import curator_view as CV                                    # noqa: E402
except ImportError as exc:                                       # no Qt WebEngine here
    print(f"skip the curator view checks: {exc}")
    CV = None

if CV is not None:
    print("--- the button beside the warning ---")
    app = QApplication.instance() or QApplication([])
    vroot = os.path.join(tmp, "view")
    os.makedirs(vroot)
    server = CV.LocalServer(vroot)
    view = CV.CuratorView(server, vroot)
    view.show()
    lines, chosen = [], []
    view.logged.connect(lines.append)
    view.backup_chosen.connect(chosen.append)
    view.run_export = lambda cb: cb(True)          # no page loaded here
    QMessageBox.open = lambda self: None           # the box once per failure run

    chk("hidden while saves succeed", view.backup_btn.isVisibleTo(view), False)
    view._page_store_failed("k", "page storage full")
    chk("not for the page's own storage failing", view.backup_btn.isVisibleTo(view), False)
    view._saved("k", 10)
    view._save_failed("k", "E: is not ready")
    chk("shown beside the warning when disk saves fail", view.backup_btn.isVisibleTo(view), True)

    stamped = "roi_regions_01.12.2026_12.00.csv"
    normal, was_backup = view.export_target(stamped)
    chk("no folder chosen yet: the usual place", (normal, was_backup),
        (os.path.join(LC.export_dir(), "01.12.2026_12.00"), False))

    pick = os.path.join(tmp, "picked")
    asked = []
    view._choose_folder = lambda s: (asked.append(s), pick)[1]
    chk("Save exports on this computer starts an export", view.save_elsewhere(), True)
    chk("...offering a folder on the computer", asked and EB.APP_FOLDER in asked[0], True)
    chk("...the offered folder, not taken and empty, is not left behind",
        os.path.exists(asked[0]) if asked else None, False)
    chk("...and says which folder was chosen", chosen, [pick])
    chk("...in the warning too", pick in view.save_warning.text(), True)
    chk("while saves fail a stamped export goes there", view.export_target(stamped),
        (os.path.join(pick, "01.12.2026_12.00"), True))
    chk("an unstamped file still goes beside the page",
        view.export_target("plate_boxes.csv")[1], False)

    view._saved("k", 10)
    chk("saves reach disk again: the button goes", view.backup_btn.isVisibleTo(view), False)
    chk("...and exports go to the usual place", view.export_target(stamped)[1], False)

    # The usual folder cannot be made: the recorded backup takes the export.
    real = os.makedirs

    def refuse(path, *a, **k):
        if path.startswith(LC.export_dir()):
            raise PermissionError(13, "The device is not ready", path)
        return real(path, *a, **k)
    os.makedirs = refuse
    try:
        target = view.export_target(stamped)
    finally:
        os.makedirs = real
    chk("usual folder refused: the chosen folder takes it", target,
        (os.path.join(pick, "01.12.2026_12.00"), True))
    chk("...and the log says so", any("instead" in ln and pick in ln for ln in lines), True)

    # ------------------------------------------------------------ written on open
    print("--- an older study gets the key when opened ---")
    import ls_project as LP                                      # noqa: E402
    import main_window as MW                                     # noqa: E402

    class Session:
        def __init__(self, project):
            self.project, self.saves, self.touched = project, 0, 0

        def save(self, parent=None):
            self.project.save()
            self.saves += 1
            return True

        def touch(self):
            self.touched += 1

    class Host:
        BACKUP_KEY = MW.MainWindow.BACKUP_KEY
        _write_backup_key = MW.MainWindow._write_backup_key
        _record_backup_dir = MW.MainWindow._record_backup_dir
        _note_output_folders = MW.MainWindow._note_output_folders

        def __init__(self, project, out_root):
            self.session, self.out_root, self.logs = Session(project), out_root, []

        def _log(self, line):
            self.logs.append(line)

    old_path = os.path.join(tmp, "older", "study.json")
    os.makedirs(os.path.dirname(old_path))
    with open(STUDY.path, encoding="utf-8") as fh:
        older = json.load(fh)
    older.pop("curator_backup_dir", None)
    with open(old_path, "w", encoding="utf-8") as fh:
        json.dump(older, fh)
    host = Host(LP.Project.open(old_path), older["out_root"])
    host._write_backup_key()
    with open(old_path, encoding="utf-8") as fh:
        on_disk = json.load(fh)
    chk("the key is written, empty, and saved", ("curator_backup_dir" in on_disk,
                                                on_disk.get("curator_backup_dir"),
                                                host.session.saves), (True, None, 1))
    chk("...with where the study writes, in the project block",
        (on_disk.get("project") or {}).get("output_folders", {}).get("out_root"),
        os.path.abspath(older["out_root"]))
    host._write_backup_key()
    chk("...once", host.session.saves, 1)
    chk("...and the study still validates", LC.validate(on_disk, old_path)[0], [])

    host._record_backup_dir(pick)
    with open(old_path, encoding="utf-8") as fh:
        on_disk = json.load(fh)
    chk("a chosen folder is saved into the study", on_disk.get("curator_backup_dir"), pick)
    table = LC.read_settings().get(LC.BACKUP_SETTING) or {}
    # The export folder cannot be written (no banner yet): the warning and button
    # stay up until an export lands, whatever curation saves reach disk meanwhile.
    class Item:
        def __init__(self, name):
            self.name, self.cancelled = name, False

        def downloadFileName(self):
            return self.name

        def cancel(self):
            self.cancelled = True

    view.backup_dir = None
    view._recorded_backup = lambda: None       # nowhere chosen or recorded yet
    os.makedirs = refuse
    try:
        it = Item(stamped)
        view._on_download(it)
    finally:
        os.makedirs = real
    chk("an export the folder refused is cancelled, and said",
        (it.cancelled, view.save_warning.isVisibleTo(view), view.backup_btn.isVisibleTo(view)),
        (True, True, True))
    view._saved("k", 10)
    chk("...a curation save reaching disk does not take it down",
        (view.save_warning.isVisibleTo(view), view.backup_btn.isVisibleTo(view)), (True, True))
    view._failing_keys.discard(CV.EXPORT_KEY)
    view._clear_if_saved("x")
    chk("...an export landing does", view.save_warning.isVisibleTo(view), False)
    os.makedirs = lambda path, *a, **k: (_ for _ in ()).throw(
        PermissionError(13, "The device is not ready", path))
    try:
        view._on_download(Item("plate_boxes.csv"))
    finally:
        os.makedirs = real
    chk("an unstamped file refused: no button (it cannot go to the backup folder)",
        view.backup_btn.isVisibleTo(view), False)
    view._failing_keys.clear()
    view._clear_if_saved("x")

    chk("...and kept in settings.json against the output folder",
        any(v.get("dir") == pick for v in table.values()), True)

    # Recorded only in settings.json (the study file could not be saved then):
    # the next open writes it into the study.
    older2 = dict(older, out_root=os.path.join(tmp, "out2"))
    p2 = os.path.join(tmp, "older2", "study.json")
    os.makedirs(os.path.dirname(p2))
    with open(p2, "w", encoding="utf-8") as fh:
        json.dump(older2, fh)
    LC.remember_backup_dir(older2["out_root"], pick)
    h2 = Host(LP.Project.open(p2), older2["out_root"])
    h2._write_backup_key()
    with open(p2, encoding="utf-8") as fh:
        chk("a folder only settings.json knew is written into the study on open",
            json.load(fh).get("curator_backup_dir"), pick)
    server.stop()

print()
print("FAILED: %d" % fails if fails else "all ok")
sys.exit(1 if fails else 0)
