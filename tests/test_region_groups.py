"""Pooling the salmon tuberal nuclei as TN (ls_regions, 04l, Set up).

The switch is off unless set; then nothing anywhere changes. On, the curator's
plates draw one TN outline where the four nuclei were, and every name a stage
reads - including a side-split one 05a wrote - is reported as TN.

Run:  python tests/test_region_groups.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))

from _fixture import use_temp_study, load_stage             # noqa: E402

STUDY = use_temp_study()
import ls_config as LC                                      # noqa: E402
import ls_regions as RG                                     # noqa: E402

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(64) + " " + repr(got))
    if not ok:
        print("     want " + repr(want))
        failures.append(label)


MEMBERS = ["Nucleus Anterior tuberal", "Nucleus Lateral tuberal",
           "Nucleus Posterior Tuberal", "Migrated posterior tuberal nucleus"]
ON = RG.active({"atlas_region_groups": {"tuberal": True}})

print("--- the table ---")
chk("unset pools nothing", RG.active({}), {})
chk("false pools nothing", RG.active({"atlas_region_groups": {"tuberal": False}}), {})
chk("a junk value pools nothing", RG.active({"atlas_region_groups": "yes"}), {})
chk("on: the four tuberal nuclei, as TN", ON, {m: "TN" for m in MEMBERS})
chk("a member is TN", RG.pooled_name("Nucleus Lateral tuberal", ON), "TN")
chk("a side-split member keeps its side",
    RG.pooled_name("Nucleus Posterior Tuberal_left", ON), "TN_left")
chk("another region is itself", RG.pooled_name("Dl", ON), "Dl")
chk("another side-split region is itself", RG.pooled_name("Dl_right", ON), "Dl_right")
chk("off: a member is itself", RG.pooled_name("Nucleus Lateral tuberal", {}),
    "Nucleus Lateral tuberal")
import csv                                                  # noqa: E402
with open(os.path.join(REPO, "atlas", "plates_final", "seeds.csv"), newline="",
          encoding="utf-8") as fh:
    ATLAS_NAMES = {r["region"] for r in csv.DictReader(fh)}
chk("the members are names the salmon atlas really has",
    [m for m in RG.GROUPS["tuberal"][1] if m not in ATLAS_NAMES], [])

print("--- the setting ---")
key = {k.path: k for k in LC.SPEC}.get("atlas_region_groups.tuberal")
chk("ls_config declares it", key is not None, True)
chk("...off by default", key.default, False)
chk("...read by 04l, 05d (the ROI area check) and 06a", sorted(key.consumers), ["04l", "05d", "06a"])
import workflow as W                                        # noqa: E402
cards = {sid: [k.path for k in keys] for sid, _t, _i, keys
         in W.setting_sections(LC.dialog_fields(), advanced=False)}
chk("Set up shows it on the Atlas card", "atlas_region_groups.tuberal" in cards.get("atlas", []),
    True)
chk("written out as false it reads as unset (no 06a out of date)",
    W._setting({"atlas_region_groups": {"tuberal": False}}, "atlas_region_groups.tuberal"), None)
chk("...on, it is on",
    W._setting({"atlas_region_groups": {"tuberal": True}}, "atlas_region_groups.tuberal"), True)
import stages as S                                          # noqa: E402
chk("06a goes out of date when it changes",
    "atlas_region_groups.tuberal" in S.BY_ID["roi_dataset"].settings, True)

print("--- the curator's plates ---")
L = load_stage("04l_roi_curator.py")
plate_dir = os.path.join(REPO, "atlas", "plates_final")
for label, groups in (("off", {}), ("on", ON)):
    seeds = L.load_seeds(plate_dir, groups)
    hulls = L.region_hulls(seeds["plate_041"])
    L.tag_rois(seeds["plate_041"], hulls)
    names = sorted({h["region"] for h in hulls})
    if label == "off":
        chk("off: plate_041 draws the three tuberal nuclei it carries",
            [n for n in names if "tuberal" in n.lower()],
            ["Migrated posterior tuberal nucleus", "Nucleus Anterior tuberal",
             "Nucleus Lateral tuberal"])
        chk("off: no outline names members", any("members" in h for h in hulls), False)
    else:
        tn = [h for h in hulls if h["region"] == "TN"]
        chk("on: no member name is left on plate_041",
            [n for n in names if "tuberal" in n.lower()], [])
        chk("on: one TN outline", len(tn), 1)
        chk("...naming the members it pools", tn[0]["members"],
            ["Migrated posterior tuberal nucleus", "Nucleus Anterior tuberal",
             "Nucleus Lateral tuberal"])
        chk("...over all six of their seeds", len(tn[0]["seeds"]), 6)
        chk("on: a TN seed keeps its atlas name",
            sorted({s.get("atlas_region") for s in seeds["plate_041"] if s["region"] == "TN"}),
            ["Migrated posterior tuberal nucleus", "Nucleus Anterior tuberal",
             "Nucleus Lateral tuberal"])
def outlines(groups):
    out = {}
    for pid, sd in L.load_seeds(plate_dir, groups).items():
        hs = L.region_hulls(sd)
        out[pid] = [(h["roi"], h["region"], h["v"]) for h in hs]
    return out


OFF_ALL, ON_ALL = outlines({}), outlines(ON)
chk("on: every plate without a tuberal nucleus is drawn exactly as before",
    [p for p in OFF_ALL if not any("tuberal" in r.lower() for _n, r, _v in OFF_ALL[p])
     and OFF_ALL[p] != ON_ALL[p]], [])
chk("on: TN is on plates 038-044 only",
    sorted(p for p, hs in ON_ALL.items() if any(r == "TN" for _n, r, _v in hs)),
    [f"plate_{i:03d}" for i in range(38, 45)])
chk("the default call pools nothing (the atlas tracer reads it too)",
    any(s["region"] == "TN" for sd in L.load_seeds(plate_dir).values() for s in sd), False)

print("--- the results (06a) ---")
import csv                                                  # noqa: E402,F811
import tempfile                                             # noqa: E402

A6 = load_stage("06a_roi_dataset.py")
G5 = A6.G5
NUC = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
       "roi_index", "nucleus_id", "czi_x", "czi_y", "sec_x", "sec_y",
       "area_um2", "equiv_diam_um", "dapi_mean", "marker_mean",
       "marker_median", "marker_p90", "censored", "artifact"]
BOX = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
       "sec_x", "sec_y", "sec_r", "czi_file", "scene_index", "czi_cx",
       "czi_cy", "czi_x0", "czi_y0", "czi_w", "czi_h", "axis_a_um", "axis_b_um"]


def run_06a(pool_on):
    """One section: an ROI curated as a member before the switch, one drawn as
    TN, one Dl, and a background disc - run through the real 06a."""
    tmp = tempfile.mkdtemp(prefix="lsrg_")
    discs = [("roi", "Nucleus Lateral tuberal_left"), ("roi", "TN"), ("roi", "Dl"),
             ("background", "__background__")]
    boxes, nuc, nid = [], [], 0
    for i, (kind, reg) in enumerate(discs, 1):
        boxes.append({"scene_uid": "S1", "animal": "LS01", "marker": "AF568",
                      "roi_kind": kind, "region": reg, "seed_n": "1", "sec_x": 128,
                      "sec_y": 128, "sec_r": 20, "czi_file": "x.czi", "scene_index": 0,
                      "czi_cx": 0, "czi_cy": 0, "czi_x0": 0, "czi_y0": 0, "czi_w": 100,
                      "czi_h": 100, "axis_a_um": 1000.0, "axis_b_um": 1000.0})
        for v in ((80.0, 90.0, 100.0, 110.0, 120.0) if kind == "background"
                  else (100.0, 200.0)):
            nid += 1
            nuc.append({"scene_uid": "S1", "animal": "LS01", "marker": "AF568",
                        "roi_kind": kind, "region": reg, "seed_n": "1", "roi_index": i,
                        "nucleus_id": nid, "czi_x": 0, "czi_y": 0, "sec_x": 128,
                        "sec_y": 128, "area_um2": 50, "equiv_diam_um": 10.0,
                        "dapi_mean": 1000, "marker_mean": v, "marker_median": v,
                        "marker_p90": v, "censored": 0, "artifact": 0})
    npath, bpath = os.path.join(tmp, "roi_nuclei.csv"), os.path.join(tmp, "roi_boxes.csv")
    for path, cols, rows in ((npath, NUC, nuc), (bpath, BOX, boxes)):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    keep = (A6.NUCLEI_CSV, A6.MEAS_CSV, A6.SPEC_CSV, G5.all_boxes,
            A6.CONFIG.get("atlas_region_groups"))
    A6.NUCLEI_CSV, A6.MEAS_CSV = npath, os.path.join(tmp, "roi_measurements.csv")
    A6.SPEC_CSV = os.path.join(tmp, "detector_specificity.csv")
    G5.all_boxes = lambda: G5.load_csv(bpath)
    A6.CONFIG["atlas_region_groups"] = {"tuberal": pool_on}
    try:
        rc = A6.main()
        return rc, G5.load_csv(A6.MEAS_CSV)
    finally:
        A6.NUCLEI_CSV, A6.MEAS_CSV, A6.SPEC_CSV, G5.all_boxes, was = keep
        if was is None:
            A6.CONFIG.pop("atlas_region_groups", None)
        else:
            A6.CONFIG["atlas_region_groups"] = was


rc, off = run_06a(False)
chk("off: 06a runs", rc, 0)
chk("off: every region as curated",
    [r["region"] for r in off if r["roi_kind"] == "roi"],
    ["Nucleus Lateral tuberal_left", "TN", "Dl"])
chk("off: no atlas_region column (the file it always wrote)",
    "atlas_region" in off[0], False)
rc, on = run_06a(True)
chk("on: 06a runs (the join still agrees)", rc, 0)
chk("on: the member, side kept, reports as TN_left; TN and Dl as they are",
    [r["region"] for r in on if r["roi_kind"] == "roi"], ["TN_left", "TN", "Dl"])
chk("on: the name as curated is kept beside it",
    [r["atlas_region"] for r in on if r["roi_kind"] == "roi"],
    ["Nucleus Lateral tuberal_left", "TN", "Dl"])
chk("on: counts are unchanged, only the names move",
    [r["n_nuclei"] for r in on], [r["n_nuclei"] for r in off])

print()
print("FAILED: " + ", ".join(failures) if failures else "all passed")
sys.exit(1 if failures else 0)
