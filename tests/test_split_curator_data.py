"""04l tells the ROI curator page about scenes cut in two (ls_split).

  * a study that never cut a scene: SPLITS says so ({"has": False}) and no
    section row gains a key, so the page and its exports are as before;
  * a half's row gets `sp`: its parent, its part, the cut line in its own
    frame (from 04y.line_in_frame) and, in a paired study, whether the other
    scan of the same section is still uncut (02 leaves both unpaired then);
  * a refused cut is passed on with its reason.

Run:  python tests/test_split_curator_data.py
"""

import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

STUDY = use_temp_study(acquisition={"layout": "paired", "markers": ["AF568", "AF488"]})
CUR = load_stage("04l_roi_curator.py")
import ls_split as SP  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


OUT = STUDY.out_root
A, B = "LS1_s01a_sc01", "LS1_s01b_sc01"          # the two scans of one section


def row(uid, m="AF568"):
    return {"uid": uid, "animal": "LS1", "m": m, "order": 2, "img": f"x/{uid}.png"}


def pairs(rows):
    with open(os.path.join(OUT, "pairs.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["section_uid", "af568_scene_uid",
                                           "af488_scene_uid", "status"])
        w.writeheader()
        w.writerows(rows)


print("--- no cut ---")
data = [row("LS1_s01a_sc00"), row(A)]
before = [dict(d) for d in data]
info = CUR.split_info(data)
chk("SPLITS says there is none", info, {"has": False, "cuts": {}, "refused": {}})
chk("rows untouched", data, before)

print("--- one scan cut, its partner not ---")
SP.save(OUT, {"version": 1, "cuts": {A: {
    "line_overview_px": [[0, 50], [100, 50]], "overview_size": [100, 100],
    "halves": [A + "-1", A + "-2"]}},
    "refused": {"LS1_s01a_sc00": {"why": "no tissue on one side"}}})
pairs([{"section_uid": "LS1_sec002-1", "af568_scene_uid": A + "-1", "af488_scene_uid": "",
        "status": "unmatched_AF568"},
       {"section_uid": "LS1_sec002-2", "af568_scene_uid": A + "-2", "af488_scene_uid": "",
        "status": "unmatched_AF568"},
       {"section_uid": "LS1_sec002", "af568_scene_uid": "", "af488_scene_uid": B,
        "status": "unmatched_AF488"}])
CUR.half_line = lambda uid: [[0.5, 128.5], [256.5, 128.5]] if uid.endswith("-1") else None
data = [row("LS1_s01a_sc00"), row(A + "-1"), row(A + "-2"), row(B, "AF488")]
info = CUR.split_info(data)
chk("SPLITS has the cut", (info["has"], info["cuts"]), (True, {A: [A + "-1", A + "-2"]}))
chk("...and the refusal", info["refused"], {"LS1_s01a_sc00": "no tissue on one side"})
by = {d["uid"]: d for d in data}
chk("half 1 knows its parent, part and line", by[A + "-1"]["sp"],
    {"of": A, "part": 1, "partner_uncut": True, "line": [[0.5, 128.5], [256.5, 128.5]]})
chk("half 2 without a line has none", by[A + "-2"]["sp"],
    {"of": A, "part": 2, "partner_uncut": True})
chk("other rows have no sp", ("sp" in by["LS1_s01a_sc00"], "sp" in by[B]), (False, False))
chk("the uncut partner scan is told its partner was cut",
    (by[B].get("partner_cut"), by["LS1_s01a_sc00"].get("partner_cut")), (True, None))

print("--- both scans cut ---")
pairs([{"section_uid": "LS1_sec002-1", "af568_scene_uid": A + "-1",
        "af488_scene_uid": B + "-1", "status": "matched"}])
data = [row(A + "-1")]
CUR.split_info(data)
chk("the partner is cut", data[0]["sp"]["partner_uncut"], False)

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
