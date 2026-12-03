"""04n builds the ROI queue for a multiplex study.

04n read only 04m's `sections_dataset.csv`, and 04m is paired-only: it joins two
passes of a section, and a multiplex scan has no partner pass. So on the
Demo study slides 04n died with a FileNotFoundError and the ROI curator, which
needs the worklist, could never be built. A multiplex queue is the sections the
marker's final reformat kept and 04j left in the analysis set, with no partner
columns and no unpaired tier.

    python tests/test_worklist_multiplex.py
"""

import contextlib
import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

STUDY = use_temp_study(
    acquisition={"layout": "multiplex", "markers": [], "channels": [
        {"name": "DAPI", "role": "nuclear", "czi_name": "DAPI", "index": 0},
        {"name": "pERK", "role": "marker", "czi_name": "AF568", "index": 1}]},
    display={"colours": {"pERK": "red"}})
M = load_stage("04n_roi_worklist.py")

fails = 0


def chk(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + label.ljust(62) + f" {got!r}"
          + ("" if ok else f"   want {want!r}"))


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# BX21: 12 sections, one excluded (not reformatted) and one censored out.
# CX21: 12 sections. AB1: 3 sections, too few to estimate from.
scenes = [(a, i) for a, n in (("BX21", 12), ("CX21", 12), ("AB1", 3)) for i in range(1, n + 1)]
uid = lambda a, i: f"{a}_s01a_sc{i:02d}"                                 # noqa: E731
write(M.MANIFEST_CSV,
      [{"scene_uid": uid(a, i), "animal": a, "marker_channel": "pERK",
        "section_order": i} for a, i in scenes])
write(M.index_csv(),
      [{"id": uid(a, i), "kind": "section"} for a, i in scenes if (a, i) != ("BX21", 5)]
      + [{"id": "plate_001", "kind": "plate"}])
write(M.NAMES.read("analysis_set", M.MARKER),
      [{"scene_uid": uid(a, i), "animal": a, "section_order": i,
        "in_analysis_set": 0 if (a, i) == ("BX21", 7) else 1}
       for a, i in scenes if (a, i) != ("BX21", 5)])

sys.argv = ["04n_roi_worklist.py"]
with contextlib.redirect_stdout(io.StringIO()):
    code = M.main()
chk("04n runs for a multiplex study", code or 0, 0)

with open(M.OUT_CSV, newline="", encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
uids = [r["scene_uid"] for r in rows]
chk("every kept, uncensored section is queued once", len(uids), 25)
chk("...not the excluded one", uid("BX21", 5) in uids, False)
chk("...nor the censored one", uid("BX21", 7) in uids, False)
chk("the two estimable animals are core", sorted({r["animal"] for r in rows
                                                  if r["tier"] == "core"}), ["BX21", "CX21"])
chk("the small animal is held out, at the end",
    [r["tier"] for r in rows if r["animal"] == "AB1"], ["animal_underpowered"] * 3)
chk("no partner, so no unpaired tier", "unpaired_unchecked" in {r["tier"] for r in rows}, False)
chk("...and the partner columns are blank",
    {r["partner_scene_uid"] for r in rows} | {r["pair_confidence"] for r in rows}, {""})
chk("each animal's first two picks are its ends",
    [r["section_order"] for r in rows if r["animal"] == "CX21"][:2], ["1", "12"])

print("--- negative reagent controls: first, never held out ---")
# A control file with a made-up animal ID (RC1) and three sections: under
# --min-sections it was tiered animal_underpowered, at the end, and never
# curated - so never measured, so missing from the report.
rc_scenes = scenes + [("RC1", i) for i in (1, 2, 3)]
write(M.MANIFEST_CSV,
      [{"scene_uid": uid(a, i), "animal": a, "marker_channel": "pERK",
        "section_order": i} for a, i in rc_scenes])
write(M.index_csv(),
      [{"id": uid(a, i), "kind": "section"} for a, i in rc_scenes if (a, i) != ("BX21", 5)]
      + [{"id": "plate_001", "kind": "plate"}])
write(M.NAMES.read("analysis_set", M.MARKER),
      [{"scene_uid": uid(a, i), "animal": a, "section_order": i,
        "in_analysis_set": 0 if (a, i) == ("BX21", 7) else 1}
       for a, i in rc_scenes if (a, i) != ("BX21", 5)])
M.CONFIG["reagent_controls"] = {"declared": "yes", "scenes": {
    uid("RC1", i): {"kind": "no_primary", "markers": []} for i in (1, 2, 3)}}
try:
    with contextlib.redirect_stdout(io.StringIO()):
        code = M.main()
finally:
    M.CONFIG.pop("reagent_controls", None)
with open(M.OUT_CSV, newline="", encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
chk("worklist_controls_first: the three negative reagent controls head the queue",
    [r["animal"] for r in rows[:3]], ["RC1"] * 3)
chk("...in core, though RC1 has fewer than --min-sections",
    {r["tier"] for r in rows if r["animal"] == "RC1"}, {"core"})
chk("...and the reason says why", all(r["tier_reason"].startswith("negative reagent control")
                                      for r in rows if r["animal"] == "RC1"), True)
chk("...the small stained animal is still held out",
    {r["tier"] for r in rows if r["animal"] == "AB1"}, {"animal_underpowered"})
chk("...nothing else moved: the rest is the queue it was",
    [r["scene_uid"] for r in rows[3:]], uids)

# The paired route: a control with no partner in the geometry-source pass used
# to land in unpaired_unchecked, which 04l --tier core never shows.
import argparse  # noqa: E402
prow = lambda u, a, o, p: {"scene_uid": u, "animal": a, "section_order": str(o),  # noqa: E731
                           "paired": p, "pair_confidence": ""}
prs = [prow(f"AN1_sc{i:02d}", "AN1", i, "1") for i in range(1, 13)] + [prow("AN1_s09nc_sc01",
                                                                          "AN1", 3, "0")]
with contextlib.redirect_stdout(io.StringIO()):
    M._write(prs, None, None, None, None, argparse.Namespace(tier=None), 10,
             {"AN1_s09nc_sc01"})
with open(M.OUT_CSV, newline="", encoding="utf-8") as fh:
    got = list(csv.DictReader(fh))
chk("paired: an unpaired negative reagent control is core and first, not unpaired_unchecked",
    (got[0]["scene_uid"], got[0]["tier"]), ("AN1_s09nc_sc01", "core"))
chk("...its reason gives both", ("negative reagent control" in got[0]["tier_reason"],
                                 "no partner" in got[0]["tier_reason"]), (True, True))
chk("...and it is not counted in its donor's series (12 stained, all core)",
    sorted({r["tier"] for r in got[1:]}), ["core"])

print("--- the stage table: a paired worklist waits for 04m ---")
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "app")]
import stages as S                                              # noqa: E402
import workflow as W                                            # noqa: E402
import ls_paths                                                 # noqa: E402


def study(layout):
    cfg = {"acquisition": {"layout": layout}, "out_root": STUDY.root}
    return W.Study(STUDY.root, ls_paths.Names(STUDY.root, ["AF568", "AF488"], layout), cfg)


wl = S.BY_ID["worklist"]
chk("paired: 04n needs 04m, the table it reads",
    [n for n in wl.needs if W.applies(S.BY_ID[n], study("paired"))[0]
     and n == "sections_dataset"], ["sections_dataset"])
chk("multiplex: that need does not apply, so it holds nothing",
    W.applies(S.BY_ID["sections_dataset"], study("multiplex"))[0], False)

print()
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
