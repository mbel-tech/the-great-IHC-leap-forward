"""A curation save that fails has to be seen, at once, until one succeeds.

The curators save on every decision through `state.Bridge`. A failed write used
to be only `print()`ed, and in the installed app stdout goes nowhere: the
operator could curate for hours with nothing reaching disk. These checks make
the write fail the ways it does in the field - a file another program holds
open (Windows refuses the replace), a project file that cannot be read back -
and look for the failure where the operator will see it, and for the last good
file still being there.

Run:  python tests/test_curation_save.py
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# The curator view reads config for its export folder; never the operator's study.
from _fixture import use_temp_study                              # noqa: E402

STUDY = use_temp_study()

from PySide6.QtWidgets import QApplication, QMessageBox          # noqa: E402

app = QApplication.instance() or QApplication([])

import ls_project as LP                                          # noqa: E402
import state as ST                                               # noqa: E402

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + label.ljust(64) + f" {got!r}"
          + ("" if ok else f"   want {want!r}"))


class held_open:
    """os.replace refusing, as Windows does while another program has the file open."""

    def __enter__(self):
        self.real = os.replace

        def refuse(src, dst):
            raise PermissionError(13, "Access is denied", src, None, dst)
        os.replace = refuse

    def __exit__(self, *exc):
        os.replace = self.real


KEY = "ls_roi_curator_v1"
GOOD = '{"AN1_s1":{"plate":"good"}}'
NEW = '{"AN1_s1":{"plate":"new"}}'

tmp = tempfile.mkdtemp()

print("--- the store keeps the last good file ---")
store = ST.CurationStore(os.path.join(tmp, "plain"))
store.write(KEY, GOOD)
try:
    with held_open():
        store.write(KEY, NEW)
    raised = None
except PermissionError as e:
    raised = type(e).__name__
chk("a refused replace raises", raised, "PermissionError")
chk("...the previous good file is intact", open(store.path(KEY), encoding="utf-8").read(), GOOD)
chk("...and no half-written temp file is left beside it", os.path.exists(store.path(KEY) + ".tmp"), False)

print("--- the bridge reports a failure instead of printing it ---")
saved, errors = [], []
br = ST.Bridge(store, on_save=lambda k, n: saved.append(k),
               on_error=lambda k, msg: errors.append((k, msg)))
with held_open():
    br.save(KEY, NEW)
chk("a failed save reaches on_error, not on_save", (len(errors), saved), (1, []))
msg = errors[0][1] if errors else ""
chk("...naming the curation", KEY in msg, True)
chk("...the file it could not write", store.path(KEY) in msg, True)
chk("...and why (the file is held open)", ("Access is denied" in msg, "open in another program" in msg), (True, True))
br.save(KEY, NEW)
chk("the next good save reaches on_save", (saved, len(errors)), ([KEY], 1))
chk("...and is on disk", open(store.path(KEY), encoding="utf-8").read(), NEW)


class BrokenProject:
    """A project whose file cannot be read back, so recording curation in it fails."""
    read_only = False
    path = os.path.join(tmp, "study.json")

    def curation_text(self, key):
        return None

    def write_curation(self, key, text, out_root=None):
        raise LP.ProjectError("%s could not be read to record curation: bad JSON" % self.path)


errors.clear()
pbr = ST.Bridge(ST.CurationStore(os.path.join(tmp, "proj"), lambda: BrokenProject()),
                on_error=lambda k, m: errors.append((k, m)))
try:
    pbr.save(KEY, NEW)
    escaped = None
except Exception as e:                                           # noqa: BLE001
    escaped = type(e).__name__
chk("a project error does not escape the slot (Qt would only print it)", escaped, None)
chk("...it is reported, naming the project file", (len(errors), BrokenProject.path in (errors[0][1] if errors else "")), (1, True))

print("--- the curator view shows it until a save succeeds ---")
import curator_view as CV                                        # noqa: E402

out = os.path.join(tmp, "view")
os.makedirs(out)
server = CV.LocalServer(out)
view = CV.CuratorView(server, out)
view.show()
lines = []
view.logged.connect(lines.append)
view.bridge.save(KEY, GOOD)


def boxes():
    return [b for b in view.findChildren(QMessageBox) if b.isVisible()]


with held_open():
    view.bridge.save(KEY, NEW)
chk("a failure puts a warning on the curator at once", view.save_warning.isVisible(), True)
chk("...that says what was not saved", KEY in view.save_warning.text(), True)
chk("...with one message box", len(boxes()), 1)
chk("...and a line in the log", any("NOT SAVED" in s and KEY in s for s in lines), True)
with held_open():
    view.bridge.save(KEY, NEW)
chk("a second failure in the same streak keeps the warning, no second box",
    (view.save_warning.isVisible(), len(boxes())), (True, 1))
chk("the good file is still the last good decision", open(view.store.path(KEY), encoding="utf-8").read(), GOOD)
for b in boxes():
    b.close()
view.refresh_seed()
with held_open():
    view.bridge.save(KEY, NEW)
chk("after a seed refresh the new bridge still reports", view.save_warning.isVisible(), True)
view.bridge.save(KEY, NEW)
chk("a save that succeeds clears the warning", view.save_warning.isVisible(), False)
chk("...and says so in the log", any("reaching disk again" in s for s in lines), True)
with held_open():
    view.bridge.save(KEY, GOOD)
chk("a new failure streak shows a box again", len(boxes()), 1)
for b in boxes():
    b.close()
view.bridge.save(KEY, GOOD)
# A key saved only when its own control is used (the radius here): its failed disk write
# must not hold the warning up until that control is used again, through curation that
# reaches disk.
with held_open():
    view.bridge.save("ls_roi_curator_v1_size", "3")
chk("a failed disk write of the radius is shown", view.save_warning.isVisible(), True)
for b in boxes():
    b.close()
view.bridge.save(KEY, NEW)
chk("...and a later save that reaches disk clears it", view.save_warning.isVisible(), False)
# On a STALE page (started from an older copy than the file) the radius is reported like
# any key, in the load-time box and the banner: what it saves is set aside, not on disk.
view.bridge.loadStale(view.guard.gen, "load-q", "ls_roi_curator_v1_size")
chk("a stale page's radius is reported at load: banner and box",
    (view.save_warning.isVisible(), len(boxes())), (True, 1))
for b in boxes():
    b.close()
server.stop()

print("--- an import is not saved over by the page that was open before it ---")
# A real page in a real QtWebEngine, because the bug lives between the two: the open
# curator keeps the pre-import state in memory and in localStorage, re-saves it (on
# every decision, every 60 s, on unload), and a reload only seeds keys that are empty.
# The page is the ROI curator's storage pattern and nothing else (04l: `let S =
# initState(localStorage.getItem(KEY))`, `save`, `setInterval(autosave)`, beforeunload),
# with the interval cut from 60 s to 200 ms.
from PySide6.QtCore import QEventLoop, QTimer                   # noqa: E402
import glob                                                      # noqa: E402
import json                                                      # noqa: E402

PAGE = """<!doctype html><meta charset="utf-8"><script>
const KEY = "ls_roi_curator_v1";
let S = JSON.parse(localStorage.getItem(KEY) || "{}");
const save = () => localStorage.setItem(KEY, JSON.stringify(S));
setInterval(save, 200);
addEventListener("beforeunload", save);
</script>"""


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def js(code):
    got, loop = [], QEventLoop()
    view.view.page().runJavaScript(code, 0, lambda v: (got.append(v), loop.quit()))
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    return got[0] if got else None


def page_state():
    raw = js("JSON.stringify(S)")
    return json.loads(raw) if raw else None


def stored():
    raw = view.store.read(KEY)
    return json.loads(raw) if raw else None


def settle(cond, ms=6000):
    """Spin until `cond()` holds or `ms` pass; a page load and a few autosaves fit easily."""
    for _ in range(ms // 100):
        if cond():
            return True
        spin(100)
    return cond()


def wait_loaded(want):
    """Until the page shows `want` and has saved it at least once more (so it is live)."""
    return settle(lambda: page_state() == want) and (spin(600) or True)


OLD = {"AN1_s1": {"plate": "old"}}
IMPORTED = {"AN1_s1": {"plate": "imported"}, "AN1_s2": {"plate": "imported"}}

out = os.path.join(tmp, "import")
os.makedirs(os.path.join(out, "reformatted"))
with open(os.path.join(out, "reformatted", "roi.html"), "w", encoding="utf-8") as fh:
    fh.write(PAGE)
ST.CurationStore(out).write(KEY, json.dumps(OLD))               # curation from an earlier day
server = CV.LocalServer(out)
view = CV.CuratorView(server, out)
view.show()
lines = []
view.logged.connect(lines.append)
view.show_page("reformatted/roi.html")
chk("the open page starts from the store", wait_loaded(OLD), True)

bundle = os.path.join(tmp, "curation_state.json")
with open(bundle, "w", encoding="utf-8") as fh:
    json.dump({KEY: json.dumps(IMPORTED)}, fh)
keys = view.store.import_bundle(bundle)
view.curation_replaced(keys)
settle(lambda: page_state() == IMPORTED)
spin(800)                                                        # several autosaves
chk("after the import the store still holds the import", stored(), IMPORTED)
chk("...the open page was reloaded with it", page_state(), IMPORTED)
chk("...so its localStorage holds it too", json.loads(js("localStorage.getItem(KEY)") or "null"), IMPORTED)
backups = glob.glob(os.path.join(out, "curation", "_backup_*", KEY + ".json"))
chk("what the import replaced is kept in a backup folder",
    [json.load(open(p, encoding="utf-8")) for p in backups], [OLD])

js("S.AN1_s3 = {plate: 'after'}; save(); true")
after = dict(IMPORTED, AN1_s3={"plate": "after"})
chk("a decision made on the reloaded page is saved", settle(lambda: stored() == after), True)
view.view.reload()
wait_loaded(after)
chk("...and a later reload does not seed the import over it again",
    (page_state(), stored()), (after, after))

lines.clear()
view.bridge.saveFrom("a page from before the import", KEY, json.dumps(OLD))
chk("a save from a page loaded before the import is not written", stored(), after)
aside = glob.glob(os.path.join(out, "curation", "_backup_*", "from_open_page", KEY + ".json"))
chk("...it is kept aside instead", [json.load(open(p, encoding="utf-8")) for p in aside], [OLD])
chk("...and the log says where", any(KEY in s and "from_open_page" in s for s in lines), True)
chk("a backup folder is not a curation file the reconcile would adopt",
    sorted(LP._files_in(out)), [KEY])

print("--- an import that runs as a stage (04q) ---")
view.hold([KEY])
js("S.AN1_s4 = {plate: 'during'}; save(); true")
during = dict(after, AN1_s4={"plate": "during"})
spin(600)
chk("while it runs, the page's saves of that key are held back", stored(), after)
view.release()
chk("a run that wrote nothing releases them to the store", stored(), during)

view.hold([KEY])
js("S.AN1_s5 = {plate: 'during'}; save(); true")
spin(600)
STAGE = {"AN1_s9": {"plate": "from 04q"}}
view.store.write(KEY, json.dumps(STAGE))                         # what 04q --write does
view.curation_replaced([KEY])
settle(lambda: page_state() == STAGE)
spin(800)
chk("a run that wrote the import keeps it", stored(), STAGE)
chk("...and the page shows it", page_state(), STAGE)
kept = sorted(glob.glob(os.path.join(out, "curation", "_backup_*", "from_open_page", KEY + ".json")))
chk("...while the page's held work is kept aside, not dropped",
    any(json.load(open(p, encoding="utf-8")).get("AN1_s5") == {"plate": "during"} for p in kept), True)
server.stop()

print("--- opening another project does not carry the open page's curation into it ---")
# The whole window, because the bug is in the order it does things: the session is already
# the new project when the window hears of it, so whatever the page still holds - its
# unload save, a decision in flight - reaches whatever store the curator writes to then.
# Every route to another project ends in session.opened: Open, Switch study (the study
# picker opens the one chosen) and New study (it saves the new project, then sets it).
from _fixture import write_study                                 # noqa: E402
import main_window as MW                                         # noqa: E402

for name in ("information", "warning"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))

SIZE = "ls_roi_curator_v1_size"
# The ROIs the operator added with ADD ROI: study curation like the rest, so it has to
# travel with its project and stay out of the next one.
CUSTOM = "ls_roi_curator_v1_custom"
A_CUSTOM = json.dumps({"_studies": {"A": {"set": {"plate_1": [{"region": "Aadd", "roi": 9}]}}}})


def study_with(name, roi, extra=None):
    """A saved project with `roi` as its ROI curation, and the curator page built."""
    path = write_study(os.path.join(tmp, name))
    p = LP.Project.open(path)
    out_root = p.get("out_root")
    os.makedirs(os.path.join(out_root, "reformatted"), exist_ok=True)
    with open(os.path.join(out_root, "reformatted", "roi.html"), "w", encoding="utf-8") as fh:
        fh.write(PAGE)
    p.write_curation(KEY, json.dumps(roi), out_root=out_root)
    for k, v in (extra or {}).items():
        p.write_curation(k, v, out_root=out_root)
    return path


def in_file(path, key=KEY):
    """What the project FILE holds for `key` (not the window's copy of the project)."""
    raw = LP.Project.open(path).curation_text(key)
    return json.loads(raw) if raw else None


A_ROI = {"AN1_s1": {"plate": "A"}}
B_ROI = {"AN9_s1": {"plate": "B"}}
C_ROI = {"AN5_s1": {"plate": "C"}}
pa = study_with("projA", A_ROI, {SIZE: "14", CUSTOM: A_CUSTOM})
pb = study_with("projB", B_ROI)
w = MW.MainWindow(REPO, config_path=pa)
view = w.curator
view.show_page("reformatted/roi.html")
chk("project A's page shows A's curation", wait_loaded(A_ROI), True)
chk("...and holds A's landmark radius", js(f"localStorage.getItem('{SIZE}')"), "14")
chk("...and the ROIs added on A, restored from A's project", json.loads(js(f"localStorage.getItem('{CUSTOM}')") or "null"), json.loads(A_CUSTOM))

# A decision on A's page that is still on its way to disk when B opens: the page
# setItem()s at once, the bridge call arrives a moment later.
js("S.AN1_s2 = {plate: 'A late'}; save(); true")
a_late = dict(A_ROI, AN1_s2={"plate": "A late"})
a_gen = view.guard.gen
w.session.open_project(None, pb, confirmed=True)
settle(lambda: page_state() == B_ROI)
spin(800)                                                        # several autosaves
chk("after opening B, B's project file still holds B's curation", in_file(pb), B_ROI)
chk("...the page shows B's curation", page_state(), B_ROI)
chk("...and A's landmark radius is not in it", js(f"localStorage.getItem('{SIZE}') === null"), True)
chk("...nor in B's project file", in_file(pb, SIZE), None)
chk("...nor the ROIs added on A", js(f"localStorage.getItem('{CUSTOM}') === null"), True)
chk("A's decision in flight reached A's project file", in_file(pa), a_late)
view.bridge.saveFrom(a_gen, KEY, json.dumps(dict(a_late, AN1_s3={"plate": "A unload"})))
chk("a save from A's page arriving after the switch does not reach B", in_file(pb), B_ROI)
chk("...it goes to A, whose work it is", in_file(pa).get("AN1_s3"), {"plate": "A unload"})
js("S.AN9_s2 = {plate: 'B new'}; save(); true")
b_new = dict(B_ROI, AN9_s2={"plate": "B new"})
chk("a decision made on B's page is saved into B", settle(lambda: in_file(pb) == b_new), True)
chk("...and not into A", in_file(pa).get("AN9_s2"), None)
# The new project's page is on a new server port, so a new origin with its own, empty
# localStorage - unless the port is one an earlier server had. Then the old keys are there,
# and the seed has to empty those the new project does not have, not only fill the rest.
js(f"localStorage['{SIZE}'] = '14'; true")             # as A's page left it: not mirrored
js(f"localStorage['{CUSTOM}'] = {A_CUSTOM!r}; true")
view.project_changed()
view.refresh_seed()
view.view.reload()
wait_loaded(b_new)
chk("reloaded on the same origin, a key the project lacks is emptied",
    js(f"localStorage.getItem('{SIZE}') === null"), True)
chk("...so it never reaches the project's file", in_file(pb, SIZE), None)
chk("...and so are the ROIs added on A's page", js(f"localStorage.getItem('{CUSTOM}') === null"), True)
js(f"localStorage.setItem('{CUSTOM}', '{{\"b\": 1}}'); true")
chk("a ROI added on B's page is saved into B", settle(lambda: in_file(pb, CUSTOM) == {"b": 1}), True)
chk("...and A's added ROIs are untouched", in_file(pa, CUSTOM), json.loads(A_CUSTOM))

print("--- the same for New study ---")
pc = study_with("projC", C_ROI)
# Its project and its plain copy both changed since they last agreed, so opening it asks
# which to keep. The question is modal - the event loop runs while it is up - and the page
# has to start from the answer, or its first autosave puts the version not chosen back.
LP.Project.open(pc).write_curation(KEY, json.dumps({"AN5_s1": {"plate": "C in project"}}))
C_ROI = {"AN5_s1": {"plate": "C edited outside"}}
with open(os.path.join(tmp, "projC", "out", "curation", KEY + ".json"), "w", encoding="utf-8") as fh:
    json.dump(C_ROI, fh)
asked_sync = []
QMessageBox.question = staticmethod(
    lambda *a, **k: (asked_sync.append(a[1]), spin(1500), QMessageBox.No)[2])
b_gen = view.guard.gen
js("S.AN9_s3 = {plate: 'B late'}; save(); true")
b_late = dict(b_new, AN9_s3={"plate": "B late"})
w.session.set_project(LP.Project.open(pc))                       # what New study ends with
settle(lambda: page_state() == C_ROI)
spin(800)
chk("opening it asked which curation to keep", asked_sync, ["Annotation differs"])
chk("after New study, its project file holds only its own curation, as chosen", in_file(pc), C_ROI)
chk("...the page shows it", page_state(), C_ROI)
chk("...B's decision in flight reached B", in_file(pb), b_late)
view.bridge.saveFrom(b_gen, KEY, json.dumps(b_late))
chk("...and a late save from B's page stays out of it", in_file(pc), C_ROI)
chk("A's curation is untouched by all of it", in_file(pa).get("AN9_s2"), None)
w.server.stop()

print("--- a full browser store: the disk still gets the save, and the app says so ---")
# The page's own localStorage refuses a write once the origin's quota is used up. The
# mirror used to call the browser's setItem first and reach the bridge only if that
# returned, so exactly these saves - the ones the browser could not keep - never reached
# disk either, and the app's banner never showed. Filled with plain property writes,
# which bypass setItem and so are not mirrored: only the curator's own save goes to disk.
out = os.path.join(tmp, "full")
os.makedirs(os.path.join(out, "reformatted"))
with open(os.path.join(out, "reformatted", "roi.html"), "w", encoding="utf-8") as fh:
    fh.write(PAGE)
server = CV.LocalServer(out)
view = CV.CuratorView(server, out)
view.show()
lines = []
view.logged.connect(lines.append)
view.show_page("reformatted/roi.html")
chk("the page starts empty", wait_loaded({}), True)
# Big pieces until one is refused, then smaller ones into what is left, so that not
# even the few bytes of a decision fit.
filled = js("var n = 0, mb = 0; [1 << 20, 1 << 14, 1 << 8, 8, 1].forEach(function (w) {"
            " for (var i = 0; i < 64; i++) { try { localStorage['fill' + (n++)] = 'x'.repeat(w);"
            " if (w === 1 << 20) mb++; } catch (e) { break; } } }); mb")
chk("the browser store fills up before 64 MB", (filled or 0) < 64, True)
FULL = {"AN1_s1": {"plate": "decided while full"}}
js("S = {AN1_s1: {plate: 'decided while full'}}; true")
chk("a save the browser refuses still reaches disk", settle(lambda: stored() == FULL), True)
chk("...the app shows its banner", view.save_warning.isVisible(), True)
chk("...saying the page's own storage refused it",
    "own storage" in view.save_warning.text() and KEY in view.save_warning.text(), True)
chk("...and logs it", any("NOT SAVED" in s and "refused" in s for s in lines), True)
for b in boxes():
    b.close()

# The file is now NEWER than the page's storage. A reload reads localStorage, and the seed
# used to fill only empty keys - so the page came back without the decision, and its first
# save sent that older copy over the file. While the store is still full the reload cannot
# take the file in either: then its saves are kept aside, never written.
view.view.reload()
chk("reloaded with the store still full, the page has only its older copy",
    settle(lambda: page_state() == {}), True)
# Said as the page loads, before anything is done on it - and not in the words of the
# page-storage warning, whose "the file on disk has it" is the opposite of true here.
chk("...and the app says so as it loads, in a box of its own",
    settle(lambda: any("started from an OLDER copy" in b.text() for b in boxes())), True)
js("S.AN1_s2 = {plate: 'after reload'}; true")
spin(1000)
chk("...and its saves do not put that older copy over the file", stored(), FULL)
stale = glob.glob(os.path.join(out, "curation", "_backup_*", "from_stale_page", KEY + ".json"))
chk("...they are kept aside instead",
    any(json.load(open(p, encoding="utf-8")).get("AN1_s2") == {"plate": "after reload"}
        for p in stale), True)
LEAD = "Annotation is NOT SAVED - this page's decisions are being set aside, not written to the file."
chk("...the banner opens with what is true", view.save_warning.text().startswith(LEAD), True)
chk("...says where they are, and that a reload will not bring them back",
    ("from_stale_page" in view.save_warning.text(),
     "will not come back" in view.save_warning.text()), (True, True))
chk("...and the box came once for this page, not once per save", len(boxes()), 1)
for b in boxes():
    b.close()

js("Object.keys(localStorage).filter(function (k) { return k.indexOf('fill') === 0; })"
   ".forEach(function (k) { localStorage.removeItem(k); }); true")
view.view.reload()
chk("with room again, a reload starts from the file", settle(lambda: page_state() == FULL), True)
js("S.AN1_s3 = {plate: 'caught up'}; true")
caught = dict(FULL, AN1_s3={"plate": "caught up"})
chk("...a decision then is saved on top of it", settle(lambda: stored() == caught), True)
chk("once the store has room again the banner goes",
    settle(lambda: not view.save_warning.isVisible()), True)
chk("...and the next load is back to filling only empty keys", view.guard.behind, set())
server.stop()

print("--- a refused snapshot is not a refused save ---")
quiet = []
qbr = ST.Bridge(ST.CurationStore(os.path.join(tmp, "quiet")),
                on_error=lambda k, m: quiet.append(k), on_page_error=lambda k, m: quiet.append(k))
qbr.saveFromRefused(qbr.guard.gen, "ls_roi_curator_v1_backup", '{"S": {}}', "QuotaExceededError")
chk("the backup key reaching disk only raises no warning", quiet, [])
chk("...it is on disk", qbr.store.read("ls_roi_curator_v1_backup"), '{"S": {}}')
# Saved only when their own control is used: a warning from one would never clear.
for k in ("ls_roi_curator_v1_size", "ls_roi_curator_v1_rois", "ls_roi_curator_v1_custom"):
    qbr.saveFromRefused(qbr.guard.gen, k, "1", "QuotaExceededError")
chk("...nor does the radius, the ROI choice or the added ROIs", quiet, [])

print("--- a stale page's saves of the radius, ROIs and added ROIs are reported ---")
seen = []
rbr = ST.Bridge(ST.CurationStore(os.path.join(tmp, "stale-quiet")),
                on_stale=lambda load, k, m: seen.append(k))
rbr.loadStale(rbr.guard.gen, "L1", ",".join(sorted(ST.QUIET_KEYS)))
chk("at load: the three, not the snapshot",
    sorted(seen), sorted(ST.QUIET_KEYS - {"ls_roi_curator_v1_backup"}))
seen.clear()
for k in sorted(ST.QUIET_KEYS):
    rbr.saveFromStale(rbr.guard.gen, "L1", k, "1")
chk("...and each save set aside, not on disk, is reported too",
    sorted(seen), sorted(ST.QUIET_KEYS - {"ls_roi_curator_v1_backup"}))

print("--- two stale loads in one session do not overwrite each other's set-aside ---")
rbr.saveFromStale(rbr.guard.gen, "L1", KEY, '{"a": 1}')
rbr.saveFromStale(rbr.guard.gen, "L2", KEY, '{"b": 2}')
rbr.saveFromStale(rbr.guard.gen, "L1", KEY, '{"a": 3}')
# KEY.json and KEY.<n>.json - not KEY_size.json and the like.
kept = glob.glob(os.path.join(tmp, "stale-quiet", "curation", "_backup_*", "from_stale_page",
                              KEY + ".*json"))
chk("one file per load, each holding that load's last save",
    sorted(json.dumps(json.load(open(p, encoding="utf-8"))) for p in kept),
    sorted(json.dumps(d) for d in ({"a": 3}, {"b": 2})))

print("--- a stale page of a project closed since keeps its saves with that project ---")
stale_seen = []
old_store = ST.CurationStore(os.path.join(tmp, "closed"))
sbr = ST.Bridge(ST.CurationStore(os.path.join(tmp, "open")),
                on_stale=lambda load, k, m: stale_seen.append(m))
sbr.guard.retired["old-gen"] = old_store
sbr.saveFromStale("old-gen", "load-1", KEY, '{"x": 1}')
chk("set aside in the closed project's curation folder",
    len(glob.glob(os.path.join(tmp, "closed", "curation", "_backup_*", "from_stale_page",
                               KEY + ".json"))), 1)
chk("...not the open one's", os.path.exists(os.path.join(tmp, "open", "curation")), False)
chk("...and never written as that project's live curation", old_store.read(KEY), None)

print()
print("FAILED: %d" % fails if fails else "ALL PASS")
sys.exit(1 if fails else 0)
