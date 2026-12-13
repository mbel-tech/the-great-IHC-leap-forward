"""06n  Count check: threshold and scale test, on the annotated crops only.

Runs after 06m. Advice for NEW studies: nothing here changes a count, a cut
or a setting, and the study config is never written.

WHICH CROPS. ROI crops (never background crops) that at least one annotator
marked done in their newest export made since the sample (06m's rules). A crop
whose saved outlines are missing or no longer match its box (06l's
box_mismatch, as 06m) is skipped with its reason, as is a crop whose marker is
not segmented by StarDist or whose section has no recorded intensity range
when the marker needs one.

THE RE-RUN. Each crop's WHOLE BOX is read off the plane 05c segments for the
marker and normalised as 05c did (ls_segment.stardist_input with the section
range in results/roi_normalisation.csv when the marker shares one, else the
box's own percentiles). It is then upsampled by 1.0, 1.5 and 2.0 with order-1
interpolation (scipy.ndimage.zoom, grid_mode, so coordinate u lands on u*s);
never downsampled. The boxes are read with 05e's read_windows. The network runs once
per scale. The cut in force is the one 05c stored in the outline npz files
(`settings`; today's config only when absent, and a note says when they differ);
every cut in ls_tune.PROB_GRID (plus the cut in force when it is off
the grid) is one non-maximum suppression of that prediction
(ls_tune.iter_instances), at the nms_thresh in force.

MATCHING. ls_count_check.match_points, as 06m: at scale s the window, the
points (crop px shifted into the box) and the tolerance
(count_check.match_tol_frac x the nucleus diameter) are all multiplied by s.
Each annotator is scored separately.

REPRODUCTION CHECK. At native size and the cut in force, a crop is reproduced
when the re-run has as many labels with a centroid in the window as the saved
outlines do. The report says "reproduced: k of n crops" and lists the rest; a
mismatch means the re-run is not what 05c ran, and the table still reports.

ADVICE per annotator and marker: the cut in force is "fine" when its F1 at
native size is within 0.02 of the best F1 over every scale and cut. Upsampling
is "worth considering for new studies" when the best F1 at 1.5x or 2x beats the
best at native size by more than 0.03. The best is chosen on the same crops it
is scored on, so it is optimistic, and the advice says so.

The CSV's density_slope_per_1000 is 06m's density slope: the log ratio on the
mean of the two densities, per 1000 nuclei/mm2.

Writes results/qc/count_check_rerun.csv and results/qc/count_check_rerun.md,
and nothing else.

    python scripts/06n_count_check_rerun.py
"""

import argparse
import csv
import collections
import importlib.util
import json
import os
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


# 06m (exports, crops, outlines; through it 05e and 06l) is loaded, not
# imported by name: its file name starts with a digit.
M = _load("_m6_for_06n", "06m_count_check_report.py")

import ls_count_check as CC  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_segment as SG  # noqa: E402
import ls_tune as TU  # noqa: E402
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401

E = M.E
D5 = E.D5
QC_DIR = E.QC_DIR
RERUN_CSV = os.path.join(QC_DIR, "count_check_rerun.csv")
RERUN_MD = os.path.join(QC_DIR, "count_check_rerun.md")
COLUMNS = ["annotator", "marker", "scale", "prob_thresh", "crops", "precision", "recall",
           "f1", "bias", "density_slope_per_1000", "in_force"]

#: Upsampling only: never below native size.
SCALES = (1.0, 1.5, 2.0)
#: The cut in force is fine within this much F1 of the best.
FINE_F1 = 0.02
#: Upsampling is worth considering when it gains more than this much F1.
UPSAMPLE_F1 = 0.03
#: Two cuts closer than this are the same cut.
_SAME = 1e-6
_EPS = 1e-9


# ---- pieces ---------------------------------------------------------------------

def upsample(a, s):
    """`a` enlarged by `s` with order-1 interpolation; refuses s < 1."""
    if not s >= 1.0:
        raise ValueError(f"scale {s} would downsample; only 1.0 and up are allowed")
    if s == 1.0:
        return a
    from scipy import ndimage
    # grid_mode maps coordinate u to u * s exactly (the default maps corners to
    # corners, which shifts centroids by up to half a pixel at 2x).
    return ndimage.zoom(np.asarray(a, np.float32), s, order=1, grid_mode=True,
                        mode="nearest")


def saved_settings(marker, uids):
    """([settings], ) the StarDist thresholds 05c recorded in `marker`'s outline npz
    files for sections `uids` (the `settings` key, JSON); files without the key,
    or with an unreadable one, are left out."""
    out = []
    for uid in sorted(set(uids)):
        path = D5.outline_path(marker, uid)
        if not os.path.exists(path):
            continue
        try:
            with np.load(path) as npz:
                if "settings" not in npz.files:
                    continue
                st = json.loads(str(npz["settings"]))
        except (OSError, ValueError, KeyError):
            continue
        if isinstance(st, dict):
            out.append(st)
    return out


def _resolve(st, model):
    th = getattr(model, "thresholds", None)
    prob = st.get("prob_thresh")
    nms = st.get("nms_thresh")
    if prob is None:
        prob = th.prob
    if nms is None:
        nms = th.nms
    return float(prob), float(nms)


def cut_in_force(marker, model, uids=()):
    """(prob_thresh, nms_thresh, source, notes): the cut the saved outlines were made
    with. It is read from the `settings` 05c stored in each npz (the most common
    one when a marker's files disagree); today's config
    (D5.stardist_settings) is the fallback when no npz has the key. `notes` says
    when the files disagree or when today's config differs from the saved cut."""
    today = D5.stardist_settings(marker)
    t_cut = _resolve(today, model)
    saved = saved_settings(marker, uids)
    if not saved:
        return t_cut[0], t_cut[1], f"{today['source']} (today's config; no saved settings)", []
    cuts = [_resolve(st, model) for st in saved]
    common = collections.Counter(cuts).most_common()
    best_n = common[0][1]
    (prob, nms) = sorted(c for c, n in common if n == best_n)[0]
    st = next(s for s, c in zip(saved, cuts) if c == (prob, nms))
    notes = []
    if len(common) > 1:
        notes.append(f"{marker}: the saved outlines disagree on the cut ("
                     + "; ".join(f"prob {c[0]:g}, nms {c[1]:g} in {n} of {len(cuts)} file(s)"
                                 for c, n in common)
                     + f"); the most common, prob {prob:g} and nms {nms:g}, is used.")
    if (abs(prob - t_cut[0]) > _SAME) or (abs(nms - t_cut[1]) > _SAME):
        notes.append(f"{marker}: the saved outlines were made with prob {prob:g} and nms "
                     f"{nms:g}; today's config would use prob {t_cut[0]:g} and nms "
                     f"{t_cut[1]:g}. The saved cut is the one in force here.")
    return prob, nms, f"{st.get('source', 'saved outlines')} (saved with the outlines)", notes


def cuts_for(force):
    """(cuts, in-force cut): PROB_GRID, with `force` added when it is off the grid
    (else the grid point it rounds to)."""
    grid = [float(p) for p in TU.PROB_GRID]
    on = next((g for g in grid if abs(g - force) < _SAME), None)
    if on is not None:
        return grid, on
    return sorted(grid + [float(force)]), float(force)


def recorded_ranges(path=None):
    """{(scene_uid, marker): (lo, hi)} from 05c's roi_normalisation.csv."""
    path = path or D5.NORM_CSV
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                out[(r["scene_uid"], r["marker"])] = (float(r["norm_lo"]), float(r["norm_hi"]))
            except (KeyError, TypeError, ValueError):
                continue
    return out


def targets_for(sample, ann, loader, ranges):
    """([target], [(crop_id, reason)]): the done ROI crops to re-run."""
    done = {c for a in ann.values() for c, v in a.items() if v["done"]}
    targets, skipped = [], []
    for row in sample:
        cid, marker = row["crop_id"], row["marker"]
        if row["roi_kind"] != "roi" or cid not in done:
            continue
        if D5.backend_for(marker) != "stardist":
            skipped.append((cid, f"{marker} is not segmented by StarDist"))
            continue
        norm = None
        if D5.needs_shared_norm(marker):
            norm = ranges.get((row["scene_uid"], marker))
            if norm is None:
                skipped.append((cid, f"no section range for {row['scene_uid']} ({marker}) "
                                     f"in roi_normalisation.csv"))
                continue
        ctx, why = loader.prepare(row)
        if ctx is None:
            skipped.append((cid, why))
            continue
        labels, bx, by = loader.outlines(marker, row["scene_uid"])[int(row["roi_index"])]
        bh, bw = labels.shape
        x0, y0, w, h = (int(row[k]) for k in ("x0", "y0", "w", "h"))
        targets.append({"row": row, "box": (bx, by, bw, bh), "window": (x0 - bx, y0 - by, w, h),
                        "saved": labels, "tol_px": ctx["tol_px"],
                        "area_mm2": ctx["area_mm2"], "norm": norm})
    return targets, skipped


def flat_reason(raw, norm):
    """Why 05c would refuse this box (ls_segment.stardist_labels), or None."""
    if norm is None and raw.size:
        lo, hi = np.percentile(raw, (1, 99.8))
        if not hi > lo and np.ptp(raw) > 0:
            return "the box has no intensity range of its own; 05c does not segment it"
    return None


def rerun_crop(model, raw, t, cuts, nms, points_by_who):
    """[(annotator, scale, cut, match result)] of one crop at every scale and cut."""
    x1 = np.asarray(SG.stardist_input(raw, t["norm"]), np.float32)
    wx, wy, ww, wh = t["window"]
    out = []
    for s in SCALES:
        xs = upsample(x1, s)
        win = (wx * s, wy * s, ww * s, wh * s)
        tol = t["tol_px"] * s
        for p, labels in TU.iter_instances(model, xs, cuts, nms, SG.tiles_for(xs)):
            for who, pts in points_by_who.items():
                scaled = [((x + wx) * s, (y + wy) * s) for x, y in pts]
                res = CC.match_points(labels, scaled, tol, win)
                out.append((who, s, p, {k: res[k] for k in
                                        ("n_human", "n_detected", "tp", "fp", "fn")}))
    return out


def table(recs, force):
    """Rows (floats) per (annotator, marker, scale, cut) from per-crop records
    (annotator, marker, crop_id, scale, cut, result, area_mm2)."""
    groups = {}
    for who, marker, _cid, s, p, res, area in recs:
        groups.setdefault((who, marker, s, p), []).append((res, area))
    rows = []
    for (who, marker, s, p), items in sorted(groups.items()):
        tp, fp, fn = (sum(r[k] for r, _a in items) for k in ("tp", "fp", "fn"))
        prec, rec, f1 = CC.prf(tp, fp, fn)
        ratios = [CC.log_ratio(r["n_detected"], r["n_human"]) for r, _a in items]
        dens = [CC.mean_density_per_1000(r["n_detected"], r["n_human"], a) for r, a in items]
        rows.append({"annotator": who, "marker": marker, "scale": s, "prob_thresh": p,
                     "crops": len(items), "precision": prec, "recall": rec, "f1": f1,
                     "bias": CC.bland_altman(ratios)["bias"],
                     "density_slope_per_1000": CC.density_slope(ratios, dens)["slope"],
                     "in_force": s == 1.0 and abs(p - force[marker]) < _SAME})
    return rows


def _best(rows):
    """The row of highest F1; ties go to the smaller scale, then the lower cut."""
    return max(rows, key=lambda r: (r["f1"], -r["scale"], -r["prob_thresh"]))


def advice(rows, force_cut):
    """Advice lines for one annotator and marker: rows with scale, prob_thresh, f1."""
    ok = [r for r in rows if r["f1"] is not None and r["f1"] == r["f1"]]
    here = next((r for r in ok if r["scale"] == 1.0
                 and abs(r["prob_thresh"] - force_cut) < _SAME), None)
    lines = []
    if here is None:
        lines.append(f"No F1 at the cut in force ({force_cut:g}): no nucleus was clicked or "
                     f"detected in the crops scored, so there is nothing to advise.")
    else:
        best = _best(ok)
        gap = best["f1"] - here["f1"]
        where = f"{best['f1']:.3f} at {best['scale']:g}x, cut {best['prob_thresh']:g}"
        if gap <= FINE_F1 + _EPS:
            lines.append(f"The cut in force ({force_cut:g}) is fine: F1 {here['f1']:.3f}, "
                         f"within {FINE_F1:g} of the best ({where}).")
        else:
            lines.append(f"The cut in force ({force_cut:g}) is not within {FINE_F1:g} F1 of "
                         f"the best: F1 {here['f1']:.3f} against {where}.")
        native = [r for r in ok if r["scale"] == 1.0]
        up = [r for r in ok if r["scale"] > 1.0]
        if native and up:
            bn, bu = _best(native), _best(up)
            gain = bu["f1"] - bn["f1"]
            if gain > UPSAMPLE_F1 + _EPS:
                lines.append(f"Upsampling is worth considering for new studies: F1 "
                             f"{bu['f1']:.3f} at {bu['scale']:g}x (cut {bu['prob_thresh']:g}) "
                             f"against {bn['f1']:.3f} at native size (cut "
                             f"{bn['prob_thresh']:g}), {gain:+.3f}.")
            else:
                lines.append(f"Upsampling does not raise F1 by more than {UPSAMPLE_F1:g} "
                             f"(best {bu['f1']:.3f} at {bu['scale']:g}x against "
                             f"{bn['f1']:.3f} at native size): native size is enough.")
    if here is not None:
        lines.append("The best is chosen on the same crops it is scored on, so its F1 is "
                     "optimistic: a gap this small may not hold on other crops.")
    lines.append("Any change of settings this suggests is for new studies only; existing "
                 "results are unchanged, and this stage writes no settings.")
    return lines


# ---- outputs --------------------------------------------------------------------

def _csv_row(r):
    return {"annotator": r["annotator"], "marker": r["marker"], "scale": repr(float(r["scale"])),
            "prob_thresh": repr(round(float(r["prob_thresh"]), 6)), "crops": r["crops"],
            **{k: M._f(r[k]) for k in ("precision", "recall", "f1", "bias")},
            "density_slope_per_1000": M._f(r["density_slope_per_1000"], 6),
            "in_force": "1" if r["in_force"] else "0"}


def write_report(path, ctx):
    p3 = M._p
    lines = ["# Count check: threshold and scale test", "",
             f"Sample drawn {ctx['meta'].get('created', '(unknown)')}. {ctx['n_crops']} ROI "
             f"crop(s) marked done re-run with StarDist on their whole box, normalised as "
             f"05c did, at " + ", ".join(f"{s:g}x" for s in SCALES) + " (upsampling only, "
             f"order-1), at every cut in PROB_GRID ({TU.PROB_GRID[0]:g} to "
             f"{TU.PROB_GRID[-1]:g}). Matched as 06m does; at scale s the window, the "
             f"points and the tolerance are multiplied by s.", "",
             "**Advice for new studies only.** Existing results are unchanged; this stage "
             "writes no settings.", "",
             "## Cut in force", "",
             "| Marker | prob_thresh | nms_thresh | From | On the grid |", "|---|---|---|---|---|"]
    for marker, (prob, nms, src, on) in sorted(ctx["force"].items()):
        lines.append(f"| {marker} | {prob:g} | {nms:g} | {src} | "
                     f"{'yes' if on else 'no (added at every scale)'} |")

    if ctx.get("notes"):
        lines += [""] + [f"- Note: {n}" for n in ctx["notes"]]
    rep = ctx["repro"]
    bad = [(cid, a, b) for cid, a, b in rep if a != b]
    lines += ["", "## Reproduction", "",
              "At native size and the cut in force, the re-run should have as many nuclei "
              "centred in each window as the saved outlines.", "",
              f"reproduced: {len(rep) - len(bad)} of {len(rep)} crops", ""]
    if bad:
        lines.append("Not reproduced (the re-run is not what 05c ran there; the tables "
                     "below still report):")
        lines += [f"- `{cid}`: re-run {a}, saved {b}" for cid, a, b in bad]
    else:
        lines.append("Every crop reproduced.")

    lines += ["", "## Advice", ""]
    for (who, marker), adv in sorted(ctx["advice"].items()):
        lines += [f"### {who}, {marker}", ""] + [f"- {a}" for a in adv] + [""]
    if not ctx["advice"]:
        lines += ["Nothing scored.", ""]

    lines += ["## Best per scale", "",
              "| Annotator | Marker | Scale | Best cut | F1 | Precision | Recall | Bias (log) |",
              "|---|---|---|---|---|---|---|---|"]
    keys = sorted({(r["annotator"], r["marker"], r["scale"]) for r in ctx["rows"]})
    for who, marker, s in keys:
        part = [r for r in ctx["rows"] if (r["annotator"], r["marker"], r["scale"]) ==
                (who, marker, s) and r["f1"] == r["f1"]]
        if not part:
            continue
        b = _best(part)
        lines.append(f"| {who} | {marker} | {s:g}x | {b['prob_thresh']:g} | {p3(b['f1'])} | "
                     f"{p3(b['precision'])} | {p3(b['recall'])} | {p3(b['bias'])} |")
    lines += ["", f"Every scale and cut: `{os.path.basename(RERUN_CSV)}`. Its "
              "`density_slope_per_1000` is the OLS slope of the log ratio on the mean of the "
              "two densities, ((human + detected) / 2) / crop area, per 1000 nuclei/mm², as "
              "06m reports it.", "",
              "## Skipped", ""]
    if ctx["skipped"]:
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
    ap.parse_args()

    sample = E.read_sample()
    if not sample:
        print(f"!! no count check sample ({E.SAMPLE_CSV}) - run 05e_count_check.py first")
        return 1
    meta = E.read_meta()
    kept, _ignored = M.since_sample(E.annotation_files(), meta.get("created"))
    if not kept:
        print("!! no points exported for this sample yet - count the crops in Curate > "
              "Count check and press Export, then run this again")
        return 1
    ann = M.load_annotations(kept)
    diam_um = float(meta.get("nucleus_diameter_um") or E.NUC_UM)
    targets, skipped = targets_for(sample, ann, M.Crops(diam_um), recorded_ranges())
    for cid, why in skipped:
        print(f"skipped {cid}: {why}")
    if not targets:
        print("!! no done ROI crop to re-run")
        return 1

    model = D5.load_model()
    force, cuts, info, notes = {}, {}, {}, []
    for marker in sorted({t["row"]["marker"] for t in targets}):
        prob, nms, src, why = cut_in_force(
            marker, model, [t["row"]["scene_uid"] for t in targets
                            if t["row"]["marker"] == marker])
        notes += why
        cuts[marker], force[marker] = cuts_for(prob)
        on_grid = len(cuts[marker]) == len(TU.PROB_GRID)
        info[marker] = (force[marker], nms, src, on_grid)

    def gone(uid, marker, rows):
        for r in rows:
            skipped.append((r["crop_id"], f"{uid} ({marker}) has no geometry any more"))

    by_id = {t["row"]["crop_id"]: t for t in targets}
    by_sec = {}
    for t in targets:
        by_sec.setdefault((t["row"]["marker"], t["row"]["scene_uid"]), []).append(t)
    recs, repro = [], []

    def boxes_of():
        # 05e's reader, asked for each box as the window: one section at a time.
        for (_m, _u), ts in sorted(by_sec.items()):
            rows = [{**t["row"], "x0": t["box"][0], "y0": t["box"][1],
                     "w": t["box"][2], "h": t["box"][3]} for t in ts]
            for label, unit in E.read_windows(rows, gone):
                yield label, unit, ts

    for label, unit, ts in boxes_of():
        try:
            boxes = D5.per_section(unit, label=label)
        except Exception as exc:                            # noqa: BLE001
            if D5.is_stop(exc):
                raise
            print(f"!! {label}: not read ({exc})")
            skipped += [(t["row"]["crop_id"], f"box not read ({exc})") for t in ts]
            continue
        for cid, raw in boxes:
            t = by_id[cid]
            marker = t["row"]["marker"]
            why = flat_reason(raw, t["norm"])
            if why:
                skipped.append((cid, why))
                continue
            pts = {w: a[cid]["points"] for w, a in ann.items()
                   if (a.get(cid) or {}).get("done")}
            print(f"{cid}: re-running at {len(SCALES)} scales, {len(cuts[marker])} cuts")
            got = rerun_crop(model, raw, t, cuts[marker], info[marker][1], pts)
            recs += [(w, marker, cid, s, p, res, t["area_mm2"]) for w, s, p, res in got]
            again = next(res["n_detected"] for _w, s, p, res in got
                         if s == 1.0 and abs(p - force[marker]) < _SAME)
            saved = CC.match_points(t["saved"], [], t["tol_px"], t["window"])["n_detected"]
            repro.append((cid, again, saved))

    rows = table(recs, force)
    adv = {}
    for who, marker in sorted({(r["annotator"], r["marker"]) for r in rows}):
        adv[(who, marker)] = advice([r for r in rows if (r["annotator"], r["marker"]) ==
                                     (who, marker)], force[marker])
    os.makedirs(QC_DIR, exist_ok=True)
    IO.atomic_write_csv(RERUN_CSV, [_csv_row(r) for r in rows], COLUMNS)
    order = {r["crop_id"]: i for i, r in enumerate(sample)}
    write_report(RERUN_MD, {
        "meta": meta, "n_crops": len(repro), "rows": rows, "advice": adv,
        "force": info, "notes": notes,
        "repro": sorted(repro, key=lambda x: order.get(x[0], 0)),
        "skipped": skipped})
    ok = sum(1 for _c, a, b in repro if a == b)
    print(f"reproduced: {ok} of {len(repro)} crops")
    for (who, marker), lines in sorted(adv.items()):
        for line in lines[:-1]:
            print(f"{who} {marker}: {line}")
    print(f"wrote {RERUN_CSV}, {RERUN_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
