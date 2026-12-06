"""00 and 01 keep the halves of a scene cut in two (ls_split).

A cut scene is two rows in manifest_scenes.csv - `<uid>-1`, `<uid>-2` - that
name the parent's CZI file and scene. 01 reads that scene ONCE and writes each
half's overview with the other side blanked, at the parent's full size (05a
checks the overview against the scene rectangle), and gives each half the
parent's measured focus.csv and saturation_raw.csv rows.

And the rule every started study depends on: no record, no change.

A stand-in for pylibCZIrw serves small planes, so no CZI is touched.

Run:  python tests/test_split_manifest_overviews.py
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
OV = load_stage("01_overviews.py")
MF = load_stage("00_manifest.py")
import ls_split as SP  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


class _Rect:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h


class _Doc:
    scenes_bounding_rectangle = {0: _Rect(0, 0, 400, 300), 1: _Rect(500, 0, 400, 300)}

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, roi, plane, scene, zoom):
        h, w = int(round(roi[3] * zoom)), int(round(roi[2] * zoom))
        a = np.full((h, w), 3000, np.uint16)
        a[h // 8:h // 3, w // 4:3 * w // 4] = 20000           # upper section
        a[2 * h // 3:7 * h // 8, w // 4:3 * w // 4] = 20000   # lower section
        return a[None, :, :]


class _PyCzi:
    @staticmethod
    def open_czi(path):
        return _Doc(path)


OV.pyczi = _PyCzi
marker = list(OV.MASK_MARKERS)[0]
FILE = "AN01_s01a.czi"
PARENT, OTHER = "AN01_s01a_sc00", "AN01_s01a_sc01"


def rows():
    return [{"scene_uid": f"AN01_s01a_sc{s:02d}", "file": FILE, "animal": "AN01",
             "slide": "1", "variant": "a", "marker_channel": marker,
             "scene_index": str(s), "section_order": str(s + 1)} for s in (0, 1)]


def write_manifest(scenes):
    keys = []
    for r in scenes:
        keys += [k for k in r if k not in keys]
    os.makedirs(os.path.join(STUDY.out_root, "manifest"), exist_ok=True)
    with open(os.path.join(STUDY.out_root, "manifest", "manifest_scenes.csv"), "w",
              newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(scenes)


def run_01():
    old = sys.argv
    sys.argv = ["01_overviews.py"]
    try:
        try:
            rc = OV.main()
        except SystemExit as e:
            rc = e.code
    finally:
        sys.argv = old
    return rc or 0


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["scene_uid"]: r for r in csv.DictReader(fh)}


def png(uid, kind="DAPI"):
    return os.path.join(OV.OVERVIEW_DIR, "AN01", marker, f"{uid}_{kind}.png")


os.makedirs(STUDY.source_dir, exist_ok=True)
open(os.path.join(STUDY.source_dir, FILE), "wb").close()
os.makedirs(OV.QC_DIR, exist_ok=True)
with open(OV.RANGES_PATH, "w", encoding="utf-8") as fh:
    json.dump({"DAPI": {"lo": 200, "hi": 20000}, marker: {"lo": 200, "hi": 20000}}, fh)

print("--- 00: no record, no change ---")
plain = rows()
out = MF.apply_splits(plain, STUDY.out_root)
chk("same list back", out is plain)
chk("no split columns", any("split_of" in r for r in out), False)

print("--- 01 on the uncut study ---")
write_manifest(rows())
chk("01 runs", run_01(), 0)
before_focus = read(OV.QC_CSV)
before_sat = read(OV.SAT_RAW_CSV)
other_bytes = open(png(OTHER), "rb").read()
w, h = Image.open(png(PARENT)).size
chk("parent overview written", (w, h) != (0, 0))

print("--- cut the parent across the middle ---")
SP.save(STUDY.out_root, {"version": 1, "cuts": {PARENT: {
    "line_overview_px": [[0, h / 2.0], [w, h / 2.0]], "overview_size": [w, h],
    "halves": [PARENT + "-1", PARENT + "-2"]}}})
cut_rows = MF.apply_splits(rows(), STUDY.out_root)
chk("00 puts the halves in the parent's place",
    [r["scene_uid"] for r in cut_rows], [PARENT + "-1", PARENT + "-2", OTHER])
chk("halves keep the parent's scene and order",
    {(r["scene_index"], r["section_order"]) for r in cut_rows[:2]}, {("0", "1")})
write_manifest(cut_rows)
chk("01 runs", run_01(), 0)

focus = read(OV.QC_CSV)
sat = read(OV.SAT_RAW_CSV)
chk("parent's focus row gone", PARENT in focus, False)
for part in (1, 2):
    u = f"{PARENT}-{part}"
    chk(f"{u} has a focus row", u in focus)
    if u in focus:
        want = dict(before_focus[PARENT], scene_uid=u)
        got = {k: v for k, v in focus[u].items() if k in want}
        chk(f"{u} focus row is the parent's", got, want)
    chk(f"{u} has a saturation row", u in sat)
    if u in sat:
        chk(f"{u} saturation numbers are the parent's",
            sat[u]["saturated_fraction_raw"], before_sat[PARENT]["saturated_fraction_raw"])
chk("the other scene's row is untouched", focus.get(OTHER), before_focus[OTHER])
chk("the other scene's PNG is untouched", open(png(OTHER), "rb").read(), other_bytes)

for part in (1, 2):
    u = f"{PARENT}-{part}"
    for kind in ("DAPI", "MARK", "RGB"):
        chk(f"{u}_{kind} exists", os.path.exists(png(u, kind)))
    a = np.asarray(Image.open(png(u)))
    chk(f"{u} is the parent's size", a.shape[:2], (h, w))
    top, bottom = a[: h // 2 - 1], a[h // 2 + 1:]
    if part == 1:
        chk("half 1 keeps the upper section", int(top.max()) > 0)
        chk("half 1 blanks the lower one", int(bottom.max()), 0)
    else:
        chk("half 2 blanks the upper section", int(top.max()), 0)
        chk("half 2 keeps the lower one", int(bottom.max()) > 0)
    clip = os.path.join(OV.CENSOR_RAW_DIR, u + "_clipped.png")
    chk(f"{u} clipped mask written", os.path.exists(clip))
    if os.path.exists(clip):
        chk(f"{u} clipped mask at the parent's size",
            np.asarray(Image.open(clip)).shape[:2], (h, w))

print("--- the display-range sample does not see the cut ---")
lookup = {}
a = OV.display_sample(rows(), lookup)
b = OV.display_sample(cut_rows, lookup)
chk("same sections sampled", [r["scene_uid"] for r in a],
    [SP.parent_of(r["scene_uid"]) or r["scene_uid"] for r in b])

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
