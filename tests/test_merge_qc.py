"""The merged-nuclei flag: ls_merge_qc's arithmetic and 06a's two trailing
columns (qc_merge_frac, qc_merge_flag). IDs are made up.

Run:  python tests/test_merge_qc.py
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
import ls_merge_qc as MQ                                     # noqa: E402

fails = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        fails.append(label)


def nuc(i, area):
    return {"nucleus_id": i, "area_um2": area}


# ---- the arithmetic -----------------------------------------------------------
rows = [{"marker": "Mk", "area_um2": a, "censored": 0, "nucleus_shaped": "1"}
        for a in (40, 50, 60)]
rows += [{"marker": "Mk", "area_um2": 9999, "censored": 1, "nucleus_shaped": "1"},
         {"marker": "Mk", "area_um2": 9999, "censored": 0, "nucleus_shaped": "0"},
         {"marker": "Other", "area_um2": 7, "censored": 0}]
med = MQ.marker_median_area(rows)
chk("median over nucleus-shaped, uncensored rows", med["Mk"], 50.0)
chk("absent nucleus_shaped reads as nuclear", med["Other"], 7.0)

fr = MQ.roi_merge_fraction([nuc(1, 50), nuc(2, 50), nuc(3, 60), nuc(4, 120.5)],
                           50.0, None, 2.0, 0.85)
chk("test_fraction_area_only: 1 of 4 above 2x median", fr, 0.25)
chk("exactly 2x median is not above", MQ.roi_merge_fraction(
    [nuc(1, 100.0)], 50.0, None, 2.0, 0.85), 0.0)

fr = MQ.roi_merge_fraction([nuc(1, 50), nuc(2, 50), nuc(3, 50), nuc(4, 50)],
                           50.0, {4: 0.5, 1: 0.95}, 2.0, 0.85)
chk("test_fraction_with_solidity: low solidity counts at normal area", fr, 0.25)
chk("a large nucleus counts whatever its solidity (either test is enough)",
    MQ.roi_merge_fraction([nuc(1, 500)], 50.0, {1: 0.97}, 2.0, 0.85), 1.0)
chk("a large nucleus with no solidity row falls back to area",
    MQ.roi_merge_fraction([nuc(1, 500)], 50.0, {2: 0.1}, 2.0, 0.85), 1.0)
chk("no nuclei: None", MQ.roi_merge_fraction([], 50.0, None, 2.0, 0.85), None)
chk("no median: None", MQ.roi_merge_fraction([nuc(1, 5)], None, None, 2.0, 0.85), None)

chk("test_flag_threshold: 0.15 is not flagged", MQ.merge_flag(0.15, 0.15), "0")
chk("...0.16 is flagged", MQ.merge_flag(0.16, 0.15), "1")
chk("...None is blank", MQ.merge_flag(None, 0.15), "")

cols = MQ.merge_columns([nuc(1, 50), nuc(2, 50), nuc(3, 500)], 50.0, None,
                        2.0, 0.85, 0.15, True)
chk("merge_columns formatted", cols, {"qc_merge_frac": "0.3333", "qc_merge_flag": "1"})
chk("test_disabled_blank", MQ.merge_columns([nuc(1, 500)], 50.0, None, 2.0, 0.85, 0.15, False),
    {"qc_merge_frac": "", "qc_merge_flag": ""})
chk("no nuclei blank", MQ.merge_columns([], 50.0, None, 2.0, 0.85, 0.15, True),
    {"qc_merge_frac": "", "qc_merge_flag": ""})

# ---- 06a --------------------------------------------------------------------
NUC = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
       "roi_index", "nucleus_id", "czi_x", "czi_y", "sec_x", "sec_y",
       "area_um2", "equiv_diam_um", "dapi_mean", "marker_mean",
       "marker_median", "marker_p90", "censored", "artifact"]
BOX = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
       "sec_x", "sec_y", "sec_r", "czi_file", "scene_index", "czi_cx",
       "czi_cy", "czi_x0", "czi_y0", "czi_w", "czi_h", "axis_a_um", "axis_b_um"]
FEAT = ["scene_uid", "marker", "roi_index", "nucleus_id", "roundness", "solidity"]


def wcsv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


# roi 1: 4 nuclei, one huge (merge); roi 2: all normal; roi 3: background disc.
AREAS = {1: (50, 50, 50, 400), 2: (50, 50, 50, 50), 3: (50, 50, 50, 50, 50)}


def run(feats=None, enabled=True):
    tmp = tempfile.mkdtemp(prefix="lsmq_")
    discs = [("roi", "Dl"), ("roi", "Vd"), ("background", "__background__")]
    boxes, nuc_rows, nid = [], [], 0
    for i, (kind, reg) in enumerate(discs, 1):
        boxes.append({"scene_uid": "A1_01a-s0", "animal": "A1", "marker": "Mk",
                      "roi_kind": kind, "region": reg, "seed_n": "1", "sec_x": 128,
                      "sec_y": 128, "sec_r": 20, "czi_file": "x.czi", "scene_index": 0,
                      "czi_cx": 0, "czi_cy": 0, "czi_x0": 0, "czi_y0": 0, "czi_w": 100,
                      "czi_h": 100, "axis_a_um": 1000.0, "axis_b_um": 1000.0})
        for a in AREAS[i]:
            nid += 1
            v = 100.0 + nid
            nuc_rows.append({"scene_uid": "A1_01a-s0", "animal": "A1", "marker": "Mk",
                             "roi_kind": kind, "region": reg, "seed_n": "1", "roi_index": i,
                             "nucleus_id": nid, "czi_x": 0, "czi_y": 0, "sec_x": 128,
                             "sec_y": 128, "area_um2": a, "equiv_diam_um": 10.0,
                             "dapi_mean": 1000, "marker_mean": v, "marker_median": v,
                             "marker_p90": v, "censored": 0, "artifact": 0})
    npath, bpath = os.path.join(tmp, "roi_nuclei.csv"), os.path.join(tmp, "roi_boxes.csv")
    wcsv(npath, NUC, nuc_rows)
    wcsv(bpath, BOX, boxes)
    fpath = os.path.join(tmp, "nucleus_features.csv")
    if feats is not None:
        wcsv(fpath, FEAT, feats(nuc_rows))
    keep = (A6.NUCLEI_CSV, A6.MEAS_CSV, A6.SPEC_CSV, G5.all_boxes, A6.QC_CSV,
            A6.FEATURES_CSV, A6.CONFIG.get("qc", {}).get("merge") if False else None)
    A6.NUCLEI_CSV, A6.MEAS_CSV = npath, os.path.join(tmp, "roi_measurements.csv")
    A6.SPEC_CSV = os.path.join(tmp, "detector_specificity.csv")
    A6.QC_CSV = os.path.join(tmp, "none.csv")
    A6.FEATURES_CSV = fpath
    A6.MERGE_ENABLED = enabled
    G5.all_boxes = lambda: G5.load_csv(bpath)
    try:
        rc = A6.main()
        return rc, G5.load_csv(A6.MEAS_CSV)
    finally:
        A6.NUCLEI_CSV, A6.MEAS_CSV, A6.SPEC_CSV, G5.all_boxes, A6.QC_CSV = keep[:5]
        A6.FEATURES_CSV = keep[5]
        A6.MERGE_ENABLED = True


rc, on = run()
chk("06a runs", rc, 0)
chk("test_06a_columns_trailing: new columns last",
    list(on[0].keys())[-2:], ["qc_merge_frac", "qc_merge_flag"])
rc, off = run(enabled=False)
chk("disabled: both columns blank on every row",
    {(r["qc_merge_frac"], r["qc_merge_flag"]) for r in off}, {("", "")})
chk("old columns identical in order and values, enabled vs disabled",
    [{k: v for k, v in r.items() if not k.startswith("qc_merge")} for r in on],
    [{k: v for k, v in r.items() if not k.startswith("qc_merge")} for r in off])
chk("old column order unchanged",
    [k for k in on[0] if not k.startswith("qc_merge")][-1], "n_censored")
chk("roi 1: 1 of 4 above 2x median (area only, no features file)",
    (on[0]["qc_merge_frac"], on[0]["qc_merge_flag"]), ("0.25", "1"))
chk("roi 2: none merged", (on[1]["qc_merge_frac"], on[1]["qc_merge_flag"]), ("0.0", "0"))
chk("background disc: blank", (on[2]["qc_merge_frac"], on[2]["qc_merge_flag"]), ("", ""))

# with features: nucleus 5 (roi 2, normal area) has low solidity; nucleus 4 (huge) is solid
def feats(nrows):
    return [{"scene_uid": r["scene_uid"], "marker": r["marker"], "roi_index": r["roi_index"],
             "nucleus_id": r["nucleus_id"],
             "roundness": 0.9, "solidity": 0.5 if r["nucleus_id"] == 5 else 0.95}
            for r in nrows]


rc, wf = run(feats)
chk("with features: the huge nucleus still counts on area",
    (wf[0]["qc_merge_frac"], wf[0]["qc_merge_flag"]), ("0.25", "1"))
chk("...a low-solidity nucleus of normal area does",
    (wf[1]["qc_merge_frac"], wf[1]["qc_merge_flag"]), ("0.25", "1"))

if fails:
    print(f"\n{len(fails)} FAILED")
    sys.exit(1)
print("\nall passed")
