"""Stage 4e - register atlas plates to sections with elastix, and carry the
region seeds across.

Adopted from BrainJ, which uses elastix, and paralleled by AnNoBrainer's AirLab
pipeline: **affine first, then a B-spline elastic stage.** Affine absorbs the
gross differences in position, scale and shear; the elastic stage corrects the
local distortion that sectioning and mounting introduce and that no global
transform can. See REFERENCES.md.

Chosen over bUnwarpJ because it is scriptable from Python (`itk-elastix`, an
abi3 wheel that installs on 3.14), needs no JVM, and is the same engine both
reference pipelines use - so the parameters are comparable to published work.

**Direction matters, and it is the classic source of error here.** elastix
computes a transform T with Moving(T(x)) ~ Fixed(x): T maps *fixed* coordinates
into *moving* coordinates, and transformix therefore carries points from fixed
space into moving space. The goal here is to take atlas seed points, which live
in plate space, into section space. So the plate is registered as **fixed** and
the section as **moving**. Registering the intuitive way round would produce a
transform that silently maps the points backwards.

Run:  python 04e_register_elastix.py --limit 6      # try a few, inspect
      python 04e_register_elastix.py                # all confirmed matches
"""

import sys
import argparse
import csv
import json
import os

import importlib.util

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_atlas as AT  # noqa: E402
import atlas_polygons as AP  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_paths as LP  # noqa: E402

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")
# Which plate set to use, from config - resolved through ls_atlas, the one
# place this is answered, rather than a copy of the same lookup carried
# separately in 04k and 04l. The two sets reuse the same plate_NNN names for
# different images, so the three copies could disagree with no error anywhere.
PLATE_SET = AT.set_name(CONFIG)
PLATE_DIR = AT.plate_dir(CONFIG)
MATCH_CSV = os.path.join(OUT_ROOT, "qc", "atlasmatch", "atlas_proposals_v2.csv")
REG_DIR = os.path.join(OUT_ROOT, "registered")

GRID = 256   # reformatted images are GRID x GRID

# The section-directory rule, borrowed rather than restated. See section_dirs.
NAMES = LP.for_config(CONFIG)


def section_dirs():
    """Every directory 04a may have written a section into, in marker order.

    The same list `05c.section_dirs` and `06g.section_dirs` build, from the
    same table. This stage read `reformatted/sections/` only, which under
    `paired` holds the geometry source's sections and no other marker's - so a
    landmark export for the other marker found none of its sections and the
    run ended "nothing refined", as if nothing had been curated. The
    unsuffixed directory stays on the end for the pre-rename layout.
    """
    dirs = [NAMES.path("sections", m) for m in NAMES.markers]
    dirs.append(os.path.join(REFORMAT_DIR, "sections"))
    seen, out = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def section_png(uid):
    """The reformatted picture of `uid`, from whichever marker's directory
    holds it, or None. A scene uid belongs to one marker under `paired`, and
    is the same picture for every marker under `multiplex`."""
    for d in section_dirs():
        p = os.path.join(d, uid + ".png")
        if os.path.exists(p):
            return p
    return None


def parameter_maps(itk, bspline_spacing):
    """Rigid, then affine, then B-spline - the standard cross-modality ladder.

    **The rigid stage was missing** and is added here. Going straight to affine
    asks the optimiser to solve rotation, translation, scale and shear at once
    from a poor initialisation; a rigid pass first removes the pose so the affine
    only has to find scale and shear.

    **The metric is mutual information, and it already was.** This is
    fluorescent-to-Nissl registration: the two images share structure but have no
    brightness relationship, so a correlation metric would be the wrong tool.
    elastix's defaults are `AdvancedMattesMutualInformation` for all three maps -
    checked, not assumed - but they are set explicitly so the intent survives a
    change in elastix defaults.
    """
    po = itk.ParameterObject.New()

    rigid = po.GetDefaultParameterMap("rigid")
    rigid["Metric"] = ["AdvancedMattesMutualInformation"]
    rigid["MaximumNumberOfIterations"] = ["512"]
    po.AddParameterMap(rigid)

    affine = po.GetDefaultParameterMap("affine")
    affine["Metric"] = ["AdvancedMattesMutualInformation"]
    affine["MaximumNumberOfIterations"] = ["512"]
    po.AddParameterMap(affine)

    bspline = po.GetDefaultParameterMap("bspline")
    bspline["Metric"] = ["AdvancedMattesMutualInformation",
                         "TransformBendingEnergyPenalty"]
    bspline["MaximumNumberOfIterations"] = ["512"]
    # Grid spacing sets how local the deformation may be. Too fine and the
    # transform will happily fold anatomy to match noise; this is deliberately
    # coarse relative to the 256 px frame.
    bspline["FinalGridSpacingInPhysicalUnits"] = [str(bspline_spacing)]
    po.AddParameterMap(bspline)
    return po


def micrograph_x0(plate, whole_plate=False):
    """Pixel column where the micrograph half of a plate starts, else 0.

    Only for atlases whose registry entry says a plate carries a micrograph beside
    its drawing (Wullimann); every other atlas is registered whole.

    Registration reads only this half: the other half is a line drawing, which
    has no tissue texture for mutual information to match against a section. 0
    means the whole plate, which is what salmon plates and `--whole-plate` get.
    """
    if whole_plate or not AT.entry(CONFIG).micrograph_half:
        return 0
    mid = plate.get("midline_frac")
    if not mid:
        return 0
    return int(round(float(mid) * int(plate["px_w"])))


def micrograph_window(plate, side="right", whole_plate=False):
    """(x0, x1, keep): the columns of the plate registration reads, and which of
    their pixels are micrograph.

    `keep` is None when every pixel in the columns is micrograph - always for a
    vertical line, where the right-hand window is exactly `micrograph_x0`'s, so
    a plate without a tilted line registers as it always has. For a tilted line
    (`atlas_polygons.midline` gives (top, bottom)) the columns run to the far end
    of the line and `keep` (bool, rows x columns) is False on the drawing side,
    whose pixels are then blanked. `side` is the registry's `micrograph_side`.
    """
    w = int(plate["px_w"])
    if whole_plate or not AT.entry(CONFIG).micrograph_half:
        return 0, w, None
    line = AP.midline(plate)
    if line is None:
        return 0, w, None
    if not isinstance(line, tuple):
        if side == "left":
            x = int(round(float(line) * w))
            return (0, x, None) if x else (0, w, None)
        x0 = micrograph_x0(plate, whole_plate)
        return x0, w, None
    h = int(plate["px_h"])
    top, bottom = line[0] * w, line[1] * w
    rows = (np.arange(h) + 0.5) / h
    xl = top + (bottom - top) * rows                       # line's x on each row
    if side == "left":
        x0, x1 = 0, int(np.ceil(max(top, bottom)))
    else:
        x0, x1 = int(np.floor(min(top, bottom))), w
    cols = np.arange(x0, x1) + 0.5
    keep = cols[None, :] < xl[:, None] if side == "left" else cols[None, :] > xl[:, None]
    return x0, x1, keep


def crop_affine(A, x0):
    """The landmark affine for a plate cropped from column `x0`.

    Landmarks and seeds stay in the full-plate frame; only the image handed to
    elastix is cropped. A crop pixel (u, v) is full-plate (u + x0, v), so the
    crop's matrix is A composed with that translation.
    """
    T = np.array([[1.0, 0.0, float(x0)], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    return A @ T


def coverage_mask(shape_crop, A_crop, shape_out, keep=None):
    """uint8 mask of where the cropped plate lands in the section's frame.

    Without it the zeros that fill the rest of the section frame count as image
    content, and mutual information spends its effort matching the section's
    other hemisphere against nothing.
    """
    from scipy import ndimage
    ones = np.ones(shape_crop, np.float32) if keep is None else keep.astype(np.float32)
    return (warp_plate_into_section(ones, A_crop, shape_out) > 0.5).astype(np.uint8)


def load_seeds(plate_id, px_w, px_h, plate=None):
    """Atlas seed points for a plate, in ORIGINAL plate pixel coordinates.

    **This used to claim it carried the seeds through the reformat geometry, and
    it did not** - it only multiplied the stored fractions by the original plate
    size, which is the identity for a plate that has not been reformatted. The
    function was also never called. Both are fixed by changing what it is for
    rather than what it does: `--from-landmarks` registers against the
    **original** plate, so original-plate pixels are exactly the right frame and
    no geometry has to be re-run.

    That is the same reasoning `04l_roi_curator.py` uses to display the original
    plate: seeds are fractions of it, so anything that stays in that frame avoids
    the reformat's rotate-crop-pad-resize chain entirely.
    """
    seeds = []
    # A polygon plate has no seed dots: its regions are outlines, and each
    # reviewed one contributes a point on the micrograph half.
    polys = AP.read_polygons(os.path.join(PLATE_DIR, "polygons.csv")).get(plate_id)
    line = AP.midline(plate) if plate else None
    if polys and line is not None:
        for r in AP.registration_seeds(polys, line, size=(px_w, px_h)):
            seeds.append({"region": r["region"], "x": r["xf"] * px_w, "y": r["yf"] * px_h})
        return seeds
    path = os.path.join(PLATE_DIR, "seeds.csv")
    if not os.path.exists(path):
        return seeds
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["plate_id"] != plate_id:
                continue
            seeds.append({"region": r["region"],
                          "x": float(r["x_frac"]) * px_w,
                          "y": float(r["y_frac"]) * px_h})
    return seeds


def write_point_file(path, pts):
    """elastix point file. `point` means world coordinates, which for these
    images equal pixel indices - spacing is 1 and origin is 0 throughout."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("point\n%d\n" % len(pts))
        for x, y in pts:
            fh.write(f"{x:.4f} {y:.4f}\n")


def seeded_parameter_maps(itk, bspline_spacing, landmark_weight):
    """The same ladder, with a corresponding-points metric alongside the image one.

    The handout's robustness tip: elastix accepts manual corresponding points to
    seed a registration, so hard sections get human help instead of hand-tuned
    parameters. Each stage optimises mutual information **and** the Euclidean
    distance between the operator's landmark pairs, weighted.

    `landmark_weight` is the trade. High, and the landmarks dominate and the
    result is little better than the thin-plate spline the curator already draws.
    Low, and a section whose image content misleads the metric drifts away from
    the points a human placed deliberately. The default of 1.0 weights them
    equally, which is the honest starting point rather than a tuned one.
    """
    po = itk.ParameterObject.New()
    for name in ("rigid", "affine", "bspline"):
        m = po.GetDefaultParameterMap(name)
        m["Registration"] = ["MultiMetricMultiResolutionRegistration"]
        metrics = ["AdvancedMattesMutualInformation",
                   "CorrespondingPointsEuclideanDistanceMetric"]
        if name == "bspline":
            metrics.insert(1, "TransformBendingEnergyPenalty")
        m["Metric"] = metrics
        for i in range(len(metrics)):
            m[f"Metric{i}Weight"] = ["1.0"]
        m[f"Metric{len(metrics) - 1}Weight"] = [str(landmark_weight)]
        # MultiMetric registration needs one pyramid, interpolator and sampler
        # entry PER METRIC. Without them elastix stops with "the fixed pyramid
        # schedule is not fully specified" and an otherwise opaque internal
        # error - the landmarks load fine, so the failure looks unrelated to the
        # thing that caused it.
        n = len(metrics)
        m["FixedImagePyramid"] = ["FixedSmoothingImagePyramid"] * n
        m["MovingImagePyramid"] = ["MovingSmoothingImagePyramid"] * n
        m["Interpolator"] = ["LinearInterpolator"] * n
        m["ImageSampler"] = ["RandomCoordinate"] * n
        m["MaximumNumberOfIterations"] = ["512"]
        if name == "bspline":
            m["FinalGridSpacingInPhysicalUnits"] = [str(bspline_spacing)]
        po.AddParameterMap(m)
    return po


def landmark_affine(pairs):
    """Least-squares affine mapping plate pixels to section pixels.

    Same fit the curator draws, recomputed here so the two stages cannot drift.
    Returns a 3x3 homogeneous matrix in (x, y) order.
    """
    P = np.array([[p[2], p[3], 1.0] for p in pairs])
    S = np.array([[p[0], p[1]] for p in pairs])
    sol, *_ = np.linalg.lstsq(P, S, rcond=None)          # (3, 2)
    return np.vstack([sol.T, [0.0, 0.0, 1.0]])


def warp_plate_into_section(plate, A, shape):
    """Resample the plate into the section's frame using the landmark affine.

    **This is why the first attempt failed.** Registering a 1095 px plate
    directly against a 256 px section made elastix map most of its samples
    outside the moving image and stop with "Too many samples map outside moving
    image buffer: 289 / 4234" - a scale difference no rigid stage can absorb.

    The landmarks already contain that scale, so they are used as the coarse
    initialisation and elastix is left with only the residual. This is the usual
    shape of these pipelines: initialise, then refine.
    """
    from scipy import ndimage
    Ainv = np.linalg.inv(A)
    # ndimage works in (row, col) = (y, x); the affine is in (x, y).
    mat = np.array([[Ainv[1, 1], Ainv[1, 0]],
                    [Ainv[0, 1], Ainv[0, 0]]])
    off = np.array([Ainv[1, 2], Ainv[0, 2]])
    return ndimage.affine_transform(plate, mat, offset=off, output_shape=shape, order=1)


def gate_on_plate_verified(by_sec, plate_rows):
    """Split landmark sections into those whose plate verified and the rest.

    `by_sec` is {scene_uid: [landmark rows]} from roi_landmarks.csv;
    `plate_rows` are the rows of the roi_plates.csv exported beside it.
    Returns `(kept, held)`: `kept` is the subset of `by_sec` to fit, `held` is
    {scene_uid: reason} for every section left out.

    The same rule `04l` applies to its own fit: landmarks are used only when the
    plate they were clicked on is still, byte for byte, the plate on disk - a
    verdict of exactly `ok`. Anything else (resized, changed, gone, unchecked,
    by_index, or a verdict this code does not know) needs a person to confirm
    first. roi_landmarks.csv carries no verdict of its own, which is how this
    stage used to fit a "gone" section's landmarks against whatever plate the
    row named. The verdict is read through `ls_atlas.restore_plate`, so a
    file from before the column existed reads `unchecked` here exactly as it
    does in the importers - not `ok`.

    A section whose landmark rows name a different plate than its roi_plates
    row is held too: the two files of one export disagreeing about the plate is
    the shape the 04l export bug left in files already written, and neither
    name can be trusted to be the one the operator clicked against.
    """
    verdict = {r.get("scene_uid", ""): r for r in plate_rows}
    kept, held = {}, {}
    for uid, rows in by_sec.items():
        pr = verdict.get(uid)
        if pr is None:
            held[uid] = "not in roi_plates.csv"
            continue
        v = AT.restore_plate(pr, pr.get("plate_index"))
        if v["verified"] != AT.OK:
            held[uid] = v["verified"]
        elif any((r.get("plate_id") or "").strip() != v["plate_id"] for r in rows):
            held[uid] = "plate_id differs from roi_plates.csv"
        else:
            kept[uid] = rows
    return kept, held


def run_from_landmarks(itk, args):
    """Refine the curator's landmark alignment with an image-driven registration.

    `04l` already produces a transform from the operator's clicked pairs - an
    affine, or a thin-plate spline from six points up. This does not replace it.
    It seeds elastix with the same pairs and then lets mutual information use the
    **image content between** the landmarks, which is the part no interpolation
    through a handful of points can know.

    Direction, stated because it is the recurring error in this file: the plate is
    **fixed** and the section is **moving**, so elastix's transform maps plate
    coordinates into section coordinates, and transformix carries the region seeds
    the right way. Verified on a synthetic case with a known transform: seeds
    landed within **0.01 px** of where the ground truth put them.

    The plate is the **original** image, not the reformatted one, so the seeds -
    which are fractions of the original - need no geometry re-run.
    """
    import tempfile
    lm_path = os.path.join(REFORMAT_DIR, "roi_landmarks.csv")
    if not os.path.exists(lm_path):
        raise SystemExit(f"{lm_path} not found - export from 04l_roi_curator.py first")

    with open(lm_path, newline="", encoding="utf-8") as fh:
        by_sec = {}
        for r in csv.DictReader(fh):
            by_sec.setdefault(r["scene_uid"], []).append(r)

    # The verdicts live in roi_plates.csv, written by the same export beside the
    # landmarks. Without it no section can be shown to be on the plate it was
    # clicked against, so refuse rather than fit everything unchecked.
    pl_path = os.path.join(os.path.dirname(lm_path), "roi_plates.csv")
    if not os.path.exists(pl_path):
        raise SystemExit(f"{pl_path} not found - it carries each section's plate_verified, "
                         "and is written by the same 04l export as roi_landmarks.csv")
    with open(pl_path, newline="", encoding="utf-8") as fh:
        by_sec, held = gate_on_plate_verified(by_sec, list(csv.DictReader(fh)))
    if held:
        why = {}
        for reason in held.values():
            why[reason] = why.get(reason, 0) + 1
        print(f"  {len(held)} section(s) withheld - their plate is not verified ok, so their "
              "landmarks may not belong to the plate on disk; confirm the plate in 04l and "
              "export again: " + ", ".join(f"{k} {n}" for k, n in sorted(why.items())))

    with open(os.path.join(PLATE_DIR, "plates.csv"), newline="", encoding="utf-8") as fh:
        plates = {p["plate_id"]: p for p in csv.DictReader(fh)}

    os.makedirs(REG_DIR, exist_ok=True)
    tmp = tempfile.mkdtemp()
    # `few` and `held` are the curation not being finished - too few landmarks,
    # or a plate not verified - and are counted, not failed: the operator's to
    # finish, like 05a's analysis-set rule. `missing`, `no_seeds` and `failed`
    # are sections this run was asked to refine and could not; any of them
    # fails the run.
    out_rows, few, missing, no_seeds, failed = [], 0, [], [], []
    items = list(by_sec.items())
    if args.limit:
        items = items[: args.limit]

    for i, (uid, rows) in enumerate(items, 1):
        if len(rows) < 3:
            few += 1
            continue
        pid = rows[0]["plate_id"]
        p = plates.get(pid)
        sec_png = section_png(uid)
        if p is None or sec_png is None:
            missing.append((uid, "no section picture in any marker's directory"
                            if p is not None else f"plate {pid} not in plates.csv"))
            continue
        plate_png = os.path.join(PLATE_DIR, p["image_file"])
        if not os.path.exists(plate_png):
            missing.append((uid, f"plate image {p['image_file']} missing"))
            continue

        # Plate inverted into DAPI polarity. Mutual information does not care
        # about polarity, but everything else in the pipeline now works in this
        # convention and a mixed one invites the next mistake.
        plate = 255.0 - np.asarray(Image.open(plate_png).convert("L")).astype(np.float32)
        section = np.asarray(Image.open(sec_png).convert("L")).astype(np.float32)

        pairs = [(float(r["sec_x"]), float(r["sec_y"]),
                  float(r["plate_x"]), float(r["plate_y"])) for r in rows]
        A = landmark_affine(pairs)
        # Wullimann: register the micrograph half only. The landmarks and seeds
        # stay in the full-plate frame; only the image is cropped, and the
        # crop's matrix carries the shift.
        x0, x1, keep = micrograph_window(p, AT.entry(CONFIG).micrograph_side, args.whole_plate)
        mask = None
        if (x0, x1) != (0, plate.shape[1]) or keep is not None:
            plate = plate[:, x0:x1]
            if keep is not None:
                plate = plate * keep               # drawing side blanked (0 = paper)
            A_img = crop_affine(A, x0)
            mask = coverage_mask(plate.shape, A_img, section.shape, keep)
            if mask.sum() < 0.05 * mask.size:
                print(f"  !! {uid}: the micrograph lands on under 5% of the section "
                      "(landmarks on the wrong half?) - skipped")
                failed.append((uid, "micrograph lands on under 5% of the section"))
                continue
        else:
            A_img = A
        plate_w = warp_plate_into_section(plate, A_img, section.shape)

        def to_sec(x, y):
            v = A @ np.array([x, y, 1.0])
            return float(v[0]), float(v[1])

        fp = os.path.join(tmp, "fp.txt")
        mp = os.path.join(tmp, "mp.txt")
        # Both sides now live in section coordinates, so the corresponding-points
        # metric starts near zero and only has to hold the fit there.
        write_point_file(fp, [to_sec(float(r["plate_x"]), float(r["plate_y"])) for r in rows])
        write_point_file(mp, [(float(r["sec_x"]), float(r["sec_y"])) for r in rows])

        po = seeded_parameter_maps(itk, args.spacing, args.landmark_weight)
        try:
            el = itk.ElastixRegistrationMethod.New(itk.image_from_array(plate_w),
                                                   itk.image_from_array(section))
            el.SetParameterObject(po)
            if mask is not None:
                el.SetFixedMask(itk.image_from_array(mask))
            el.SetFixedPointSetFileName(fp)
            el.SetMovingPointSetFileName(mp)
            el.SetLogToConsole(False)
            el.UpdateLargestPossibleRegion()
            tp = el.GetTransformParameterObject()
        except Exception as exc:                                   # noqa: BLE001
            print(f"  !! {uid}: {str(exc)[:90]}")
            failed.append((uid, f"elastix: {str(exc)[:60]}"))
            continue

        seeds = load_seeds(pid, int(p["px_w"]), int(p["px_h"]), p)
        if not seeds:
            # Was a silent `continue`: a registered section with nothing to
            # carry across left no row and no word.
            no_seeds.append((uid, f"plate {pid} has no seeds or reviewed polygons"))
            continue
        sf = os.path.join(tmp, "seeds.txt")
        # Seeds go through the SAME initialisation before transformix, so the
        # composition is simply affine-then-elastix.
        write_point_file(sf, [to_sec(s["x"], s["y"]) for s in seeds])
        outd = os.path.join(tmp, "out")
        os.makedirs(outd, exist_ok=True)
        try:
            tf = itk.TransformixFilter.New(itk.image_from_array(section))
            tf.SetTransformParameterObject(tp)
            tf.SetFixedPointSetFileName(sf)
            tf.SetOutputDirectory(outd)
            tf.SetLogToConsole(False)
            tf.UpdateLargestPossibleRegion()
            moved = read_output_points(os.path.join(outd, "outputpoints.txt"))
        except Exception as exc:                                   # noqa: BLE001
            print(f"  !! {uid}: transformix {str(exc)[:80]}")
            failed.append((uid, f"transformix: {str(exc)[:60]}"))
            continue
        if len(moved) != len(seeds):
            failed.append((uid, f"transformix moved {len(moved)} of {len(seeds)} seeds"))
            continue

        for s, (x, y) in zip(seeds, moved):
            out_rows.append({"scene_uid": uid, "animal": rows[0]["animal"],
                             "plate_id": pid, "region": s["region"],
                             "sec_x": round(x, 2), "sec_y": round(y, 2),
                             "n_landmarks": len(rows)})
        print(f"\r  refined {i}/{len(items)}", end="")
    print(f"\r  refined {len({r['scene_uid'] for r in out_rows})} sections        ")

    not_done = missing + no_seeds + failed
    if not out_rows:
        report_not_done(not_done)
        raise SystemExit(f"nothing refined ({few} section(s) with fewer than 3 "
                         f"landmark pairs, {len(held)} withheld, {len(not_done)} "
                         f"could not be refined)")
    out = os.path.join(REG_DIR, "roi_regions_refined.csv")
    # Atomic: a crash mid-write must not leave a partial table that reads
    # as a finished refinement.
    IO.atomic_write_csv(out, out_rows, list(out_rows[0].keys()))

    print()
    print("=" * 74)
    print(f"{len(out_rows)} seed positions -> {out}")
    print(f"  sections with fewer than 3 landmark pairs: {few}")
    print(f"  sections withheld (plate not verified ok): {len(held)}")
    print(f"  missing a section picture or plate        : {len(missing)}")
    print(f"  registered, but no seeds on the plate     : {len(no_seeds)}")
    print(f"  failed in elastix / transformix           : {len(failed)}")
    print()
    print("Compare against roi_regions.csv from the curator: that is the landmark")
    print("interpolation alone, this adds the image content between the landmarks.")
    print("Where the two disagree by a lot, look at the section - it means the image")
    print("metric pulled away from where a human put the points.")
    print("=" * 74)
    return fail_if_not_done(not_done, "refined")


def report_not_done(not_done):
    """Name the sections a run could not do, and why."""
    if not not_done:
        return
    print(f"  {len(not_done)} section(s) could not be done:")
    for uid, why in not_done[:15]:
        print(f"    {uid:<24} {why}")
    if len(not_done) > 15:
        print(f"    ... and {len(not_done) - 15} more")


def fail_if_not_done(not_done, verb):
    """1, with the reason as the last line printed, when sections were skipped.

    05c's rule (REVIEW.md rule 2): what was done is written and stays, and a
    run that skipped work it was asked to do says so in its exit status - an
    exception per section used to be caught and carried past, and a section
    with no seeds was a silent `continue`, so a run that did half its
    sections exited like one that did all of them.
    """
    if not not_done:
        return 0
    report_not_done(not_done)
    print(f"!! {len(not_done)} section(s) NOT {verb.upper()} (see above): this run "
          f"is not complete. Fix the cause and run it again.")
    return 1


def read_output_points(path):
    """Parse transformix's outputpoints.txt - the OutputPoint column."""
    pts = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if "OutputPoint" not in line:
                continue
            s = line.split("OutputPoint")[1]
            v = s[s.index("[") + 1: s.index("]")].split()
            pts.append((float(v[0]), float(v[1])))
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--spacing", type=float, default=32.0)
    ap.add_argument("--from-landmarks", action="store_true",
                    help="seed elastix with 04l's clicked landmark pairs and refine")
    ap.add_argument("--landmark-weight", type=float, default=1.0,
                    help="weight of the corresponding-points metric against image MI")
    ap.add_argument("--whole-plate", action="store_true",
                    help="Wullimann only: register the whole plate, drawing included, "
                         "instead of the micrograph half (for comparison)")
    ap.add_argument("--use", default="proposed",
                    choices=["proposed", "confirmed"],
                    help="which plate assignment to register against")
    args = ap.parse_args()

    try:
        import itk
    except ImportError:
        raise SystemExit("itk-elastix is not installed (the app installers leave it out). "
                         "From source:  python -m pip install -r requirements-registration.txt")

    if args.from_landmarks:
        return run_from_landmarks(itk, args)

    os.makedirs(REG_DIR, exist_ok=True)
    if not os.path.exists(MATCH_CSV):
        raise SystemExit(f"{MATCH_CSV} not found - run 04c_atlas_match.py first")
    with open(MATCH_CSV, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    if args.use == "confirmed":
        rows = [r for r in rows if r.get("confirmed_plate")]
        if not rows:
            raise SystemExit("no confirmed matches yet - curate first, or use --use proposed")
    if args.limit:
        rows = rows[: args.limit]

    po = parameter_maps(itk, args.spacing)
    results = []
    not_done = []
    for i, r in enumerate(rows, 1):
        plate_id = r["confirmed_plate"] or r["proposed_plate"] if args.use == "confirmed" else r["proposed_plate"]
        sec_path = section_png(r["scene_uid"]) or ""
        plate_path = os.path.join(REFORMAT_DIR, AT.reformatted_dir(CONFIG), plate_id + ".png")
        # A plate id with no reformatted image used to be SKIPPED silently. That
        # was masking a real mismatch until 2026-09-23: 04a_reformat builds
        # these images from its own hardcoded extraction set (untouched here -
        # that move is Task 8b) while PLATE_DIR above now comes from the
        # study's configured set. On this drive plates_final has 64 ids and
        # the extraction set's reformatted/plates/ only ever held images for
        # 47 of them, so 17 hit this branch every run. Each is now named, and
        # the run fails for it (fail_if_not_done), so the gap is measured, not
        # rediscovered. The section picture comes from whichever marker's
        # directory holds it (section_png), not from `sections/` alone.
        if not (os.path.exists(sec_path) and os.path.exists(plate_path)):
            not_done.append((r["scene_uid"], "no reformatted section picture"
                             if not os.path.exists(sec_path)
                             else f"no reformatted image for {plate_id}"))
            continue

        section = np.asarray(Image.open(sec_path).convert("L")).astype(np.float32)
        if int(r.get("flipped", 0)):
            # Apply the flip the matcher proposed, so the registration sees the
            # same orientation that produced the score.
            section = section[:, ::-1].copy()
        plate = np.asarray(Image.open(plate_path).convert("L")).astype(np.float32)

        fixed = itk.image_from_array(plate)     # plate is FIXED - see module docstring
        moving = itk.image_from_array(section)  # section is MOVING

        try:
            resampled, transform = itk.elastix_registration_method(
                fixed, moving, parameter_object=po, log_to_console=False)
        except Exception as exc:  # noqa: BLE001
            # Counted: this was a bare `continue`, so a section elastix failed
            # on vanished from the quality table with the run exiting 0.
            print(f"  !! {r['scene_uid']}: {str(exc)[:90]}")
            not_done.append((r["scene_uid"], f"elastix: {str(exc)[:60]}"))
            continue

        out_img = np.asarray(resampled)
        Image.fromarray(np.clip(out_img, 0, 255).astype(np.uint8)).save(
            os.path.join(REG_DIR, f"{r['scene_uid']}_to_{plate_id}.png"))

        # Overlap of the registered section with the plate, as a quality number.
        pm = plate > np.percentile(plate[plate > 0], 20) if (plate > 0).any() else plate > 0
        rm = out_img > np.percentile(out_img[out_img > 0], 20) if (out_img > 0).any() else out_img > 0
        overlap = float(np.logical_and(pm, rm).sum() / max(np.logical_or(pm, rm).sum(), 1))

        results.append({"scene_uid": r["scene_uid"], "plate_id": plate_id,
                        "animal": r["animal"], "section_order": r["section_order"],
                        "flipped": r.get("flipped", 0),
                        "match_score": r["proposed_score"],
                        "post_reg_iou": round(overlap, 3)})
        print(f"\r  [{i}/{len(rows)}] {r['scene_uid']} -> {plate_id}  IoU {overlap:.3f}   ", end="")

    print()
    if not results:
        report_not_done(not_done)
        raise SystemExit(f"nothing registered ({len(not_done)} section(s) could "
                         f"not be, see above)")

    out = os.path.join(REG_DIR, "registration_quality.csv")
    IO.atomic_write_csv(out, results, list(results[0].keys()))

    pre = [float(x["match_score"]) for x in results]
    post = [x["post_reg_iou"] for x in results]
    print()
    print("=" * 72)
    print(f"registered {len(results)} sections -> {out}")
    print(f"  IoU before registration : median {np.median(pre):.3f}")
    print(f"  IoU after  registration : median {np.median(post):.3f}")
    print()
    if np.median(post) <= np.median(pre):
        print("Registration did NOT improve overlap. Either the plate assignment is")
        print("wrong, or the B-spline grid is too coarse to correct the distortion.")
        print("Check a few outputs in registered/ before changing parameters.")
    else:
        print("Overlap improved. Inspect registered/ overlays before trusting the")
        print("region transfer - a high IoU on silhouettes does not guarantee that")
        print("internal structures line up.")
    print("=" * 72)
    return fail_if_not_done(not_done, "registered")


if __name__ == "__main__":
    raise SystemExit(main())
