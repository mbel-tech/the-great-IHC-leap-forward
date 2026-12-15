"""Stage 5d - check ROI areas per atlas plate. Warn only.

A hand-drawn outline three times the size of every other outline of that region
on the same atlas plate - drawn too big, too small, under the wrong region or
on the wrong plate - changes a density without any error. This flags such
outlines so they can be looked at again before the long nucleus detection
(05c). Nothing measured changes, no stage is blocked, and the flags are worked
out without the study's treatment groups.

The rule is ls_area_qc (read its docstring): each region outline on a section
is compared with the same region on the same plate in the OTHER animals, each
of which counts once; and a region drawn on both sides of one section is
flagged when left and right differ by more than `qc.roi_area.lr_ratio`.

Reads, per marker, the boxes 05a wrote (`roi_boxes_<marker>.csv`: area_um2 and,
from this version of 05a on, plate_id / side / part / plate_interpolated). Boxes
written by an older 05a carry no plate: they are matched to the export 05a
consumed (`roi_regions_used_<marker>.csv`) by section, region and position.

Writes
    results/qc/roi_area_qc.csv   one row per checked ROI box (scene_uid,
                                 marker, roi_index as 06a numbers them), every
                                 box of one region outline carrying its verdict
    results/qc/roi_area_qc.png   per region, ln area by plate, one colour per
                                 animal, flagged outlines ringed

Run:  python 05d_roi_area_qc.py
"""

import csv
import importlib.util
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_spec = importlib.util.spec_from_file_location("_g5_qc", os.path.join(_HERE, "05a_roi_geometry.py"))
G5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G5)

from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import ls_area_qc as Q  # noqa: E402
import ls_regions as RG  # noqa: E402
import ls_atlas as AT  # noqa: E402
import atlas_polygons as AP  # noqa: E402

QC_DIR = os.path.join(G5.OUT_ROOT, "results", "qc")
# As 05a names a region (misreads corrected, then this study's per-plate renames).
RENAMES = AP.RenameBook(G5.OUT_ROOT)
QC_CSV = os.path.join(QC_DIR, "roi_area_qc.csv")
QC_PNG = os.path.join(QC_DIR, "roi_area_qc.png")

COLUMNS = ["scene_uid", "marker", "roi_index", "animal", "plate_id", "region",
           "side", "area_um2", "unit_area_um2", "n_peer_rois", "n_peer_animals",
           "reference_um2", "ratio", "mod_z", "rule", "flag", "lr_ratio",
           "lr_flag", "plate_interpolated", "reason"]


def _pos(row):
    try:
        return (round(float(row["sec_x"]), 2), round(float(row["sec_y"]), 2))
    except (KeyError, TypeError, ValueError):
        return None


def _plates_beside(marker):
    """{scene_uid: plates row} from the roi_plates file beside the export 05a
    consumed for `marker` (named in roi_regions_used_<marker>.txt), or {}."""
    note = os.path.join(G5.REFORMAT_DIR, f"roi_regions_used_{marker}.txt")
    try:
        with open(note, encoding="utf-8") as fh:
            src = next((ln.split(":", 1)[1].strip() for ln in fh
                        if ln.startswith("source")), "")
    except OSError:
        return {}
    d, b = os.path.split(src)
    p = os.path.join(d, b.replace("roi_regions", "roi_plates"))
    if not src or not os.path.exists(p):
        return {}
    return {r["scene_uid"]: r for r in G5.load_csv(p) if r.get("scene_uid")}


def _export_index(marker):
    """(scene_uid, base region, (x, y)) -> the consumed export's row."""
    p = G5.used_copy_csv(marker)
    if not os.path.exists(p):
        return {}
    out = {}
    for r in G5.load_csv(p):
        pos = _pos(r)
        if pos is None:
            continue
        # As 05a measured it: a misread name of the row's plate set corrected,
        # or an older export would never meet its own box.
        base, _s = Q.base_region(RENAMES.name(r.get("plate_set", ""), r.get("plate_id", ""),
                                              r.get("region") or ""))
        out.setdefault((r["scene_uid"], base, pos), r)
    return out


def is_checked(b):
    """A drawn region outline: not a background disc, not a `__` row, not a disc."""
    if (b.get("roi_kind") or "roi") == "background":
        return False
    if (b.get("region") or "").startswith("__"):
        return False
    shape = b.get("roi_shape") or ("polygon" if b.get("sec_poly") else "disc")
    return shape == "polygon"


def collect(markers=None, pool=None):
    """(rows for ls_area_qc.units, per-row meta, number of boxes not matched).

    `meta` lines up with the rows: scene_uid, marker, roi_index, area_um2.
    """
    markers = list(markers or G5.MARKERS)
    rows, meta, unmatched = [], [], []
    for m in markers:
        p = G5.resolve_paths(m)[1]
        if not os.path.exists(p):
            continue
        boxes = G5.load_csv(p)
        plates = _plates_beside(m)
        index = None
        seen = {}
        for b in boxes:
            uid = b["scene_uid"]
            seen[uid] = seen.get(uid, 0) + 1
            roi_index = seen[uid]
            if not is_checked(b):
                continue
            region = RG.pooled_name(b.get("region") or "", pool)
            plate, side, interp = (b.get("plate_id"), b.get("side"),
                                   b.get("plate_interpolated"))
            if "plate_id" not in b:
                # A box from before 05a carried the plate: match it to the
                # export 05a consumed. Never guessed: unmatched is reported.
                if index is None:
                    index = _export_index(m)
                base, _s = Q.base_region(b.get("region") or "")
                r = index.get((uid, base, _pos(b)))
                if r is None:
                    unmatched.append((uid, b.get("region", "")))
                    continue
                plate, side = r.get("plate_id"), r.get("side")
            pr = plates.get(uid) or {}
            if (pr.get("excluded") or "") == "1":
                continue
            if not interp:
                interp = pr.get("plate_interpolated", "")
            if not plate:
                continue
            try:
                area = float(b.get("area_um2") or "")
            except ValueError:
                continue
            rows.append({"scene_uid": uid, "animal": b.get("animal", ""),
                         "marker": b.get("marker") or m, "plate_id": plate,
                         "region": region, "side": side or "", "area_um2": area,
                         "plate_interpolated": interp})
            meta.append({"scene_uid": uid, "marker": b.get("marker") or m,
                         "roi_index": roi_index, "area_um2": area})
    return rows, meta, unmatched


def _fmt(x, nd=3):
    return "" if x is None else round(x, nd)


def report_rows(rows, meta, s):
    us = Q.units(rows)
    verdict = Q.judge(us, s)
    by_key = {u["key"]: u for u in us}
    out = []
    for r, mt in zip(rows, meta):
        region, suf = Q.base_region(r["region"])
        side = (r["side"] or "").strip().lower() or suf
        key = (r["scene_uid"], r["marker"], region, side)
        v, u = verdict.get(key), by_key.get(key)
        if v is None:
            continue
        out.append({
            "scene_uid": mt["scene_uid"], "marker": mt["marker"],
            "roi_index": mt["roi_index"], "animal": r["animal"],
            "plate_id": r["plate_id"], "region": region, "side": side,
            "area_um2": round(mt["area_um2"], 1),
            "unit_area_um2": round(u["area_um2"], 1),
            "n_peer_rois": v["n_peer_rois"], "n_peer_animals": v["n_peer_animals"],
            "reference_um2": _fmt(v["reference_um2"], 1), "ratio": _fmt(v["ratio"]),
            "mod_z": _fmt(v["mod_z"], 2), "rule": v["rule"], "flag": v["flag"],
            "lr_ratio": _fmt(v["lr_ratio"]), "lr_flag": v["lr_flag"],
            "plate_interpolated": 1 if v["low_confidence"] else 0,
            "reason": v["reason"] + (" (plate interpolated: low confidence)"
                                     if v["low_confidence"] and v["flag"] else ""),
        })
    return out, us, verdict


def plot(us, verdict, path):
    """One panel per region: ln area by plate, a colour per animal, flags ringed."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    regions = sorted({u["region"] for u in us if u["key"] in verdict})
    if not regions:
        return False
    animals = sorted({u["animal"] for u in us})
    cmap = plt.get_cmap("tab20")
    colour = {a: cmap(i % 20) for i, a in enumerate(animals)}
    ncol = min(3, len(regions))
    nrow = math.ceil(len(regions) / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(5 * ncol, 3.2 * nrow), squeeze=False)
    for ax, region in zip(axes.flat, regions):
        mine = [u for u in us if u["region"] == region and u["key"] in verdict]
        plates = sorted({u["plate_id"] for u in mine})
        xi = {p: i for i, p in enumerate(plates)}
        for u in mine:
            v = verdict[u["key"]]
            x = xi[u["plate_id"]] + (sum(map(ord, u["scene_uid"])) % 7 - 3) * 0.04
            ax.scatter([x], [u["area_um2"]], s=18, color=colour[u["animal"]], zorder=2)
            if v["flag"] or v["lr_flag"]:
                ax.scatter([x], [u["area_um2"]], s=90, facecolors="none",
                           edgecolors="red" if v["flag"] == "strong" else "orange",
                           linewidths=1.4, zorder=3)
        ax.set_yscale("log")
        ax.set_title(region, fontsize=9)
        ax.set_xticks(range(len(plates)))
        ax.set_xticklabels([AT.plate_label(p) for p in plates], rotation=90, fontsize=6)
        ax.set_ylabel("area (µm²)", fontsize=7)
    for ax in list(axes.flat)[len(regions):]:
        ax.axis("off")
    fig.suptitle("ROI area per atlas plate (ringed: flagged; orange check, red strong)",
                 fontsize=10)
    fig.tight_layout()
    tmp = path + ".tmp.png"
    fig.savefig(tmp, dpi=150)
    plt.close(fig)
    os.replace(tmp, path)
    return True


def main():
    s = Q.settings(CONFIG)
    pool = RG.active(CONFIG)
    rows, meta, unmatched = collect(pool=pool)
    if not rows:
        # Still write the (header-only) report, so the stage counts as done.
        os.makedirs(QC_DIR, exist_ok=True)
        G5.IO.atomic_write_csv(QC_CSV, [], COLUMNS)
        print("no measured ROI outlines with a plate to check - run 05a first "
              "(disc ROIs and background discs are not checked)")
        print(f"wrote {QC_CSV} (header only)")
        return 0
    out, us, verdict = report_rows(rows, meta, s)
    os.makedirs(QC_DIR, exist_ok=True)
    G5.IO.atomic_write_csv(QC_CSV, out, COLUMNS)
    drew = plot(us, verdict, QC_PNG)

    n_units = len(verdict)
    flagged = [v for v in verdict.values() if v["flag"]]
    strong = [v for v in flagged if v["flag"] == "strong"]
    lr = sum(1 for v in verdict.values() if v["lr_flag"]) // 2
    few = sum(1 for v in verdict.values() if v["rule"] == "too_few_peers")
    print(f"{len(flagged)} of {n_units} region outlines flagged "
          f"({len(strong)} strong); {lr} left/right pairs differ by more than "
          f"{s['lr_ratio']}x")
    if few:
        print(f"  {few} not judged: fewer than {s['min_peer_animals']} other "
              f"animals on that plate")
    if unmatched:
        print(f"  {len(unmatched)} older boxes could not be matched to the export "
              f"05a used, so were not checked: "
              + ", ".join(f"{u} {r}" for u, r in unmatched[:6])
              + (" ..." if len(unmatched) > 6 else ""))
    for r in [r for r in out if r["flag"] or r["lr_flag"]][:15]:
        what = r["reason"] if r["flag"] else f"left/right differ {r['lr_ratio']}x"
        print(f"  {r['flag'] or 'l/r'}: {r['scene_uid']} {r['region']} "
              f"{r['side']} - {what}")
    print(f"wrote {QC_CSV}" + (f" and {os.path.basename(QC_PNG)}" if drew else ""))
    print("Warn only: nothing measured changed. Open the flagged sections in the "
          "ROI curator to check them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
