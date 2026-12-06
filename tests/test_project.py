"""The project file: create, open, modify, save - and what must never happen.

A project is the study config plus a `project` block only the app reads. What is
pinned, and why each is a place it could go quietly wrong:

  - opening a file and saving it without a change must not rewrite it (a project
    that churns on every open fills version control and hides real changes)
  - a failed write must leave the old file whole (atomic), and a save keeps
    backups
  - `groups.*` values must never reach the decision trail (that is the
    unblinding key)
  - the run history must not carry unsaved edits to disk, and must not make the
    config look changed (the config hash ignores the `project` block)
  - a file from a newer app opens read-only and is never rewritten
  - every list in the block is bounded

Run:  python tests/test_project.py
"""

import copy
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(72) + " " + repr(got)[:90])
    if not ok:
        print("     want " + repr(want)[:200])
        failures.append(label)


def raises(fn, cls, needle=""):
    try:
        fn()
    except cls as e:
        return needle in str(e)
    return False


from _fixture import write_study                              # noqa: E402

TMP = tempfile.mkdtemp()
os.environ["LS_HOME"] = os.path.join(TMP, "home")             # never the real one

import ls_config as LC                                          # noqa: E402
import ls_jsonio                                                # noqa: E402
import ls_project as P                                          # noqa: E402

P._now = lambda: "2026-01-02T03:04:05+00:00"


def read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def fresh(name="s"):
    d = os.path.join(TMP, name)
    os.makedirs(d, exist_ok=True)
    return write_study(d), d


print("--- atomic writes ---")
f = os.path.join(TMP, "a", "x.json")
ls_jsonio.write_json_atomic(f, {"a": 1})
chk("a write creates the folder and the file", read(f), {"a": 1})
chk("...and leaves no temp file", os.path.exists(f + ".tmp"), False)


class Boom:
    def __repr__(self):
        raise RuntimeError("cannot serialise")


try:
    ls_jsonio.write_json_atomic(f, {"a": object()})
except TypeError:
    pass
chk("a failed write leaves the old file whole", read(f), {"a": 1})
chk("...and cleans its temp file", os.path.exists(f + ".tmp"), False)
for v in (2, 3, 4, 5):
    ls_jsonio.write_json_atomic(f, {"a": v}, backups=3)
chk("backups keep the newest previous versions", [read(f + ".bak%d" % n)["a"] for n in (1, 2, 3)], [4, 3, 2])
chk("...and no more than asked", os.path.exists(f + ".bak4"), False)

print("--- creating ---")
p = P.Project.new("My study")
chk("a new project has a name", p.name, "My study")
chk("...is dirty (never saved)", p.dirty, True)
chk("...has a project block at version 1", p.block["project_version"], 1)
chk("...with an id and a created time", (len(p.block["id"]) == 36, p.block["created"]), (True, "2026-01-02T03:04:05+00:00"))
chk("...and empty history", (p.block["detected"], p.block["decisions"], p.block["runs"]), ([], [], []))
chk("the stock template has no project block",
    "project" in json.load(open(os.path.join(LC.REPO, "config.example.json"))), False)
chk("a project with no file cannot be saved", raises(p.save, P.ProjectError, "save_as"), True)
chk("nothing to revert on a never-saved project", raises(p.revert, P.ProjectError, "never been saved"), True)

print("--- save as, open, modify, save ---")
path, d = fresh("one")
q = P.Project.open(path)
chk("a legacy file (no block) opens clean", q.dirty, False)
chk("...and is given a block in memory", "project" in q.cfg, True)
target = os.path.join(d, "proj.json")
q.save_as(target)
chk("save as writes the file", os.path.exists(target), True)
chk("...stamps modified", read(target)["project"]["modified"], "2026-01-02T03:04:05+00:00")
chk("...and is clean afterwards", q.dirty, False)
chk("save as will not overwrite another file", raises(lambda: P.Project.open(path).save_as(target), P.ProjectError, "exists"), True)

r = P.Project.open(target)
chk("a saved project opens clean", r.dirty, False)
before = open(target, "rb").read()
r.save()
chk("opening and saving with no change rewrites the same bytes", open(target, "rb").read(), before)
chk("set reports a real change", r.set("pixel_size_um", 0.5, by="test"), True)
chk("...and no change at all", r.set("pixel_size_um", 0.5, by="test"), False)
chk("...which makes the project dirty", r.dirty, True)
chk("...and is recorded as a decision",
    [(x["key"], x["from"], x["to"], x["by"]) for x in r.block["decisions"]], [("pixel_size_um", 0.65, 0.5, "test")])
r.save()
chk("saving writes it", read(target)["pixel_size_um"], 0.5)
chk("...keeps a backup of the previous file", read(target + ".bak1")["pixel_size_um"], 0.65)
chk("...and is clean again", r.dirty, False)
chk("a nested key is set without disturbing its siblings",
    (r.set("display.nuclear_colour", "cyan"), r.get("display.colours"), r.get("display.nuclear_colour")), (True, {}, "cyan"))
r.revert()
chk("revert discards unsaved changes", (r.get("display.nuclear_colour"), r.dirty), ("blue", False))
chk("the project validates as a study config", r.validate()[0], [])
chk("apply_edits returns what changed",
    r.apply_edits({"display.nuclear_colour": "cyan", "pixel_size_um": 0.5}, by="editor"), ["display.nuclear_colour"])

print("--- blinding ---")
r2 = P.Project.open(target)
r2.set("groups.by_animal", {"AN1": "TREATMENT X"}, by="test")
r2.set("groups.order", ["A", "B"], by="test")
trail = json.dumps(r2.block["decisions"])
chk("the animal-to-treatment key is recorded by name only", ("TREATMENT X" in trail, "AN1" in trail), (False, False))
chk("...and marked as withheld", [x.get("redacted") for x in r2.block["decisions"][-2:]], [True, True])
chk("(the value is still in the config, where it already was)", r2.get("groups.by_animal"), {"AN1": "TREATMENT X"})
big = [{"name": "ch%d" % i, "role": "marker", "czi_name": "x" * 40} for i in range(60)]
r2.set("acquisition.channels", big, by="test")
last = r2.block["decisions"][-1]
chk("a large value is summarised, not copied into the trail",
    (last["to"].get("large"), len(last["to"]["sha"])), ("list of 60", 12))

print("--- detected evidence ---")
r3 = P.Project.open(target)
r3.note_detected("/x/a.czi", [{"name": "DAPI", "band": "blue"}])
r3.note_detected("/x/a.czi", [{"name": "DAPI", "band": "blue"}, {"name": "AF568", "band": "red"}])
chk("detection is kept once per file, newest wins", [(d["file"], len(d["channels"])) for d in r3.block["detected"]],
    [(os.path.abspath("/x/a.czi"), 2)])
chk("and never touches the config proper", r3.get("acquisition"), P.Project.open(target).get("acquisition"))

print("--- the run history ---")
r4 = P.Project.open(target)
r4.set("pixel_size_um", 0.9, by="test")                       # an UNSAVED edit
rec = r4.record_run("05c_detect_rois", True, "2026-01-02T03:00:00+00:00", "2026-01-02T03:05:00+00:00")
on_disk = read(target)
chk("a run is on disk", [x["stage"] for x in on_disk["project"]["runs"]], ["05c_detect_rois"])
chk("...without the unsaved edit", on_disk["pixel_size_um"], 0.5)
chk("...and the edit is still unsaved in memory", (r4.get("pixel_size_um"), r4.dirty), (0.9, True))
chk("the run records the hash of what is on disk, not of the edit",
    rec["config_sha"], P.config_sha(on_disk))
chk("the config hash ignores the project block",
    P.config_sha(on_disk), P.config_sha({k: v for k, v in on_disk.items() if k != "project"}))
chk("...so a run does not look like a config change", P.config_sha(on_disk), P.config_sha(read(target)))
r4.revert()
chk("reverting keeps the run (it already happened)", [x["stage"] for x in r4.block["runs"]], ["05c_detect_rois"])
chk("a run does not make a clean project dirty", (P.Project.open(target).dirty, r4.dirty), (False, False))
_fp = {"files": {"roi_geometry": "ab"}, "settings": {"pixel_size_um": "cd"}}
r4.record_run("detect", True, "a", "b", inputs=_fp)
chk("a run keeps what it read, on disk and in memory",
    (read(target)["project"]["runs"][-1].get("inputs"), r4.block["runs"][-1].get("inputs")),
    (_fp, _fp))

print("--- bounds ---")
r5 = P.Project.open(target)
for i in range(P.CAPS["runs"] + 5):
    r5.record_run("s%d" % i, True, "a", "b")
runs = read(target)["project"]["runs"]
chk("the run list is capped", len(runs), P.CAPS["runs"])
chk("...dropping the oldest", (runs[0]["stage"], runs[-1]["stage"]), ("s5", "s%d" % (P.CAPS["runs"] + 4)))
for i in range(P.CAPS["decisions"] + 3):
    r5.set("notes_x%d" % (i % 2), i, by="t")
chk("the decision list is capped", len(r5.block["decisions"]), P.CAPS["decisions"])
for i in range(P.CAPS["detected"] + 3):
    r5.note_detected("/f/%d.czi" % i, [])
chk("the detected list is capped", len(r5.block["detected"]), P.CAPS["detected"])
over = dict(read(target)); over["project"] = dict(over["project"], runs=[{}] * (P.CAPS["runs"] + 1))
chk("a hand-made oversize list is a config error",
    any("most kept" in e for e in LC.validate(over, "x")[0]), True)
chk("a malformed block is a config error", any("project" in e for e in LC.validate(dict(read(target), project=5), "x")[0]), True)

print("--- versions and conflicts ---")
future = read(target)
future["project"]["project_version"] = 99
fp = os.path.join(d, "future.json")
json.dump(future, open(fp, "w"))
fb = open(fp, "rb").read()
r6 = P.Project.open(fp)
chk("a project from a newer app opens read-only", r6.read_only, True)
chk("...cannot be changed", raises(lambda: r6.set("pixel_size_um", 1), P.ProjectError, "newer"), True)
chk("...or saved", raises(r6.save, P.ProjectError, "newer"), True)
chk("...and the file is untouched", open(fp, "rb").read(), fb)
P.UPGRADES[1] = lambda b: dict(b, upgraded=True)
P.PROJECT_VERSION = 2
old = P.Project.open(target)
chk("an older block is upgraded in memory", (old.block["project_version"], old.block.get("upgraded")), (2, True))
P.PROJECT_VERSION = 1
P.UPGRADES.clear()

c1 = P.Project.open(target)
with open(target, "r+", encoding="utf-8") as fh:               # someone edits it by hand
    t = json.load(fh); t["pixel_size_um"] = 7; fh.seek(0); json.dump(t, fh, indent=2); fh.truncate()
c1.set("display.nuclear_colour", "cyan")
chk("saving over a hand edit is refused", raises(c1.save, P.ProjectConflict, "changed on disk"), True)
c1.save(force=True)
chk("...unless forced", read(target)["display"]["nuclear_colour"], "cyan")

# Two copies of the app on one study file. The partial writers (a curation decision, a sync
# mark, a run row) used to take whatever stamp was on disk as their own, so B's saved setting
# was silently overwritten by A's next full save. They must still write (only their own keys),
# but A's later save has to stop and say the file changed.
for label, partial in (
        ("a curation decision", lambda q, out: q.write_curation("ls_note", "x")),
        ("a sync mark", lambda q, out: q._mark_synced("ls_sync_probe", "abc123")),
        ("a run row", lambda q, out: q.record_run("s_conflict", True, "a", "b"))):
    cfp, _cfd = fresh("conflict_" + label.split()[-1])
    pa, pb = P.Project.open(cfp), P.Project.open(cfp)
    pb.set("pixel_size_um", 0.77, by="B")
    pb.save()
    partial(pa, None)
    on = read(cfp)
    chk("%s from A after B saved keeps B's setting on disk" % label, on["pixel_size_um"], 0.77)
    pa.set("section_thickness_um", 33.0, by="A")
    chk("...and A's next save is refused, not B's change lost (%s)" % label,
        raises(pa.save, P.ProjectConflict, "changed on disk"), True)
    chk("...leaving B's setting in the file (%s)" % label, read(cfp)["pixel_size_um"], 0.77)
    pa.reload()
    pa.set("section_thickness_um", 33.0, by="A")
    pa.save()
    chk("...until A reloads, after which it saves both (%s)" % label,
        (read(cfp)["pixel_size_um"], read(cfp)["section_thickness_um"]), (0.77, 33.0))

# What the partial writers own moving under them is not a conflict: another copy's curation
# decision, or a stage's detection.auto, are taken in (memory follows disk for them) and the
# next save neither asks nor drops them.
bfp, _bfd = fresh("benign")
qa, qb = P.Project.open(bfp), P.Project.open(bfp)
qb.write_curation("ls_from_b", "1")
qa.write_curation("ls_from_a", "2")
disk = read(bfp)
disk.setdefault("detection", {})["auto"] = {"AF488": {"threshold": 3}}
ls_jsonio.write_json_atomic(bfp, disk, compact=P.COMPACT)    # a stage tuning detection
qa.record_run("05b_tune_detection", True, "a", "b")
qa.set("pixel_size_um", 0.66, by="A")
chk("another copy's curation and a stage's output are not a conflict", qa.save() == bfp, True)
on = read(bfp)
chk("...and the save keeps both of them",
    (sorted(on["curation"]), on["detection"]["auto"]), (["ls_from_a", "ls_from_b"], {"AF488": {"threshold": 3}}))

# "Save over it anyway" overwrites the other copy's SETTINGS, as asked - never its curation
# decisions, sync marks or run rows, which are not anyone's unsaved edit.
for via_partial in (False, True):
    ffp, _ffd = fresh("force_%d" % via_partial)
    fa, fb = P.Project.open(ffp), P.Project.open(ffp)
    fb.write_curation("ls_by_b", '{"s1": "keep"}')
    fb._mark_synced("ls_by_b", "feedbeef0000")
    fb.record_run("b_run", True, "a", "b")
    fb.set("pixel_size_um", 0.81, by="B")
    fb.save()
    if via_partial:
        fa.write_curation("ls_by_a", "1")                       # arms the conflict
    fa.set("section_thickness_um", 44.0, by="A")
    chk("forced save (%s): unforced is refused" % ("after a partial write" if via_partial else "direct"),
        raises(fa.save, P.ProjectConflict, "changed on disk"), True)
    fa.save(force=True)
    on = read(ffp)
    chk("...forced keeps B's curation decision, mark and run row",
        (on["curation"].get("ls_by_b"), on["project"]["synced"].get("ls_by_b"),
         [r["stage"] for r in on["project"]["runs"]]), ({"s1": "keep"}, "feedbeef0000", ["b_run"]))
    chk("...and writes A's settings over B's, as asked",
        (on["section_thickness_um"], on["pixel_size_um"]), (44.0, 0.65))

# A Save while 05b is running: the stage wrote detection.auto, no run row yet. That is not a
# conflict, and the Save keeps the tuned values.
sfp, _sfd = fresh("save_during_05b")
sa = P.Project.open(sfp)
disk = read(sfp)
disk.setdefault("detection", {})["auto"] = {"AF568": {"threshold": 5}}
ls_jsonio.write_json_atomic(sfp, disk, compact=P.COMPACT)
sa.set("pixel_size_um", 0.61, by="A")
sa.save()
chk("a Save during a 05b run neither asks nor drops the tuned values",
    (read(sfp)["detection"]["auto"], read(sfp)["pixel_size_um"]), ({"AF568": {"threshold": 5}}, 0.61))

# The same on a file with no `project` block yet: what only memory holds (a sync mark
# `_mark_synced` could not write, the block's id and created date) is not dropped because the
# file has no block to take them from.
nfp, _nfd = fresh("save_unseeded")
na = P.Project.open(nfp)
na._mark_synced("ls_mem_only", "abcabcabc123")
chk("a sync mark on a file with no project block stays in memory only",
    ("project" in read(nfp), na.block["synced"].get("ls_mem_only")), (False, "abcabcabc123"))
nid, ncreated = na.block["id"], na.block["created"]
disk = read(nfp)
disk.setdefault("detection", {})["auto"] = {"AF488": {"threshold": 2}}
ls_jsonio.write_json_atomic(nfp, disk, compact=P.COMPACT)
na.set("pixel_size_um", 0.62, by="A")
na.save()
blk = read(nfp)["project"]
chk("...and a Save after a stage moved the file keeps it, with the block's id and date",
    (blk.get("synced", {}).get("ls_mem_only"), blk.get("id"), blk.get("created"),
     read(nfp)["detection"]["auto"]), ("abcabcabc123", nid, ncreated, {"AF488": {"threshold": 2}}))

print("--- bad files ---")
bad = os.path.join(d, "bad.json")
open(bad, "w").write("{nope")
chk("invalid JSON is refused with the path", raises(lambda: P.Project.open(bad), P.ProjectError, "bad.json"), True)
open(bad, "w").write("[1,2]")
chk("a non-object is refused", raises(lambda: P.Project.open(bad), P.ProjectError, "not a project"), True)
chk("a missing file is refused", raises(lambda: P.Project.open(os.path.join(d, "none.json")), P.ProjectError, "could not be read"), True)
open(bad, "w").write(json.dumps({"project": 5}))
chk("a non-block project key is refused", raises(lambda: P.Project.open(bad), P.ProjectError, "block"), True)

print("--- unset, unrecorded sets, reload ---")
u = P.Project.open(target)
n0 = len(u.block["decisions"])
chk("set with record=False changes the config but not the trail",
    (u.set("section_thickness_um", 33.0, record=False), len(u.block["decisions"])), (True, n0))
chk("unset removes a key and records it", (u.unset("section_thickness_um", by="t"), u.get("section_thickness_um"),
    u.block["decisions"][-1]["key"], u.block["decisions"][-1]["to"]), (True, None, "section_thickness_um", None))
chk("unsetting what is not there is a no-op", u.unset("no.such.key"), False)
u.unset("groups.by_animal", by="t")
chk("unsetting groups.* records the name only", u.block["decisions"][-1].get("redacted"), True)
u.set("pixel_size_um", 12.0)
u.reload()
chk("reload drops unsaved changes and re-reads the file", (u.get("pixel_size_um"), u.dirty), (read(target)["pixel_size_um"], False))
with open(target, "r+", encoding="utf-8") as fh:
    t = json.load(fh); t["pixel_size_um"] = 6.5; fh.seek(0); json.dump(t, fh, indent=2); fh.truncate()
u.reload()
chk("...and sees what another writer put there, without a conflict on the next save",
    (u.get("pixel_size_um"), u.set("pixel_size_um", 6.6), u.save() is not None), (6.5, True, True))

print("--- portable paths ---")
import shutil                                                   # noqa: E402

A = os.path.join(TMP, "mv_a")
os.makedirs(os.path.join(A, "slides"))
os.makedirs(os.path.join(A, "out"))
open(os.path.join(A, "atlas.pdf"), "wb").close()
elsewhere = os.path.join(TMP, "mv_outside_exports")
os.makedirs(elsewhere)
mp = write_study(A, export_dir=elsewhere)
m = P.Project.open(mp)
m.save()
disk = read(mp)
chk("the record lists the paths inside the project's folder",
    disk["project"]["portable"], {"source_dir": "slides", "out_root": "out", "atlas_pdf": "atlas.pdf"})
chk("a path outside the folder is not recorded (it stays absolute)", "export_dir" in disk["project"]["portable"], False)
chk("the settings themselves stay absolute (the Fiji stages read them as they are)",
    all(os.path.isabs(disk[k]) for k in ("source_dir", "out_root", "atlas_pdf", "export_dir")), True)
chk("the record validates", LC.validate(disk, "x")[0], [])

Bdir = os.path.join(TMP, "mv_b")
shutil.move(A, Bdir)
moved = P.Project.open(os.path.join(Bdir, "study.json"))
chk("moved together, the settings follow", [(k, os.path.relpath(n, Bdir).replace("\\", "/")) for k, o, n in moved.reanchored],
    [("source_dir", "slides"), ("out_root", "out"), ("atlas_pdf", "atlas.pdf")])
chk("...to absolute paths at the new place", moved.get("source_dir"), os.path.join(Bdir, "slides"))
chk("...the outside path is left alone", moved.get("export_dir"), elsewhere)
chk("...the project is unsaved until the person saves", moved.dirty, True)
chk("...each is a recorded decision", sorted(d["by"] for d in moved.block["decisions"][-3:]), ["portable paths"] * 3)
chk("...and it now validates against the real folders", moved.validate()[0], [])
moved.save()
chk("saving keeps the record, and a second open changes nothing", (P.Project.open(moved.path).reanchored, P.Project.open(moved.path).dirty), ([], False))

keep = P.Project.open(moved.path)
other = os.path.join(TMP, "mv_other_slides")
os.makedirs(other)
keep.set("source_dir", other)
keep.save()
chk("a path that exists elsewhere is a choice, not stale: left as it is",
    (P.Project.open(keep.path).get("source_dir"), "source_dir" in read(keep.path)["project"]["portable"]), (other, False))

sa = P.Project.open(moved.path)
C = os.path.join(TMP, "mv_c")
sa.save_as(os.path.join(C, "copy.json"))
chk("save as to another folder re-records relative to it (data stays where it was, so nothing is inside)",
    read(os.path.join(C, "copy.json"))["project"]["portable"], {})

gone = P.Project.open(os.path.join(Bdir, "study.json"))
shutil.rmtree(os.path.join(Bdir, "slides"))
shutil.move(Bdir, Bdir + "_again")
chk("a recorded place that does not exist is not invented", [k for k, o, n in P.Project.open(os.path.join(Bdir + "_again", "study.json")).reanchored], ["out_root", "atlas_pdf"])
for bad in ({"source_dir": "/abs/slides"}, {"source_dir": "../up"}, {"source_dir": 5}, ["x"]):
    chk("an unsafe record is a config error: %r" % (bad,),
        any("portable" in e for e in LC.validate(dict(read(mp if os.path.exists(mp) else os.path.join(Bdir + "_again", "study.json")), project={"portable": bad}), "x")[0]), True)
legacy = P.Project.open(write_study(os.path.join(TMP, "mv_legacy")))
chk("a legacy file with no record opens untouched", (legacy.reanchored, legacy.dirty), ([], False))
chk("the keys come from the spec", P.path_keys(),
    ["source_dir", "out_root", "atlas_pdf", "export_dir", "curator_backup_dir",
     "scene_render.out_dir"])

print("--- curation inside the project file ---")
cpath, cdir = fresh("cur")
cout = read(cpath)["out_root"]
cp_ = P.Project.open(cpath)
chk("a project with no curation holds none", (cp_.curation_keys(), cp_.curation_text("ls_roi_curator_v1")), ([], None))
cp_.set("pixel_size_um", 0.99, by="t")                                   # an UNSAVED edit
disk_before = read(cpath)
chk("writing curation reports a change", cp_.write_curation("ls_roi_curator_v1", '{"AN1_s1": {"plate": "p"}}', out_root=cout), True)
on = read(cpath)
chk("it is in the project file at once, parsed", on["curation"], {"ls_roi_curator_v1": {"AN1_s1": {"plate": "p"}}})
chk("...without the unsaved settings edit", on["pixel_size_um"], disk_before["pixel_size_um"])
chk("...and the edit is still unsaved in memory", (cp_.get("pixel_size_um"), cp_.dirty), (0.99, True))
chk("a decision does not make a clean project unsaved",
    (lambda q: (q.write_curation("ls_roi_curator_v1_rois", '["Dm"]'), q.dirty)[1])(P.Project.open(cpath)), False)
chk("the plain copy the stages read is written too, compact like JSON.stringify",
    open(os.path.join(cout, "curation", "ls_roi_curator_v1.json")).read(), '{"AN1_s1":{"plate":"p"}}')
chk("the same value again changes nothing", cp_.write_curation("ls_roi_curator_v1", '{"AN1_s1": {"plate": "p"}}', out_root=cout), False)
chk("a number and a non-JSON string both round-trip",
    (cp_.write_curation("ls_roi_curator_v1_size", "7"), cp_.curation_text("ls_roi_curator_v1_size"),
     cp_.write_curation("ls_note", "not json"), cp_.curation_text("ls_note")), (True, "7", True, "not json"))
for badkey in ("../evil", "a/b", "", ".hidden", "x" * 90, "a..b"):
    chk("a curation name that could leave the folder is refused: %r" % badkey[:12], raises(lambda k=badkey: cp_.write_curation(k, "1"), P.ProjectError, "usable"), True)
bad_cfg = dict(read(cpath), curation={"../x": 1})
chk("a hand-made bad name is a config error", any("curation" in e for e in LC.validate(bad_cfg, "x")[0]), True)
chk("the config hash ignores curation and the project block",
    (P.config_sha(read(cpath)), P.config_sha({k: v for k, v in read(cpath).items() if k not in ("curation", "project")})) and
    P.config_sha(read(cpath)) == P.config_sha({k: v for k, v in read(cpath).items() if k not in ("curation", "project")}), True)
cp_.save()
chk("saving keeps the curation", read(cpath)["curation"]["ls_roi_curator_v1"], {"AN1_s1": {"plate": "p"}})
chk("a curation write never leaves a temp file", [f for f in os.listdir(cdir) if f.endswith(".tmp")], [])
cp_.revert()
chk("revert keeps curation made since the last save (a decision is not an edit to undo)", cp_.curation_text("ls_roi_curator_v1_size"), "7")
nv = P.Project.new("n")
nv.write_curation("ls_roi_curator_v1", "[1]")
chk("a never-saved project holds curation in memory", (nv.curation_text("ls_roi_curator_v1"), nv.dirty), ("[1]", True))
fut = P.Project.open(cpath); fut.read_only = True
chk("a read-only project refuses curation", raises(lambda: fut.write_curation("ls_roi_curator_v1", "1"), P.ProjectError, "newer"), True)

print("--- reconciling with the copies in out_root ---")
rp, rdir = fresh("rec")
rout = read(rp)["out_root"]
cur_dir = os.path.join(rout, "curation")
os.makedirs(cur_dir, exist_ok=True)
open(os.path.join(cur_dir, "ls_roi_curator_v1.json"), "w").write('{"a":1}')
open(os.path.join(cur_dir, "ls_level_curator_v1.json"), "w").write('{"lv": 2}')
open(os.path.join(cur_dir, "ls_junk.json.tmp"), "w").write("half")
os.makedirs(os.path.join(cur_dir, "_backup_20200101_000000"), exist_ok=True)
r1 = P.Project.open(rp)
res = r1.reconcile_curation(rout)
chk("curation made before the project held it is adopted, temp files and backups ignored",
    (res.adopt, res.restore, res.conflict, bool(res)), (["ls_level_curator_v1", "ls_roi_curator_v1"], [], [], True))
done = r1.apply_reconcile(rout, res)
chk("adopting takes the files into the project, parsed", (r1.curation_text("ls_roi_curator_v1"), r1.get("curation")["ls_level_curator_v1"]), ('{"a":1}', {"lv": 2}))
chk("...and the project file has them", sorted(read(rp)["curation"]), ["ls_level_curator_v1", "ls_roi_curator_v1"])
chk("...leaving the project clean", r1.dirty, False)
chk("...and a README beside the copies says they are generated", os.path.exists(os.path.join(cur_dir, "README.txt")), True)
chk("a second look finds everything in sync", bool(r1.reconcile_curation(rout)), False)
chk("...and records that they agree", sorted(read(rp)["project"]["synced"]), ["ls_level_curator_v1", "ls_roi_curator_v1"])

os.remove(os.path.join(cur_dir, "ls_level_curator_v1.json"))
res = r1.reconcile_curation(rout)
chk("a missing copy is restored from the project", res.restore, ["ls_level_curator_v1"])
chk("materialize writes only what is stale", (r1.materialize_curation(rout), open(os.path.join(cur_dir, "ls_level_curator_v1.json")).read()), (["ls_level_curator_v1"], '{"lv":2}'))

r1.write_curation("ls_roi_curator_v1", '{"a": 2}')                        # the project moves on (no copy written)
res = r1.reconcile_curation(rout)
chk("the project newer than a copy untouched since: the copy is stale", (res.restore, res.conflict), (["ls_roi_curator_v1"], []))
r1.materialize_curation(rout)
open(os.path.join(cur_dir, "ls_roi_curator_v1.json"), "w").write('{"a":3}')   # something else edits the copy
res = r1.reconcile_curation(rout)
chk("a copy edited by something else while the project is untouched is adopted", (res.adopt, res.conflict), (["ls_roi_curator_v1"], []))

r1.write_curation("ls_roi_curator_v1", '{"a": 4}')                        # now BOTH move
res = r1.reconcile_curation(rout)
chk("both changed since they last agreed is a conflict, decided by a person", (res.conflict, res.adopt, res.restore), (["ls_roi_curator_v1"], [], []))
done = r1.apply_reconcile(rout, res)
chk("an unanswered conflict is left alone", (done["restored"], done["adopted"], r1.curation_text("ls_roi_curator_v1"),
    open(os.path.join(cur_dir, "ls_roi_curator_v1.json")).read()), ([], [], '{"a":4}', '{"a":3}'))
done = r1.apply_reconcile(rout, res, resolve={"ls_roi_curator_v1": "project"})
chk("the project's version wins when chosen...", (r1.curation_text("ls_roi_curator_v1"), open(os.path.join(cur_dir, "ls_roi_curator_v1.json")).read()), ('{"a":4}', '{"a":4}'))
chk("...and the files' version is kept in a backup", open(os.path.join(done["backup"], "ls_roi_curator_v1.json")).read(), '{"a":3}')
open(os.path.join(cur_dir, "ls_roi_curator_v1.json"), "w").write('{"a":5}')
r1.write_curation("ls_roi_curator_v1", '{"a": 6}')
res = r1.reconcile_curation(rout)
done = r1.apply_reconcile(rout, res, resolve={"ls_roi_curator_v1": "files"})
chk("the files' version wins when chosen, the project's is backed up",
    (r1.curation_text("ls_roi_curator_v1"), open(os.path.join(done["backup"], "ls_roi_curator_v1.json")).read()), ('{"a":5}', '{"a":6}'))
chk("whitespace-only differences are not differences",
    (open(os.path.join(cur_dir, "ls_level_curator_v1.json"), "w").write('{ "lv" : 2 }'), bool(r1.reconcile_curation(rout)))[1], False)
chk("a project opened elsewhere (no marker, same content) is simply in sync",
    bool(P.Project.open(rp).reconcile_curation(rout)), False)

print("--- the project file stays readable ---")
rp2, _d2 = fresh("compact")
q2 = P.Project.open(rp2)
q2.write_curation("ls_roi_curator_v1", json.dumps({"S%d" % i: {"pairs": [[0.1, 0.2]] * 30} for i in range(50)}), out_root=read(rp2)["out_root"])
q2.save()
txt = open(rp2, encoding="utf-8").read()
chk("curation is one line per state, not tens of thousands", txt.count("\n") < 400, True)
chk("the settings around it are still indented", '\n  "pixel_size_um"' in txt, True)
chk("it parses back to exactly the same project", json.loads(txt)["curation"], q2.cfg["curation"])
chk("a string that looks like our placeholder in a setting is left alone",
    (lambda t: json.loads(t)["study"]["name"])(ls_jsonio._dump({"study": {"name": "\u0001LSCOMPACT0\u0001"}, "curation": {"k": [1]}}, ("curation",))), "\u0001LSCOMPACT0\u0001")
chk("with no compact blocks it is plain indented JSON", ls_jsonio._dump({"a": {"b": 1}}, ()), json.dumps({"a": {"b": 1}}, indent=2))

print("--- recent projects ---")
LC.remember_project(target)
LC.remember_project(path)
chk("recent lists the newest first", LC.recent_projects(), [os.path.abspath(path), os.path.abspath(target)])
LC.remember_project(target)
chk("...and re-opening moves one to the front, once", LC.recent_projects(), [os.path.abspath(target), os.path.abspath(path)])
os.remove(path)
chk("...and drops a file that has gone", LC.recent_projects(), [os.path.abspath(target)])
chk("the last project is remembered", LC.read_settings()["last_project"], os.path.abspath(target))

print("--- the version stamp ---")
chk("a code version is a short hash or None", P.code_version() is None or isinstance(P.code_version(), str), True)

print()
print("FAILED: " + ", ".join(failures) if failures else "ALL PASS")
sys.exit(1 if failures else 0)
