"""06a's ROI area check columns (qc_area_flag, qc_area_ratio, qc_lr_flag),
read from 05d's results/qc/roi_area_qc.csv. Without that file 06a writes the
file it always did; with it, every row gets the three columns and nothing else
changes. IDs are made up.

Run:  python tests/test_area_qc_06a.py
"""

import csv
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage              # noqa: E402

STUDY = use_temp_study()
A6 = load_stage("06a_roi_dataset.py")
G5 = A6.G5

fails = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        fails.append(label)


NUC = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
       "roi_index", "nucleus_id", "czi_x", "czi_y", "sec_x", "sec_y",
       "area_um2", "equiv_diam_um", "dapi_mean", "marker_mean",
       "marker_median", "marker_p90", "censored", "artifact"]
BOX = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
       "sec_x", "sec_y", "sec_r", "czi_file", "scene_index", "czi_cx",
       "czi_cy", "czi_x0", "czi_y0", "czi_w", "czi_h", "axis_a_um", "axis_b_um"]
QCC = ["scene_uid", "marker", "roi_index", "region", "area_um2", "ratio", "flag",
       "lr_flag"]


def wcsv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def run(qc_rows):
    tmp = tempfile.mkdtemp(prefix="lsqc6a_")
    discs = [("roi", "Dl"), ("roi", "Vd"), ("background", "__background__")]
    boxes, nuc, nid = [], [], 0
    for i, (kind, reg) in enumerate(discs, 1):
        boxes.append({"scene_uid": "F01_1a-s0", "animal": "F01", "marker": "Mk",
                      "roi_kind": kind, "region": reg, "seed_n": "1", "sec_x": 128,
                      "sec_y": 128, "sec_r": 20, "czi_file": "x.czi", "scene_index": 0,
                      "czi_cx": 0, "czi_cy": 0, "czi_x0": 0, "czi_y0": 0, "czi_w": 100,
                      "czi_h": 100, "axis_a_um": 1000.0, "axis_b_um": 1000.0})
        for v in ((80.0, 90.0, 100.0, 110.0, 120.0) if kind == "background"
                  else (100.0, 200.0)):
            nid += 1
            nuc.append({"scene_uid": "F01_1a-s0", "animal": "F01", "marker": "Mk",
                        "roi_kind": kind, "region": reg, "seed_n": "1", "roi_index": i,
                        "nucleus_id": nid, "czi_x": 0, "czi_y": 0, "sec_x": 128,
                        "sec_y": 128, "area_um2": 50, "equiv_diam_um": 10.0,
                        "dapi_mean": 1000, "marker_mean": v, "marker_median": v,
                        "marker_p90": v, "censored": 0, "artifact": 0})
    npath, bpath = os.path.join(tmp, "roi_nuclei.csv"), os.path.join(tmp, "roi_boxes.csv")
    wcsv(npath, NUC, nuc)
    wcsv(bpath, BOX, boxes)
    qpath = os.path.join(tmp, "roi_area_qc.csv")
    if qc_rows is not None:
        wcsv(qpath, QCC, qc_rows)
    keep = (A6.NUCLEI_CSV, A6.MEAS_CSV, A6.SPEC_CSV, G5.all_boxes, A6.QC_CSV)
    A6.NUCLEI_CSV, A6.MEAS_CSV = npath, os.path.join(tmp, "roi_measurements.csv")
    A6.SPEC_CSV = os.path.join(tmp, "detector_specificity.csv")
    A6.QC_CSV = qpath
    G5.all_boxes = lambda: G5.load_csv(bpath)
    try:
        rc = A6.main()
        return rc, G5.load_csv(A6.MEAS_CSV)
    finally:
        A6.NUCLEI_CSV, A6.MEAS_CSV, A6.SPEC_CSV, G5.all_boxes, A6.QC_CSV = keep


AREA = round(3.141592653589793 * 1000.0 * 1000.0, 1)
rc, plain = run(None)
chk("without a QC file 06a runs", rc, 0)
# The merged-nuclei flag's two columns (test_merge_qc.py) are always last.
chk("...and writes no qc_area columns (the file it always wrote)",
    [k for k in plain[0] if k.startswith("qc_") and not k.startswith("qc_merge")], [])

rc, withqc = run([
    {"scene_uid": "F01_1a-s0", "marker": "Mk", "roi_index": 1, "region": "Dl",
     "area_um2": AREA, "ratio": 2.7, "flag": "check", "lr_flag": ""},
    # stale: 05a re-ran and roi 2 changed area since 05d - must not be attached
    {"scene_uid": "F01_1a-s0", "marker": "Mk", "roi_index": 2, "region": "Vd",
     "area_um2": 12.0, "ratio": 9.0, "flag": "strong", "lr_flag": "check"},
])
chk("with a QC file 06a runs", rc, 0)
chk("qc columns appended last",
    list(withqc[0].keys())[-5:-2], ["qc_area_flag", "qc_area_ratio", "qc_lr_flag"])
chk("every other column identical",
    [{k: v for k, v in r.items() if k not in ("qc_area_flag", "qc_area_ratio", "qc_lr_flag")}
     for r in withqc], plain)
chk("Dl carries its flag", (withqc[0]["region"], withqc[0]["qc_area_flag"],
                            withqc[0]["qc_area_ratio"]), ("Dl", "check", "2.7"))
chk("a stale QC row (area no longer matches) is not attached",
    (withqc[1]["qc_area_flag"], withqc[1]["qc_lr_flag"]), ("", ""))
chk("a background disc has blank qc columns", withqc[2]["qc_area_flag"], "")

if fails:
    print(f"\n{len(fails)} FAILED")
    sys.exit(1)
print("\nall passed")
