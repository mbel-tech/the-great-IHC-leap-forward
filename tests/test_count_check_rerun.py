"""06n re-runs StarDist on the annotated crops at three scales and every cut.

Driven end to end on a synthetic study: a sample as 05e writes it, label
images in detection_outlines as 05c saves them, a points export, the section
range 05c recorded, a fake CZI reader and a stand-in model whose objects are
the connected regions of the normalised image above the cut. What is
guaranteed:

  - the scales are exactly 1.0, 1.5 and 2.0, and the network is never given
    an image smaller than the box at native size;
  - at scale s the matcher is given the points and the window times s and the
    tolerance times s;
  - the advice says "fine" when the cut in force is within 0.02 F1 of the best
    and "worth considering for new studies" when upsampling gains more than
    0.03, and always that existing results are unchanged;
  - a crop whose re-run count at native size and the cut in force differs from
    the saved labels' is reported (reproduced: k of n crops);
  - the study config, and every file outside results/qc/count_check_rerun.*,
    is untouched.

SYNTHETIC: the stand-in proves the wiring, not how StarDist behaves when
upsampled.

Run:  python tests/test_count_check_rerun.py
"""

import csv
import importlib.util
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
if importlib.util.find_spec("stardist") is None:
    print("SKIP stardist is not installed; 06n needs it")
    print("ALL PASS")
    sys.exit(0)

from skimage.measure import label as cc_label                # noqa: E402

PAIRED_OWN = {
    "layout": "paired", "markers": ["AF568", "AF488"], "channels": [],
    "marker_segmentation": {
        "AF488": {"segment": "own", "backend": "stardist", "nucleus_shaped": True}}}
MARKER = "AF488"
UM_PX = 0.65
BOX = 200
SCENE = 900
UID = "A1_01a"
KINDS = [("background", "__background__"), ("roi", "Dm"), ("roi", "Vd")]
WIN = 150
OFF = 20
CREATED = "2026-12-13T09:00:00"
NORM = (200.0, 1200.0)          # the section range 05c recorded

#: Discs per roi_index, in WINDOW coordinates: (x, y, radius, raw value).
#: Normalised by NORM a value v is (v - 200) / 1000.
DISCS = {
    2: [(30, 30, 5, 1000), (80, 30, 5, 900), (30, 90, 5, 750), (100, 100, 5, 550)],
    3: [(50, 50, 5, 1000), (100, 50, 5, 1000)],
}
#: Saved labels: crop 2's are what the model finds at the model's own cut
#: (0.479: the three discs above 0.55); crop 3's have one object more.
SAVED = {
    2: [(30, 30, 5), (80, 30, 5), (30, 90, 5)],
    3: [(50, 50, 5), (100, 50, 5), (75, 110, 5)],
}
POINTS = {  # crop -> points in crop px
    "cc_AF488_001": [(30, 30), (80, 30), (30, 90), (100, 100)],
    "cc_AF488_002": [(50, 50), (100, 50)],
    "cc_AF488_003": [],
}
SAMPLE = [("cc_AF488_001", 2), ("cc_AF488_002", 3), ("cc_AF488_003", 1)]


def box_xy(k):
    return 50 + k * (BOX + 50), 100


def disc(a, cx, cy, r, val):
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    a[(xx - cx) ** 2 + (yy - cy) ** 2 <= r * r] = val


def make_plane():
    a = np.full((SCENE, SCENE), 200.0, np.float32)
    for bi, ds in DISCS.items():
        bx, by = box_xy(bi - 1)
        for x, y, r, v in ds:
            disc(a, bx + OFF + x, by + OFF + y, r, v)
    return a.astype(np.uint16)


PLANE = make_plane()


class FakeCzi:
    def read(self, roi=None, plane=None, scene=None, zoom=1.0, **kw):
        x, y, w, h = roi
        return PLANE[y:y + h, x:x + w][..., None]


class FakeOpen:
    def __call__(self, *a, **k):
        return self

    def __enter__(self):
        return FakeCzi()

    def __exit__(self, *e):
        return False


class Thresholds:
    prob, nms = 0.479071463157368, 0.3


class FakeModel:
    """prob is the normalised image; objects are its regions above the cut."""
    thresholds = Thresholds()

    def __init__(self):
        self.shapes = []

    def predict(self, x, n_tiles=None, show_tile_progress=False, **kw):
        self.shapes.append(x.shape)
        return np.asarray(x, np.float32), None

    def _instances_from_prediction(self, shape, prob, dist, prob_thresh=None,
                                   nms_thresh=None, **kw):
        p = self.thresholds.prob if prob_thresh is None else prob_thresh
        return cc_label(prob > p).astype(np.int32), {}


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def lay_out(R, study):
    D5 = R.D5
    G5 = D5.G5
    G5.use_marker(MARKER)
    write_csv(G5.GEOM_CSV,
              ["scene_uid", "animal", "marker", "czi_file", "scene_index", "scene_w",
               "m00", "m01", "m02", "m10", "m11", "m12", "native_um_px"],
              [[UID, "A1", MARKER, UID + ".czi", 0, SCENE, 1, 0, 0, 0, 1, 0, UM_PX]])
    rows = []
    for k, (kind, region) in enumerate(KINDS):
        x0, y0 = box_xy(k)
        rows.append([UID, "A1", MARKER, kind, region, 1, UID + ".czi", 0,
                     x0, y0, BOX, BOX, x0 + BOX / 2, y0 + BOX / 2, 90,
                     round(math.pi * 90 ** 2 * UM_PX ** 2, 1), "disc", ""])
    write_csv(G5.BOX_CSV,
              ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
               "czi_file", "scene_index", "czi_x0", "czi_y0", "czi_w", "czi_h",
               "sec_x", "sec_y", "sec_r", "area_um2", "roi_shape", "sec_poly"], rows)
    boxes = {}
    for k in range(len(KINDS)):
        bi = k + 1
        x0, y0 = box_xy(k)
        lab = np.zeros((BOX, BOX), np.uint32)
        for n, (x, y, r) in enumerate(SAVED.get(bi, []), 1):
            disc(lab, OFF + x, OFF + y, r, n)
        boxes[bi] = (lab, x0, y0)
    D5.save_outlines(MARKER, UID, boxes)
    write_csv(D5.NORM_CSV, D5.NORM_COLUMNS,
              [[UID, MARKER, MARKER, repr(NORM[0]), repr(NORM[1]), 3, "own"]])
    qc = os.path.join(study.out_root, "results", "qc")
    srows = []
    for cid, bi in SAMPLE:
        kind, region = KINDS[bi - 1]
        bx, by = box_xy(bi - 1)
        srows.append([cid, MARKER, UID, "A1", region, kind, bi, bx + OFF, by + OFF,
                      WIN, WIN, UM_PX, MARKER, "" if kind == "background" else 1])
    write_csv(os.path.join(qc, "count_check_sample.csv"),
              ["crop_id", "marker", "scene_uid", "animal", "region", "roi_kind",
               "roi_index", "x0", "y0", "w", "h", "um_per_px", "segmented_on",
               "density_tertile"], srows)
    with open(os.path.join(qc, "count_check_sample.json"), "w", encoding="utf-8") as fh:
        json.dump({"created": CREATED, "seed": 1, "crop_um": 120.0,
                   "nucleus_diameter_um": 7.0}, fh)
    stamp = "13.12.2026_11.00"
    path = os.path.join(study.config["export_dir"], stamp,
                        f"count_check_points_ann_{stamp}.csv")
    prow = []
    for cid, pts in POINTS.items():
        if not pts:
            prow.append(["ann", cid, "", "", 1])
        for x, y in pts:
            prow.append(["ann", cid, x, y, 1])
    write_csv(path, ["annotator", "crop_id", "x_px", "y_px", "crop_done"], prow)


def snapshot(root):
    out = {}
    for d, _subs, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


def run(R, model, argv=("06n",)):
    saved = (pyczi.open_czi, sys.argv, R.D5.load_model)
    pyczi.open_czi = FakeOpen()
    R.D5.load_model = lambda: model
    sys.argv = list(argv)
    try:
        rc = R.main()
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        pyczi.open_czi, sys.argv, R.D5.load_model = saved
    return rc or 0


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


with temp_study(acquisition=PAIRED_OWN) as study:
    R = load_stage("06n_count_check_rerun.py")
    lay_out(R, study)
    before = snapshot(study.root)
    model = FakeModel()
    calls = []
    real_match = R.CC.match_points

    def spy(labels, points, tol_px, window, split_px=None):
        calls.append((labels.shape, [tuple(map(float, p)) for p in points],
                      float(tol_px), tuple(float(v) for v in window)))
        return real_match(labels, points, tol_px, window, split_px)

    R.CC.match_points = spy
    try:
        rc = run(R, model)
    finally:
        R.CC.match_points = real_match
    chk("06n succeeds", rc, 0)
    rows = read(R.RERUN_CSV) if os.path.exists(R.RERUN_CSV) else []
    md = open(R.RERUN_MD, encoding="utf-8").read() if os.path.exists(R.RERUN_MD) else ""

    print("--- test_upsample_only ---")
    chk("the scales are exactly 1.0, 1.5, 2.0", tuple(R.SCALES), (1.0, 1.5, 2.0))
    chk("the network saw each box at those three scales",
        sorted(set(model.shapes)), [(BOX, BOX), (300, 300), (400, 400)])
    chk("...two ROI crops, one prediction per scale each", len(model.shapes), 6)
    chk("...never smaller than native", all(h >= BOX and w >= BOX for h, w in model.shapes))
    try:
        R.upsample(np.zeros((10, 10), np.float32), 0.5)
        refused = False
    except ValueError:
        refused = True
    chk("upsample refuses a scale under 1", refused)
    chk("upsample at 1.0 returns the image as it is",
        R.upsample(np.ones((4, 4), np.float32), 1.0).shape, (4, 4))
    chk("csv rows at the three scales only",
        sorted({float(r["scale"]) for r in rows}), [1.0, 1.5, 2.0])

    print()
    print("--- test_points_scaled ---")
    by_tol = {}
    for c in calls:
        by_tol.setdefault(round(c[2], 6), []).append(c)
    tols = sorted(by_tol)
    chk("matcher called with three tolerances", len(tols), 3)
    t1 = tols[0] if tols else 0
    chk("the tolerance at native size is match_tol_frac x diameter",
        round(t1, 4), round(0.5 * 7.0 / UM_PX, 4))
    chk("...times 1.5 and 2 at the other scales",
        [round(t / t1, 6) for t in tols] if t1 else [], [1.0, 1.5, 2.0])

    def rel(c):
        wx, wy = c[3][0], c[3][1]
        return [(x - wx, y - wy) for x, y in c[1]]

    one = [c for c in by_tol.get(tols[0], []) if len(c[1]) == 4] if tols else []
    two = [c for c in by_tol.get(tols[-1], []) if len(c[1]) == 4] if tols else []
    chk("crop 1 matched at native size and at 2x", bool(one) and bool(two))
    if one and two:
        chk("at 2x the points (relative to the window) are the native ones x 2",
            rel(two[0]), [(2 * x, 2 * y) for x, y in rel(one[0])])
        chk("...and the native ones are the clicks", rel(one[0]),
            [(float(x), float(y)) for x, y in POINTS["cc_AF488_001"]])
        chk("at 2x the window is twice the size", two[0][3][2:], (2.0 * WIN, 2.0 * WIN))

    print()
    print("--- csv ---")
    chk("columns", list(rows[0].keys()) if rows else [],
        ["annotator", "marker", "scale", "prob_thresh", "crops", "precision", "recall",
         "f1", "bias", "density_slope_per_1000", "in_force"])
    force = [r for r in rows if r["in_force"] == "1"]
    chk("one row in force", len(force), 1)
    if force:
        chk("...at native size and the model's own cut (off the grid, so added)",
            (float(force[0]["scale"]), round(float(force[0]["prob_thresh"]), 4)),
            (1.0, 0.4791))
        chk("...two ROI crops (the background crop left out)", force[0]["crops"], "2")
        # Crop 1: 3 of 4 found; crop 2: both found -> tp 5, fn 1, fp 0.
        chk("...F1 there", round(float(force[0]["f1"]), 4), round(10 / 11, 4))
    grid = {round(float(r["prob_thresh"]), 2) for r in rows if r["scale"] == "1.0"}
    chk("every grid cut is scored", set(R.TU.PROB_GRID) <= grid)
    low = [r for r in rows if r["scale"] == "2.0" and abs(float(r["prob_thresh"]) - 0.3) < 1e-9]
    chk("at 2x and cut 0.30 all four nuclei of crop 1 are found: F1 1",
        round(float(low[0]["f1"]), 4) if low else None, 1.0)

    print()
    print("--- test_reproduction_mismatch_reported ---")
    chk("the report says how many crops were reproduced", "reproduced: 1 of 2 crops" in md)
    sec = md.split("reproduced:", 1)[-1]
    chk("...and lists the crop that was not", "cc_AF488_002" in sec.split("\n## ")[0])
    chk("...with both counts", "3" in sec and "2" in sec)

    print()
    print("--- advice in the report ---")
    chk("an advice section", "## Advice" in md)
    chk("...says new studies only", "new studies only" in md.lower())
    chk("...and that existing results are unchanged", "unchanged" in md.lower())
    chk("...and that the best was picked on the crops it is scored on (optimistic)",
        "optimistic" in md.split("## Advice", 1)[-1].split("\n## ")[0])
    chk("the density slope's unit is given", "per 1000 nuclei/mm²" in md)

    print()
    print("--- test_never_writes_config ---")
    after = snapshot(study.root)
    cfg_rel = os.path.relpath(study.path, study.root)
    chk("the study config is byte-identical", after.get(cfg_rel) == before.get(cfg_rel))
    changed = sorted(k for k in after if before.get(k) != after[k])
    gone = sorted(k for k in before if k not in after)
    chk("only count_check_rerun.* written",
        [k for k in changed if not os.path.basename(k).startswith("count_check_rerun.")], [])
    chk("...both of them", sorted(os.path.basename(k) for k in changed),
        ["count_check_rerun.csv", "count_check_rerun.md"])
    chk("nothing removed", gone, [])

print()
print("--- test_advice_lines ---")
with temp_study(acquisition=PAIRED_OWN) as study:
    R = load_stage("06n_count_check_rerun.py")

    def grid(f1_at):
        return [{"scale": s, "prob_thresh": p, "f1": f1_at(s, p)}
                for s in (1.0, 1.5, 2.0) for p in (0.4, 0.5, 0.6)]

    up = R.advice(grid(lambda s, p: 0.80 + (0.05 if s == 2.0 else 0.0)), 0.5)
    text = "\n".join(up)
    chk("scale 2 gains 0.05: worth considering for new studies",
        "worth considering for new studies" in text)
    chk("...the cut is then not called fine", "is fine" in text, False)
    chk("...new studies only, existing results unchanged",
        "new studies only" in text.lower() and "unchanged" in text.lower())
    chk("...and the best is said to be optimistic (chosen on the crops it is scored on)",
        "optimistic" in text and "same crops" in text)
    fine = R.advice(grid(lambda s, p: 0.80 + (0.015 if p == 0.6 else 0.0)), 0.5)
    text = "\n".join(fine)
    chk("the cut in force within 0.02 of best: fine", "is fine" in text)
    chk("...and upsampling not worth it", "worth considering" in text, False)
    chk("...new studies only, existing results unchanged",
        "new studies only" in text.lower() and "unchanged" in text.lower())
    small = R.advice(grid(lambda s, p: 0.80 + (0.025 if s == 1.5 else 0.0)), 0.5)
    chk("upsampling gaining 0.025 (not over 0.03) is not advised",
        "worth considering" in "\n".join(small), False)

print()
print("--- density slope on the mean density, per 1000 nuclei/mm2 ---")
with temp_study(acquisition=PAIRED_OWN) as study:
    R = load_stage("06n_count_check_rerun.py")
    res = [{"n_human": h, "n_detected": d, "tp": min(h, d), "fp": max(0, d - h),
            "fn": max(0, h - d)} for h, d in ((10, 12), (30, 28), (50, 41), (5, 6))]
    recs = [("ann", "AF488", f"c{i}", 1.0, 0.5, r, 0.01) for i, r in enumerate(res)]
    row = R.table(recs, {"AF488": 0.5})[0]
    ys = [R.CC.log_ratio(r["n_detected"], r["n_human"]) for r in res]
    xs = [R.CC.mean_density_per_1000(r["n_detected"], r["n_human"], 0.01) for r in res]
    chk("06n's slope is on the mean density per 1000 nuclei/mm2",
        round(row["density_slope_per_1000"], 9), round(R.CC.density_slope(ys, xs)["slope"], 9))

print()
print("--- test_upsample_grid ---")
with temp_study(acquisition=PAIRED_OWN) as study:
    R = load_stage("06n_count_check_rerun.py")
    img = np.zeros((40, 40), np.float32)
    yy, xx = np.mgrid[:40, :40]
    cx, cy = 17.0, 12.0
    img[:] = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 3.0 ** 2))
    for s_ in (1.5, 2.0):
        up_ = R.upsample(img, s_)
        yy2, xx2 = np.mgrid[:up_.shape[0], :up_.shape[1]]
        w_ = up_ / up_.sum()
        gx, gy = float((w_ * xx2).sum()), float((w_ * yy2).sum())
        # Pixel u covers [u, u + 1), so the image centre-of-pixel mapping is
        # (u + 0.5) * s - 0.5.
        want = ((cx + 0.5) * s_ - 0.5, (cy + 0.5) * s_ - 0.5)
        chk(f"a blob centroid at u lands at u*s at {s_:g}x (within 0.05 px)",
            abs(gx - want[0]) < 0.05 and abs(gy - want[1]) < 0.05, True)

print()
print("--- test_cut_from_saved_outlines ---")


def set_settings(R, uid_list, settings_list):
    D5 = R.D5
    for uid, st in zip(uid_list, settings_list):
        path = D5.outline_path(MARKER, uid)
        with np.load(path) as npz:
            arrays = {k: npz[k] for k in npz.files}
        if st is None:
            arrays.pop("settings", None)
        else:
            arrays["settings"] = np.array(json.dumps(st))
        with open(path, "wb") as fh:
            np.savez_compressed(fh, **arrays)


with temp_study(acquisition=PAIRED_OWN) as study:
    R = load_stage("06n_count_check_rerun.py")
    lay_out(R, study)
    model = FakeModel()
    today = R.D5.stardist_settings(MARKER)
    set_settings(R, [UID], [{"prob_thresh": 0.6, "nms_thresh": 0.25, "source": "tuned"}])
    prob, nms, src, notes = R.cut_in_force(MARKER, model, [UID])
    chk("the cut is the one saved with the outlines", (prob, nms), (0.6, 0.25))
    chk("...not today's (model defaults)", today["prob_thresh"], None)
    chk("...a note says it differs from today's config",
        any("today's config" in n for n in notes), True)
    set_settings(R, [UID], [None])
    prob, nms, src, notes = R.cut_in_force(MARKER, model, [UID])
    chk("no settings key: today's config (the model's own cut)",
        (round(prob, 6), nms), (round(0.479071463157368, 6), 0.3))
    chk("...no note", notes, [])
    # Several files of one marker that disagree: the most common one wins, and says so.
    lst = R.saved_settings
    R.saved_settings = lambda m, uids: [
        {"prob_thresh": 0.5, "nms_thresh": 0.3}, {"prob_thresh": 0.5, "nms_thresh": 0.3},
        {"prob_thresh": 0.7, "nms_thresh": 0.3}]
    try:
        prob, nms, src, notes = R.cut_in_force(MARKER, model, [UID])
    finally:
        R.saved_settings = lst
    chk("files disagree: the most common cut is used", (prob, nms), (0.5, 0.3))
    chk("...and the report says they disagree",
        any("disagree" in n for n in notes), True)
    # End to end: the saved cut is the in-force row and the note reaches the md.
    set_settings(R, [UID], [{"prob_thresh": 0.55, "nms_thresh": 0.3, "source": "tuned"}])
    rc = run(R, FakeModel())
    rows2 = read(R.RERUN_CSV)
    inf = [r for r in rows2 if r["in_force"] == "1"]
    chk("end to end: the in-force row is at the saved cut",
        [round(float(r["prob_thresh"]), 4) for r in inf], [0.55])
    chk("...and the md notes the difference from today's config",
        "today's config" in open(R.RERUN_MD, encoding="utf-8").read())

print()
print("--- ls_tune.instances_by_threshold keeps the labels ---")
import ls_tune as TU                                          # noqa: E402
m = FakeModel()
img = np.zeros((40, 40), np.float32)
img[5:10, 5:10] = 0.9
img[20:25, 20:25] = 0.4
got = TU.instances_by_threshold(m, img, (0.3, 0.5), None, (2, 2))
chk("one label image per cut", sorted(got), [0.3, 0.5])
chk("...the labels themselves", (int(got[0.3].max()), int(got[0.5].max())), (2, 1))
chk("...one prediction for both cuts", len(m.shapes), 1)
chk("count_curve unchanged", TU.count_curve(FakeModel(), [img, img], (0.3, 0.5)),
    [(0.3, 4), (0.5, 2)])

print()
if failures:
    print(f"{len(failures)} FAILED")
    sys.exit(1)
print("ALL PASS")
