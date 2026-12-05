"""Stage 04y: applying a cut drawn in the ROI curator, and joining it back.

The curator saves what the operator asked for under the key
`ls_roi_curator_v1_cuts` - {parent uid: {"ask": "cut", "clicks": [[u, v] ...]}}
in the curator's canonical frame, or {"ask": "join"}. 04y turns a cut into
rows and pictures the rest of the pipeline already understands:

  * the clicks go back to the parent's OVERVIEW pixels through the same
    reformat 04a ran (refused if that no longer reproduces the recorded angle);
  * manifest_scenes.csv, focus.csv and saturation_raw.csv get the two halves in
    the parent's place, every other row untouched;
  * each half's overview PNGs are the parent's, other side blanked, full size;
  * manifest/scene_splits.json records the line and the parent's rows, so a
    join puts the three tables back byte for byte.

Run:  python tests/test_split_stage.py
"""

import csv
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

STUDY = use_temp_study()
SY = load_stage("04y_split_scenes.py")
RF = SY.RF
import ls_split as SP  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


OUT = STUDY.out_root
MARKER = RF.MARKERS[0]
ANIMAL = "LS01"
PARENT, OTHER = "LS01_s01a_sc00", "LS01_s01a_sc01"
W, H = 240, 160


def overview(path, two=True):
    a = np.zeros((H, W), np.uint8)
    a[:] = 10
    if two:
        a[30:70, 30:210] = 200          # upper section
        a[90:130, 30:210] = 200         # lower section
    else:
        a[40:120, 40:200] = 200
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(a).save(path)
    return a


def write_csv(path, rows, keys=None):
    keys = keys or list(rows[0])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def setup():
    ov = os.path.join(OUT, "overviews", ANIMAL, MARKER)
    for uid, two in ((PARENT, True), (OTHER, False)):
        overview(os.path.join(ov, uid + "_DAPI.png"), two)
        overview(os.path.join(ov, uid + "_MARK.png"), two)
        g = np.asarray(Image.open(os.path.join(ov, uid + "_DAPI.png")))
        Image.fromarray(np.dstack([g, g, g])).save(os.path.join(ov, uid + "_RGB.png"))
    man = [{"scene_uid": u, "file": "LS01_1a.czi", "animal": ANIMAL, "slide": "1",
            "variant": "a", "marker_channel": MARKER, "scene_index": str(i),
            "center_x_um": str(1000 * i), "center_y_um": "0", "width_um": "1248",
            "height_um": "832", "section_order": str(i + 1)}
           for i, u in enumerate((PARENT, OTHER))]
    write_csv(os.path.join(OUT, "manifest", "manifest_scenes.csv"), man)
    focus = [{"scene_uid": r["scene_uid"], "file": r["file"], "animal": ANIMAL,
              "slide": "1", "variant": "a", "marker_channel": MARKER,
              "scene_index": r["scene_index"], "section_order": r["section_order"],
              "width": str(W), "height": str(H), "um_px": "5.20",
              "focus_score": "0.5"} for r in man]
    write_csv(os.path.join(OUT, "qc", "focus.csv"), focus)
    sat = [{"scene_uid": r["scene_uid"], "file": r["file"], "animal": ANIMAL,
            "marker_channel": MARKER, "scene_index": r["scene_index"],
            "section_order": r["section_order"], "width": str(W), "height": str(H),
            "saturated_fraction_raw": "0.001", "mask_path": ""} for r in man]
    write_csv(os.path.join(OUT, "qc", "saturation_raw.csv"), sat)
    idx = []
    for r in man:
        rep = {}
        out = RF.reformat(os.path.join(ov, r["scene_uid"] + "_DAPI.png"),
                          light_background=False, report=rep)
        idx.append({"kind": "section", "id": r["scene_uid"], "angle": round(out[2], 1),
                    "fill": "0.5", "animal": ANIMAL, "section_order": r["section_order"],
                    "manual_rotation": 0.0, "manual_flip": 0})
    write_csv(RF.marker_paths(MARKER)["index"], idx)


def ask(entries):
    os.makedirs(os.path.join(OUT, "curation"), exist_ok=True)
    with open(os.path.join(OUT, "curation", SP.CURATOR_KEY + ".json"), "w",
              encoding="utf-8") as fh:
        json.dump(entries, fh)


def tables():
    return {n: read_bytes(os.path.join(OUT, *p)) for n, p in (
        ("manifest", ("manifest", "manifest_scenes.csv")),
        ("focus", ("qc", "focus.csv")),
        ("sat", ("qc", "saturation_raw.csv")))}


def rows(*p):
    with open(os.path.join(OUT, *p), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


setup()
before = tables()
HALF_LINE = [[0, 128], [256, 128]]       # across the middle of the 256 frame

print("--- the clicks land on the parent's overview ---")
line = SY.clicks_to_overview(PARENT, HALF_LINE)
ys = [p[1] for p in line]
chk("the line runs across the middle of the overview",
    all(abs(y - H / 2) <= 4 for y in ys), True)

print("--- apply ---")
ask({PARENT: {"ask": "cut", "clicks": HALF_LINE}})
chk("04y --apply exits 0", SY.main(["--apply"]), 0)
man = rows("manifest", "manifest_scenes.csv")
chk("halves in the parent's place",
    [r["scene_uid"] for r in man], [PARENT + "-1", PARENT + "-2", OTHER])
chk("halves name the parent's scene", {r["scene_index"] for r in man[:2]}, {"0"})
chk("the other row is as it was", man[2]["center_x_um"], "1000")
foc = {r["scene_uid"]: r for r in rows("qc", "focus.csv")}
chk("focus rows for both halves", sorted(foc), sorted([PARENT + "-1", PARENT + "-2", OTHER]))
sat = {r["scene_uid"]: r for r in rows("qc", "saturation_raw.csv")}
chk("saturation rows for both halves", PARENT + "-2" in sat and PARENT not in sat)
for part in (1, 2):
    p = os.path.join(OUT, "overviews", ANIMAL, MARKER, f"{PARENT}-{part}_DAPI.png")
    chk(f"half {part} overview written", os.path.exists(p))
    if os.path.exists(p):
        a = np.asarray(Image.open(p))
        chk(f"half {part} at the parent's size", a.shape, (H, W))
        upper, lower = int(a[30:70].max()), int(a[90:130].max())
        chk(f"half {part} keeps only its section",
            (upper > 0, lower > 0), (True, False) if part == 1 else (False, True))
rec = SP.load(OUT)
chk("record holds the cut", sorted(SP.cuts(rec)), [PARENT])
chk("record keeps the parent's rows",
    sorted(rec["cuts"][PARENT].get("parent_rows", {})), ["focus", "manifest", "sat"])
chk("apply again does nothing", SY.main(["--apply"]), 0)
chk("...still two halves", [r["scene_uid"] for r in rows("manifest", "manifest_scenes.csv")],
    [PARENT + "-1", PARENT + "-2", OTHER])

print("--- join back ---")
# What later stages made for the halves, keyed by their names: a later cut of
# the same scene must not find any of it (04o, 04r and friends skip a file that
# is there). Curation and exports are the operator's, and are kept.
derived = [os.path.join(OUT, "reformatted", "sections_X_rgb", PARENT + "-1.png"),
           os.path.join(OUT, "outlines", "auto", PARENT + "-2.json"),
           os.path.join(OUT, "artifacts", PARENT + "-1_artifact.png")]
kept = [os.path.join(OUT, "exports", "x", PARENT + "-1.csv"),
        os.path.join(OUT, "curation", PARENT + "-1.json"),
        os.path.join(OUT, "reformatted", "sections_X_rgb", OTHER + ".png"),
        os.path.join(OUT, "reformatted", "sections_X_rgb", PARENT + "-10.png")]
for f in derived + kept:
    os.makedirs(os.path.dirname(f), exist_ok=True)
    open(f, "w").close()
ask({PARENT: {"ask": "join"}})
chk("04y --apply exits 0", SY.main(["--apply"]), 0)
chk("what stages made for the halves is gone", [os.path.exists(f) for f in derived],
    [False] * len(derived))
chk("curation, exports and other sections' files are kept",
    [os.path.exists(f) for f in kept], [True] * len(kept))
after = tables()
for n in before:
    chk(f"{n} table byte-identical to before the cut", after[n], before[n])
chk("half pictures removed", os.path.exists(
    os.path.join(OUT, "overviews", ANIMAL, MARKER, PARENT + "-1_DAPI.png")), False)
chk("parent's picture kept", os.path.exists(
    os.path.join(OUT, "overviews", ANIMAL, MARKER, PARENT + "_DAPI.png")))
chk("record empty", SP.cuts(SP.load(OUT)), {})

print("--- refusals ---")
idx_path = RF.marker_paths(MARKER)["index"]
idx = rows(os.path.relpath(idx_path, OUT))
idx[0]["angle"] = str(float(idx[0]["angle"]) + 2.0)
write_csv(idx_path, idx)
ask({PARENT: {"ask": "cut", "clicks": HALF_LINE}})
chk("a refused cut does not stop the run (the page says why)", SY.main(["--apply"]), 0)
chk("nothing written", tables(), before)
rec = SP.load(OUT)
chk("refusal recorded for the page", PARENT in rec.get("refused", {}))
chk("...naming the reason", "angle" in rec.get("refused", {}).get(PARENT, {}).get("why", ""))
idx[0]["angle"] = str(float(idx[0]["angle"]) - 2.0)
write_csv(idx_path, idx)

ask({PARENT: {"ask": "cut", "clicks": [[0, 2], [256, 2]]}})
chk("a cut along the edge is refused", SY.main(["--apply"]), 0)
chk("...nothing written", tables(), before)
chk("...the reason says a half is empty",
    "no tissue" in SP.load(OUT).get("refused", {}).get(PARENT, {}).get("why", ""))

print("--- a cut drawn on a picture that has changed since ---")
ix_row = {r["id"]: r for r in rows(os.path.relpath(idx_path, OUT))}[PARENT]
ask({PARENT: {"ask": "cut", "clicks": HALF_LINE, "frame": "999.0|0|0"}})
SY.main(["--apply"])
chk("is refused", PARENT in SP.cuts(SP.load(OUT)), False)
chk("...saying the picture changed",
    "changed" in SP.load(OUT).get("refused", {}).get(PARENT, {}).get("why", ""))
chk("the page's frame stamp is the index's", SP.frame_id(ix_row).split("|")[0],
    str(ix_row["angle"]))

print("--- asks filed per study, as the app stores the key ---")
import ls_curation as CU  # noqa: E402
mine = {PARENT: {"ask": "cut", "clicks": HALF_LINE}}
ask({"_studies": {CU.study_id(OUT): mine, "another_study": {OTHER: {"ask": "join"}}},
     "_tokens": {}})
chk("this study's asks are read, not another's", SY.asks(), mine)
with open(os.path.join(OUT, "curation", SP.CURATOR_KEY + ".json"), "w",
          encoding="utf-8") as fh:
    json.dump(json.dumps({"_studies": {CU.study_id(OUT): mine}}), fh)
chk("...also when stored as a JSON string", SY.asks(), mine)

print("--- the cut line in a half's own curator frame (04l shows it) ---")
chk("04y --apply exits 0", SY.main(["--apply"]), 0)
idx = rows(os.path.relpath(idx_path, OUT))
ov = os.path.join(OUT, "overviews", ANIMAL, MARKER)
for part in (1, 2):
    uid = f"{PARENT}-{part}"
    out = RF.reformat(os.path.join(ov, uid + "_DAPI.png"), light_background=False, report={})
    idx.append({"kind": "section", "id": uid, "angle": round(out[2], 1), "fill": "0.5",
                "animal": ANIMAL, "section_order": "1", "manual_rotation": 0.0,
                "manual_flip": 0})
write_csv(idx_path, idx)
for part in (1, 2):
    uid = f"{PARENT}-{part}"
    got = SY.line_in_frame(uid)
    rep, _src = SY.parent_frame(uid)
    x, y = SY.GEO.grid_to_overview(rep)(*SY.GEO.curator_to_grid(
        [p[0] for p in got], [p[1] for p in got]))
    pts, size = SP.line_of(SP.load(OUT), uid)
    want = SP.extend_to_edges(pts, *size)
    chk(f"half {part}: back on the overview it is the cut line",
        max(max(abs(a - w[0]), abs(b - w[1])) for a, b, w in zip(x, y, want)) < 0.01)
chk("an uncut section has no line", SY.line_in_frame(OTHER), None)

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
