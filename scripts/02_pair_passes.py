"""Stage 2 - pair the AF568 and AF488 passes onto the same physical sections.

Both passes imaged the same slides, but the scan regions were redrawn each time,
so scene indices do not correspond (AN33_8a has 10 scenes, AN33_8b has 12).
Matching therefore has to go through stage coordinates, not indices.

The slide sits in a kinematic holder, so a reload displaces it by a small rigid
translation. That offset is recovered by voting: every possible pairing casts a
vote for the translation it implies, and the translation with the most inliers
wins. With sections ~7-10 mm apart and reload offsets far smaller, the vote is
unambiguous. Assignment under the winning offset is then solved optimally rather
than greedily, so one bad section cannot cascade.

Produces the canonical `section_uid` that every later stage keys on, and lists
unmatched sections explicitly rather than dropping them.

Run:  python 02_pair_passes.py
"""

import sys
import csv
import json
import os
from collections import defaultdict

import numpy as np
from scipy.optimize import linear_sum_assignment

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_naming as NM  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_paths as LP  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import ls_split as SP  # noqa: E402

OUT_ROOT = CONFIG["out_root"]
MANIFEST_DIR = os.path.join(OUT_ROOT, "manifest")

# The two passes, in declared order. `paired` means "two physical scans of one
# section", not "two scans called AF568 and AF488" - this stage is reachable
# for any paired study (ls_layouts.RESTRICTED), and it used to compute this
# list and then discard it in favour of the two fluorophore names.
#
# Order is the config's, and it is the only thing that decides which pass is
# `a`: they are symmetric here, and the column names below carry the marker's
# own name, so nothing depends on which came first beyond the column order.
MARKERS = tuple(CH.marker_names(CONFIG))

# Tolerances are expressed as fractions of the nearest-neighbour spacing within
# a constellation, never as absolute distances. Scan regions are hand-drawn, so
# a box centre can sit 1-2.5 mm from the section centre even when the two passes
# imaged the identical slide (residuals of 220-2500 um are normal). What
# distinguishes the same slide from a different one is whether the residual is
# small *relative to how far apart the sections are*, which an absolute
# threshold cannot express.
INLIER_TOL_FRAC = 0.45
MAX_MATCH_FRAC = 0.50
SAME_SLIDE_TOL_FRAC = 0.50
# Median residual below this fraction of section spacing = same physical slide.
SAME_SLIDE_MEDIAN_FRAC = 0.35
# Fraction of the smaller constellation that must agree.
SAME_SLIDE_MIN_FRACTION = 0.6
# A kinematic slide holder cannot displace a reloaded slide further than this.
# Without the constraint the vote happily locks onto a one-section shift, which
# scores nearly as well on a regular grid and produced spurious 12 mm offsets.
MAX_RELOAD_UM = 3000.0


def nn_spacing(pts):
    """Median nearest-neighbour distance - the natural length scale of a slide."""
    if len(pts) < 2:
        return np.inf
    d = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
    np.fill_diagonal(d, np.inf)
    return float(np.median(d.min(axis=1)))


def _fnum(v):
    """A float cell, or nan for a blank one - a scene with no recorded centre
    must load rather than kill the run. nan is NOT ignored by the distance
    maths: one in the cost matrix makes linear_sum_assignment raise, so main()
    takes these scenes out before matching (has_centre) and lists them."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def has_centre(r):
    """Whether a scene can be placed at all. A section cannot be paired by a
    position it has not got."""
    return bool(np.isfinite(r["center_x_um"]) and np.isfinite(r["center_y_um"]))


def _um(v):
    """A centre for pairs.csv: blank, not the string 'nan', when there is none."""
    return round(v, 1) if np.isfinite(v) else ""


def load_scenes():
    path = os.path.join(MANIFEST_DIR, "manifest_scenes.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["slide"] = int(r["slide"])
        r["scene_index"] = int(r["scene_index"])
        r["slide_serial"] = int(r["slide_serial"])
        r["section_order"] = int(r["section_order"])
        r["center_x_um"] = _fnum(r["center_x_um"])
        r["center_y_um"] = _fnum(r["center_y_um"])
    return rows


def choose_variants(rows):
    """One variant per (animal, slide, marker).

    Where a slide was re-scanned (e.g. AN1_8b and AN1_8c, or AN1_7a and AN1_7b-) prefer
    the variant with more scenes, then the earlier letter. Stage 1's focus
    scores can override this later via manifest/chosen_variants.csv.

    A reagent control is never the chosen scan of a slide that has a stained
    one: flagged scenes (from config, through ls_reagent_controls.expand, not
    the manifest column) do not count, so a control scan with more scenes
    than the stained scan cannot win, and an override naming a scan with no
    stained scene is not followed. The chosen scan keeps all its rows: a
    single control section on a stained slide is still paired.

    NOR DOES A CONTROL SCAN VANISH. A scan whose every scene is a reagent
    control is carried as an entry of its own, keyed (animal + "#rc", slide,
    marker) - the series 00 numbered it in - beside the stained pick, so it
    is matched with the other pass's control scan, reaches pairs.csv and 04i
    carries its curation over like any other section. Before, a control that
    shared (animal, slide, marker) with a stained scan was simply not chosen:
    no pairs.csv row, so 04m called it unpaired, 04n held it back and the
    report never saw it. Among several control scans of one slide the choice
    is made as for stained re-scans. The "#rc" key is internal: it is never
    written to a file (main() writes the real animal).
    """
    override_path = os.path.join(MANIFEST_DIR, "chosen_variants.csv")
    overrides = {}
    if os.path.exists(override_path):
        with open(override_path, newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            # A person writes this file: a missing column is a refusal naming
            # the file and the column, not a bare KeyError (00 reads it too).
            for col in ("animal", "slide", "marker_channel", "variant"):
                IO.pick_column(rd.fieldnames, col, what=override_path)
            for r in rd:
                overrides[(r["animal"], int(r["slide"]), r["marker_channel"])] = r["variant"]
        print(f"Loaded {len(overrides)} variant override(s)")

    lookup = RC.expand(CONFIG, rows)
    by_key = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_key[(r["animal"], r["slide"], r["marker_channel"])][r["variant"]].append(r)

    chosen, notes = {}, []
    for key, variants in by_key.items():
        stained = {v: [r for r in rs
                       if not RC.is_control(lookup, r["scene_uid"], r["marker_channel"])]
                   for v, rs in variants.items()}
        stained = {v: rs for v, rs in stained.items() if rs}
        controls = {v: rs for v, rs in variants.items() if v not in stained}
        rc_key = (key[0] + RC.RC_SERIES, key[1], key[2])
        for series_key, pool in ((key, stained), (rc_key, controls)):
            if not pool:
                continue
            if key in overrides and overrides[key] in pool:
                pick = overrides[key]
            else:
                pick = sorted(pool, key=lambda v: (-len(pool[v]), v))[0]
            chosen[series_key] = variants[pick]
            # variant_choices.csv is read by 01d to drop superseded re-scans,
            # keyed by the real animal: the stained pick, or the control pick
            # of a slide that has no stained scan (01d keeps reagent controls
            # either way).
            if len(variants) > 1 and (series_key == key or not stained):
                notes.append(
                    {
                        "animal": key[0], "slide": key[1], "marker_channel": key[2],
                        "chosen_variant": pick,
                        "candidates": "|".join(f"{v}({len(variants[v])})"
                                               for v in sorted(variants)),
                        "source": "override" if overrides.get(key) == pick else "most_scenes",
                    }
                )
    return chosen, notes


def best_offset(a_pts, b_pts, inlier_tol):
    """Translation taking A onto B, chosen by inlier vote."""
    if not len(a_pts) or not len(b_pts):
        return np.array([0.0, 0.0]), 0
    INLIER_TOL_UM = inlier_tol

    best, best_score = np.array([0.0, 0.0]), (-1, np.inf)
    candidates = [np.array([0.0, 0.0])]
    candidates += [b - a for a in a_pts for b in b_pts]

    for offset in candidates:
        if np.linalg.norm(offset) > MAX_RELOAD_UM:
            continue
        shifted = a_pts + offset
        d = np.linalg.norm(shifted[:, None, :] - b_pts[None, :, :], axis=2)
        nearest = d.min(axis=1)
        inliers = int((nearest <= INLIER_TOL_UM).sum())
        # Tie-break on residual: a one-section shift can match the inlier count
        # of the true offset but never its residual.
        residual = float(nearest[nearest <= INLIER_TOL_UM].sum()) if inliers else np.inf
        if (inliers, -residual) > (best_score[0], -best_score[1]):
            best, best_score = offset, (inliers, residual)
    best_inliers = best_score[0]

    # Refine on the inlier set so the estimate is not tied to one arbitrary pair.
    shifted = a_pts + best
    d = np.linalg.norm(shifted[:, None, :] - b_pts[None, :, :], axis=2)
    nearest = d.argmin(axis=1)
    keep = d.min(axis=1) <= INLIER_TOL_UM
    if keep.any():
        refined = np.mean(b_pts[nearest[keep]] - a_pts[keep], axis=0)
        # Refinement is unconstrained, so re-apply the physical limit rather
        # than let a skewed inlier set drag the estimate past it.
        if np.linalg.norm(refined) <= MAX_RELOAD_UM:
            best = refined
    return best, best_inliers


def match_slide(a_rows, b_rows):
    """Optimal 1:1 assignment under the recovered offset, plus a same-slide call.

    The two passes are only the same physical slide if the constellations agree
    tightly after a small translation. Where they do not - for example a
    2-row layout in one pass against a 3-row grid in the other with a 4 mm
    origin shift -
    forcing matches would invent correspondences that do not exist.
    """
    a_pts = np.array([[r["center_x_um"], r["center_y_um"]] for r in a_rows])
    b_pts = np.array([[r["center_x_um"], r["center_y_um"]] for r in b_rows])

    scale = min(nn_spacing(a_pts), nn_spacing(b_pts))
    if not np.isfinite(scale):
        scale = 8000.0
    offset, votes = best_offset(a_pts, b_pts, INLIER_TOL_FRAC * scale)

    cost = np.linalg.norm((a_pts + offset)[:, None, :] - b_pts[None, :, :], axis=2)
    rows_i, cols_i = linear_sum_assignment(cost)
    assigned = [(i, j, float(cost[i, j])) for i, j in zip(rows_i, cols_i)]

    tight = [d for _, _, d in assigned if d <= SAME_SLIDE_TOL_FRAC * scale]
    fraction = len(tight) / max(min(len(a_rows), len(b_rows)), 1)
    median_residual = float(np.median([d for _, _, d in assigned])) if assigned else float("nan")
    same_slide = (
        fraction >= SAME_SLIDE_MIN_FRACTION
        and median_residual <= SAME_SLIDE_MEDIAN_FRAC * scale
    )

    pairs, used_a, used_b = [], set(), set()
    if same_slide:
        for i, j, d in assigned:
            if d <= MAX_MATCH_FRAC * scale:
                pairs.append((a_rows[i], b_rows[j], d))
                used_a.add(i)
                used_b.add(j)

    unmatched_a = [a_rows[i] for i in range(len(a_rows)) if i not in used_a]
    unmatched_b = [b_rows[j] for j in range(len(b_rows)) if j not in used_b]
    diagnostics = {
        "same_slide": same_slide,
        "tight_fraction": round(fraction, 3),
        "median_residual_um": round(median_residual, 1),
        "votes": votes,
    }
    return pairs, unmatched_a, unmatched_b, offset, diagnostics


def _half_place(rec, row):
    """A half's place in its scene in micrometres from the scene's centre."""
    off = SP.half_offset(rec, row["scene_uid"])
    if off is None:
        return None
    try:
        return np.array([off[0] * float(row["width_um"]), off[1] * float(row["height_um"])])
    except (KeyError, TypeError, ValueError):
        return np.array(off, float)


def expand_entry(e, halves_of, rec, marker_a, marker_b):
    """[(suffix, entry)] for one numbered position: itself, or its halves.

    02 pairs PARENT scenes; a scene cut in two (ls_split) is expanded only here,
    so nothing about the matching, the variant choice or anybody else's
    section_uid depends on a cut. Both passes cut: each half pairs with the
    partner half at the same place in its scene. One pass cut: its halves and
    the uncut partner are all unpaired - the owner cuts each scan by hand, and
    pairing one half with the whole of the other scan's two sections would
    carry its rotation onto the wrong tissue (04i).
    """
    a, b = e["a"], e["b"]
    ha = halves_of.get(a["scene_uid"]) if a else None
    hb = halves_of.get(b["scene_uid"]) if b else None
    if not ha and not hb:
        return [("", e)]
    def part(r):
        return SP.part_of(r["scene_uid"]) or 0
    if ha and hb:
        ha, hb = sorted(ha, key=part), sorted(hb, key=part)
        pa = [_half_place(rec, r) for r in ha]
        pb = [_half_place(rec, r) for r in hb]
        swap = False
        if len(ha) == 2 and len(hb) == 2 and all(p is not None for p in pa + pb):
            same = np.linalg.norm(pa[0] - pb[0]) + np.linalg.norm(pa[1] - pb[1])
            cross = np.linalg.norm(pa[0] - pb[1]) + np.linalg.norm(pa[1] - pb[0])
            swap = cross < same
        if swap:
            hb = [hb[1], hb[0]]
        return [(f"-{part(x)}", dict(e, a=x, b=y)) for x, y in zip(ha, hb)]
    cut, other = (ha, b) if ha else (hb, a)
    cut_marker, other_marker = (marker_a, marker_b) if ha else (marker_b, marker_a)
    out = []
    for r in sorted(cut, key=part):
        status = f"unmatched_{cut_marker}" if other else e["status"]
        out.append((f"-{part(r)}", dict(e, a=r if ha else None, b=None if ha else r,
                                       dist="", status=status)))
    if other:
        out.append(("", dict(e, a=None if ha else other, b=other if ha else None,
                             dist="", status=f"unmatched_{other_marker}")))
    return out


def main():
    rows = load_scenes()
    # A scene cut in two in the ROI curator is paired as the one scene it is,
    # and expanded into its halves only when the positions are numbered.
    split_rec = SP.load(OUT_ROOT)
    rows, halves_of = SP.collapse_rows(rows)
    chosen, variant_notes = choose_variants(rows)

    # THE TWO PASSES COME FROM THE STUDY. This was `marker_a, marker_b =
    # "AF568", "AF488"`, three lines under a `markers = sorted({...})` whose
    # result it discarded. For any other paired study `chosen.get((animal,
    # slide, "AF568"))` was [] for every slide, the "only one pass present"
    # branch then iterated an empty list, nothing was appended, and _write
    # printed "(nothing to write for pairs.csv)". The warning below did not
    # fire - there really were two markers - so that one line was the only
    # sign that stage 2 had produced nothing at all.
    #
    # A stop rather than a warning: 02 pairs sections between exactly two
    # passes, and there is no sensible thing for it to do with one or three.
    # Carrying on printed a warning and then wrote an empty pairs.csv, which
    # reads exactly like a study where nothing happened to pair.
    if len(MARKERS) != 2:
        raise SystemExit(
            f"02 pairs two passes of the same physical sections; this study "
            f"declares {list(MARKERS)}. Fix acquisition.markers in "
            f"{CONFIG_PATH}, or - if the study really has one scan per section "
            f"carrying every marker - set acquisition.layout to multiplex, "
            f"which skips this stage.")
    marker_a, marker_b = MARKERS

    # What the manifest actually holds, against what the study declared. A
    # channel nobody declared is a hard stop, not a note: `chosen` is keyed on
    # it, only marker_a and marker_b are ever looked up, and every scene of a
    # third channel would drop out of pairs.csv without appearing in any count.
    seen = sorted({r["marker_channel"] for r in rows})
    undeclared = [m for m in seen if m not in MARKERS]
    if undeclared:
        raise SystemExit(
            f"manifest_scenes.csv carries marker channel(s) {undeclared} that "
            f"{CONFIG_PATH} does not declare (acquisition.markers = "
            f"{list(MARKERS)}). Their scenes would be dropped silently.")
    if len(seen) != 2:
        print(f"  !! the manifest carries {seen}, not both declared passes "
              f"{list(MARKERS)} - every section will come out as only_<marker>")

    # Derived column and status names. `slug("AF568")` is "af568", which is the
    # literal this stage has always written, so the live pairs.csv header comes
    # back character for character and no fallback is needed - pinned in
    # tests/test_layouts.py rather than left as a coincidence. The STATUS
    # values keep the marker name verbatim, because that is what is on disk in
    # the marker_channel column and in every overview path.
    a_slug, b_slug = LP.slug(marker_a), LP.slug(marker_b)

    animals = sorted({r["animal"] for r in rows}, key=NM.natural_key)
    pair_rows, offset_rows, no_centre = [], [], []

    for animal in animals:
        # The animal's stained series, then its reagent-control series: a
        # control scan is matched only against the other pass's control scan,
        # never against a stained one, and numbered after the stained
        # sections, so the donor's section_uids do not move.
        ordered = []
        for series in (animal, animal + RC.RC_SERIES):
            slides = sorted({k[1] for k in chosen if k[0] == series})
            entries = []
            n_offsets = len(offset_rows)

            for slide in slides:
                a_all = chosen.get((series, slide, marker_a), [])
                b_all = chosen.get((series, slide, marker_b), [])

                # A scene with no recorded centre cannot be matched by position,
                # and its nan would poison the whole slide's cost matrix. It keeps
                # its own row in pairs.csv, as no_centre_<marker>, so it is listed
                # rather than dropped - the same rule as every other status here.
                a_rows = [r for r in a_all if has_centre(r)]
                b_rows = [r for r in b_all if has_centre(r)]
                blank = ([(marker_a, r) for r in a_all if not has_centre(r)]
                         + [(marker_b, r) for r in b_all if not has_centre(r)])
                for marker, r in blank:
                    entries.append({"slide": slide, "serial": r["slide_serial"], "marker": marker,
                                    "a": r if marker == marker_a else None,
                                    "b": r if marker == marker_b else None,
                                    "dist": "", "status": f"no_centre_{marker}"})
                    no_centre.append(r["scene_uid"])
                blank_note = (f"; {len(blank)} scene(s) with no centre left out of matching"
                              if blank else "")

                if not a_rows or not b_rows:
                    only = marker_a if a_rows else marker_b
                    other = marker_b if a_rows else marker_a
                    # The other pass was scanned but none of its scenes can be
                    # placed: these are unmatched, not the only pass there is.
                    other_scanned = bool(b_all if a_rows else a_all)
                    for r in (a_rows or b_rows):
                        entries.append({"slide": slide, "serial": r["slide_serial"], "marker": only,
                                        "a": r if a_rows else None, "b": None if a_rows else r,
                                        "dist": "",
                                        "status": (f"unmatched_{only}" if other_scanned
                                                   else f"only_{only}")})
                    offset_rows.append({"animal": animal, "slide": slide,
                                        f"n_{a_slug}": len(a_all),
                                        f"n_{b_slug}": len(b_all), "same_slide": "",
                                        "tight_fraction": "", "median_residual_um": "",
                                        "dx_um": "", "dy_um": "",
                                        "inlier_votes": "", "n_matched": 0,
                                        "note": (f"no {other} scene has a centre" if other_scanned
                                                 else f"only {only} present") + blank_note})
                    continue

                pairs, un_a, un_b, offset, diag = match_slide(a_rows, b_rows)
                same = diag["same_slide"]

                for a, b, dist in pairs:
                    entries.append({"slide": slide, "serial": a["slide_serial"], "marker": marker_a,
                                    "a": a, "b": b, "dist": round(dist, 1), "status": "matched"})
                for r in un_a:
                    entries.append({"slide": slide, "serial": r["slide_serial"], "marker": marker_a,
                                    "a": r, "b": None, "dist": "",
                                    "status": (f"unmatched_{marker_a}" if same
                                               else f"separate_slide_{marker_a}")})
                for r in un_b:
                    entries.append({"slide": slide, "serial": r["slide_serial"], "marker": marker_b,
                                    "a": None, "b": r, "dist": "",
                                    "status": (f"unmatched_{marker_b}" if same
                                               else f"separate_slide_{marker_b}")})

                offset_rows.append({
                    "animal": animal, "slide": slide,
                    f"n_{a_slug}": len(a_all), f"n_{b_slug}": len(b_all),
                    "same_slide": int(same),
                    "tight_fraction": diag["tight_fraction"],
                    "median_residual_um": diag["median_residual_um"],
                    "dx_um": round(float(offset[0]), 1), "dy_um": round(float(offset[1]), 1),
                    "inlier_votes": diag["votes"], "n_matched": len(pairs),
                    "note": ("" if same else "constellations disagree - treat as separate slides")
                            + blank_note,
                })

            if series != animal:
                for r in offset_rows[n_offsets:]:
                    r["note"] = "negative reagent control scan" + ("; " + r["note"] if r["note"] else "")
            entries.sort(key=lambda e: (e["slide"], e["serial"], e["marker"]))
            ordered.extend(entries)

        # Canonical rostro-caudal numbering across the whole animal.
        for position, e0 in enumerate(ordered, start=1):
            for suffix, e in expand_entry(e0, halves_of, split_rec, marker_a, marker_b):
                a, b = e["a"], e["b"]
                pair_rows.append({
                    "section_uid": f"{animal}_sec{position:03d}{suffix}",
                    "animal": animal,
                    "slide": e["slide"],
                    "slide_serial": e["serial"],
                    "status": e["status"],
                    f"{a_slug}_file": a["file"] if a else "",
                    f"{a_slug}_scene": a["scene_index"] if a else "",
                    f"{a_slug}_scene_uid": a["scene_uid"] if a else "",
                    f"{b_slug}_file": b["file"] if b else "",
                    f"{b_slug}_scene": b["scene_index"] if b else "",
                    f"{b_slug}_scene_uid": b["scene_uid"] if b else "",
                    "match_distance_um": e["dist"],
                    "center_x_um": _um((a or b)["center_x_um"]),
                    "center_y_um": _um((a or b)["center_y_um"]),
                })

    # Named, not just counted: the fix is in the manifest (stage 00), and the
    # operator needs to know which scenes to look at.
    if no_centre:
        print(f"  !! {len(no_centre)} scene(s) have no recorded centre and were "
              f"left out of matching (status no_centre_<marker>):")
        for uid in no_centre:
            print(f"       {uid}")

    _write(os.path.join(OUT_ROOT, "pairs.csv"), pair_rows)
    _write(os.path.join(OUT_ROOT, "qc", "pairing_offsets.csv"), offset_rows)
    if variant_notes:
        _write(os.path.join(MANIFEST_DIR, "variant_choices.csv"), variant_notes)

    _report(pair_rows, offset_rows, variant_notes)


def _write(path, rows):
    if not rows:
        print(f"  (nothing to write for {os.path.basename(path)})")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Swapped in, not written in place: a crash part-way through pairs.csv
    # left a truncated one that 03 onwards read as the complete pairing.
    IO.atomic_write_csv(path, rows, list(rows[0].keys()))
    print(f"  wrote {os.path.basename(path)}  ({len(rows)} rows)")


def _report(pair_rows, offset_rows, variant_notes):
    counts = defaultdict(int)
    for r in pair_rows:
        counts[r["status"]] += 1
    total = len(pair_rows)
    matched = counts.get("matched", 0)

    print()
    print("=" * 72)
    print(f"physical sections identified : {total}")
    for status, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {status:<18}: {n}  ({100.0 * n / max(total, 1):.1f}%)")

    dists = [r["match_distance_um"] for r in pair_rows if r["status"] == "matched"]
    if dists:
        print(f"match distance um            : median {np.median(dists):.0f}  p95 {np.percentile(dists, 95):.0f}  max {np.max(dists):.0f}")

    offsets = [(r["dx_um"], r["dy_um"]) for r in offset_rows if r["dx_um"] != ""]
    if offsets:
        dx = [o[0] for o in offsets]
        dy = [o[1] for o in offsets]
        print(f"slide reload offset um       : dx median {np.median(dx):+.0f} (range {min(dx):+.0f}..{max(dx):+.0f})")
        print(f"                               dy median {np.median(dy):+.0f} (range {min(dy):+.0f}..{max(dy):+.0f})")

    by_animal = defaultdict(lambda: defaultdict(int))
    for r in pair_rows:
        by_animal[r["animal"]][r["status"]] += 1
    print("\nper animal (matched / total):")
    for animal in sorted(by_animal, key=NM.natural_key):
        d = by_animal[animal]
        tot = sum(d.values())
        print(f"  {animal:<7} {d.get('matched', 0):>4} / {tot:<4}"
              + ("   " + ", ".join(f"{k}={v}" for k, v in sorted(d.items()) if k != "matched") if len(d) > 1 else ""))

    if variant_notes:
        print(f"\nre-scanned slides resolved: {len(variant_notes)}")
        for n in variant_notes:
            print(f"  {n['animal']} slide {n['slide']} {n['marker_channel']}: chose {n['chosen_variant']} from {n['candidates']} ({n['source']})")

    print("=" * 72)
    print("section_uid in pairs.csv is now the canonical id for every later stage.")


if __name__ == "__main__":
    main()
