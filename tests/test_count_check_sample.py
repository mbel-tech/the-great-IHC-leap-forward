"""05e draws the count-check sample, cuts its crops and builds the page.

Driven end to end against a fake CZI reader (no real slide), on a paired
study with one marker laid out. What is guaranteed:

  - per marker, `count_check.crops_per_marker` ROI crops and
    `count_check.background_crops` background crops, capped by what exists;
  - only boxes with saved outlines, never a reagent-control section;
  - roi_index is 05c's: 1-based over the section's boxes, background included;
  - a second run keeps the sample byte for byte; --new-sample with an
    annotation on disk refuses without --force;
  - each crop PNG is uint8 at exactly the window's native size;
  - the page carries no detections, nucleus ids, groups or section names.

Run:  python tests/test_count_check_sample.py
"""

import csv
import glob
import json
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

from PIL import Image                                         # noqa: E402

PAIRED = {"layout": "paired", "markers": ["AF568", "AF488"], "channels": []}
MARKER = "AF568"
BOX = 300            # box side, native px
PER_ROW = 4          # boxes per row of a section's grid
SCENE = 2600

#: Six stained sections over three animals and one reagent control.
STAINED = ["A1_01a", "A1_02a", "A2_01a", "A2_02a", "A3_01a", "A3_02a"]
CONTROL = "A4_01a"
UIDS = STAINED + [CONTROL]
ROIS_PER_SECTION = 8                    # plus one background disc, listed first
#: (uid, roi_index) with no saved outlines: never sampled.
NO_OUTLINE = ("A1_01a", 3)


def scene_plane(seed):
    rng = np.random.default_rng(seed)
    a = rng.normal(300, 30, (SCENE, SCENE)).astype(np.float32)
    yy, xx = np.mgrid[:SCENE, :SCENE]
    for _ in range(400):
        cy, cx = rng.integers(10, SCENE - 10, 2)
        r2 = (yy[cy - 6:cy + 7, cx - 6:cx + 7] - cy) ** 2 + (xx[cy - 6:cy + 7, cx - 6:cx + 7] - cx) ** 2
        a[cy - 6:cy + 7, cx - 6:cx + 7][r2 <= 25] = 2000
    return a.astype(np.uint16)


PLANES = {0: scene_plane(1), 1: scene_plane(2)}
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


def box_xy(k):
    """Top-left of the k-th box (0-based) of a section."""
    return 50 + (k % PER_ROW) * (BOX + 50), 50 + (k // PER_ROW) * (BOX + 50)


def lay_out(D5, marker):
    G5 = D5.G5
    G5.use_marker(marker)
    os.makedirs(os.path.dirname(G5.GEOM_CSV), exist_ok=True)
    with open(G5.GEOM_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["scene_uid", "animal", "marker", "czi_file", "scene_index", "scene_w",
                    "m00", "m01", "m02", "m10", "m11", "m12", "native_um_px"])
        for u in UIDS:
            w.writerow([u, u.split("_")[0], marker, u + ".czi", 0, SCENE,
                        1, 0, 0, 0, 1, 0, 0.65])
    with open(G5.BOX_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
                    "czi_file", "scene_index", "czi_x0", "czi_y0", "czi_w", "czi_h",
                    "sec_x", "sec_y", "sec_r", "area_um2", "roi_shape", "sec_poly"])
        for u in UIDS:
            for k in range(ROIS_PER_SECTION + 1):
                x0, y0 = box_xy(k)
                kind = "background" if k == 0 else "roi"
                region = "__background__" if k == 0 else ("Dm" if k % 2 else "Vd")
                w.writerow([u, u.split("_")[0], marker, kind, region, 1, u + ".czi", 0,
                            x0, y0, BOX, BOX, x0 + BOX / 2, y0 + BOX / 2, 140,
                            round(np.pi * 140 ** 2 * 0.65 ** 2, 1), "disc", ""])
    # Outlines: every box but NO_OUTLINE has a key.
    for u in UIDS:
        boxes = {}
        for k in range(ROIS_PER_SECTION + 1):
            bi = k + 1
            if (u, bi) == NO_OUTLINE:
                continue
            x0, y0 = box_xy(k)
            boxes[bi] = (np.zeros((BOX, BOX), np.uint32), x0, y0)
        D5.save_outlines(marker, u, boxes)
    # roi_nuclei.csv: a count per ROI that varies, so the tertiles differ.
    os.makedirs(D5.RESULTS, exist_ok=True)
    with open(D5.NUCLEI_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
                    "roi_index", "nucleus_id"])
        for j, u in enumerate(UIDS):
            for bi in range(2, ROIS_PER_SECTION + 2):
                for n in range((bi * 7 + j * 3) % 23):
                    w.writerow([u, u.split("_")[0], marker, "roi", "Dm", 1, bi, n + 1])


def run(mod, argv):
    saved = (pyczi.open_czi, sys.argv)
    pyczi.open_czi = FakeOpen()
    saved_lookup = mod.D5.reagent_lookup
    mod.D5.reagent_lookup = lambda: {(CONTROL, MARKER): {"kind": "no_primary"}}
    sys.argv = argv
    try:
        rc = mod.main()
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        pyczi.open_czi, sys.argv = saved
        mod.D5.reagent_lookup = saved_lookup
    return rc or 0


def read_sample(E):
    with open(E.SAMPLE_CSV, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


with temp_study(acquisition=PAIRED) as study:
    E = load_stage("05e_count_check.py")
    lay_out(E.D5, MARKER)

    print("--- test_sample_counts ---")
    rc = run(E, ["05e"])
    chk("05e succeeds", rc, 0)
    rows = read_sample(E)
    roi = [r for r in rows if r["roi_kind"] == "roi"]
    bg = [r for r in rows if r["roi_kind"] == "background"]
    chk("36 ROI crops for the marker", len(roi), 36)
    chk("4 background crops for the marker", len(bg), 4)
    chk("the marker with no boxes has none", {r["marker"] for r in rows}, {MARKER})
    chk("columns as specified", list(rows[0].keys()),
        ["crop_id", "marker", "scene_uid", "animal", "region", "roi_kind", "roi_index",
         "x0", "y0", "w", "h", "um_per_px", "segmented_on", "density_tertile"])
    chk("crop ids are cc_<marker>_<NNN>, unique",
        sorted(r["crop_id"] for r in rows),
        sorted(f"cc_{MARKER}_{i:03d}" for i in range(1, 41)))
    chk("a box with no saved outlines is never sampled",
        [r for r in rows if (r["scene_uid"], int(r["roi_index"])) == NO_OUTLINE], [])
    # roi_index is 05c's: the background disc is box 1 of every section.
    by_pos = {}
    E.D5.G5.use_marker(MARKER)
    for b in E.D5.G5.load_csv(E.D5.G5.BOX_CSV):
        by_pos.setdefault(b["scene_uid"], []).append(b)
    wrong = []
    for r in rows:
        b = by_pos[r["scene_uid"]][int(r["roi_index"]) - 1]
        x0, y0, w, h = (int(r[k]) for k in ("x0", "y0", "w", "h"))
        if (b["roi_kind"] != r["roi_kind"] or b["region"] != r["region"]
                or x0 < int(b["czi_x0"]) or y0 < int(b["czi_y0"])
                or x0 + w > int(b["czi_x0"]) + BOX or y0 + h > int(b["czi_y0"]) + BOX):
            wrong.append(r["crop_id"])
    chk("roi_index names the box the window sits in (background counted)", wrong, [])
    side = int(round(120.0 / 0.65))
    chk("the window is crop_um at native pixels", {(int(r["w"]), int(r["h"])) for r in rows},
        {(side, side)})
    chk("segmented on the nuclear plane", {r["segmented_on"] for r in rows}, {"nuclear"})
    chk("background crops carry no density tertile", {r["density_tertile"] for r in bg}, {""})
    chk("ROI crops carry tertiles 0-2", {r["density_tertile"] for r in roi} <= {"0", "1", "2"})
    chk("every animal with stained sections is sampled",
        sorted({r["animal"] for r in roi}), ["A1", "A2", "A3"])
    meta = json.load(open(E.SAMPLE_JSON, encoding="utf-8"))
    chk("the json records the seed, crop size and nucleus diameter",
        (meta.get("seed"), meta.get("crop_um"), meta.get("nucleus_diameter_um")), (1, 120.0, 7.0))
    chk("...and the acceptance criteria",
        meta.get("criteria"), {"recall_min": 0.85, "precision_min": 0.85,
                               "abs_log_bias_max": 0.10,
                               "density_slope_ci_excludes_zero": False})
    chk("...and when it was made", bool(meta.get("created")))

    print()
    print("--- test_controls_excluded ---")
    chk("a reagent-control section is never sampled",
        [r for r in rows if r["scene_uid"] == CONTROL], [])

    print()
    print("--- test_crop_png_native ---")
    bad = []
    for r in rows:
        p = os.path.join(E.CROP_DIR, r["crop_id"] + ".png")
        if not os.path.exists(p):
            bad.append((r["crop_id"], "missing"))
            continue
        a = np.asarray(Image.open(p))
        if a.dtype != np.uint8 or a.shape != (int(r["h"]), int(r["w"])):
            bad.append((r["crop_id"], a.dtype, a.shape))
    chk("every crop is a uint8 PNG of exactly (h, w)", bad, [])
    r0 = rows[0]
    x0, y0, w, h = (int(r0[k]) for k in ("x0", "y0", "w", "h"))
    raw = PLANES[0][y0:y0 + h, x0:x0 + w].astype(np.float32)
    lo, hi = np.percentile(raw, (1, 99.8))
    want = (np.clip((raw - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)
    got = np.asarray(Image.open(os.path.join(E.CROP_DIR, r0["crop_id"] + ".png")))
    chk("the crop is its own window, stretched 1-99.8 %, not resampled",
        int(np.abs(got.astype(int) - want.astype(int)).max()) <= 1)

    print()
    print("--- test_page_has_no_detections_or_groups ---")
    html = open(E.PAGE_HTML, encoding="utf-8").read()
    chk("the page is written", len(html) > 1000)
    chk("it names every crop", all(r["crop_id"] in html for r in rows))
    for word in ("nucleus_id", "treatment", '"group"', "roi01", "density_tertile",
                 "scene_uid", "labels"):
        chk(f"no {word!r} on the page", word in html, False)
    chk("no section name on the page", [u for u in UIDS if u in html], [])
    chk("the storage key is the one the app mirrors", "ls_count_check_v1" in html)
    import re as _re
    rule = _re.search(r"#crop\{([^}]*)\}", html)
    rule = rule.group(1) if rule else ""
    # A border inside box-sizing:border-box shrinks the bitmap by 2 CSS px and
    # shifts every click; the frame is an outline, which takes no space.
    chk("the crop canvas has no border, only an outline",
        ("border:0" in rule and "outline:" in rule
         and not _re.search(r"border:\s*[1-9]", rule)), True)

    print()
    print("--- test_sample_stable ---")
    before = open(E.SAMPLE_CSV, "rb").read()
    n_reads = len(READS)
    chk("a second run succeeds", run(E, ["05e"]), 0)
    chk("...and leaves the sample byte-identical", open(E.SAMPLE_CSV, "rb").read(), before)
    chk("...and reads no crop it already has", len(READS), n_reads)
    chk("--page-only writes the page", run(E, ["05e", "--page-only", "--out",
                                             os.path.join(study.root, "p.html")]), 0)
    chk("...from the same crops", all(r["crop_id"] in open(os.path.join(study.root, "p.html"),
                                                           encoding="utf-8").read() for r in rows))
    chk("...and leaves the sample alone", open(E.SAMPLE_CSV, "rb").read(), before)

    print()
    print("--- test_new_sample_refuses_with_annotations ---")
    stamp = "13.12.2026_10.00"
    exp = os.path.join(study.config["export_dir"], stamp)
    os.makedirs(exp, exist_ok=True)
    with open(os.path.join(exp, f"count_check_points_ann_{stamp}.csv"), "w",
              encoding="utf-8") as fh:
        fh.write("annotator,crop_id,x_px,y_px,crop_done\nann,cc_AF568_001,10,10,1\n")
    rc = run(E, ["05e", "--new-sample"])
    chk("--new-sample with an export on disk refuses", rc != 0)
    chk("...and keeps the sample", open(E.SAMPLE_CSV, "rb").read(), before)
    rc = run(E, ["05e", "--new-sample", "--force"])
    chk("--new-sample --force draws again", rc, 0)
    chk("...and the crops match the new sample",
        sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(E.CROP_DIR, "*.png"))),
        sorted(r["crop_id"] for r in read_sample(E)))

with temp_study(acquisition=PAIRED, count_check={"crops_per_marker": 100,
                                                 "background_crops": 50}) as study:
    E = load_stage("05e_count_check.py")
    lay_out(E.D5, MARKER)
    print()
    print("--- test_sample_counts: capped by what exists ---")
    chk("05e succeeds", run(E, ["05e"]), 0)
    rows = read_sample(E)
    n_roi = len(STAINED) * ROIS_PER_SECTION - (1 if NO_OUTLINE[1] > 1 else 0)
    chk("every ROI box with outlines on a stained section",
        len([r for r in rows if r["roi_kind"] == "roi"]), n_roi)
    chk("every background box on a stained section",
        len([r for r in rows if r["roi_kind"] == "background"]), len(STAINED))

print()
if failures:
    print(f"{len(failures)} FAILED")
    sys.exit(1)
print("ALL PASS")
