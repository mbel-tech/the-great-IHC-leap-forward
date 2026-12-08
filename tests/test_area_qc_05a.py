"""05a's part in the ROI area check: the join columns appended to roi_boxes
(plate_id, side, part, roi_n, plate_interpolated), and the per-section area
factor (um^2 per curator grid unit^2) the curator's live warning uses.

Uses the same stand-ins for reformat and the CZI as tests/test_roi_geometry.py.
Every ID is made up.

Run:  python tests/test_area_qc_05a.py
"""

import csv
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import temp_study, load_stage                  # noqa: E402

fails = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        fails.append(label)


def close(label, got, want, tol):
    chk(label, abs(float(got) - float(want)) <= tol, True)


def wcsv(path, rows, cols):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)


# Non-square overview and a crop, so the factor is not trivially 1.
REP = {"src_w": 1200, "src_h": 800, "work_size": 400, "angle": 0.0,
       "flip": False, "rot_w": 400, "rot_h": 400, "x0": 20, "y0": 40,
       "crop_w": 300, "crop_h": 300, "side": 300, "ox": 0, "oy": 0,
       "grid": 256}


def fake_reformat(src, report=None, **kw):
    if report is not None:
        report.update(REP)
    return np.zeros((256, 256), np.uint8)


OLD_COLS = ["scene_uid", "marker", "roi_kind", "region", "seed_n",
            "sec_x", "sec_y", "sec_r", "sec_poly"]
NEW_COLS = ["plate_id", "roi_shape", "part", "roi_n", "side"]

with temp_study(acquisition={"layout": "paired", "markers": ["Mk1", "Mk2"]}) as ST:
    P5 = load_stage("05a_roi_geometry.py", name="lsstage_05a_areaqc")
    U = "F01_1a-s0"
    wcsv(P5.FOCUS_CSV, [{"scene_uid": U, "animal": "F01", "marker_channel": "Mk1",
                          "um_px": "5.2"}], ["scene_uid", "animal", "marker_channel", "um_px"])
    wcsv(P5.MANIFEST_CSV, [{"scene_uid": U, "file": "F01_1a.czi", "scene_index": "0"}],
         ["scene_uid", "file", "scene_index"])
    wcsv(P5.RF.marker_paths("Mk1")["index"],
         [{"id": U, "kind": "section", "angle": "0", "manual_rotation": "0",
           "manual_flip": "0"}], ["id", "kind", "angle", "manual_rotation", "manual_flip"])
    d = os.path.join(P5.OVERVIEW_DIR, "F01", "Mk1")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, U + "_DAPI.png"), "wb").close()

    rows = [
        {"scene_uid": U, "marker": "Mk1", "roi_kind": "roi", "region": "R1",
         "seed_n": "1", "sec_x": "128", "sec_y": "128", "sec_r": "10", "sec_poly": "",
         "plate_id": "plate_010", "roi_shape": "disc", "part": "", "roi_n": "1", "side": ""},
        {"scene_uid": U, "marker": "Mk1", "roi_kind": "roi", "region": "R2",
         "seed_n": "", "sec_x": "60", "sec_y": "60", "sec_r": "",
         "sec_poly": "50 50;70 50;70 70;50 70",
         "plate_id": "plate_010", "roi_shape": "polygon", "part": "2", "roi_n": "2",
         "side": "left"},
    ]
    new_csv = os.path.join(ST.root, "roi_regions_new.csv")
    old_csv = os.path.join(ST.root, "roi_regions_old.csv")
    wcsv(new_csv, rows, OLD_COLS + NEW_COLS)
    wcsv(old_csv, [{k: r[k] for k in OLD_COLS} for r in rows], OLD_COLS)
    plates_csv = os.path.join(ST.root, "roi_plates.csv")
    wcsv(plates_csv, [{"scene_uid": U, "marker": "Mk1", "plate_id": "plate_010",
                       "excluded": "0", "plate_interpolated": "1"}],
         ["scene_uid", "marker", "plate_id", "excluded", "plate_interpolated"])

    saved = (P5.RF.reformat, P5.scene_rects)
    try:
        P5.RF.reformat = fake_reformat
        P5.scene_rects = lambda path: {0: (100, 200, 1200 * 8, 800 * 8)}
        P5.use_marker("Mk1")
        geom, boxes, _sk = P5.build(new_csv, plates_csv=plates_csv,
                                    require_background=False)
        _g0, boxes_old, _sk0 = P5.build(old_csv, require_background=False)
        focus, man, index = P5.frame_tables()
        sr, why = P5.section_rep(U, focus, man, index)
    finally:
        P5.RF.reformat, P5.scene_rects = saved

    chk("two boxes", len(boxes), 2)
    _k = list(boxes_old[0].keys())
    old_keys = _k[:_k.index("sec_poly") + 1]      # what 05a wrote before this
    chk("old columns come first, unchanged order", list(boxes[0].keys())[:len(old_keys)], old_keys)
    chk("new columns appended",
        list(boxes[0].keys())[len(old_keys):],
        ["plate_id", "side", "part", "roi_n", "plate_interpolated"])
    for i in range(2):
        chk(f"box {i} old values identical",
            {k: boxes[i][k] for k in old_keys}, {k: boxes_old[i][k] for k in old_keys})
    chk("plate_id carried", boxes[1]["plate_id"], "plate_010")
    chk("side carried", boxes[1]["side"], "left")
    chk("part carried", boxes[1]["part"], "2")
    chk("roi_n carried", boxes[1]["roi_n"], "2")
    chk("plate_interpolated from plates", boxes[1]["plate_interpolated"], "1")
    chk("an old export leaves them blank", boxes_old[0].get("plate_id", ""), "")

    chk("section_rep finds the section", why, None)
    fac = P5.area_factor(sr["rep"], sr["um_px"])
    close("area_factor agrees with the written matrix",
          fac, P5.area_factor_from_geometry(geom[0]), fac * 1e-9)
    # A polygon's area in um^2 is its grid area times the factor (affine).
    close("polygon area = grid area x factor",
          float(boxes[1]["area_um2"]), 400.0 * fac, 400.0 * fac * 1e-3 + 0.1)
    close("disc area = pi r^2 x factor (128-gon)",
          float(boxes[0]["area_um2"]), math.pi * 100 * fac, math.pi * 100 * fac * 2e-3)

if fails:
    print(f"\n{len(fails)} FAILED")
    sys.exit(1)
print("\nall passed")
