"""Core logic of the count check (scripts/ls_count_check.py) and its config
keys. Every ID and fixture here is made up.

Run:  LS_CONFIG_STRICT=1 python tests/test_count_check_core.py
"""

import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import ls_config as C                                       # noqa: E402
import ls_count_check as K                                  # noqa: E402

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        failures.append(label)


def near(label, got, want, tol=1e-9):
    ok = (math.isnan(got) and math.isnan(want)) or abs(got - want) <= tol
    chk(label, True if ok else got, True if ok else want)


def blank(h=40, w=60):
    return np.zeros((h, w), dtype=np.int32)


def block(lab, y, x, n, i):
    lab[y:y + n, x:x + n] = i


def counts(r):
    return {k: r[k] for k in ("n_human", "n_detected", "tp", "fp", "fn", "merges", "split_candidates")}


WIN = (0, 0, 60, 40)

# ---- place_window ----------------------------------------------------------
box = {"czi_x0": 100, "czi_y0": 200, "czi_w": 50, "czi_h": 40}
x0, y0, w, h = K.place_window(box, 200, 10, lambda x, y: True)
chk("small box: window clamped to box", (w, h), (50, 40))
chk("small box: window inside box",
    100 <= x0 and x0 + w <= 150 and 200 <= y0 and y0 + h <= 240, True)

big = {"czi_x0": 1000, "czi_y0": 2000, "czi_w": 1000, "czi_h": 800}
x0, y0, w, h = K.place_window(big, 200, 50, lambda x, y: x > 1500)
chk("margin: size", (w, h), (200, 200))
chk("margin: edges kept",
    x0 >= 1050 and x0 + w <= 1950 and y0 >= 2050 and y0 + h <= 2750, True)
chk("margin: centre satisfies inside", x0 + w / 2 > 1500, True)
x0, y0, w, h = K.place_window(big, 200, 50, lambda x, y: True)
chk("centre preferred", (x0, y0), (1400, 2300))
x0, y0, w, h = K.place_window({"czi_x0": 0, "czi_y0": 0, "czi_w": 220, "czi_h": 220},
                              200, 50, lambda x, y: True)
chk("no margin fits: centred", (x0, y0), (10, 10))

# ---- match_points ----------------------------------------------------------
lab = blank()
block(lab, 5, 5, 6, 1); block(lab, 5, 25, 6, 2); block(lab, 25, 40, 6, 3)
r = K.match_points(lab, [(7, 7), (27, 7), (42, 27)], 4, WIN)
chk("basic", counts(r), dict(n_human=3, n_detected=3, tp=3, fp=0, fn=0, merges=0, split_candidates=0))
chk("basic: matched pairs", sorted(r["matched"]), [(0, 1), (1, 2), (2, 3)])

lab = blank(); block(lab, 5, 5, 8, 1)
r = K.match_points(lab, [(7, 7), (10, 10)], 4, WIN)
chk("merge", counts(r), dict(n_human=2, n_detected=1, tp=1, fn=1, fp=0, merges=1, split_candidates=0))
chk("merge: one missed point", len(r["missed"]), 1)

lab = blank(); block(lab, 9, 9, 3, 1)           # centroid (10, 10)
chk("tolerance: tol 5 matches", K.match_points(lab, [(13, 10)], 5, WIN)["tp"], 1)
r = K.match_points(lab, [(13, 10)], 1, WIN)
chk("tolerance: tol 1 misses", (r["tp"], r["fn"], r["fp"]), (0, 1, 1))

lab = blank(); block(lab, 5, 5, 6, 1); block(lab, 5, 11, 6, 2)
r = K.match_points(lab, [(7, 7)], 4, WIN)
chk("split candidate", counts(r), dict(n_human=1, n_detected=2, tp=1, fp=1, fn=0, merges=0, split_candidates=1))
r = K.match_points(lab, [(7, 7)], 4, WIN, split_px=2)
chk("split candidate: split_px narrows", r["split_candidates"], 0)

lab = blank(); block(lab, 5, 5, 6, 1); block(lab, 5, 52, 6, 2)
r = K.match_points(lab, [(7, 7)], 4, (0, 0, 50, 40))
chk("centroid outside window ignored", (r["n_detected"], r["fp"], r["tp"]), (1, 0, 1))

lab = blank(); block(lab, 5, 5, 6, 1); block(lab, 5, 9, 6, 2)   # touching pair
r = K.match_points(lab, [(7, 7), (12, 7)], 4, WIN)
chk("two points two labels", (r["tp"], r["merges"]), (2, 0))
lab = blank(); block(lab, 5, 5, 6, 1); block(lab, 5, 20, 6, 2)   # centroids x=7.5, x=22.5
r = K.match_points(lab, [(7, 7), (12, 7)], 11, WIN)   # (12, 7) is background, nearest label 1
chk("background point goes to nearest centroid (merge)",
    (r["tp"], r["merges"], r["fp"], r["fn"]), (1, 1, 1, 1))
r = K.match_points(blank(), [(7, 7)], 4, WIN)
chk("point on empty crop is a miss", (r["tp"], r["fn"], r["missed"]), (0, 1, [0]))
r = K.match_points(blank(), [], 4, WIN)
chk("empty", counts(r), dict(n_human=0, n_detected=0, tp=0, fp=0, fn=0, merges=0, split_candidates=0))

# ---- point sets ------------------------------------------------------------
r = K.match_point_sets([(0, 0), (10, 10), (50, 50)], [(1, 1), (11, 10), (30, 30)], 3)
chk("point sets", r, {"tp": 2, "fp": 1, "fn": 1})
r = K.match_point_sets([(0, 0), (1, 0)], [(0.4, 0)], 3)
chk("point sets one-to-one", r, {"tp": 1, "fp": 0, "fn": 1})

# ---- sampling --------------------------------------------------------------
rows = [{"id": i, "region": "ab"[i % 2], "t": i % 3} for i in range(30)]
a = K.stratified_sample(rows, 12, ("region", "t"), 7)
b = K.stratified_sample(rows, 12, ("region", "t"), 7)
chk("stratified: deterministic", a, b)
chk("stratified: no repeats", len({r["id"] for r in a}), 12)
chk("stratified: all 6 strata first", len({(r["region"], r["t"]) for r in a[:6]}), 6)
chk("stratified: different seed differs", a == K.stratified_sample(rows, 12, ("region", "t"), 8), False)
chk("stratified: n above size", len(K.stratified_sample(rows, 99, ("region",), 1)), 30)

chk("tertile", K.density_tertile([5, 1, 3, 2, 6, 4]), [2, 0, 1, 0, 2, 1])
chk("tertile empty", K.density_tertile([]), [])

# ---- statistics ------------------------------------------------------------
p = K.prf(0, 0, 0)
chk("prf nan", all(math.isnan(v) for v in p), True)
p = K.prf(8, 2, 2)
near("prf precision", p[0], 0.8); near("prf recall", p[1], 0.8); near("prf f1", p[2], 0.8)
near("log_ratio", K.log_ratio(3, 3), 0.0)
near("log_ratio value", K.log_ratio(9, 0), math.log(9.5) - math.log(0.5))
ba = K.bland_altman([0, 0, 0])
chk("bland_altman zero", (ba["bias"], ba["loa_low"], ba["loa_high"], ba["n"]), (0, 0, 0, 3))
ba = K.bland_altman([0.1, -0.1, 0.3, 0.1])
near("bland_altman bias", ba["bias"], 0.1)
near("bland_altman loa", ba["loa_high"] - ba["bias"], 1.96 * float(np.std([0.1, -0.1, 0.3, 0.1], ddof=1)))
s = K.density_slope([1.0, 2.0, 3.0, 4.0], [10, 20, 30, 40])
near("slope", s["slope"], 0.1); near("slope se", s["se"], 0.0, 1e-9)
near("slope ci", s["ci_low"], 0.1, 1e-9)
s = K.density_slope([1, 2], [1, 2])
chk("slope n<3 nan", math.isnan(s["slope"]) and s["n"] == 2, True)
crit = {"recall_min": 0.85, "precision_min": 0.85, "abs_log_bias_max": 0.10}
chk("verdict pass", K.verdict({"recall": 0.9, "precision": 0.85, "bias": -0.05}, crit),
    {"recall": True, "precision": True, "bias": True})
chk("verdict fail", K.verdict({"recall": 0.8, "precision": float("nan"), "bias": 0.2}, crit),
    {"recall": False, "precision": False, "bias": False})

# ---- config ----------------------------------------------------------------
want = {
    "count_check.crops_per_marker": 36, "count_check.background_crops": 4,
    "count_check.crop_um": 120.0, "count_check.seed": 1,
    "count_check.match_tol_frac": 0.5, "count_check.accept.recall_min": 0.85,
    "count_check.accept.precision_min": 0.85,
    "count_check.accept.abs_log_bias_max": 0.10, "qc.merge.enabled": True,
    "qc.merge.area_factor": 2.0, "qc.merge.solidity_min": 0.85,
    "qc.merge.frac_flag": 0.15,
}
spec = {k.path: k for k in C.SPEC}
for path, val in want.items():
    chk("config " + path, spec[path].default if path in spec else "missing", val)
    if path in spec:
        want_cons = ["06a"] if path.startswith("qc.") else ["05e", "06m", "06n"]
        chk("consumers " + path, sorted(spec[path].consumers), want_cons)

print()
if failures:
    print(f"{len(failures)} FAILED")
    sys.exit(1)
print("all passed")
