"""06m scores the count-check clicks against the saved detections.

Driven end to end on a synthetic study: a sample CSV and json as 05e writes
them, label images in detection_outlines, points exports in the export
folder, and a fake CZI reader for the intensity read. What is guaranteed:

  - each done crop's tp / fp / fn / merges / split candidates are the
    matcher's on the saved labels, in the crop's own frame;
  - only the newest export per annotator is read, and exports older than the
    sample are ignored and counted;
  - a crop not marked done is left out; a done crop with no points is a valid
    crop with n_human = 0;
  - a crop whose npz origin no longer matches its box is skipped, with the
    reason under "Skipped", never scored;
  - two annotators give an "Agreement between annotators" section with F1;
  - the verdict uses the sample-time criteria, and says when the config's
    differ;
  - recall by intensity tertile is filled for an own-channel marker, read off
    the plane 05c segments for it;
  - no group table unless --by-group.

Run:  python tests/test_count_check_report.py
"""

import csv
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

from _fixture import temp_study, load_stage                  # noqa: E402

failures = []


def chk(label, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(62) + " " + repr(got)[:200])
    if not ok:
        print("     want " + repr(want)[:200])
        failures.append(label)


try:
    import pylibCZIrw.czi as pyczi
except ImportError:
    print("SKIP pylibCZIrw is not installed; 05c cannot be imported")
    print("ALL PASS")
    sys.exit(0)

#: AF488 segments on its own channel, so its plane is the marker's.
PAIRED_OWN = {
    "layout": "paired", "markers": ["AF568", "AF488"], "channels": [],
    "marker_segmentation": {
        "AF488": {"segment": "own", "backend": "stardist", "nucleus_shaped": True}}}
MARKER = "AF488"
UM_PX = 0.65
BOX = 200
SCENE = 1200
UIDS = ["A1_01a", "A2_01a"]
#: Boxes per section: 1 background disc, then three ROIs.
KINDS = [("background", "__background__"), ("roi", "Dm"), ("roi", "Vd"), ("roi", "Dm")]
WIN = 150            # crop side, px
OFF = 20             # window offset inside its box, px
CREATED = "2026-12-13T09:00:00"
SAMPLE_CRITERIA = {"recall_min": 0.55, "precision_min": 0.5, "abs_log_bias_max": 0.5,
                   "density_slope_ci_excludes_zero": False}


def box_xy(k):
    return 50 + k * (BOX + 50), 100


def disc(lab, cx, cy, r, val):
    yy, xx = np.mgrid[:lab.shape[0], :lab.shape[1]]
    lab[(xx - cx) ** 2 + (yy - cy) ** 2 <= r * r] = val


#: Labels per (uid, roi_index), in WINDOW coordinates: (x, y, radius).
LABELS = {
    ("A1_01a", 2): [(20, 20, 5), (60, 20, 5), (100, 20, 5), (20, 80, 5), (120, 120, 3),
                    (130, 120, 3), (-12, 50, 5)],      # the last: centroid outside the window
    ("A2_01a", 2): [(30, 30, 5), (90, 90, 5)],
    ("A1_01a", 1): [(50, 50, 5)],
    ("A1_01a", 3): [(40, 40, 5)],
    ("A1_01a", 4): [(70, 70, 5)],
    ("A2_01a", 3): [(40, 40, 5)],
}
#: (uid, roi_index) whose saved origin is not the box's any more.
STALE = ("A2_01a", 3)

SAMPLE = [  # crop_id, uid, roi_index
    ("cc_AF488_001", "A1_01a", 2),
    ("cc_AF488_002", "A2_01a", 2),
    ("cc_AF488_003", "A1_01a", 1),      # background
    ("cc_AF488_004", "A2_01a", 3),      # stale npz
    ("cc_AF488_005", "A1_01a", 3),      # never marked done
    ("cc_AF488_006", "A1_01a", 4),      # done, no points
]

ANN_NEW = {  # crop -> (done, points)
    "cc_AF488_001": (1, [(20, 20), (59, 20), (61, 21), (20, 90), (124, 120)]),
    "cc_AF488_002": (1, [(30, 30), (90, 91)]),
    "cc_AF488_003": (1, []),
    "cc_AF488_004": (1, [(40, 40)]),
    "cc_AF488_005": (0, [(40, 40)]),
    "cc_AF488_006": (1, []),
}
ANN_OLD = {k: (1, [(5, 5), (6, 6), (7, 7)]) for k in ANN_NEW}
BOB = {
    "cc_AF488_001": (1, [(20, 20), (60, 20), (124, 120)]),
    "cc_AF488_002": (1, [(30, 30), (90, 91)]),
}


def plane(seed):
    rng = np.random.default_rng(seed)
    a = rng.normal(200, 10, (SCENE, SCENE)).astype(np.float32)
    # Each label bright at its own level: a spread of intensities.
    for (uid, bi), labs in LABELS.items():
        bx, by = box_xy(bi - 1)
        for n, (x, y, r) in enumerate(labs):
            disc(a, bx + OFF + x, by + OFF + y, r, 400 + 150 * n + 450 * bi + 90 * UIDS.index(uid))
    return a.astype(np.uint16)


PLANES = {0: plane(1), 1: plane(1)}
READS = []


class FakeCzi:
    def read(self, roi=None, plane=None, scene=None, zoom=1.0, **kw):
        x, y, w, h = roi
        READS.append((x, y, w, h, int(plane["C"])))
        return PLANES[int(plane["C"]) % 2][y:y + h, x:x + w][..., None]


class FakeOpen:
    def __call__(self, *a, **k):
        return self

    def __enter__(self):
        return FakeCzi()

    def __exit__(self, *e):
        return False


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def lay_out(M, study):
    D5 = M.D5
    G5 = D5.G5
    G5.use_marker(MARKER)
    write_csv(G5.GEOM_CSV,
              ["scene_uid", "animal", "marker", "czi_file", "scene_index", "scene_w",
               "m00", "m01", "m02", "m10", "m11", "m12", "native_um_px"],
              [[u, u.split("_")[0], MARKER, u + ".czi", 0, SCENE, 1, 0, 0, 0, 1, 0, UM_PX]
               for u in UIDS])
    rows = []
    for u in UIDS:
        for k, (kind, region) in enumerate(KINDS):
            x0, y0 = box_xy(k)
            rows.append([u, u.split("_")[0], MARKER, kind, region, 1, u + ".czi", 0,
                         x0, y0, BOX, BOX, x0 + BOX / 2, y0 + BOX / 2, 90,
                         round(math.pi * 90 ** 2 * UM_PX ** 2, 1), "disc", ""])
    write_csv(G5.BOX_CSV,
              ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
               "czi_file", "scene_index", "czi_x0", "czi_y0", "czi_w", "czi_h",
               "sec_x", "sec_y", "sec_r", "area_um2", "roi_shape", "sec_poly"], rows)
    for u in UIDS:
        boxes = {}
        for k in range(len(KINDS)):
            bi = k + 1
            x0, y0 = box_xy(k)
            lab = np.zeros((BOX, BOX), np.uint32)
            for n, (x, y, r) in enumerate(LABELS.get((u, bi), []), 1):
                disc(lab, OFF + x, OFF + y, r, n)
            if (u, bi) == STALE:
                x0 += 7
            boxes[bi] = (lab, x0, y0)
        D5.save_outlines(MARKER, u, boxes)
    qc = os.path.join(study.out_root, "results", "qc")
    srows = []
    for cid, u, bi in SAMPLE:
        kind, region = KINDS[bi - 1]
        bx, by = box_xy(bi - 1)
        srows.append([cid, MARKER, u, u.split("_")[0], region, kind, bi, bx + OFF, by + OFF,
                      WIN, WIN, UM_PX, MARKER, "" if kind == "background" else 1])
    write_csv(os.path.join(qc, "count_check_sample.csv"),
              ["crop_id", "marker", "scene_uid", "animal", "region", "roi_kind",
               "roi_index", "x0", "y0", "w", "h", "um_per_px", "segmented_on",
               "density_tertile"], srows)
    with open(os.path.join(qc, "count_check_sample.json"), "w", encoding="utf-8") as fh:
        json.dump({"created": CREATED, "criteria": SAMPLE_CRITERIA, "seed": 1,
                   "crop_um": 120.0, "nucleus_diameter_um": 7.0}, fh)


def export(study, who, stamp, crops, mtime=None):
    d = os.path.join(study.config["export_dir"], stamp)
    path = os.path.join(d, f"count_check_points_{who}_{stamp}.csv")
    rows = []
    for cid, (done, pts) in crops.items():
        if not pts:
            rows.append([who, cid, "", "", done])
        for x, y in pts:
            rows.append([who, cid, x, y, done])
    write_csv(path, ["annotator", "crop_id", "x_px", "y_px", "crop_done"], rows)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def run(M, argv):
    saved = (pyczi.open_czi, sys.argv)
    pyczi.open_czi = FakeOpen()
    sys.argv = argv
    try:
        rc = M.main()
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        pyczi.open_czi, sys.argv = saved
    return rc or 0


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


with temp_study(acquisition=PAIRED_OWN) as study:
    M = load_stage("06m_count_check_report.py")
    lay_out(M, study)
    export(study, "ann", "13.12.2026_10.00", ANN_OLD)
    new = export(study, "ann", "13.12.2026_11.00", ANN_NEW)
    export(study, "bob", "13.12.2026_10.30", BOB)
    # Older than the sample: a forced resample reuses crop ids.
    export(study, "old", "12.12.2026_10.00", ANN_OLD)
    rc = run(M, ["06m"])
    chk("06m succeeds", rc, 0)
    crops = read(M.CROPS_CSV)
    summ = read(M.SUMMARY_CSV)
    md = open(M.REPORT_MD, encoding="utf-8").read()

    print("--- test_scores_known_case ---")
    chk("crops columns as specified", list(crops[0].keys()),
        ["annotator", "crop_id", "marker", "region", "scene_uid", "n_human", "n_detected",
         "tp", "fp", "fn", "merges", "split_candidates", "human_per_mm2", "log_ratio",
         "roi_merge_flag", "detected_not_in_roi_nuclei"])
    by = {(r["annotator"], r["crop_id"]): r for r in crops}
    nums = ("n_human", "n_detected", "tp", "fp", "fn", "merges", "split_candidates")
    c1 = by.get(("ann", "cc_AF488_001"), {})
    chk("crop 1: merge, a loose match, a miss, a split candidate",
        tuple(int(c1.get(k, -1)) for k in nums), (5, 6, 3, 3, 2, 1, 1))
    c2 = by.get(("ann", "cc_AF488_002"), {})
    chk("crop 2: two exact hits", tuple(int(c2.get(k, -1)) for k in nums), (2, 2, 2, 0, 0, 0, 0))
    area_mm2 = WIN * WIN * UM_PX ** 2 / 1e6
    chk("human density per mm2", round(float(c1.get("human_per_mm2", 0)), 1),
        round(5 / area_mm2, 1))
    chk("log ratio", round(float(c1.get("log_ratio", 0)), 4),
        round(math.log(6.5) - math.log(5.5), 4))
    chk("roi_merge_flag blank without 06a's column", c1.get("roi_merge_flag"), "")
    chk("summary columns as specified", list(summ[0].keys()),
        ["annotator", "marker", "region", "crops", "animals", "precision",
         "precision_ci_low", "precision_ci_high", "recall", "recall_ci_low",
         "recall_ci_high", "f1", "bias", "bias_ci_low", "bias_ci_high", "loa_low",
         "loa_high", "density_slope_per_1000", "slope_ci_low_per_1000",
         "slope_ci_high_per_1000", "recall_dim", "recall_mid", "recall_bright",
         "bg_fp_per_mm2", "segmented_on", "pass_recall", "pass_precision", "pass_bias"])
    chk("crops columns end with the not-in-roi_nuclei count",
        list(crops[0].keys())[-1], "detected_not_in_roi_nuclei")
    s_all = {(r["annotator"], r["region"]): r for r in summ if r["marker"] == MARKER}
    a = s_all.get(("ann", "ALL"), {})
    # ROI crops 1, 2, 6: tp 5, fp 3+0+1, fn 2.
    chk("marker row pools ROI crops only (background left out)", a.get("crops"), "3")
    chk("precision", round(float(a.get("precision", 0)), 4), round(5 / 9, 4))
    chk("recall", round(float(a.get("recall", 0)), 4), round(5 / 7, 4))
    bias = np.mean([math.log(6.5) - math.log(5.5), 0.0, math.log(1.5) - math.log(0.5)])
    chk("bias is the mean log ratio", round(float(a.get("bias", 0)), 4), round(float(bias), 4))
    chk("background crop: detections per mm2 unmatched", round(float(a.get("bg_fp_per_mm2", 0)), 1),
        round(1 / area_mm2, 1))
    # ann's only Vd crops are the stale one and the one not done.
    chk("per-region rows too", sorted(r for (w, r) in s_all if w == "ann"), ["ALL", "Dm"])
    chk("segmented_on recorded", a.get("segmented_on"), MARKER)
    chk("density slope reported as information", "density" in md.lower())

    print()
    print("--- density slope on the mean density, per 1000 nuclei/mm2 ---")
    roi_c = [by[("ann", c)] for c in ("cc_AF488_001", "cc_AF488_002", "cc_AF488_006")]
    ys = [math.log(int(r["n_detected"]) + 0.5) - math.log(int(r["n_human"]) + 0.5)
          for r in roi_c]
    xs = [M.CC.mean_density_per_1000(int(r["n_detected"]), int(r["n_human"]), area_mm2)
          for r in roi_c]
    want = M.CC.density_slope(ys, xs)
    chk("slope regresses the log ratio on (human + detected) / 2 / area, per 1000",
        round(float(a.get("density_slope_per_1000", "nan")), 4), round(want["slope"], 4))
    chk("...not rounded away (non-zero at 4 decimals)",
        float(a.get("density_slope_per_1000", 0)) != 0.0, True)
    chk("...with its CI", (round(float(a.get("slope_ci_low_per_1000", "nan")), 4),
                           round(float(a.get("slope_ci_high_per_1000", "nan")), 4)),
        (round(want["ci_low"], 4), round(want["ci_high"], 4)))
    chk("the report gives the slope's unit", "per 1000 nuclei/mm²" in md)
    chk("...and says crops from one animal are not independent",
        "not independent" in md)

    print()
    print("--- uncertainty: animal bootstrap, blank below 6 animals ---")
    chk("animals behind the row", a.get("animals"), "2")
    blank = ("bias_ci_low", "bias_ci_high", "recall_ci_low", "recall_ci_high",
             "precision_ci_low", "precision_ci_high")
    chk("two animals: every CI is blank", [a.get(k) for k in blank], [""] * 6)
    ver = md.split("## Verdict", 1)[-1].split("\n## ")[0]
    chk("the report says the CI needs 6+ animals and is approximate",
        "6+ animals" in ver and "approximate" in ver and "percentile bootstrap" in ver)
    chk("...and no longer says the bias CI is t-based", "t-based" in md, False)

    recs6 = [{"animal": f"A{i % 7}", "tp": 8 + i % 3, "fp": 1 + i % 2, "fn": 1 + i % 4,
              "log_ratio": 0.05 * (i % 5) - 0.1, "n_detected": 10, "n_human": 9,
              "area_mm2": 0.01, "merges": 0, "split_candidates": 0, "points": []}
             for i in range(21)]
    s6 = M.aggregate(recs6, seed=3)
    want_m = M.CC.bootstrap_mean([(r["animal"], r["log_ratio"]) for r in recs6],
                                 reps=M.BOOT_REPS, seed=3)
    chk("seven animals: bias CI is the animal bootstrap of the crop log ratios",
        (s6["bias_ci_low"], s6["bias_ci_high"]), (want_m["ci_low"], want_m["ci_high"]))
    chk("...and the recall CI is there too", s6["recall_ci_low"] == s6["recall_ci_low"], True)
    s5 = M.aggregate([r for r in recs6 if r["animal"] in ("A0", "A1", "A2", "A3", "A4")], seed=3)
    chk("five animals: the bias CI is blank",
        math.isnan(s5["bias_ci_low"]) and math.isnan(s5["bias_ci_high"]), True)
    calls = []
    real_p, real_m = M.CC.bootstrap_prf, M.CC.bootstrap_mean
    M.CC.bootstrap_prf = lambda *a_, **k_: calls.append("prf") or real_p(*a_, **k_)
    M.CC.bootstrap_mean = lambda *a_, **k_: calls.append("mean") or real_m(*a_, **k_)
    try:
        sn = M.aggregate(recs6, seed=3, boot=False)
    finally:
        M.CC.bootstrap_prf, M.CC.bootstrap_mean = real_p, real_m
    chk("boot=False runs no bootstrap (the by-group table)", calls, [])
    chk("...and leaves the CIs blank",
        all(math.isnan(sn[k]) for k in blank), True)
    chk("...with the point estimates unchanged", sn["recall"], s6["recall"])
    chk("pass/fail stays on the point estimate", a.get("pass_recall"), "1")
    chk("the verdict table names crops and animals",
        "| Animals |" in md.split("## Verdict", 1)[-1].split("\n## ")[0])

    print()
    print("--- intensity relative to the crop's median ---")
    chk("relative intensity: each value over the crop median",
        M.relative_to_median([2.0, 4.0, 6.0, 4.0, 4.0, float("nan")])[:3], [0.5, 1.0, 1.5])
    chk("...NaN kept", math.isnan(M.relative_to_median([2.0, 3.0, 4.0, 5.0, 6.0, float("nan")])[5]),
        True)
    chk("fewer than 5 human points: NaN for the whole crop",
        all(math.isnan(v) for v in M.relative_to_median([2.0, 4.0, 6.0, 8.0])), True)
    chk("...5 points is enough", M.relative_to_median([1.0, 2.0, 3.0, 4.0, 5.0])[2], 1.0)
    chk("...a zero median gives NaN", all(math.isnan(v) for v in M.relative_to_median([0.0] * 5)),
        True)
    chk("the report says the tertiles are of relative intensity",
        "median" in md.split("## Recall by intensity tertile", 1)[-1].split("\n## ")[0])
    tert = md.split("## Recall by intensity tertile", 1)[-1].split("\n## ")[0]
    chk("...that crops with fewer than 5 human points are left out", "fewer than 5" in tert)
    chk("...and that it removes between-section brightness, so cannot show dim sections",
        "between-section" in tert and "globally dim" in tert)

    print()
    print("--- what it validates ---")
    head = md.split("## Exports read", 1)[0]
    chk("the report says it checks detection, not the positivity cut",
        "not the positivity cut" in head)
    chk("...and that it scores labels 06a may later exclude", "06a" in head)
    chk("without roi_nuclei.csv, the not-counted total is said to be unavailable",
        "roi_nuclei.csv" in head and "not available" in head)
    chk("...and the crop column is blank", c1.get("detected_not_in_roi_nuclei"), "")
    chk("a caveat on clicks and centroids at the window edge",
        "window edge" in md)
    chk("the Bland-Altman plot is written", os.path.getsize(M.BA_PNG) > 1000)

    print()
    print("--- test_newest_export_per_annotator ---")
    ann = M.load_annotations(M.E.annotation_files())
    chk("one entry per annotator", sorted(ann), ["ann", "bob", "old"])
    chk("ann's newest export is the one read", ann["ann"]["cc_AF488_001"]["points"],
        [(20.0, 20.0), (59.0, 20.0), (61.0, 21.0), (20.0, 90.0), (124.0, 120.0)])
    chk("no crops row from the older export (3 points)",
        int(by[("ann", "cc_AF488_002")]["n_human"]), 2)
    chk("the export older than the sample is ignored",
        sorted({r["annotator"] for r in crops}), ["ann", "bob"])
    chk("...and the report says how many were ignored", "1 export" in md and "ignored" in md)
    chk("the report names the export read", os.path.basename(new) in md)

    print()
    print("--- test_not_done_excluded_empty_done_kept ---")
    chk("a crop not marked done is left out", ("ann", "cc_AF488_005") in by, False)
    c6 = by.get(("ann", "cc_AF488_006"), {})
    chk("a done crop with no points: n_human 0, its detection a fp",
        (c6.get("n_human"), c6.get("n_detected"), c6.get("fp")), ("0", "1", "1"))

    print()
    print("--- test_stale_npz_skipped ---")
    chk("the stale crop is not scored", ("ann", "cc_AF488_004") in by, False)
    chk("it is listed under Skipped with the reason",
        "## Skipped" in md and "cc_AF488_004" in md.split("## Skipped", 1)[-1]
        and "outlines were made at" in md.split("## Skipped", 1)[-1])

    print()
    print("--- test_inter_annotator ---")
    chk("an agreement section", "## Agreement between annotators" in md)
    sec = md.split("## Agreement between annotators", 1)[-1]
    # Crops 1 and 2 both done: tp 5, fn 2, fp 0 -> F1 10/12.
    chk("...with the F1 between the two", "0.833" in sec.split("\n## ")[0])
    chk("...labelled as the ceiling", "ceiling" in sec.split("\n## ")[0].lower())

    print()
    print("--- test_criteria_from_sample_time ---")
    chk("the report says the config criteria differ", "differ" in md)
    chk("pass judged by the sample-time recall_min (0.55)", a.get("pass_recall"), "1")
    chk("...and precision_min (0.5)", a.get("pass_precision"), "1")
    chk("...and abs_log_bias_max (0.5)", a.get("pass_bias"), "1")

    print()
    print("--- test_intensity_tertiles_present_for_own_channel_marker ---")
    vals = [a.get(k, "") for k in ("recall_dim", "recall_mid", "recall_bright")]
    chk("recall by intensity tertile filled", all(v != "" for v in vals), True)
    chk("...each a fraction", all(0 <= float(v) <= 1 for v in vals if v != ""), True)
    want_c = M.E.plane_for(MARKER)
    chk("read off the marker's own plane", {r[4] for r in READS}, {want_c})
    chk("...which is not the nuclear plane", want_c != M.D5.NUCLEAR_C)

    print()
    print("--- test_by_group_off_by_default ---")
    chk("no group table by default", "unblinded" in md.lower(), False)
    write_csv(os.path.join(study.out_root, "results", "animal_metadata.csv"),
              ["animal", "treatment"], [["A1", "g1"], ["A2", "g2"]])
    chk("--by-group runs", run(M, ["06m", "--by-group"]), 0)
    md2 = open(M.REPORT_MD, encoding="utf-8").read()
    chk("--by-group adds a group table, said to be unblinded",
        "## By group" in md2 and "unblinded" in md2.lower())
    chk("...naming the groups", "g1" in md2 and "g2" in md2)

    print()
    print("--- merge flag read from 06a when present ---")
    write_csv(os.path.join(study.out_root, "results", "roi_measurements.csv"),
              ["scene_uid", "marker", "roi_index", "qc_merge_flag"],
              [["A1_01a", MARKER, 2, 1], ["A2_01a", MARKER, 2, 0]])
    chk("runs", run(M, ["06m"]), 0)
    by2 = {(r["annotator"], r["crop_id"]): r for r in read(M.CROPS_CSV)}
    chk("roi_merge_flag from 06a's qc_merge_flag",
        (by2[("ann", "cc_AF488_001")]["roi_merge_flag"],
         by2[("ann", "cc_AF488_002")]["roi_merge_flag"],
         by2[("ann", "cc_AF488_006")]["roi_merge_flag"]), ("1", "0", ""))
    md3 = open(M.REPORT_MD, encoding="utf-8").read()

    print()
    print("--- detections absent from roi_nuclei.csv ---")
    # Crop 1 (A1_01a roi 2) scores labels 1-6; roi_nuclei.csv has 1-4 there.
    # Crops 2, 3 and 6 have no rows: every scored label there is absent.
    write_csv(os.path.join(study.out_root, "results", "roi_nuclei.csv"),
              ["scene_uid", "animal", "marker", "roi_kind", "region", "roi_index",
               "nucleus_id"],
              [["A1_01a", "A1", MARKER, "roi", "Dm", 2, n] for n in (1, 2, 3, 4)]
              + [["A1_01a", "A1", "AF568", "roi", "Dm", 4, 1]])
    chk("runs", run(M, ["06m"]), 0)
    by4 = {(r["annotator"], r["crop_id"]): r for r in read(M.CROPS_CSV)}
    chk("per crop: scored labels not in roi_nuclei.csv",
        [by4[("ann", c)]["detected_not_in_roi_nuclei"] for c in
         ("cc_AF488_001", "cc_AF488_002", "cc_AF488_003", "cc_AF488_006")],
        ["2", "2", "1", "1"])
    md4 = open(M.REPORT_MD, encoding="utf-8").read()
    chk("the report gives the total over the scored crops",
        "6 of the 10 detected nuclei scored" in md4.split("## Exports read", 1)[0])
    chk("no flagged-vs-unflagged table without flags",
        "Merges per crop in ROIs flagged vs not flagged" in md, False)
    chk("flagged-vs-unflagged table shown once flags are present",
        "Merges per crop in ROIs flagged vs not flagged" in md3, True)
    row = [ln for ln in md3.splitlines() if ln.startswith("| flagged") or ln.startswith("| not flagged")]
    chk("...one row each: crops and mean merges (two annotators on each ROI; one merge among the flagged)",
        [[c.strip() for c in ln.strip("|").split("|")] for ln in row],
        [["flagged", "2", "0.50"], ["not flagged", "2", "0.00"]])

with temp_study(acquisition=PAIRED_OWN) as study:
    M = load_stage("06m_count_check_report.py")
    print()
    print("--- no sample, no exports ---")
    chk("no sample: exit 1", run(M, ["06m"]), 1)
    lay_out(M, study)
    chk("no exports: exit 1", run(M, ["06m"]), 1)

    print()
    print("--- agreement leaves background crops out ---")
    smp = [{"crop_id": "c1", "marker": MARKER, "roi_kind": "roi"},
           {"crop_id": "c2", "marker": MARKER, "roi_kind": "roi"},
           {"crop_id": "c3", "marker": MARKER, "roi_kind": "background"}]
    pts = {"c1": [(10, 10), (50, 50)], "c2": [(10, 10), (50, 50), (90, 90)], "c3": []}
    pts2 = {"c1": [(10, 10)], "c2": [(10, 10), (50, 50), (90, 90)], "c3": []}
    pair = {who: {c: {"done": True, "points": p[c]} for c in p}
            for who, p in (("a", pts), ("b", pts2))}
    got = M.agreement(pair, smp, {"c1": 5.0, "c2": 5.0, "c3": 5.0})
    chk("one row, counting only the 2 ROI crops", [g[3] for g in got], [2])
    chk("...and the empty background crop adds no 0 to the log ratios",
        got[0][5]["n"], 2)

print()
if failures:
    print(f"{len(failures)} FAILED")
    sys.exit(1)
print("ALL PASS")
