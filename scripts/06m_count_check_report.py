"""06m  Count check report: score the saved detections against the clicks.

Runs after 05e, once at least one person has exported points from the count
check page. Nothing is detected again and no count changes: the detected
objects are the label images 05c saved (detection_outlines/<marker>/<uid>.npz),
and the human ones are the points in count_check_points_*.csv.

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
over ROI crops: precision, recall, F1, the Bland-Altman bias and 95% limits of
log(detected + 0.5) - log(human + 0.5), the OLS slope of that log ratio on the
human density (information, not a pass condition), and recall by intensity
tertile. Intensity is the mean of the plane 05c segments for the marker
(segmented_on) in a disc of radius 0.3 x nucleus diameter around each human
point, read once per crop window from the CZI; tertiles are cut within each
marker over every annotator's points. Background crops give only
bg_fp_per_mm2: detections no human point matched, per mm2.

VERDICT per marker against the criteria fixed in count_check_sample.json when
the sample was drawn (recall_min, precision_min, abs_log_bias_max). When the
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
                "human_per_mm2", "log_ratio", "roi_merge_flag"]
SUMMARY_COLUMNS = ["annotator", "marker", "region", "crops", "precision", "recall", "f1",
                   "bias", "loa_low", "loa_high", "density_slope", "slope_ci_low",
                   "slope_ci_high", "recall_dim", "recall_mid", "recall_bright",
                   "bg_fp_per_mm2", "segmented_on", "pass_recall", "pass_precision",
                   "pass_bias"]

TOL_FRAC = float((CONFIG.get("count_check") or {}).get("match_tol_frac", 0.5))
#: Intensity disc radius, as a fraction of the nucleus diameter.
DISC_FRAC = 0.3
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


def read_windows(rows):
    """({crop_id: window array}, [notes]): each row's window off the plane 05c
    segments for its marker (05e.plane_for), one CZI opening per section."""
    from pylibCZIrw import czi as pyczi
    got, notes = {}, []
    by_sec, geoms = {}, {}
    for r in rows:
        by_sec.setdefault((r["marker"], r["scene_uid"]), []).append(r)
    for (marker, uid), rs in sorted(by_sec.items()):
        if marker not in geoms:
            G5.use_marker(marker)
            geoms[marker] = ({g["scene_uid"]: g for g in G5.load_csv(G5.GEOM_CSV)}
                             if os.path.exists(G5.GEOM_CSV) else {})
        g = geoms[marker].get(uid)
        if g is None:
            notes.append(f"{uid} ({marker}): no geometry; intensity not read for "
                         f"{len(rs)} crop(s)")
            continue
        path = os.path.join(CONFIG["source_dir"], g["czi_file"])
        plane = E.plane_for(marker)

        def unit(rs=rs, g=g, path=path, plane=plane):
            out = {}
            with CR.open_czi(path, int(float(g.get("scene_w") or 0)) or None,
                             pyczi=pyczi) as doc:
                for r in rs:
                    x0, y0, w, h = (int(r[k]) for k in ("x0", "y0", "w", "h"))
                    raw = CR.read_plane(doc, D5._Rect(x0, y0, w, h), plane,
                                        scene=int(g["scene_index"])).astype(np.float32)
                    if raw.shape != (h, w):
                        raise CR.ReadError(f"{r['crop_id']}: read {raw.shape}, "
                                           f"expected {(h, w)}")
                    out[r["crop_id"]] = raw
            return out

        try:
            got.update(D5.per_section(unit, label=f"{uid} ({g['czi_file']})"))
        except Exception as exc:                            # noqa: BLE001
            if D5.is_stop(exc):
                raise
            notes.append(f"{uid} ({marker}): intensity not read ({exc})")
    return got, notes


# ---- scoring -----------------------------------------------------------------

def score(sample, ann, crops_ctx, windows, flags):
    """Per (annotator, done crop) records, in sample order."""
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
                ints = disc_means(windows[cid], a["points"], DISC_FRAC * ctx["diam_px"])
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
                "roi_merge_flag": flag,
                "points": [(ints[i], i in hit) for i in counted]})
    return recs


def tertile_cuts(recs):
    """{marker: (q1, q2)} over every annotator's ROI points with an intensity."""
    vals = {}
    for r in recs:
        if not r["background"]:
            vals.setdefault(r["marker"], []).extend(v for v, _ in r["points"] if v == v)
    return {m: tuple(np.quantile(v, [1 / 3, 2 / 3])) for m, v in vals.items() if len(v) >= 3}


def aggregate(recs, cuts=None):
    """The summary numbers of a list of ROI crop records."""
    tp, fp, fn = (sum(r[k] for r in recs) for k in ("tp", "fp", "fn"))
    p, rc, f = CC.prf(tp, fp, fn)
    ratios = [r["log_ratio"] for r in recs]
    ba = CC.bland_altman(ratios)
    ds = CC.density_slope(ratios, [r["human_per_mm2"] for r in recs])
    out = {"crops": len(recs), "tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": rc,
           "f1": f, "bias": ba["bias"], "loa_low": ba["loa_low"], "loa_high": ba["loa_high"],
           "density_slope": ds["slope"], "slope_ci_low": ds["ci_low"],
           "slope_ci_high": ds["ci_high"], "merges": sum(r["merges"] for r in recs),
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


def summary_rows(recs, sample, criteria):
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
            s = aggregate(part, cuts.get(marker))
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


def _pf(ok):
    return "pass" if ok else "FAIL"


def write_report(path, ctx):
    meta, recs = ctx["meta"], ctx["recs"]
    lines = ["# Count check report", ""]
    lines.append(f"Sample drawn {meta.get('created', '(unknown)')}: {ctx['n_sample']} crops. "
                 f"Nucleus diameter {ctx['diam_um']:g} µm; a point with no nucleus under it "
                 f"matches a detection within {TOL_FRAC:g} x that.")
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
              f"{float(crit['abs_log_bias_max']):g} (fixed when the sample was drawn). The "
              f"density slope is shown as information, not a pass condition."]
    if ctx["criteria_note"]:
        lines += ["", "**" + ctx["criteria_note"] + "**"]

    lines += ["", "## Verdict", "",
              "| Annotator | Marker | ROI crops | Recall | Precision | F1 | Bias (log) | "
              "95% limits | Recall | Precision | Bias |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for (who, marker), (s, v) in sorted(ctx["verdicts"].items()):
        lines.append(f"| {who} | {marker} | {s['crops']} | {_p(s['recall'])} | "
                     f"{_p(s['precision'])} | {_p(s['f1'])} | {_p(s['bias'])} | "
                     f"{_rng(s['loa_low'], s['loa_high'])} | {_pf(v['recall'])} | "
                     f"{_pf(v['precision'])} | {_pf(v['bias'])} |")

    lines += ["", "## Per region", "",
              "| Annotator | Marker | Region | Crops | Recall | Precision | F1 | Bias |",
              "|---|---|---|---|---|---|---|---|"]
    def _c(v):
        return _p(float(v)) if v != "" else ""

    for r in ctx["summary"]:
        if r["region"] != "ALL":
            lines.append(f"| {r['annotator']} | {r['marker']} | {r['region']} | {r['crops']} | "
                         f"{_c(r['recall'])} | {_c(r['precision'])} | {_c(r['f1'])} | "
                         f"{_c(r['bias'])} |")

    lines += ["", "## Density bias (information)", "",
              "OLS slope of the log ratio on the human density (per mm²), with its 95% CI. "
              "A CI excluding zero means detection under- or over-counts more where nuclei "
              "are dense. Not a pass condition.", "",
              "| Annotator | Marker | Slope | 95% CI |", "|---|---|---|---|"]
    for (who, marker), (s, _v) in sorted(ctx["verdicts"].items()):
        lines.append(f"| {who} | {marker} | {_p(s['density_slope'], 6) or '-'} | "
                     f"{_rng(s['slope_ci_low'], s['slope_ci_high'], 6)} |")

    lines += ["", "## Recall by intensity tertile", "",
              f"Intensity: mean of the segmented plane in a disc of {DISC_FRAC:g} x the nucleus "
              "diameter around each human point; tertiles within each marker.", "",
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
        lines += ["", "Mean merges per crop in ROIs 06a flags as merged: "
                  f"{_p(float(np.mean(flagged)) if flagged else CC.NAN, 2) or '-'} "
                  f"({len(flagged)} crops); unflagged: "
                  f"{_p(float(np.mean(unflagged)) if unflagged else CC.NAN, 2) or '-'} "
                  f"({len(unflagged)} crops)."]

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
                    s = aggregate(part)
                    lines.append(f"| {who} | {marker} | {g or '(none)'} | {s['crops']} | "
                                 f"{_p(s['bias'])} | {_p(s['recall'])} | "
                                 f"{_p(s['precision'])} |")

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

    recs = score(sample, ann, ctxs, windows, merge_flags())
    summary, verdicts = summary_rows(recs, sample, criteria)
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
        "summary": summary, "intensity_notes": notes,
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
