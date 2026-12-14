"""Scenes cut in two (ls_split) on the way back in, and in the provenance table.

  * 04q imports an export carrying split_of / split_part like any other (the
    columns are informative, the uid is the key);
  * a row for a half whose cut no longer exists (joined back since the export)
    is refused, named, and not imported - its parent is curated again instead;
  * an export from a study with no cut imports exactly as before;
  * 04p lists a cut parent with status "cut", saying which halves it became.

Run:  python tests/test_split_import.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

STUDY = use_temp_study()
IMP = load_stage("04q_import_curation.py")
PROV = load_stage("04p_section_provenance.py")
import ls_split as SP  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


OUT = STUDY.out_root
P = "AN1_s01a_sc03"
CUT = {"version": 1, "cuts": {P: {
    "halves": [P + "-1", P + "-2"], "line_overview_px": [[0, 5], [10, 5]],
    "overview_size": [10, 10],
    "parent_rows": {"manifest": {"scene_uid": P, "file": "AN1_1a.czi", "animal": "AN1",
                                 "slide": "1", "variant": "a", "marker_channel": "AF568",
                                 "scene_index": "3", "section_order": "4"}}}}}


def plates(*uids, split=True):
    rows = []
    for u in uids:
        r = {"scene_uid": u, "marker": "AF568", "plate_id": "", "plate_index": "",
             "favorite": "1", "excluded": "0", "status": "favourite_only"}
        if split:
            r.update(split_of=SP.parent_of(u) or "", split_part=str(SP.part_of(u) or ""))
        rows.append(r)
    return rows


print("--- 04q ---")
state, _ = IMP.build(plates("AN1_s01a_sc00", P + "-1"), [], [], lambda u, m: 1)
kept, refused = IMP.drop_orphan_halves(dict(state), CUT)
chk("an export with split columns imports", sorted(kept), ["AN1_s01a_sc00", P + "-1"])
chk("...nothing refused while the cut exists", refused, [])
kept, refused = IMP.drop_orphan_halves(dict(state), {"version": 1, "cuts": {}})
chk("a half whose cut is gone is refused", refused, [P + "-1"])
chk("...and not imported", sorted(kept), ["AN1_s01a_sc00"])
plain, _ = IMP.build(plates("AN1_s01a_sc00", "AN1_s01a_sc01", split=False), [], [],
                     lambda u, m: 1)
kept, refused = IMP.drop_orphan_halves(dict(plain), {"version": 1, "cuts": {}})
chk("an export with no cut: as before", (kept, refused), (plain, []))

print("--- the uncut original of a cut scene ---")
old, _ = IMP.build(plates(P, "AN1_s01a_sc00", split=False), [], [], lambda u, m: 1)
kept, refused = IMP.drop_cut_parents(dict(old), CUT)
chk("a row for a scene cut since the export is refused", refused, [P])
chk("...and not imported (its halves are curated instead)", sorted(kept), ["AN1_s01a_sc00"])
kept, refused = IMP.drop_cut_parents(dict(old), {"version": 1, "cuts": {}})
chk("no cut: imported as before", (sorted(kept), refused), (sorted(old), []))

print("--- 04p ---")
cols = PROV.COLUMNS
rows = PROV.cut_rows(CUT)
chk("one row for the cut parent", [r["scene_uid"] for r in rows], [P])
chk("...status cut", rows[0]["status"], "cut")
chk("...saying what it became", rows[0]["decision_reason"], f"cut into {P}-1 and {P}-2")
chk("...from its manifest row", (rows[0]["animal"], rows[0]["czi_file"], rows[0]["scene_index"]),
    ("AN1", "AN1_1a.czi", "3"))
chk("...every column present", sorted(rows[0]), sorted(cols))
chk("no cut, no row", PROV.cut_rows({"version": 1, "cuts": {}}), [])

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
