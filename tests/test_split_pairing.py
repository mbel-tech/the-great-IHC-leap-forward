"""02 pairs the halves of a scene cut in two, and leaves everything else alone.

The owner cuts each scan pass by hand. 02 pairs the PARENT scenes exactly as
before - offsets, variant choice and section numbering never see a half - and
only then:

  * both passes cut: each half pairs with the partner half whose centroid sits
    at the same place relative to its own scene's centre (so a line drawn the
    other way round in one pass still pairs the right sections);
  * one pass cut: its halves and the uncut partner are all left unpaired;
  * a half's section_uid is its parent's plus -1/-2; nobody else's moves.

Reagent controls listed per scene pass their status to both halves.

Run:  python tests/test_split_pairing.py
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
    acquisition={"layout": "paired", "markers": ["AF568", "AF488"]},
    reagent_controls={"declared": "unsure",
                      "scenes": {"LS1_s01a_sc02": {"kind": "no_primary", "markers": []}}})
P2 = load_stage("02_pair_passes.py")
import ls_split as SP  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


OUT = STUDY.out_root
A, B = "AF568", "AF488"
W, H = 200, 300           # overview px; 10 um/px over a 2000 x 3000 um scene


def scene(marker, variant, i, dx=0.0):
    return {"scene_uid": f"LS1_s01{variant}_sc{i:02d}", "file": f"LS1_1{variant}.czi",
            "animal": "LS1", "slide": "1", "variant": variant, "marker_channel": marker,
            "scene_index": str(i), "slide_serial": str(i + 1), "section_order": str(i + 1),
            "center_x_um": str(8000.0 * i + dx), "center_y_um": "0",
            "width_um": "2000", "height_um": "3000"}


def manifest(rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    os.makedirs(os.path.join(OUT, "manifest"), exist_ok=True)
    with open(os.path.join(OUT, "manifest", "manifest_scenes.csv"), "w", newline="",
              encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, restval="")
        w.writeheader()
        w.writerows(rows)


def run():
    with contextlib.redirect_stdout(io.StringIO()):
        P2.main()
    with open(os.path.join(OUT, "pairs.csv"), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def record(cuts):
    SP.save(OUT, {"version": 1, "cuts": {
        p: {"line_overview_px": line, "overview_size": [W, H],
            "halves": [p + "-1", p + "-2"]} for p, line in cuts.items()}})


BASE = [scene(A, "a", i) for i in range(4)] + [scene(B, "b", i, dx=150.0) for i in range(4)]
HORIZ = [[0, 150], [200, 150]]          # half 1 upper, half 2 lower
VERT = [[100, 0], [100, 300]]           # half 1 left, half 2 right
# a line drawn the other way: across, but the halves come out top/bottom too
TILT = [[0, 140], [200, 160]]

print("--- no cuts: pairs.csv exactly as before ---")
SP.save(OUT, {"version": 1, "cuts": {}})
manifest(BASE)
plain = run()
chk("four matched sections", [(r["section_uid"], r["status"]) for r in plain],
    [(f"LS1_sec{i:03d}", "matched") for i in range(1, 5)])
with open(os.path.join(OUT, "pairs.csv"), "rb") as fh:
    plain_bytes = fh.read()
os.remove(os.path.join(OUT, "manifest", "scene_splits.json"))
run()
with open(os.path.join(OUT, "pairs.csv"), "rb") as fh:
    chk("no record at all: same bytes", fh.read(), plain_bytes)

print("--- both passes cut ---")
pa, pb = "LS1_s01a_sc01", "LS1_s01b_sc01"
record({pa: HORIZ, pb: TILT})
manifest(SP.expand_scene_rows([dict(r) for r in BASE], SP.load(OUT)))
rows = run()
by = {r["section_uid"]: r for r in rows}
chk("section uids", [r["section_uid"] for r in rows],
    ["LS1_sec001", "LS1_sec002-1", "LS1_sec002-2", "LS1_sec003", "LS1_sec004"])
chk("upper half pairs upper half",
    (by["LS1_sec002-1"]["af568_scene_uid"], by["LS1_sec002-1"]["af488_scene_uid"]),
    (pa + "-1", pb + "-1"))
chk("...and both are matched", {by["LS1_sec002-1"]["status"], by["LS1_sec002-2"]["status"]},
    {"matched"})
chk("others unchanged", [by[u] for u in ("LS1_sec001", "LS1_sec003", "LS1_sec004")],
    [r for r in plain if r["section_uid"] in ("LS1_sec001", "LS1_sec003", "LS1_sec004")])

print("--- pairing by place, not by part number ---")
# Sections top-right and bottom-left. Pass a's line runs as much across as
# down, so its half 1 is the UPPER one (top-right); pass b's runs more down
# than across, so its half 1 is the LEFT one (bottom-left). Place decides.
record({pa: [[0, 50], [200, 250]], pb: [[0, 0], [200, 300]]})
manifest(SP.expand_scene_rows([dict(r) for r in BASE], SP.load(OUT)))
by = {r["section_uid"]: r for r in run()}
chk("top-right pairs top-right", by["LS1_sec002-1"]["af488_scene_uid"], pb + "-2")
chk("bottom-left pairs bottom-left", by["LS1_sec002-2"]["af488_scene_uid"], pb + "-1")

print("--- one pass cut ---")
record({pa: HORIZ})
manifest(SP.expand_scene_rows([dict(r) for r in BASE], SP.load(OUT)))
rows = run()
by = {r["section_uid"]: r for r in rows}
chk("halves and partner listed", sorted(u for u in by if u.startswith("LS1_sec002")),
    ["LS1_sec002", "LS1_sec002-1", "LS1_sec002-2"])
chk("halves unpaired", {by["LS1_sec002-1"]["status"], by["LS1_sec002-2"]["status"]},
    {f"unmatched_{A}"})
chk("partner unpaired", by["LS1_sec002"]["status"], f"unmatched_{B}")
chk("partner kept its scene", by["LS1_sec002"]["af488_scene_uid"], pb)
chk("others unchanged", [by[u] for u in ("LS1_sec001", "LS1_sec003", "LS1_sec004")],
    [r for r in plain if r["section_uid"] in ("LS1_sec001", "LS1_sec003", "LS1_sec004")])

print("--- one pass cut: the uncut partner keeps what 04i derived for it ---")
PI = load_stage("04i_propagate_to_perk.py")
held_rows = [{"section_uid": "LS1_sec002-1", PI.SOURCE_UID_COL: pa + "-1", PI.TARGET_UID_COL: ""},
             {"section_uid": "LS1_sec002", PI.SOURCE_UID_COL: "", PI.TARGET_UID_COL: pb},
             {"section_uid": "LS1_sec003", PI.SOURCE_UID_COL: "x", PI.TARGET_UID_COL: "y"}]
chk("the partner waiting for its cut is found", PI.partner_cut_targets(held_rows), {pb})
old_row = {k: "" for k in PI.OVERRIDE_KEYS}
old_row.update(perk_scene_uid=pb, pcna_scene_uid=pa, extra_rotation="12.5",
               source="derived")
old_row["derived_as"] = PI.decision_of(old_row)
m = PI.merge_hand_rows([], [dict(old_row)], held={pb})
chk("its derived row is kept while it waits", [r["extra_rotation"] for r in m["rows"]], ["12.5"])
m = PI.merge_hand_rows([], [dict(old_row)])
chk("...where without a cut it would be dropped", m["rows"], [])

print("--- reagent controls ---")
lookup = RC.expand(STUDY.config, SP.expand_scene_rows(
    [dict(r) for r in BASE], {"version": 1, "cuts": {"LS1_s01a_sc02": {
        "halves": ["LS1_s01a_sc02-1", "LS1_s01a_sc02-2"]}}}))
chk("a control scene's halves are controls",
    (RC.is_control(lookup, "LS1_s01a_sc02-1", A), RC.is_control(lookup, "LS1_s01a_sc02-2", A)),
    (True, True))

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
