"""Stage 05d (the ROI area check report) on a hand-made study, and 06a's
columns from it. Every animal ID here is made up.

Run:  python tests/test_area_qc_stage.py
"""

import csv
import io
import contextlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage              # noqa: E402

STUDY = use_temp_study(acquisition={"layout": "paired", "markers": ["Mk1", "Mk2"]})
QC = load_stage("05d_roi_area_qc.py", name="lsstage_05d_test")
G5 = QC.G5

fails = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        fails.append(label)


def wcsv(path, rows, cols):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


OLD = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n", "sec_x",
       "sec_y", "sec_r", "czi_file", "area_um2", "roi_shape", "sec_poly"]
NEW = OLD + ["plate_id", "side", "part", "roi_n", "plate_interpolated"]
POLY = "1 1;2 1;2 2"


def box(uid, animal, marker, region, area, x, plate="plate_010", side="",
        kind="roi", shape="polygon", interp=""):
    return {"scene_uid": uid, "animal": animal, "marker": marker, "roi_kind": kind,
            "region": region, "seed_n": "", "sec_x": f"{x:.2f}", "sec_y": "50.00",
            "sec_r": "" if shape == "polygon" else "8", "czi_file": "x.czi",
            "area_um2": str(area), "roi_shape": shape,
            "sec_poly": POLY if shape == "polygon" else "", "plate_id": plate,
            "side": side, "part": "", "roi_n": "", "plate_interpolated": interp}


def study_boxes():
    mk1, mk2 = [], []
    # Mk1: F01..F04, region R1 on plate_010. F01 is drawn 3.2x too big.
    for i, (a, area) in enumerate([("F01", 320000), ("F02", 100000),
                                   ("F03", 105000), ("F04", 95000)]):
        uid = f"{a}_1a-s{i}"
        mk1.append(box(uid, a, "Mk1", "__background__", 5000, 10, kind="background",
                       shape="disc"))
        mk1.append(box(uid, a, "Mk1", "R1", area, 40))
        # a disc ROI is never checked
        mk1.append(box(uid, a, "Mk1", "R2", 9999999, 60, shape="disc"))
    # Mk2: F05, F06 (paired: other sections), same plate/region, pooled with Mk1.
    for i, (a, area) in enumerate([("F05", 98000), ("F06", 102000)]):
        uid = f"{a}_2a-s{i}"
        mk2.append(box(uid, a, "Mk2", "R1", area, 40))
    # A left/right pair on F06 differing 2x
    mk2.append(box("F06_2a-s0", "F06", "Mk2", "R3", 50000, 30, side="left"))
    mk2.append(box("F06_2a-s0", "F06", "Mk2", "R3", 100000, 70, side="right"))
    return mk1, mk2


def run(capture=True):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = QC.main()
    return rc, buf.getvalue()


def read_qc():
    with open(QC.QC_CSV, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


mk1, mk2 = study_boxes()
wcsv(G5.box_csv("Mk1"), mk1, NEW)
wcsv(G5.box_csv("Mk2"), mk2, NEW)
rc, out = run()
chk("exit code 0 with flags (warn only)", rc, 0)
rows = read_qc()
by = {(r["scene_uid"], r["region"], r["side"]): r for r in rows}
f01 = by.get(("F01_1a-s0", "R1", ""))
chk("F01's outlier is flagged", f01 and f01["flag"], "strong")
chk("...against 5 other animals across both markers", f01 and f01["n_peer_animals"], "5")
chk("...with the robust rule", f01 and f01["rule"], "robust")
chk("F01 roi_index is its place in the section's boxes (background first)",
    f01 and f01["roi_index"], "2")
chk("a normal outline is not flagged", by[("F02_1a-s1", "R1", "")]["flag"], "")
chk("no background disc in the report", any(r["region"].startswith("__") for r in rows), False)
chk("no disc ROI in the report", any(r["region"] == "R2" for r in rows), False)
chk("left/right pair flagged on both sides",
    (by[("F06_2a-s0", "R3", "left")]["lr_flag"], by[("F06_2a-s0", "R3", "right")]["lr_flag"]),
    ("check", "check"))
chk("summary names the count", "1 of " in out and "(1 strong)" in out, True)
chk("the figure is written", os.path.exists(QC.QC_PNG), True)

# ---- the same study measured by an older 05a: no plate columns on the boxes
print("--- boxes from before 05a carried the plate ---")
os.remove(QC.QC_CSV)
wcsv(G5.box_csv("Mk1"), mk1, OLD)
wcsv(G5.box_csv("Mk2"), mk2, OLD)
for m, bs in (("Mk1", mk1), ("Mk2", mk2)):
    exp = os.path.join(STUDY.root, f"export_{m}", "roi_regions_x.csv")
    wcsv(exp, bs, ["scene_uid", "marker", "plate_id", "roi_kind", "region", "sec_x",
                   "sec_y", "side"])
    wcsv(G5.used_copy_csv(m), bs, ["scene_uid", "marker", "plate_id", "roi_kind",
                                   "region", "sec_x", "sec_y", "side"])
    plates = [{"scene_uid": b["scene_uid"], "plate_id": "plate_010",
               "excluded": "1" if b["scene_uid"] == "F04_1a-s3" else "0"} for b in bs]
    wcsv(exp.replace("roi_regions", "roi_plates"), plates,
         ["scene_uid", "plate_id", "excluded"])
    with open(os.path.join(G5.REFORMAT_DIR, f"roi_regions_used_{m}.txt"), "w",
              encoding="utf-8") as fh:
        fh.write(f"source   : {exp}\nmodified : x\n")
rc, out = run()
rows = read_qc()
by = {(r["scene_uid"], r["region"], r["side"]): r for r in rows}
chk("old_boxes_matched: F01 still flagged", by.get(("F01_1a-s0", "R1", ""), {}).get("flag"),
    "strong")
chk("old_boxes_matched: side from the export",
    by.get(("F06_2a-s0", "R3", "left"), {}).get("lr_flag"), "check")
chk("an excluded section (from roi_plates) is left out",
    ("F04_1a-s3", "R1", "") in by, False)
chk("nothing unmatched", "could not be matched" in out, False)

# ---- split_sides keeps left with left
print("--- split_sides ---")
rows_in, meta, _u = QC.collect()
s = QC.Q.settings({"qc": {"roi_area": {"split_sides": True}}})
rep, _us, _v = QC.report_rows(rows_in, meta, s)
chk("split_sides runs", len(rep) > 0, True)

if fails:
    print(f"\n{len(fails)} FAILED")
    sys.exit(1)
print("\nall passed")
