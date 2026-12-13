"""06m  Count check report: score the saved detections against the clicks.

Runs after 05e, once at least one person has exported points from the count
check page. Nothing is detected again and no count changes: the detected
objects are the label images 05c saved (detection_outlines/<marker>/<uid>.npz),
and the human ones are the points in count_check_points_*.csv.

WHAT IT VALIDATES. Nucleus detection on the plane 05c segments for the marker,
not the positivity cut. It scores every saved label centred in the window,
including labels 06a later leaves out of the per-ROI counts (outside the ROI
shape, on an artifact, off the tissue). Per crop it counts how many scored
labels are absent from results/roi_nuclei.csv for that (scene_uid, marker,
roi_index) (`detected_not_in_roi_nuclei`), and the report gives the total.

WHICH EXPORTS. Every points export 05e's annotation_files() finds (beside the
page, in the export folder, in the backup folder). Only the newest per
annotator is read, newest by the _DD.MM.YYYY_HH.MM stamp in its name (its
mtime when the name has none). An export older than the sample
(count_check_sample.json "created") is ignored and counted in the report: a
new sample reuses crop ids, so its points belong to other crops.

WHICH CROPS. A crop the annotator marked done; a done crop with no points is a
real crop with n_human = 0. A crop not marked done is left out. A crop whose
box has no saved outlines, or whose outlines' origin or shape is no longer the
box's (06l's box_mismatch: 05c or 05a re-run since the sample was drawn), is
skipped with its reason under "Skipped" - never scored against other labels.

MATCHING (ls_count_check.match_points). The labels are cut out of the box with
a margin, so a nucleus on the window edge keeps its true centroid; the
detected objects are the labels whose centroid lies inside the window. The
tolerance is count_check.match_tol_frac x the nucleus diameter in pixels.
Merges count as misses; split candidates are false positives near a match.

AGGREGATES per annotator, marker and region (region ALL for the marker row),
over ROI crops: crops and animals, precision, recall and F1 (with percentile
bootstrap 95% CIs over animals: BOOT_REPS resamples seeded by count_check.seed;
blank with fewer than 6 animals, where it is too coarse and only approximate), the
count bias (mean of log(detected + 0.5) - log(human + 0.5), with a 95% CI
from the same animal bootstrap over the crop log ratios) and its Bland-Altman 95% limits, the density bias (the OLS slope of
that log ratio on the mean of the two densities, ((human + detected) / 2) /
area, per 1000 nuclei/mm2; information, not a pass condition), and recall by
intensity tertile. Intensity is the mean of the plane 05c segments for the
marker (segmented_on) in a disc of radius 0.3 x nucleus diameter around each
human point, read once per crop window from the CZI, divided by the median of
that over the human points in the same crop (relative intensity; NaN for a
crop with fewer than 5 human points, which is then left out of the tertiles;
this removes between-section brightness by design); tertiles
are cut within each marker over every annotator's points. Background crops
give only bg_fp_per_mm2: detections no human point matched, per mm2.

VERDICT per marker, on the point estimates, against the criteria recorded in
count_check_sample.json when the sample was drawn (recall_min, precision_min,
abs_log_bias_max). When the
config's count_check.accept.* differ, the report says so and still uses the
sample-time values.

Two annotators who both marked a crop done are compared point to point with
the same tolerance (ls_count_check.match_point_sets): the ceiling detection
can be held to.

--by-group (off by default) adds a per-group bias table from
results/animal_metadata.csv (06b) and config groups.by_animal. That table is
unblinded and the report says so.

Writes results/qc/count_check_crops.csv, count_check_summary.csv,
count_check_report.md and count_check_bland_altman.png.

    python scripts/06m_count_check_report.py
    python scripts/06m_count_check_report.py --by-group
"""

import argparse
import csv
import datetime
import importlib.util
import math
import os
import re
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# 05e (the sample, the exports, the plane) and 06l (the outlines and their
# checks) are loaded, not imported by name: their file names start with a digit.
E = _load("_e5_for_06m", "05e_count_check.py")
L = _load("_l6_for_06m", "06l_nucleus_features.py")

from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import czi_read as CR  # noqa: E402
import ls_count_check as CC  # noqa: E402
import ls_io as IO  # noqa: E402

D5 = E.D5
G5 = D5.G5
OUT_ROOT = E.OUT_ROOT
RESULTS = os.path.join(OUT_ROOT, "results")
QC_DIR = E.QC_DIR
CROPS_CSV = os.path.join(QC_DIR, "count_check_crops.csv")
SUMMARY_CSV = os.path.join(QC_DIR, "count_check_summary.csv")
REPORT_MD = os.path.join(QC_DIR, "count_check_report.md")
BA_PNG = os.path.join(QC_DIR, "count_check_bland_altman.png")
#: 06a's per-ROI table; its qc_merge_flag column, once there, fills roi_merge_flag.
MEAS_CSV = os.path.join(RESULTS, "roi_measurements.csv")
#: 06b's per-animal table, read only with --by-group.
META_CSV = os.path.join(RESULTS, "animal_metadata.csv")

CROP_COLUMNS = ["annotator", "crop_id", "marker", "region", "scene_uid", "n_human",
                "n_detected", "tp", "fp", "fn", "merges", "split_candidates",
                "human_per_mm2", "log_ratio", "roi_merge_flag",
                "detected_not_in_roi_nuclei"]
SUMMARY_COLUMNS = ["annotator", "marker", "region", "crops", "animals", "precision",
                   "precision_ci_low", "precision_ci_high", "recall", "recall_ci_low",
                   "recall_ci_high", "f1", "bias", "bias_ci_low", "bias_ci_high",
                   "loa_low", "loa_high", "density_slope_per_1000",
                   "slope_ci_low_per_1000", "slope_ci_high_per_1000", "recall_dim",
                   "recall_mid", "recall_bright", "bg_fp_per_mm2", "segmented_on",
                   "pass_recall", "pass_precision", "pass_bias"]

TOL_FRAC = float((CONFIG.get("count_check") or {}).get("match_tol_frac", 0.5))
#: Intensity disc radius, as a fraction of the nucleus diameter.
DISC_FRAC = 0.3
#: Bootstrap replicates (animals resampled) for the recall and precision CIs.
BOOT_REPS = 2000
#: 05c's per-nucleus table: which saved labels it counted.
NUCLEI_CSV = D5.NUCLEI_CSV
#: The criteria that decide pass/fail; any other key in the json is shown only.
PASS_KEYS = ("recall_min", "precision_min", "abs_log_bias_max")

_STAMP = re.compile(r"_(\d{2})\.(\d{2})\.(\d{4})_(\d{2})\.(\d{2})\.csv$", re.I)


# ---- exports -----------------------------------------------------------------

def export_time(path):
    """When an export was made: the stamp in its name, else its mtime."""
    m = _STAMP.search(os.path.basename(path))
    if m:
        d, mo, y, h, mi = (int(v) for v in m.groups())
        try:
            return datetime.datetime(y, mo, d, h, mi)
        except ValueError:
            pass
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


def _parse_time(text):
    try:
        return datetime.datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def since_sample(paths, created):
    """(kept, ignored): the exports made at or after the sample, and the rest.

    The stamp has minute resolution, so `created` is compared to the minute.
    Without a readable `created` nothing is ignored.
    """
    t0 = _parse_time(created)
    if t0 is None:
        return list(paths), []
    t0 = t0.replace(second=0, microsecond=0, tzinfo=None)
    kept, ignored = [], []
    for p in paths:
        (kept if export_time(p) >= t0 else ignored).append(p)
    return kept, ignored


def _read_export(path):
    """(annotator, {crop_id: {"done", "points"}}) of one points export."""
    who, crops = "", {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            who = who or (r.get("annotator") or "").strip()
            cid = (r.get("crop_id") or "").strip()
            if not cid:
                continue
            c = crops.setdefault(cid, {"done": False, "points": []})
            if str(r.get("crop_done") or "").strip() in ("1", "true", "True"):
                c["done"] = True
            x, y = (r.get("x_px") or "").strip(), (r.get("y_px") or "").strip()
            if x and y:
                c["points"].append((float(x), float(y)))
    if not who:
        name = _STAMP.sub("", os.path.basename(path))
        who = name[len("count_check_points_"):] if name.startswith(
            "count_check_points_") else name
    return who, crops


def newest_exports(paths):
    """{annotator: path}: each annotator's newest export (stamp, then mtime)."""
    best = {}
    for p in paths:
        who, _crops = _read_export(p)
        key = (export_time(p), os.path.getmtime(p), p)
        if who not in best or key > best[who][0]:
            best[who] = (key, p)
    return {w: v[1] for w, v in best.items()}


def load_annotations(paths):
    """{annotator: {crop_id: {"done": bool, "points": [(x, y), ...]}}}, from the
    newest export per annotator among `paths`."""
    return {w: _read_export(p)[1] for w, p in sorted(newest_exports(paths).items())}


# ---- other inputs -------------------------------------------------------------

def merge_flags(path=None):
    """{(scene_uid, marker, roi_index): flag} from 06a's qc_merge_flag; {} when
    06a has no such column (yet)."""
    path = path or MEAS_CSV
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        if "qc_merge_flag" not in (rd.fieldnames or []):
            return out
        for r in rd:
            try:
                k = (r["scene_uid"], r.get("marker", ""), int(r["roi_index"]))
            except (KeyError, ValueError):
                continue
            out[k] = (r.get("qc_merge_flag") or "").strip()
    return out


def nucleus_ids(keys, path=None):
    """{(scene_uid, marker, roi_index): {nucleus_id}} from 05c's roi_nuclei.csv,
    for `keys` only; None without the file (or without those columns)."""
    path = path or NUCLEI_CSV
    if not os.path.exists(path):
        return None
    want = {(u, m, int(i)) for u, m, i in keys}
    out = {k: set() for k in want}
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.reader(fh)
        head = next(rd, None) or []
        try:
            iu, im, ir, ino = (head.index(c) for c in
                               ("scene_uid", "marker", "roi_index", "nucleus_id"))
        except ValueError:
            return None
        top = max(iu, im, ir, ino)
        for row in rd:
            if len(row) <= top:
                continue
            try:
                k = (row[iu], row[im], int(row[ir]))
            except ValueError:
                continue
            if k in want:
                try:
                    out[k].add(int(float(row[ino])))
                except ValueError:
                    pass
    return out


def groups_by_animal(path=None):
    """{animal: group} from 06b's animal_metadata.csv and config groups.by_animal
    (which wins); None without 06b's table."""
    path = path or META_CSV
    if not os.path.exists(path):
        return None
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("animal"):
                out[r["animal"]] = (r.get("treatment") or r.get("group") or "").strip()
    for a, g in ((CONFIG.get("groups") or {}).get("by_animal") or {}).items():
        out[a] = str(g)
    return out


def criteria_in_force(meta):
    """(criteria, note): the sample-time criteria, and a sentence when the
    config's differ from them (or when the sample recorded none)."""
    now = {k: float(E.CRITERIA[k]) for k in PASS_KEYS}
    saved = meta.get("criteria") or {}
    if not all(k in saved for k in PASS_KEYS):
        return dict(E.CRITERIA), ("The sample recorded no acceptance criteria; the "
                                  "config's `count_check.accept.*` are used.")
    crit = dict(saved)
    diff = [k for k in PASS_KEYS if float(saved[k]) != now[k]]
    if not diff:
        return crit, ""
    return crit, ("The config's criteria now differ from those fixed when the sample "
                  "was drawn (" + ", ".join(f"`{k}` {now[k]:g} now, {float(saved[k]):g} "
                                            f"then" for k in diff)
                  + "); the sample-time values are used.")


# ---- crops ----------------------------------------------------------------------

class Crops:
    """The labels around each crop window, loaded once per section."""

    def __init__(self, diam_um):
        self.diam_um = diam_um
        self._boxes = {}
        self._outlines = {}

    def boxes(self, marker, uid):
        if marker not in self._boxes:
            G5.use_marker(marker)
            by_sec = {}
            if os.path.exists(G5.BOX_CSV):
                for b in G5.load_csv(G5.BOX_CSV):
                    by_sec.setdefault(b["scene_uid"], []).append(b)
            self._boxes[marker] = by_sec
        return self._boxes[marker].get(uid, [])

    def outlines(self, marker, uid):
        k = (marker, uid)
        if k not in self._outlines:
            path = D5.outline_path(marker, uid)
            self._outlines[k] = L.load_outlines(marker, uid) if os.path.exists(path) else None
        return self._outlines[k]

    def prepare(self, row):
        """(crop, None) or (None, reason). `crop` holds the labels cut out of the
        box with a margin, the window in that frame, the shift from window to
        frame and the tolerance in px."""
        marker, uid, ri = row["marker"], row["scene_uid"], int(row["roi_index"])
        outlines = self.outlines(marker, uid)
        if outlines is None:
            return None, (f"no saved outlines (detection_outlines/{marker}/{uid}.npz "
                          f"is missing)")
        boxes = self.boxes(marker, uid)
        why = L.box_mismatch(outlines, ri, boxes)
        if why:
            return None, why
        labels, bx, by = outlines[ri]
        x0, y0, w, h = (int(row[k]) for k in ("x0", "y0", "w", "h"))
        bh, bw = labels.shape
        if x0 < bx or y0 < by or x0 + w > bx + bw or y0 + h > by + bh:
            return None, f"roi{ri:02d}: the crop window is no longer inside its box"
        um_px = float(row["um_per_px"])
        diam_px = self.diam_um / um_px
        m = int(math.ceil(2 * diam_px))
        lx0, ly0 = max(0, x0 - bx - m), max(0, y0 - by - m)
        lx1, ly1 = min(bw, x0 - bx + w + m), min(bh, y0 - by + h + m)
        sx, sy = x0 - bx - lx0, y0 - by - ly0
        return {"labels": np.asarray(labels[ly0:ly1, lx0:lx1]), "window": (sx, sy, w, h),
                "shift": (sx, sy), "tol_px": TOL_FRAC * diam_px, "diam_px": diam_px,
                "area_mm2": w * h * um_px ** 2 / 1e6}, None


def disc_means(raw, points, radius):
    """Mean of `raw` in a disc of `radius` px around each (x, y) (pixel centres
    at +0.5); the nearest pixel when the disc holds none."""
    h, w = raw.shape
    yy, xx = np.mgrid[:h, :w]
    out = []
    for x, y in points:
        mask = (xx + 0.5 - x) ** 2 + (yy + 0.5 - y) ** 2 <= radius * radius
        if mask.any():
            out.append(float(raw[mask].mean()))
        else:
            out.append(float(raw[min(h - 1, max(0, int(y))), min(w - 1, max(0, int(x)))]))
    return out


#: Fewest human points in a crop for its intensities to be made relative.
MIN_INTENSITY_POINTS = 5


def relative_to_median(values):
    """Each value over the median of the finite values (NaN kept; NaN for all
    when that median is not above zero, or the crop has fewer than
    MIN_INTENSITY_POINTS points: a median of a few points is too noisy to
    divide by). One crop's intensities are put on a common footing this way
    before tertiles are cut across sections."""
    if len(values) < MIN_INTENSITY_POINTS:
        return [CC.NAN] * len(values)
    fin = [v for v in values if v == v]
    med = float(np.median(fin)) if fin else CC.NAN
    if not med == med or med <= 0:
        return [CC.NAN] * len(values)
    return [v / med if v == v else CC.NAN for v in values]


def read_windows(rows):
    """({crop_id: window array}, [notes]): each row's window off the plane 05c
    segments for its marker (05e.read_windows), one CZI opening per section."""
    got, notes = {}, []

    def gone(uid, marker, rs):
        notes.append(f"{uid} ({marker}): no geometry; intensity not read for "
                     f"{len(rs)} crop(s)")

    for label, unit in E.read_windows(rows, gone):
        try:
            got.update(D5.per_section(unit, label=label))
        except Exception as exc:                            # noqa: BLE001
            if D5.is_stop(exc):
                raise
            notes.append(f"{label}: intensity not read ({exc})")
    return got, notes


# ---- scoring -----------------------------------------------------------------

def score(sample, ann, crops_ctx, windows, flags, counted_ids=None):
    """Per (annotator, done crop) records, in sample order.

    `counted_ids` is nucleus_ids(): with it, each record carries how many of
    the scored detected labels are absent from roi_nuclei.csv."""
    recs = []
    for who in sorted(ann):
        for row in sample:
            cid = row["crop_id"]
            a = ann[who].get(cid)
            if not a or not a["done"] or cid not in crops_ctx:
                continue
            ctx = crops_ctx[cid]
            sx, sy = ctx["shift"]
            pts = [(x + sx, y + sy) for x, y in a["points"]]
            res = CC.match_points(ctx["labels"], pts, ctx["tol_px"], ctx["window"])
            ints = [CC.NAN] * len(pts)
            if cid in windows:
                ints = relative_to_median(
                    disc_means(windows[cid], a["points"], DISC_FRAC * ctx["diam_px"]))
            scored = sorted({lab for _i, lab in res["matched"]} | set(res["false"]))
            key = (row["scene_uid"], row["marker"], int(row["roi_index"]))
            absent = ("" if counted_ids is None
                      else sum(1 for lab in scored if lab not in counted_ids.get(key, set())))
            hit = {i for i, _lab in res["matched"]}
            counted = sorted(hit | set(res["missed"]))
            flag = flags.get((row["scene_uid"], row["marker"], int(row["roi_index"])), "")
            recs.append({
                "annotator": who, "crop_id": cid, "marker": row["marker"],
                "region": row["region"], "scene_uid": row["scene_uid"],
                "animal": row.get("animal", ""), "background": row["roi_kind"] == "background",
                "area_mm2": ctx["area_mm2"],
                **{k: res[k] for k in ("n_human", "n_detected", "tp", "fp", "fn", "merges",
                                       "split_candidates")},
                "human_per_mm2": res["n_human"] / ctx["area_mm2"],
                "log_ratio": CC.log_ratio(res["n_detected"], res["n_human"]),
                "roi_merge_flag": flag, "detected_not_in_roi_nuclei": absent,
                "points": [(ints[i], i in hit) for i in counted]})
    return recs


def tertile_cuts(recs):
    """{marker: (q1, q2)} over every annotator's ROI points with an intensity
    (relative to the median of the points in the same crop)."""
    vals = {}
    for r in recs:
        if not r["background"]:
            vals.setdefault(r["marker"], []).extend(v for v, _ in r["points"] if v == v)
    return {m: tuple(np.quantile(v, [1 / 3, 2 / 3])) for m, v in vals.items() if len(v) >= 3}


def aggregate(recs, cuts=None, seed=None, boot=True):
    """The summary numbers of a list of ROI crop records.

    The density slope regresses the log ratio on the mean of the two
    densities, ((human + detected) / 2) / area, in 1000 nuclei/mm2, so it is
    per 1000 nuclei/mm2. The recall, precision and bias CIs are a percentile
    bootstrap over animals (BOOT_REPS, seeded by `seed`, count_check.seed when
    None), blank with fewer than CC.MIN_ANIMALS animals. `boot=False` skips
    them (the by-group table does not show them)."""
    tp, fp, fn = (sum(r[k] for r in recs) for k in ("tp", "fp", "fn"))
    p, rc, f = CC.prf(tp, fp, fn)
    ratios = [r["log_ratio"] for r in recs]
    ba = CC.bland_altman(ratios)
    dens = [CC.mean_density_per_1000(r["n_detected"], r["n_human"], r["area_mm2"])
            for r in recs]
    ds = CC.density_slope(ratios, dens)
    sd = E.SEED if seed is None else seed
    bs = {"animals": len({str(r.get("animal", "")) for r in recs}),
          "recall_ci_low": CC.NAN, "recall_ci_high": CC.NAN,
          "precision_ci_low": CC.NAN, "precision_ci_high": CC.NAN}
    bm = {"ci_low": CC.NAN, "ci_high": CC.NAN}
    if boot:
        bs = CC.bootstrap_prf([(r.get("animal", ""), r["tp"], r["fp"], r["fn"]) for r in recs],
                              reps=BOOT_REPS, seed=sd)
        bm = CC.bootstrap_mean([(r.get("animal", ""), r["log_ratio"]) for r in recs],
                               reps=BOOT_REPS, seed=sd)
    out = {"crops": len(recs), "animals": bs["animals"], "tp": tp, "fp": fp, "fn": fn,
           "precision": p, "recall": rc, "f1": f,
           "precision_ci_low": bs["precision_ci_low"],
           "precision_ci_high": bs["precision_ci_high"],
           "recall_ci_low": bs["recall_ci_low"], "recall_ci_high": bs["recall_ci_high"],
           "bias": ba["bias"], "bias_ci_low": bm["ci_low"], "bias_ci_high": bm["ci_high"],
           "loa_low": ba["loa_low"], "loa_high": ba["loa_high"],
           "density_slope_per_1000": ds["slope"], "slope_ci_low_per_1000": ds["ci_low"],
           "slope_ci_high_per_1000": ds["ci_high"], "merges": sum(r["merges"] for r in recs),
           "split_candidates": sum(r["split_candidates"] for r in recs),
           "recall_dim": CC.NAN, "recall_mid": CC.NAN, "recall_bright": CC.NAN}
    if cuts:
        q1, q2 = cuts
        bins = {"recall_dim": [], "recall_mid": [], "recall_bright": []}
        for r in recs:
            for v, hit in r["points"]:
                if v != v:
                    continue
                k = "recall_dim" if v <= q1 else "recall_mid" if v <= q2 else "recall_bright"
                bins[k].append(hit)
        for k, hits in bins.items():
            out[k] = sum(hits) / len(hits) if hits else CC.NAN
    return out


def bg_fp_per_mm2(recs):
    bg = [r for r in recs if r["background"]]
    area = sum(r["area_mm2"] for r in bg)
    return sum(r["fp"] for r in bg) / area if area else CC.NAN


def _f(v, nd=4):
    if v is None or (isinstance(v, float) and v != v):
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        return repr(round(v, nd))
    return v


def summary_rows(recs, sample, criteria, seed=None):
    """Rows of count_check_summary.csv, and {(annotator, marker): verdict}."""
    seg = {}
    for r in sample:
        seg.setdefault(r["marker"], set()).add(r.get("segmented_on", ""))
    cuts = tertile_cuts(recs)
    rows, verdicts = [], {}
    for who, marker in sorted({(r["annotator"], r["marker"]) for r in recs}):
        mine = [r for r in recs if r["annotator"] == who and r["marker"] == marker]
        roi = [r for r in mine if not r["background"]]
        regions = sorted({r["region"] for r in roi})
        for region in ["ALL"] + regions:
            part = roi if region == "ALL" else [r for r in roi if r["region"] == region]
            s = aggregate(part, cuts.get(marker), seed)
            row = {"annotator": who, "marker": marker, "region": region,
                   **{k: _f(s[k]) for k in SUMMARY_COLUMNS if k in s},
                   "segmented_on": "/".join(sorted(seg.get(marker, {""}))),
                   "bg_fp_per_mm2": "", "pass_recall": "", "pass_precision": "",
                   "pass_bias": ""}
            if region == "ALL":
                v = CC.verdict(s, criteria)
                verdicts[(who, marker)] = (s, v)
                row["bg_fp_per_mm2"] = _f(bg_fp_per_mm2(mine), 2)
                row["pass_recall"], row["pass_precision"], row["pass_bias"] = (
                    _f(v["recall"]), _f(v["precision"]), _f(v["bias"]))
            rows.append(row)
    return rows, verdicts


def agreement(ann, sample, crops_tol):
    """[(a, b, marker, crops, f1, ba)]: each pair of annotators over the crops
    both marked done, matched point to point with each crop's tolerance."""
    by_id = {r["crop_id"]: r for r in sample}
    out = []
    names = sorted(ann)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            both = [c for c in by_id if c in crops_tol
                    and by_id[c]["roi_kind"] != "background"
                    and (ann[a].get(c) or {}).get("done") and (ann[b].get(c) or {}).get("done")]
            for marker in sorted({by_id[c]["marker"] for c in both}):
                cs = [c for c in both if by_id[c]["marker"] == marker]
                tp = fp = fn = 0
                ratios = []
                for c in cs:
                    pa, pb = ann[a][c]["points"], ann[b][c]["points"]
                    m = CC.match_point_sets(pa, pb, crops_tol[c])
                    tp, fp, fn = tp + m["tp"], fp + m["fp"], fn + m["fn"]
                    ratios.append(CC.log_ratio(len(pb), len(pa)))
                out.append((a, b, marker, len(cs), CC.prf(tp, fp, fn)[2],
                            CC.bland_altman(ratios)))
    return out


# ---- outputs ---------------------------------------------------------------------

def plot_bland_altman(recs, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    roi = [r for r in recs if not r["background"]]
    markers = sorted({r["marker"] for r in roi}) or ["(none)"]
    fig, axes = plt.subplots(1, len(markers), figsize=(4.5 * len(markers), 4), squeeze=False)
    for ax, marker in zip(axes[0], markers):
        mine = [r for r in roi if r["marker"] == marker]
        for n, who in enumerate(sorted({r["annotator"] for r in mine})):
            rs = [r for r in mine if r["annotator"] == who]
            x = [(math.log(r["n_detected"] + 0.5) + math.log(r["n_human"] + 0.5)) / 2
                 for r in rs]
            y = [r["log_ratio"] for r in rs]
            colour = f"C{n % 10}"
            ax.scatter(x, y, s=18, color=colour, label=who)
            ba = CC.bland_altman(y)
            for v, ls in ((ba["bias"], "-"), (ba["loa_low"], "--"), (ba["loa_high"], "--")):
                if v == v:
                    ax.axhline(v, color=colour, ls=ls, lw=0.8)
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_title(marker, fontsize=10)
        ax.set_xlabel("mean log count", fontsize=8)
        ax.set_ylabel("log(detected+0.5) - log(human+0.5)", fontsize=8)
        if mine:
            ax.legend(fontsize=7)
    fig.suptitle("Count check: Bland-Altman per marker (bias solid, 95% limits dashed)",
                 fontsize=10)
    fig.tight_layout()
    tmp = path + ".tmp.png"
    fig.savefig(tmp, dpi=120)
    plt.close(fig)
    os.replace(tmp, path)


def _p(v, nd=3):
    return "" if v is None or v != v else f"{v:.{nd}f}"


def _rng(lo, hi, nd=3):
    return f"{_p(lo, nd)} to {_p(hi, nd)}" if lo == lo and hi == hi else "-"


def _ci(s, k, nd=3):
    """`value (low to high)`, or the value alone when the CI is undefined."""
    lo, hi = s.get(k + "_ci_low", CC.NAN), s.get(k + "_ci_high", CC.NAN)
    v = _p(s.get(k, CC.NAN), nd)
    return f"{v} ({_rng(lo, hi, nd)})" if lo == lo and hi == hi else v


def _pf(ok):
    return "pass" if ok else "FAIL"


def write_report(path, ctx):
    meta, recs = ctx["meta"], ctx["recs"]
    lines = ["# Count check report", ""]
    lines.append(f"Sample drawn {meta.get('created', '(unknown)')}: {ctx['n_sample']} crops. "
                 f"Nucleus diameter {ctx['diam_um']:g} µm; a point with no nucleus under it "
                 f"matches a detection within {TOL_FRAC:g} x that.")
    lines += ["", "**What this checks.** Nucleus detection on the plane 05c segments for "
              "each marker, not the positivity cut: a nucleus counts whether or not it is "
              "above the marker's cut. It scores every saved label centred in the crop "
              "window, including labels that 06a later leaves out of the per-ROI counts "
              "(outside the ROI shape, on an artifact, off the tissue)."]
    nc = ctx.get("not_counted")
    if nc is None:
        lines.append("How many of the scored detections are not in `results/roi_nuclei.csv` "
                     "is not available: that file is missing.")
    else:
        lines.append(f"{nc[0]} of the {nc[1]} detected nuclei scored (over {nc[2]} crops) "
                     f"are not in `results/roi_nuclei.csv` for their ROI, so 05c did not "
                     f"count them there (per crop: `detected_not_in_roi_nuclei` in "
                     f"`{os.path.basename(CROPS_CSV)}`).")
    lines += ["", "## Exports read", "", "| Annotator | File | Made |", "|---|---|---|"]
    for who, p in sorted(ctx["newest"].items()):
        lines.append(f"| {who} | `{os.path.basename(p)}` | {export_time(p):%Y-%m-%d %H:%M} |")
    n_ign = len(ctx["ignored"])
    lines += ["", f"{n_ign} export{'' if n_ign == 1 else 's'} older than the sample "
              f"ignored (a new sample reuses crop ids)."
              + (" Ignored: " + ", ".join(f"`{os.path.basename(p)}`" for p in ctx["ignored"])
                 if n_ign else ""),
              "Only the newest export per annotator is read."]
    for who in sorted(ctx["ann"]):
        nd = sum(1 for r in ctx["sample"] if r["crop_id"] not in
                 {c for c, v in ctx["ann"][who].items() if v["done"]})
        lines.append(f"- {who}: {nd} crop(s) not marked done, left out.")

    crit = ctx["criteria"]
    lines += ["", "## Criteria", "",
              f"Recall at least {float(crit['recall_min']):g}, precision at least "
              f"{float(crit['precision_min']):g}, |mean log ratio| at most "
              f"{float(crit['abs_log_bias_max']):g} (recorded when the sample was drawn; "
              f"the report says when the config differs). Pass or fail is judged on the "
              f"point estimates; the 95% CIs show how far they can be trusted. The "
              f"density slope is shown as information, not a pass condition."]
    if ctx["criteria_note"]:
        lines += ["", "**" + ctx["criteria_note"] + "**"]

    lines += ["", "## Verdict", "",
              "The count bias is the mean log ratio, log(detected + 0.5) - log(human + 0.5). "
              "The 95% CIs of recall, precision and the bias are a percentile bootstrap over "
              f"animals ({BOOT_REPS} resamples, seeded by `count_check.seed`; the bias "
              "resamples animals and takes the mean of their crops' log ratios). A CI is shown "
              f"only with {CC.MIN_ANIMALS}+ animals; a percentile bootstrap over animals is "
              "approximate.", "",
              "| Annotator | Marker | ROI crops | Animals | Recall (95% CI) | "
              "Precision (95% CI) | F1 | Bias (log) (95% CI) | 95% limits | Recall | "
              "Precision | Bias |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (who, marker), (s, v) in sorted(ctx["verdicts"].items()):
        lines.append(f"| {who} | {marker} | {s['crops']} | {s['animals']} | "
                     f"{_ci(s, 'recall')} | {_ci(s, 'precision')} | {_p(s['f1'])} | "
                     f"{_ci(s, 'bias')} | {_rng(s['loa_low'], s['loa_high'])} | "
                     f"{_pf(v['recall'])} | {_pf(v['precision'])} | {_pf(v['bias'])} |")

    lines += ["", "## Per region", "",
              "| Annotator | Marker | Region | Crops | Animals | Recall | Precision | F1 | "
              "Bias |",
              "|---|---|---|---|---|---|---|---|---|"]
    def _c(v):
        return _p(float(v)) if v != "" else ""

    for r in ctx["summary"]:
        if r["region"] != "ALL":
            lines.append(f"| {r['annotator']} | {r['marker']} | {r['region']} | {r['crops']} | "
                         f"{r['animals']} | {_c(r['recall'])} | {_c(r['precision'])} | "
                         f"{_c(r['f1'])} | {_c(r['bias'])} |")

    lines += ["", "## Density bias (information)", "",
              "OLS slope of the log ratio on the mean of the two densities, "
              "((human + detected) / 2) / crop area, per 1000 nuclei/mm² (the slope's unit), "
              "with its 95% CI (t, n - 2 df). The mean is used, as in a Bland-Altman plot, "
              "so the human count is not on both axes. A CI excluding zero means detection "
              "under- or over-counts more where nuclei are dense. Not a pass condition. "
              "The crops of one animal are not independent, so this CI (and the bias CI) "
              "is optimistic when a few animals give most crops.", "",
              "| Annotator | Marker | Slope per 1000 nuclei/mm² | 95% CI |",
              "|---|---|---|---|"]
    for (who, marker), (s, _v) in sorted(ctx["verdicts"].items()):
        lines.append(f"| {who} | {marker} | {_p(s['density_slope_per_1000'], 4) or '-'} | "
                     f"{_rng(s['slope_ci_low_per_1000'], s['slope_ci_high_per_1000'], 4)} |")

    lines += ["", "## Recall by intensity tertile", "",
              f"Intensity: mean of the segmented plane in a disc of {DISC_FRAC:g} x the nucleus "
              "diameter around each human point, divided by the median of that over every "
              "human point in the same crop (relative intensity, so sections stained or "
              "scanned brighter do not fill the top tertile); tertiles of that within each "
              "marker. Crops with fewer than "
              f"{MIN_INTENSITY_POINTS} human points are left out of the tertiles. Dividing by "
              "the crop's own median removes between-section brightness by design, so this "
              "table cannot show lower recall in globally dim sections.", "",
              "| Annotator | Marker | Dim | Mid | Bright |", "|---|---|---|---|---|"]
    for (who, marker), (s, _v) in sorted(ctx["verdicts"].items()):
        lines.append(f"| {who} | {marker} | {_p(s['recall_dim'])} | {_p(s['recall_mid'])} | "
                     f"{_p(s['recall_bright'])} |")
    for n in ctx["intensity_notes"]:
        lines.append(f"- {n}")

    lines += ["", "## Background crops", "",
              "Detections no human point matched, per mm² of background crop.", "",
              "| Annotator | Marker | Crops | False positives per mm² |", "|---|---|---|---|"]
    for who, marker in sorted({(r["annotator"], r["marker"]) for r in recs}):
        bg = [r for r in recs if r["annotator"] == who and r["marker"] == marker
              and r["background"]]
        lines.append(f"| {who} | {marker} | {len(bg)} | {_p(bg_fp_per_mm2(bg), 1)} |")

    lines += ["", "## Merges and splits", "",
              "A merge is one detection holding two or more human points (the extra points "
              "count as misses). A split candidate is an unmatched detection next to a "
              "matched one.", "",
              "| Annotator | Marker | Merges | Split candidates |", "|---|---|---|---|"]
    for (who, marker), (s, _v) in sorted(ctx["verdicts"].items()):
        lines.append(f"| {who} | {marker} | {s['merges']} | {s['split_candidates']} |")
    roi = [r for r in recs if not r["background"]]
    flagged = [r["merges"] for r in roi if r["roi_merge_flag"] in ("1", "True", "true")]
    unflagged = [r["merges"] for r in roi if r["roi_merge_flag"] in ("0", "False", "false")]
    if flagged or unflagged:
        lines += ["", "Merges per crop in ROIs flagged vs not flagged by 06a's merged-nuclei "
                  "check (`qc_merge_flag`):", "",
                  "| ROIs | Crops | Mean merges per crop |", "|---|---|---|"]
        for name, vals in (("flagged", flagged), ("not flagged", unflagged)):
            lines.append(f"| {name} | {len(vals)} | "
                         f"{_p(float(np.mean(vals)) if vals else CC.NAN, 2) or '-'} |")

    lines += ["", "## Agreement between annotators", ""]
    if ctx["agreement"]:
        lines += ["Two people on the same crops, matched point to point: the ceiling "
                  "detection can be held to.", "",
                  "| Annotators | Marker | Crops both done | F1 | Bias (log) | 95% limits |",
                  "|---|---|---|---|---|---|"]
        for a, b, marker, n, f1, ba in ctx["agreement"]:
            lines.append(f"| {a} vs {b} | {marker} | {n} | {_p(f1)} | {_p(ba['bias'])} | "
                         f"{_rng(ba['loa_low'], ba['loa_high'])} |")
    else:
        lines.append("Only one annotator; a second person counting the same crops gives the "
                     "ceiling detection can be held to.")

    if ctx["by_group"] is not None:
        lines += ["", "## By group (unblinded)", ""]
        groups = ctx["by_group"]
        if not groups:
            lines.append("No `results/animal_metadata.csv`: run 06b first.")
        else:
            lines += ["**This table is unblinded**: it uses the treatment groups.", "",
                      "| Annotator | Marker | Group | Crops | Bias (log) | Recall | Precision |",
                      "|---|---|---|---|---|---|---|"]
            for who, marker in sorted({(r["annotator"], r["marker"]) for r in roi}):
                mine = [r for r in roi if r["annotator"] == who and r["marker"] == marker]
                for g in sorted({groups.get(r["animal"], "") for r in mine}):
                    part = [r for r in mine if groups.get(r["animal"], "") == g]
                    s = aggregate(part, seed=int(meta.get("seed", E.SEED)), boot=False)
                    lines.append(f"| {who} | {marker} | {g or '(none)'} | {s['crops']} | "
                                 f"{_p(s['bias'])} | {_p(s['recall'])} | "
                                 f"{_p(s['precision'])} |")

    lines += ["", "## Caveats", "",
              "- The crops of one animal are not independent; the bootstrap CIs resample "
              "animals, the density slope CI does not.",
              "- At the window edge a click inside the frame can belong to a nucleus whose "
              "detected centroid lies just outside it (or the reverse): that click is then a "
              "miss, or that detection is not scored. Matching is not adjusted for this.",
              "- Crops sit at the most central valid position of each ROI box, so ROI edges "
              "are under-sampled."]

    lines += ["", "## Skipped", ""]
    if ctx["skipped"]:
        lines.append("Marked done but not scored: the saved outlines are missing or no "
                     "longer match the crop's box (05c or 05a re-run since the sample was "
                     "drawn).")
        lines += [f"- `{cid}`: {why}" for cid, why in ctx["skipped"]]
    else:
        lines.append("None.")
    lines.append("")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    os.replace(tmp, path)


# ---- main ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--by-group", action="store_true",
                    help="add a per-group bias table from 06b's animal_metadata.csv "
                         "(unblinded; off by default)")
    args = ap.parse_args()

    sample = E.read_sample()
    if not sample:
        print(f"!! no count check sample ({E.SAMPLE_CSV}) - run 05e_count_check.py first")
        return 1
    meta = E.read_meta()
    kept, ignored = since_sample(E.annotation_files(), meta.get("created"))
    if ignored:
        print(f"ignoring {len(ignored)} export(s) older than the sample")
    if not kept:
        print("!! no points exported for this sample yet - count the crops in Curate > "
              "Count check and press Export, then run this again")
        return 1
    newest = newest_exports(kept)
    ann = load_annotations(kept)
    criteria, note = criteria_in_force(meta)
    if note:
        print(note)
    diam_um = float(meta.get("nucleus_diameter_um") or E.NUC_UM)

    done_by_any = {c for a in ann.values() for c, v in a.items() if v["done"]}
    loader = Crops(diam_um)
    ctxs, skipped = {}, []
    for row in sample:
        if row["crop_id"] not in done_by_any:
            continue
        ctx, why = loader.prepare(row)
        if ctx is None:
            skipped.append((row["crop_id"], why))
            print(f"skipped {row['crop_id']}: {why}")
        else:
            ctxs[row["crop_id"]] = ctx

    to_read = [r for r in sample if r["crop_id"] in ctxs and r["roi_kind"] != "background"]
    windows, notes = read_windows(to_read) if to_read else ({}, [])
    for n in notes:
        print("!! " + n)

    counted = nucleus_ids({(r["scene_uid"], r["marker"], int(r["roi_index"]))
                           for r in sample if r["crop_id"] in ctxs})
    recs = score(sample, ann, ctxs, windows, merge_flags(), counted)
    seed = int(meta.get("seed", E.SEED))
    summary, verdicts = summary_rows(recs, sample, criteria, seed)
    not_counted = None
    if counted is not None:
        once = {r["crop_id"]: r for r in recs}
        not_counted = (sum(r["detected_not_in_roi_nuclei"] for r in once.values()),
                       sum(r["n_detected"] for r in once.values()), len(once))
    os.makedirs(QC_DIR, exist_ok=True)
    IO.atomic_write_csv(CROPS_CSV, [{k: _f(r[k], 2 if k == "human_per_mm2" else 4)
                                     for k in CROP_COLUMNS} for r in recs], CROP_COLUMNS)
    IO.atomic_write_csv(SUMMARY_CSV, summary, SUMMARY_COLUMNS)
    plot_bland_altman(recs, BA_PNG)
    tol = {c: v["tol_px"] for c, v in ctxs.items()}
    # Agreement needs no labels, but a crop a person could not be scored on is
    # left out of it too, so both tables cover the same crops.
    write_report(REPORT_MD, {
        "meta": meta, "recs": recs, "n_sample": len(sample), "diam_um": diam_um,
        "newest": newest, "ignored": ignored, "ann": ann, "sample": sample,
        "criteria": criteria, "criteria_note": note, "verdicts": verdicts,
        "summary": summary, "intensity_notes": notes, "not_counted": not_counted,
        "agreement": agreement(ann, sample, tol),
        "by_group": (groups_by_animal() or {}) if args.by_group else None,
        "skipped": skipped})
    for (who, marker), (s, v) in sorted(verdicts.items()):
        print(f"{who} {marker}: recall {_p(s['recall'])} ({_pf(v['recall'])}), precision "
              f"{_p(s['precision'])} ({_pf(v['precision'])}), bias {_p(s['bias'])} "
              f"({_pf(v['bias'])}) over {s['crops']} crops")
    print(f"wrote {CROPS_CSV}, {SUMMARY_CSV}, {REPORT_MD}, {BA_PNG}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
