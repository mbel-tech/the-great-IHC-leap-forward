"""New study asks for the marker names and the sampling workbook up front.

Before, New study asked for neither: the markers stayed as the dye names (or a
template placeholder like Marker1) until someone found Set up > Channels and
markers, and the sampling workbook was first looked at by 06b at Unblind, the
very end of a study. Now both are on the dialog, the markers filled in from the
slide headers once read, and Create saves them where Set up keeps them.

    python tests/test_new_study.py
"""

import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts"), HERE]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _fixture import use_temp_study                             # noqa: E402

STUDY = use_temp_study()
os.environ["LS_HOME"] = tempfile.mkdtemp()

failures = []


def chk(name, got, want=True):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name:<70} {got!r}" + ("" if ok else f"  (wanted {want!r})"))
    if not ok:
        failures.append(name)


# Reuse the header writers from test_autodetect (everything above its first scenario).
src = open(os.path.join(HERE, "test_autodetect.py")).read().split('print("--- one scan per marker')[0]
ns = {"__name__": "autodetect_helpers", "__file__": os.path.join(HERE, "test_autodetect.py")}
exec(compile(src, "test_autodetect_helpers", "exec"), ns)
xml, write_czi = ns["xml"], ns["write_czi"]
DAPI, AF568, AF488 = ns["DAPI"], ns["AF568"], ns["AF488"]

import autodetect as AD                                         # noqa: E402

PAIRED = os.path.join(STUDY.root, "paired")
MULTI = os.path.join(STUDY.root, "multi")
os.makedirs(PAIRED)
os.makedirs(MULTI)
for n in range(1, 3):
    write_czi(os.path.join(PAIRED, "AN14_%da.czi" % n), xml([DAPI, AF568]))
    write_czi(os.path.join(PAIRED, "AN14_%db.czi" % n), xml([DAPI, AF488]))
    write_czi(os.path.join(MULTI, "AN3%d_1a.czi" % n), xml([DAPI, AF488, AF568]))

print("--- the markers the headers name ---")
chk("paired: one per scan's marker channel", AD.markers_found(AD.detect(PAIRED)),
    ["AF568", "AF488"])
chk("multiplex: the marker channels of the table", AD.markers_found(AD.detect(MULTI)),
    ["AF488", "AF568"])
chk("nothing read: none", AD.markers_found(None), [])

print("--- naming them on a new project ---")
p, found = AD.new_project(PAIRED, os.path.join(STUDY.root, "o1"), 14, detection=AD.detect(PAIRED))
chk("paired names nothing wrong", AD.name_markers(p, {"AF568": "pERK", "AF488": "PCNA"}), [])
# Paired scans are matched to their marker by the channel name, so the dye
# name stays the marker and the antibody is what it stains - as the channel
# editor writes it.
chk("...the markers keep the scan names pairing needs", p.get("acquisition.markers"),
    ["AF568", "AF488"])
chk("...and what each stains is recorded", p.get("marker_identity"),
    {"AF568": "pERK", "AF488": "PCNA"})
chk("...the study is still valid", p.validate()[0], [])

p, found = AD.new_project(MULTI, os.path.join(STUDY.root, "o2"), 14, detection=AD.detect(MULTI))
chk("multiplex names nothing wrong", AD.name_markers(p, {"AF488": "PCNA", "AF568": "pERK"}), [])
chan = {c["czi_name"]: c["name"] for c in p.get("acquisition.channels")}
chk("...the channels are renamed, still found by their dye name", chan,
    {"DAPI": "DAPI", "AF488": "PCNA", "AF568": "pERK"})
chk("...the study is still valid", p.validate()[0], [])
p2, _ = AD.new_project(MULTI, os.path.join(STUDY.root, "o3"), 14, detection=AD.detect(MULTI))
chk("left as found changes nothing",
    (AD.name_markers(p2, {"AF488": "AF488", "AF568": ""}),
     [c["name"] for c in p2.get("acquisition.channels")]), ([], ["DAPI", "AF488", "AF568"]))
chk("two markers given one name is refused",
    bool(AD.name_markers(p2, {"AF488": "pERK", "AF568": "pERK"})), True)

print("--- the dialog ---")
from PySide6.QtCore import QCoreApplication                     # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox         # noqa: E402

app = QApplication.instance() or QApplication([])
warned = []
QMessageBox.warning = staticmethod(lambda p, t, x, *a, **k: warned.append(x))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from new_study import NewStudyDialog                            # noqa: E402


def settle(dlg):
    end = time.monotonic() + 20
    while dlg.slide_read.busy and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    for _ in range(5):
        QCoreApplication.processEvents()


book = os.path.join(STUDY.root, "sampling.xlsx")
open(book, "wb").close()
dlg = NewStudyDialog()
chk("no markers shown before the slides are read", dlg.marker_names(), {})
dlg.slides.edit.setText(PAIRED)
dlg._read_slides()
settle(dlg)
chk("after the read, a name per marker, the dye name to start with", dlg.marker_names(),
    {"AF568": "AF568", "AF488": "AF488"})
dlg.marker_edits["AF568"].setText("pERK")
chk("the dialog has a sampling workbook field", hasattr(dlg, "workbook"), True)
dlg.workbook.setValue(book)
out = os.path.join(STUDY.root, "made")
dlg.output.edit.setText(out)
dlg.thickness.setValue(14.0)
dlg._create()
chk("the study is made", os.path.isfile(AD.study_file(out)), True)
proj = dlg.project
chk("...with the marker named", (proj.get("marker_identity") or {}).get("AF568"), "pERK")
chk("...the other left as it was", "AF488" in (proj.get("marker_identity") or {}), False)
chk("...and the workbook kept as 06b's own option",
    proj.stage_options("join_sampling"), {"--xlsx": book})

import ls_project as LP                                         # noqa: E402
again = LP.Project.open(AD.study_file(out))
chk("both are in the saved study file",
    (again.get("marker_identity"), again.stage_options("join_sampling")),
    ({"AF568": "pERK"}, {"--xlsx": book}))

dlg = NewStudyDialog()
dlg.slides.edit.setText(MULTI)
dlg._read_slides()
settle(dlg)
dlg.marker_edits["AF488"].setText("pERK")
dlg.marker_edits["AF568"].setText("pERK")
out2 = os.path.join(STUDY.root, "made2")
dlg.output.edit.setText(out2)
dlg.thickness.setValue(14.0)
warned.clear()
dlg._create()
chk("one name for two markers is not made", os.path.exists(AD.study_file(out2)), False)
chk("...and says why", any("pERK" in w for w in warned), True)
chk("...with no workbook, none is kept", dlg.workbook.value(), "")

print("--- Set up > Slides: Check workbook ---")
# 06b's matching run early, on the fish the study has, writing nothing.
import openpyxl                                                 # noqa: E402
import workbook_check as WC                                     # noqa: E402

LIVE = ["Fish ID", "timepoint", "environment", "Tank", "treatment", "Body weight(g)", "Sex"]
good = os.path.join(STUDY.root, "groups.xlsx")
wb = openpyxl.Workbook()
wb.active.append(LIVE)
wb.active.append([14, 1, "env A", "23", "control", None, "f"])
wb.save(good)

import main_window as MW                                        # noqa: E402

w = MW.MainWindow(REPO, config_path=STUDY.path)
s = w.setup
project = s.session.project
project.set("source_dir", PAIRED, by="test")
for key in ("slide_naming.pattern", "slide_naming.case_insensitive"):
    project.set(key, AD.detect(PAIRED).values[key], by="test")
chk("the study's fish, from the slide names before any manifest",
    WC.study_animals(project.cfg), ({"AN14": 4}, "slide file names"))
chk("Set up shows the workbook next to a Check button",
    hasattr(s, "workbook_field") and hasattr(s, "check_workbook_btn"), True)
s.workbook_field.setValue(good)
s.workbook_field.valueChanged.emit(good)
chk("...and keeps it as 06b's own option", project.stage_options("join_sampling"),
    {"--xlsx": good})
# The study's saved choice of columns (Set up > Slides > Match the sheet).
project.set("sampling", {"id_column": "Fish ID", "group_columns": ["treatment"],
                         "match": "number", "fill": []}, by="test")
before = sorted(os.listdir(STUDY.root))
s.check_workbook_btn.click()
chk("...the check runs off the window's thread", s.workbook_check.busy, True)
end = time.monotonic() + 20
while s.workbook_check.busy and time.monotonic() < end:
    app.processEvents()
    time.sleep(0.005)
app.processEvents()
chk("...and says how many were matched", "1 of 1 animals (4 of 4 slides) matched to a group"
    in s.workbook_line.text(), True)
chk("...writing nothing", sorted(os.listdir(STUDY.root)), before)
chk("...not in the results either",
    os.path.exists(os.path.join(project.get("out_root"), "results", "animal_metadata.csv")),
    False)

print("--- Set up > Slides: Slide manifest ---")
import slide_manifest_dialog as SMD                             # noqa: E402
_shown = []
_mexec = SMD.SlideManifestDialog.exec
SMD.SlideManifestDialog.exec = lambda self: (_shown.append(self), 0)[1]
try:
    line_before = s.workbook_line.text()
    s.manifest_btn.click()
    chk("the manifest is built off the window's thread", s.manifest_job.busy, True)
    end = time.monotonic() + 20
    while s.manifest_job.busy and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
    chk("...and opens a window", len(_shown), 1)
    _m = _shown[0].manifest if _shown else {"rows": []}
    chk("...one row per animal, its treatment from the workbook",
        [(r["animal"], r["treatment"], r["files"], r["status"]) for r in _m["rows"]],
        [("AN14", "control", 4, "OK")])
    chk("...the button is back", (s.manifest_btn.isEnabled(), s.manifest_btn.text()),
        (True, "Slide manifest…"))
    chk("...the Check workbook line is left as it was", s.workbook_line.text(), line_before)
    chk("...writing nothing until Save", sorted(os.listdir(STUDY.root)), before)
finally:
    SMD.SlideManifestDialog.exec = _mexec

print("--- Set up > Slides: the Shotgun groups ---")
import ls_sampling as SAMPLING                                  # noqa: E402
from PySide6.QtWidgets import QMessageBox                       # noqa: E402
_q = QMessageBox.question
# The window is modal and takes no close for an answer, so the suite answers it
# through the screen's own seam: `_asked` is every window opened, `_answer` what
# the person does in it.
_asked = []
_answer = {"do": lambda dlg: dlg.use()}


def _answering(dlg):
    _asked.append(dlg)
    _answer["do"](dlg)
    return dlg.choice()


s._shotgun_answer = _answering


def _wait_check():
    end = time.monotonic() + 20
    while s.workbook_check.busy and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()


chk("blind until asked: no groups in the study", project.get("groups.by_animal") or {}, {})
chk("...and the question has never been put", SAMPLING.shotgun_state(project.cfg), "unasked")
chk("...and Remove is off", s.clear_groups_btn.isEnabled(), False)
chk("the button names what it asks", s.groups_btn.text(), "Shotgun groups…")
s.groups_btn.click()
_wait_check()
chk("the button opens the question", len(_asked), 1)
chk("...which cannot be closed unanswered the first time", _asked[0].may_cancel, False)
chk("...offering the sheet's treatment column", list(_asked[0].columns), ["treatment"])
chk("...with counts, never which fish", _asked[0].columns["treatment"], {"control": 1})
chk("choosing keeps the study's whole key, as Load did", project.get("groups.by_animal"),
    {"AN14": "control"})
chk("...and its order", project.get("groups.order"), ["control"])
chk("...and the deck's own choice beside it", project.get("shotgun"),
    {"use": True, "column": "treatment", "order": ["control"],
     "by_animal": {"AN14": "control"}, "labels": {"control": "Group A"}})
chk("...recorded by name only, never by value",
    [d for d in project.block.get("decisions", [])
     if (d["key"].startswith("groups.") or d["key"].startswith("shotgun."))
     and ("to" in d or "from" in d)], [])
chk("...the screen gives counts, not which fish",
    "1 animals" in s.groups_line.text() and "AN14" not in s.groups_line.text(), True)
chk("...and names the group by its letter only, never by its name",
    ("Group A" in s.groups_line.text(), "control" in s.groups_line.text()), (True, False))
chk("...and Remove turns on", s.clear_groups_btn.isEnabled(), True)
s.groups_btn.click()
_wait_check()
chk("asked again, a study that has answered may cancel", _asked[-1].may_cancel, True)
s.clear_groups_btn.click()
chk("Remove makes the study blind again",
    (project.get("groups.by_animal"), project.get("groups.order")), ({}, []))
chk("...and is kept as the answer, so the study is not asked again",
    SAMPLING.shotgun_state(project.cfg), "off")
chk("...with none of the deck's groups left behind",
    (project.get("shotgun.order"), project.get("shotgun.by_animal")), ([], {}))
chk("...and says so", "not using Shotgun" in s.groups_line.text()
    and "blind" in s.groups_line.text(), True)

# "I am not using Shotgun": recorded, nothing loaded.
del project.cfg["shotgun"]
_answer["do"] = lambda dlg: dlg.decline()
s.groups_btn.click()
_wait_check()
chk("declining loads nothing", project.get("groups.by_animal") or {}, {})
chk("...and is remembered", project.get("shotgun"), {"use": False})

# A study opened: asked once if it never was, and only if someone is looking.
del project.cfg["shotgun"]
_asked.clear()
_answer["do"] = lambda dlg: dlg.use()
s.offer_shotgun()
_wait_check()
chk("a study opened with no window on screen is not asked", len(_asked), 0)
w.show()
app.processEvents()
s.offer_shotgun()
_wait_check()
chk("a study from before the question is asked on opening", len(_asked), 1)
chk("...and has to answer", _asked[0].may_cancel, False)
chk("...and its answer is kept", SAMPLING.shotgun_state(project.cfg), "on")
s.offer_shotgun()
_wait_check()
chk("...so it is not asked a second time", len(_asked), 1)
# A copy shared as blinded: the answer travelled, the groups did not.
project.set("shotgun.by_animal", {}, by="test")
project.set("shotgun.order", [], by="test")
chk("a blinded copy arrives wanting Shotgun with no groups",
    SAMPLING.shotgun_state(project.cfg), "empty")
s.offer_shotgun()
_wait_check()
chk("...and is asked for them", len(_asked), 2)
# No workbook to read here: nothing can be asked, so the line says what to do.
del project.cfg["shotgun"]
_was = s.workbook_field.value()
s.workbook_field.setValue(os.path.join(STUDY.root, "gone.xlsx"))
s.offer_shotgun()
_wait_check()
chk("with no workbook here, nothing is asked", len(_asked), 2)
chk("...and the groups line says why and what to press",
    "could not be read here" in s.groups_line.text()
    and "Shotgun groups…" in s.groups_line.text(), True)
chk("...leaving the question open", SAMPLING.shotgun_state(project.cfg), "unasked")
s.workbook_field.setValue(_was)
w.hide()
s.clear_groups_btn.click()

print("--- Set up > Slides: Match the sheet ---")
import sheet_match as SM                                         # noqa: E402
other = os.path.join(STUDY.root, "other.xlsx")
wb = openpyxl.Workbook()
wb.active.append(["Code", "Animal", "Diet", "Week"])
wb.active.append(["a", "AN14", "high", 1])
wb.active.append(["b", "AN99", "low", 2])
wb.save(other)
dlg = SM.SheetMatchDialog(other, {"AN14": 4}, "slide file names", None)
roles = [c.currentText() for c in dlg.roles]
chk("the ID column is guessed from the slide names", roles[1], "Animal ID")
chk("...the check says the animal has a row", "1 of 1" in dlg.check.text(), True)
chk("...and no treatment yet: Save is off", dlg.save_btn.isEnabled(), False)
dlg.roles[2].setCurrentText("Treatment")
dlg.roles[3].setCurrentText("Treatment")
chk("two treatment columns make one group (counted, never named)",
    ("1 treatment group found." in dlg.check.text(), "high" in dlg.check.text()), (True, False))
chk("...and Save turns on", dlg.save_btn.isEnabled(), True)
dlg.roles[0].setCurrentText("Animal ID")
chk("one ID column: choosing another moves it", dlg.roles[1].currentText(), "Keep")
chk("...and the check shows the slide has no row", "No row for AN14" in dlg.check.text(), True)
dlg.roles[1].setCurrentText("Animal ID")
chk("the window's choice", {k: v for k, v in dlg.mapping().items() if k != "fill"},
    {"id_column": "Animal", "group_columns": ["Diet", "Week"], "ignore_columns": [],
     "match": "auto"})
dlg.close()

_exec = SM.SheetMatchDialog.exec


def _save(self):
    self.roles[2].setCurrentText("Treatment")
    return True


SM.SheetMatchDialog.exec = _save
_asked.clear()
_answer["do"] = lambda dlg: dlg.decline()
try:
    s.workbook_field.setValue(other)
    s.workbook_field.valueChanged.emit(other)
    s.match_sheet_btn.click()
    end = time.monotonic() + 20
    while s.workbook_check.busy and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()
finally:
    SM.SheetMatchDialog.exec = _exec
chk("matching the sheet is followed by the Shotgun question", len(_asked), 1)
chk("...about the column just chosen", list(_asked[0].columns) if _asked else None, ["Diet"])
chk("Save keeps the choice in the study", (project.get("sampling") or {}).get("group_columns"),
    ["Diet"])
chk("...and the workbook is checked with it", "1 of 1 animals" in s.workbook_line.text(), True)

s.workbook_field.setValue(os.path.join(STUDY.root, "none.xlsx"))
s.check_workbook_btn.click()
end = time.monotonic() + 20
while s.workbook_check.busy and time.monotonic() < end:
    app.processEvents()
    time.sleep(0.005)
app.processEvents()
chk("a workbook that is not there is said so", "no workbook" in s.workbook_line.text(), True)

print("--- Set up > Slides: paste the sheet from the clipboard ---")
import ls_sampling as SAMPLING                                  # noqa: E402
chk("Set up has a Paste button", s.paste_sheet_btn.isEnabled(), True)
app.clipboard().setText("just one word")
chk("a clipboard with no table is refused", s.paste_sheet(), None)
chk("...and says so", "does not hold a table" in s.workbook_line.text(), True)
app.clipboard().setText("ID\tGroup\tTreatment\tDate to tank\r\n"
                        "AN14\tControl\tObserver\t25.11.04\r\n")
s.paste_sheet_btn.click()
pasted = os.path.join(project.folder(), SAMPLING.PASTED_NAME)
chk("Paste saves the table in the study folder and chooses it",
    (os.path.isfile(pasted), s.workbook_field.value(),
     project.stage_options("join_sampling").get("--xlsx")), (True, pasted, pasted))
chk("...and says what it kept", "1 fish rows and 4 columns" in s.workbook_line.text(), True)
project.set("sampling", {"id_column": "ID", "group_columns": ["Group", "Treatment"],
                         "match": "exact", "fill": []}, by="test")
s.check_workbook_btn.click()
end = time.monotonic() + 20
while s.workbook_check.busy and time.monotonic() < end:
    app.processEvents()
    time.sleep(0.005)
app.processEvents()
chk("...and the pasted sheet checks like a workbook",
    "1 of 1 animals" in s.workbook_line.text(), True)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
try:
    app.clipboard().setText("ID\tGroup\nAN14\tother\n")
    chk("pasting again over it asks first, and No keeps the old sheet",
        (s.paste_sheet(), SAMPLING.table(pasted)[1][0][1]), (None, "Control"))
finally:
    QMessageBox.question = _q

print("--- a sheet row two animals match: refused in red, left out by name ---")
import screens as SC                                             # noqa: E402
shared_book = os.path.join(STUDY.root, "shared.xlsx")
wb = openpyxl.Workbook()
for r in (["Fish", "Group", "Tank", "Sex"], [1, "control", 23, "F"], [5, "exercise", 21, "M"]):
    wb.active.append(r)
wb.save(shared_book)
_h, _r = SAMPLING.table(shared_book)
_m = {"id_column": "Fish", "group_columns": ["Group"], "match": "number", "fill": []}
_sum = SM.summary(_h, _r, ["AN1", "AN01", "AN5"], _m)
chk("Match the sheet: a shared row on a four-column sheet is named",
    (_sum["shared"], _sum["matched"]), ([("1", ["AN01", "AN1"])], 1))
_join = SAMPLING.join
SAMPLING.join = lambda *a, **k: (_ for _ in ()).throw(ValueError("boom"))
try:
    import contextlib as _cl
    import io as _sio
    _err = _sio.StringIO()
    with _cl.redirect_stderr(_err):
        _sum = SM.summary(_h, _r, ["AN5"], _m)
    chk("...and a fault in the join is a problem shown, not raised out of the slot",
        any("boom" in p for p in _sum["problems"]), True)
    chk("...naming the exception's type",
        any("ValueError: boom" in p for p in _sum["problems"]), True)
    chk("...with its traceback logged",
        ("Traceback" in _err.getvalue(), "ValueError: boom" in _err.getvalue()),
        (True, True))
finally:
    SAMPLING.join = _join
_rep = SAMPLING.check(shared_book, {"AN1": 1, "AN01": 1, "AN5": 1}, _m)
s._load_groups_after_check = False
s._workbook_checked(_rep)
chk("Check workbook: a shared row is shown in red",
    SC.COLOUR["failed"] in s.workbook_line.styleSheet(), True)
_dup = SAMPLING.check(shared_book, {"AN5": 1}, _m)
_dup["duplicate"] = ["AN7"]
s._workbook_checked(_dup)
chk("...and so is an animal on two rows", SC.COLOUR["failed"] in s.workbook_line.styleSheet(),
    True)
_asked.clear()
_answer["do"] = lambda dlg: dlg.decline()
s._ask_shotgun(_rep)
_told = _asked[0].left_out.text() if _asked else ""
chk("Shotgun groups: the shared animals are listed as left out",
    "skips them" in _told and "AN01" in _told and "AN1" in _told, True)

print("--- the Shotgun question, from the places a study is really opened ---")
import copy as _copy                                            # noqa: E402
s.workbook_field.setValue(good)
s.workbook_field.valueChanged.emit(good)
project.set("sampling", {"id_column": "Fish ID", "group_columns": ["treatment"],
                         "match": "number", "fill": []}, by="test")
project.cfg.pop("shotgun", None)
_asked.clear()
_answer["do"] = lambda dlg: dlg.decline()
w.show()
app.processEvents()


def _pump(seconds=20):
    """Let the queued question run: the single-shot, then the check off the thread."""
    app.processEvents()
    end = time.monotonic() + seconds
    while s.workbook_check.busy and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()


# A different study becoming the open one goes through _project_opened.
w._project_opened(w.config_path, again=True)
s._shotgun_answer = _answering          # the reload rebuilt nothing; keep the seam
_pump()
chk("opening a study asks the question (the hook in _project_opened)", len(_asked), 1)
chk("...once: the answer is kept", SAMPLING.shotgun_state(s.session.project.cfg), "off")
project = s.session.project
# The tutorial's study has a workbook; a window that will not close must not sit on it.
project.cfg.pop("shotgun", None)
w.tutorial = object()
w._offer_shotgun()
_pump(2)
chk("not while the tutorial runs", len(_asked), 1)
w.tutorial = None
# Nor while a stage is running: an answer changes the study it was started on.
w._thread = object()
w._offer_shotgun()
_pump(2)
chk("not while a stage is running", len(_asked), 1)
w._thread = None
w._offer_shotgun()
_pump()
chk("...and then it is", len(_asked), 2)

# A key that is already there is not replaced: it may hold entries typed by hand
# for animals the sheet cannot resolve, and this window is forced on every study.
project.cfg.pop("shotgun", None)
project.set("groups.order", ["control", "kept"], by="test")
project.set("groups.by_animal", {"AN14": "control", "AN900": "kept"}, by="test")
_answer["do"] = lambda dlg: dlg.use()
w._offer_shotgun()
_pump()
chk("choosing groups keeps a treatment key that was already there",
    project.get("groups.by_animal"), {"AN14": "control", "AN900": "kept"})
chk("...and its order", project.get("groups.order"), ["control", "kept"])
chk("...while the deck gets its own choice from the sheet",
    project.get("shotgun.by_animal"), {"AN14": "control"})

# A study with no workbook at all has nothing to be told, however often it opens.
project.cfg.pop("shotgun", None)
project.set("groups.order", [], by="test")
project.set("groups.by_animal", {}, by="test")
project.set("sampling", None, by="test")
s.workbook_field.setValue("")
project.set_stage_options("join_sampling", {})
_asked.clear()
s.workbook_line.setText("")
s.workbook_line.setStyleSheet(SC.QUIET)
_logged = []
s.logged.connect(_logged.append)
w._offer_shotgun()
_pump()
chk("a study with no workbook is not asked", len(_asked), 0)
chk("...and opening it says nothing about the workbook: no red line, no log entry",
    (s.workbook_line.text(), [m for m in _logged if "workbook" in m]), ("", []))
chk("...and its groups line is the ordinary one, not a complaint",
    ("could not be read" in s.groups_line.text(),
     SC.COLOUR["failed"] in s.groups_line.styleSheet()), (False, False))
# One that named a workbook this machine cannot find is told, quietly.
s.workbook_field.setValue(os.path.join(STUDY.root, "elsewhere.xlsx"))
s.workbook_field.valueChanged.emit(os.path.join(STUDY.root, "elsewhere.xlsx"))
w._offer_shotgun()
_pump()
chk("a named workbook that is not here: told what to do, not in red",
    ("could not be read here" in s.groups_line.text(),
     SC.COLOUR["failed"] in s.groups_line.styleSheet()), (True, False))
w.hide()

# The study the app STARTS on never goes through _project_opened: the window asks
# from its own constructor, once the event loop runs (and so after show()).
_started = []
_real = MW.MainWindow._offer_shotgun
MW.MainWindow._offer_shotgun = lambda self: _started.append(self)
try:
    w2 = MW.MainWindow(REPO, config_path=STUDY.path)
    chk("the window does not ask while it is still being built", len(_started), 0)
    app.processEvents()
    chk("...it asks once the event loop runs, for the study it started on",
        _started == [w2], True)
    w2.server.stop()
    w2.deleteLater()
    app.processEvents()
finally:
    MW.MainWindow._offer_shotgun = _real

print("\n%s" % ("FAILED: %s" % failures if failures else "all passed"))
sys.exit(1 if failures else 0)
