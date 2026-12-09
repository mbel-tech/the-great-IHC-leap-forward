"""Stage 4g - detect and mask bright artifacts inside the tissue.

Section-level exclusion (`04f`) throws away whole sections that cannot be
measured. This is the other half: sections that are fine overall but carry
bubbles, antibody aggregates or fibres *inside* otherwise good tissue. Those
cannot be dropped, only masked.

Measured on this dataset before building anything: in 139 random sections,
**86% carry at least one bright artifact strictly inside the tissue**, median 4
objects per section, up to 23.

**Be clear about how much this changes.** The masked area is small - median
**0.13%** of tissue, p95 0.48%, worst 1.13%. For a density per mm2 that is
negligible. It is not negligible for anything driven by *intensity*, because
these are by construction the brightest pixels in the section, and Andhari et
al. 2024 showed artifact-inflated intensities skewing normalisation so badly
that cell labels changed **outside** the artifact regions. This project's
primary readouts are DAPI-normalised, so the mask must be applied *before*
normalising, not after.

Where the parameters come from
------------------------------

**Resolution: the overviews, 5.20 um/px.** DIAGNijmegen's pathology artifact
detector runs at **4.0 um/px** - essentially this scale. That is the useful fact
from that repository: artifact detection does not need full resolution, so this
runs on PNGs that already exist instead of re-reading 730,000 tiles from the
CZIs. The model itself is not transferable (DeepLabV3+/EfficientNet-B2 trained
on brightfield H&E and chromogenic IHC, and it needs an 11 GB GPU).

**Two shape classes, not one.** QUALIFAI and DIAGNijmegen both separate air
bubbles from external artifacts/dust, and they have different origins -
coverslipping versus sample preparation. Splitting them here costs nothing and
keeps the counts interpretable.

**Detected on DAPI.** Following QUALIFAI's channel-agnostic/channel-specific
split: bubbles, fibres and folds affect every channel identically and are
annotated on DAPI; antibody aggregates are channel-specific and are not. This
mask is therefore the channel-agnostic one. A per-channel aggregate mask would
have to be built on the marker channel and would break the blinding, so it is
deliberately left out.

**The tissue rim is eroded away before deciding.** The edge of a section is
genuinely DAPI-bright - pial surface, ventricular lining - and a brightness rule
without this step masks real anatomy. Eroding 6 px (31 um) clears it.

Not detected here: **tissue folds**. Named by all three sources, and a fold in
fluorescence is doubled tissue - brighter, but with normal granularity, so the
smoothness test that finds bubbles will not find it. Left as a manual judgement
rather than guessed at.

Run:  python 04g_artifact_mask.py --preview 8     # look before committing
      python 04g_artifact_mask.py
      python 04g_artifact_mask.py --limit 20   # trial: writes artifact_summary*.trial20.csv
"""

import sys
import argparse
import csv
import importlib.util
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage

_SPEC = importlib.util.spec_from_file_location(
    "reformat_mod", os.path.join(os.path.dirname(os.path.abspath(__file__)), "04a_reformat.py"))
_RF = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_RF)

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)

tissue_mask, WORK = _RF.tissue_mask, _RF.WORK_SIZE

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_parallel as LPAR  # noqa: E402

# The markers this study measures, in declared order. ls_channels is the
# single source of that list; naming a fluorophore here would pin the stage
# to one study.
MARKERS = list(CH.marker_names(CONFIG))

OUT_ROOT = CONFIG["out_root"]
OVERVIEW_DIR = os.path.join(OUT_ROOT, "overviews")
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")
QC_CSV = os.path.join(OUT_ROOT, "qc", "focus.csv")
MASK_DIR = os.path.join(OUT_ROOT, "artifacts")
# summary_row()'s columns, pinned so an empty run still writes a header.
SUMMARY_KEYS = ["scene_uid", "animal", "section_order", "excluded", "tissue_mm2",
                "n_compact", "n_elongated", "compact_mm2", "elongated_mm2",
                "artifact_mm2", "artifact_pct_of_tissue", "measurable_mm2",
                "saturated_fraction", "saturated_fraction_raw"]
REPORT_DIR = os.path.join(OUT_ROOT, "qc", "artifacts")

# NO PIXEL SIZE HERE. Every area below is in mm2 and is converted with the
# section's own scale - focus.csv's `um_px`, through 04a.overview_um_px - not
# with a literal. This was `UM_PX = 5.20e-3`, the first study's overview scale,
# so for a study exported at any other scale every object area, the 1.2 mm2
# anatomy gate and the tissue and measurable areas in the summary were wrong by
# the square of the ratio, and nothing said so.

# Label values written into the mask PNG. 0 is clean.
LBL_COMPACT = 1     # air bubble / antibody aggregate
LBL_ELONGATED = 2   # fibre / hair / external debris

RIM_ERODE_PX = 6            # 31 um - clears the genuinely bright tissue edge
BRIGHT_PCTL = 99.0          # seed: of in-tissue intensity
SMOOTH_FRAC = 0.35          # seed: texture below this fraction of median in-tissue texture
GROW_PCTL = 95.0            # grow: the artifact's halo is bright but not flat
GROW_ITERS = 25             # 130 um - bounds growth so it cannot flood the tissue rim
# Second growth pass, to swallow the halo the first one leaves behind.
#
# The first pass stops at GROW_PCTL, and on large artifacts the outer glow falls
# below that, so the mask came out as a black hole ringed by the brightest part
# of the thing it was supposed to remove. Measured on the worst sections, the
# pixels immediately outside the base mask have a median brightness of 37-49
# against a tissue median of 5 - unambiguously still artifact.
#
# Deliberately gentler and bounded: a lower threshold but only 10 dilations.
# Sweeping further (p85/15, p80/20) kept adding area without a reason to.
HALO_PCTL = 90.0
HALO_ITERS = 10
# ~0.0004 mm2 (15 px at 5.20 um/px - the same cut there); below this it is noise
MIN_OBJ_MM2 = 4.0e-4
# Below this much tissue core (after the rim erosion) there is nothing to
# judge against. 0.0135 mm2 is 500 px at 5.20 um/px, the same cut there
# (500 px is 0.01352, 499 px 0.01349); it was the pixel count `500`.
MIN_CORE_MM2 = 0.0135
MAX_OBJ_MM2 = 1.2           # above this it is not an artifact, it is anatomy
ELONGATION_SPLIT = 3.0      # bbox aspect ratio dividing compact from elongated
FILL_SPLIT = 0.55           # area / bbox area; a curved fibre is low, a disc is high


def texture(im):
    """Local high-frequency energy.

    At 5.20 um/px a nucleus is 1-2 px, so real tissue is granular at the pixel
    scale while a bubble or an aggregate is a smooth dome. The median filter
    removes that granularity; what is left is how granular the neighbourhood was.
    """
    return ndimage.uniform_filter(np.abs(im - ndimage.median_filter(im, size=3)), size=9)


def detect(im, tis, mm_px):
    """Return (label image, per-object records).

    `mm_px` is this overview's pixel size in mm (04a.overview_um_px / 1000):
    the area gates are physical, so they need the section's own scale.
    """
    px_mm2 = mm_px ** 2
    core = ndimage.binary_erosion(tis, np.ones((2 * RIM_ERODE_PX + 1,) * 2))
    if core.sum() * px_mm2 < MIN_CORE_MM2:
        return np.zeros(im.shape, np.uint8), []

    tex = texture(im)
    t_med = float(np.median(tex[tis]))
    if t_med <= 0:
        return np.zeros(im.shape, np.uint8), []

    # Hysteresis, and it is not a refinement - without it the mask is wrong.
    #
    # The smoothness test finds the flat interior of a bubble but fails at its
    # edge, where the intensity gradient is steep and the texture measure is
    # therefore high. Thresholding on smoothness alone masks the core of each
    # artifact and leaves its bright halo behind - which defeats the purpose,
    # since the halo is still among the brightest pixels in the section and
    # still skews normalisation.
    #
    # So: seed on bright AND smooth AND away from the rim, then grow into the
    # merely-bright region. Growth is capped at GROW_ITERS dilations because the
    # tissue rim is bright and connected all the way round a section; unbounded
    # propagation from a seed touching it would flood the entire outline.
    seed = (im > np.percentile(im[tis], BRIGHT_PCTL)) & (tex < SMOOTH_FRAC * t_med) & core
    seed = ndimage.binary_opening(seed, np.ones((3, 3)))
    if not seed.any():
        return np.zeros(im.shape, np.uint8), []
    halo = ndimage.binary_fill_holes(im > np.percentile(im[tis], GROW_PCTL))
    hot = ndimage.binary_dilation(seed, np.ones((3, 3)), iterations=GROW_ITERS, mask=halo)
    hot = ndimage.binary_fill_holes(hot)

    out = np.zeros(im.shape, np.uint8)
    labels, n = ndimage.label(hot)
    records = []
    if n == 0:
        return out, records
    for i, sl in enumerate(ndimage.find_objects(labels), 1):
        m = labels[sl] == i
        area = int(m.sum())
        if area * px_mm2 > MAX_OBJ_MM2:
            # Growth escaped - almost certainly along the bright tissue rim.
            # Fall back to the seed for this object rather than dropping it,
            # so a real artifact is still partly masked and the rim is not.
            m = m & seed[sl]
            area = int(m.sum())
        if area * px_mm2 < MIN_OBJ_MM2:
            continue
        h, w = m.shape
        elong = max(h, w) / max(min(h, w), 1)
        # Bounding-box aspect alone calls a curved fibre "compact", because a
        # C-shape has a near-square box. Fill separates them: a disc packs its
        # box, a worm does not.
        fill = area / float(h * w)
        lbl = LBL_ELONGATED if (elong >= ELONGATION_SPLIT or fill < FILL_SPLIT) else LBL_COMPACT
        region = out[sl]
        region[m] = lbl
        records.append({"label": lbl, "area_mm2": area * px_mm2,
                        "elongation": round(float(elong), 2), "fill": round(float(fill), 2)})

    # Halo pass. New pixels inherit the label of the nearest existing one, so an
    # object cannot change class merely by growing.
    base = out > 0
    if base.any():
        halo2 = ndimage.binary_fill_holes(im > float(np.percentile(im[tis], HALO_PCTL)))
        ext = ndimage.binary_dilation(base, np.ones((3, 3), bool),
                                      iterations=HALO_ITERS, mask=halo2) & tis
        if int(ext.sum()) > int(base.sum()):
            near = ndimage.distance_transform_edt(~base, return_distances=False,
                                                  return_indices=True)
            out = np.where(ext & ~base, out[tuple(near)], out).astype(np.uint8)
            # Areas are recomputed from the final mask by the caller, so the
            # per-object records are refreshed rather than left stale.
            labels2, n2 = ndimage.label(out > 0)
            records = []
            for i, sl in enumerate(ndimage.find_objects(labels2), 1):
                m = labels2[sl] == i
                a = int(m.sum())
                if a * px_mm2 < MIN_OBJ_MM2:
                    continue
                vals = out[sl][m]
                records.append({"label": int(np.bincount(vals).argmax()),
                                "area_mm2": a * px_mm2})
    return out, records


def load_artifact_mask(scene_uid, shape=None):
    """Load one section's artifact mask. The public entry point for later stages.

    **Frame:** the same pixel grid as `overviews/<animal>/<channel>/<uid>_DAPI.png`,
    i.e. the section as scanned, at 5.20 um/px - *not* the reformatted frame,
    which is rotated, cropped and rescaled for atlas matching. Stages 3 and 5
    work at native CZI resolution in the scanned frame, so this is the frame they
    need; pass `shape` to nearest-neighbour resize onto a finer grid.

    Values: 0 clean, 1 compact (bubble/aggregate), 2 elongated (fibre/debris).
    Returns None when no mask has been computed for that section.
    """
    path = os.path.join(MASK_DIR, scene_uid + "_artifact.png")
    if not os.path.exists(path):
        return None
    m = Image.open(path)
    if shape is not None and (m.size[1], m.size[0]) != tuple(shape):
        m = m.resize((shape[1], shape[0]), Image.NEAREST)
    return np.asarray(m)


def measurable(scene_uid, tissue, shape=None):
    """Tissue with artifacts removed - the mask to measure inside, and the one
    whose area belongs in the denominator of any density."""
    art = load_artifact_mask(scene_uid, shape=tissue.shape)
    return tissue if art is None else (tissue & (art == 0))


def load_tissue(im):
    small = np.asarray(Image.fromarray(im).resize((WORK, WORK), Image.BILINEAR)).astype(np.float32)
    t = tissue_mask(small, light_background=False)
    if t is None:
        return None
    return np.asarray(Image.fromarray(t.astype(np.uint8) * 255).resize(
        (im.shape[1], im.shape[0]), Image.NEAREST)) > 127


def summary_row(uid, r, recs, tissue_mm2, satur, satur_raw):
    """One artifact_summary row. Pure, so the columns can be pinned by a test."""
    a_c = sum(x["area_mm2"] for x in recs if x["label"] == LBL_COMPACT)
    a_e = sum(x["area_mm2"] for x in recs if x["label"] == LBL_ELONGATED)
    return {
        "scene_uid": uid, "animal": r["animal"], "section_order": r["section_order"],
        # Which rows describe the analysis set and which describe sections
        # that were thrown out. Without it a consumer joining on this file
        # would silently gain the rejects.
        "excluded": r.get("excluded", 0),
        "tissue_mm2": round(tissue_mm2, 3),
        "n_compact": sum(1 for x in recs if x["label"] == LBL_COMPACT),
        "n_elongated": sum(1 for x in recs if x["label"] == LBL_ELONGATED),
        "compact_mm2": round(a_c, 4), "elongated_mm2": round(a_e, 4),
        "artifact_mm2": round(a_c + a_e, 4),
        "artifact_pct_of_tissue": round(100 * (a_c + a_e) / max(tissue_mm2, 1e-9), 3),
        # Tissue that survives masking - the denominator any later density
        # should use.
        "measurable_mm2": round(tissue_mm2 - a_c - a_e, 3),
        # Channel-specific and NOT masked here; carried so the two can be
        # joined later without recomputing. Both columns from focus.csv:
        # `saturated_fraction` is after the tile-field correction and
        # undercounts clipping by about 2x; `_raw` is measured before it and is
        # the one to judge on. The old column stays so nothing reading it breaks.
        "saturated_fraction": satur.get(uid, ""),
        "saturated_fraction_raw": satur_raw.get(uid, ""),
    }


def run_plan(preview, collected):
    """(keep processing, write masks). --preview N is a LOOK: it stops once N
    overlays are collected and writes nothing to MASK_DIR on the way."""
    if not preview:
        return True, True
    return collected < preview, False

def summary_csv(marker):
    """This stage's own per-marker summary. 04a's naming rule, 04g's directory.

    Not from 04a.marker_paths - that table is about the reformat's files, and
    this one lives in MASK_DIR - but the RULE is 04a's and is taken from it:
    the unsuffixed name belongs to DEFAULT_MARKER, and under `multiplex` one
    scan carries every marker so every marker answers with the unsuffixed
    name. This used to test the literal "AF488", which agreed with 04a only
    for the live study.
    """
    if _RF.LAYOUT == CH.LAYOUT_MULTIPLEX or marker == _RF.DEFAULT_MARKER:
        return os.path.join(MASK_DIR, "artifact_summary.csv")
    return os.path.join(MASK_DIR, f"artifact_summary_{marker}.csv")


def output_path(marker, limit):
    """Where this run's summary goes: summary_csv(marker), or for `--limit N`
    `<name>.trialN.csv` beside it.

    04p reads the summary as the record of every masked section, and the app
    counts the stage done when it exists. A trial on the first N sections
    written over it dropped every other section's artifact numbers from that
    record, with the stage still showing done. Same rule as 04i's --limit. The masks a trial
    writes are the ones a full run writes for those sections, so only the
    table needs to go aside.
    """
    out = summary_csv(marker)
    if not limit:
        return out
    root, ext = os.path.splitext(out)
    return f"{root}.trial{limit}{ext}"


def build_parser():
    """The parser, built separately so a test can read the marker default off
    it. The default is not a detail: it selects which pass gets masked."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=int, default=0, help="render N overlays and stop")
    ap.add_argument("--limit", type=int, default=0)
    # 04a and 04g have always defaulted to the SECOND marker (AF488 = PCNA):
    # it is the pass that was curated first. Kept rather than adopting the
    # first-declared default, because this default selects which sections get
    # written and a silent flip would process the wrong pass. Pinned in
    # tests/test_reformat_layout.py, alongside 04a's, and read off the built
    # parser rather than from the help text - a reviewer flipped this to
    # MARKERS[0] and the whole suite stayed green.
    _default = MARKERS[1] if len(MARKERS) > 1 else (MARKERS[0] if MARKERS else None)
    ap.add_argument("--marker", default=_default, choices=MARKERS,
                    help=f"which marker to process (default {_default})")
    ap.add_argument("--include-excluded", action="store_true",
                    help="mask every scanned section of the marker, from "
                         "focus.csv, excluded ones included, so they can be "
                         "reviewed with a mask like every other section. Needs "
                         "no reformat first. Excluded ones are marked excluded=1 "
                         "in the summary.")
    ap.add_argument("--workers", type=int, default=1, metavar="N",
                    help="mask with N worker processes (default 1: in this "
                         "process). Capped by the cores and the free RAM. Not "
                         "with --preview")
    ap.add_argument(LPAR.SHARD_FLAG, default=None, help=argparse.SUPPRESS)
    return ap


#: RAM one worker process of this stage needs at most (`--workers`).
WORKER_RAM = 0.8e9


def indexed_sections(paths):
    """The sections in this marker's reformat index - the curated survivors.

    04a WROTE that file, so 04a says what it is called. This used to rebuild
    the name against the literal "AF488", which agreed with 04a only because
    AF488 happens to be this study's DEFAULT_MARKER: for markers ['Mk1', 'Mk2'],
    04a writes Mk2's index as reformat_index.csv while this read
    reformat_index_Mk2.csv and failed - or worse, under a study whose second
    marker is called AF488, read the other pass.
    """
    with open(paths["index"], newline="", encoding="utf-8") as fh:
        return [{"id": r["id"], "animal": r["animal"],
                 "section_order": r["section_order"], "excluded": 0}
                for r in csv.DictReader(fh) if r["kind"] == "section"]


def every_section(marker, paths):
    """Every scanned section of this marker, from focus.csv, with `excluded`
    recording what the curation says about it at the time of the run.

    **Why this needs no reformat in front of it.** The detector reads the DAPI
    overview and writes its mask in the overview frame; nothing about a
    section's rotation or crop reaches it. With --include-excluded the set is
    every scanned section anyway - the index's survivors plus the excluded
    ones, which was always the whole of focus.csv for this marker - so asking
    for the index first only made this stage wait for a reformat pass. Taken
    from focus.csv it runs straight after the export, before the rotation
    curator, and is finished by the time anyone needs it.

    Excluded sections get a mask too, and that is the point of the flag: the
    ROI curator's Review mode offers a with/without-mask comparison, and
    reviewing an exclusion is exactly when you want to know whether an artifact
    drove it. Masking one changes nothing downstream: 04a reads the mask only
    for sections it reformats, and excluded ones are not in its index.
    """
    _, excluded = _RF.load_overrides(paths)
    excluded, _ = _RF.apply_review(excluded, marker)
    with open(QC_CSV, newline="", encoding="utf-8") as fh:
        frames = _RF.frames_for(csv.DictReader(fh), marker)
    return [{"id": r["scene_uid"], "animal": r["animal"],
             "section_order": r["section_order"],
             "excluded": int(r["scene_uid"] in excluded)} for r in frames]


def main():
    args = build_parser().parse_args()
    os.makedirs(MASK_DIR, exist_ok=True)
    os.makedirs(REPORT_DIR, exist_ok=True)

    chan, satur, satur_raw, um_px = {}, {}, {}, {}
    with open(QC_CSV, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            chan[r["scene_uid"]] = r["marker_channel"]
            # The scale this section's overview was exported at; see
            # 04a.overview_um_px.
            if _RF.own_um_px(r) is not None:
                um_px[r["scene_uid"]] = _RF.own_um_px(r)
            try:
                satur[r["scene_uid"]] = float(r["saturated_fraction"])
            except (KeyError, ValueError):
                pass
            try:
                satur_raw[r["scene_uid"]] = float(r["saturated_fraction_raw"])
            except (KeyError, ValueError):
                pass

    paths = _RF.marker_paths(args.marker)
    if args.include_excluded:
        index = every_section(args.marker, paths)
        n_exc = sum(r["excluded"] for r in index)
        print(f"  masking all {len(index)} scanned section(s), {n_exc} of them "
              f"excluded by the curation so far")
    else:
        index = indexed_sections(paths)

    if args.limit:
        index = index[: args.limit]
    _RF.report_scale_fallbacks([r["id"] for r in index], set(um_px))

    rows, previews = [], []
    # Sections this run was asked to mask and could not. Both used to be a
    # silent `continue`: the summary came out shorter, the stage showed done,
    # and the section's `_artifact.png` from an earlier run stayed on disk
    # looking like this run's answer - 04a and 05c read it as current.
    not_masked = []
    # EXCLUDED sections (only --include-excluded reaches them) that could not
    # be masked. Kept apart from `not_masked`, 04a --render-excluded's rule
    # (excl_failed there): excluded sections are exactly the torn, empty or
    # debris ones whose overview forms no tissue mask, and they are never going
    # into the analysis. The app always runs 04g with --include-excluded, so
    # counted as a failure one such section failed the stage for good -
    # excluding it again changes nothing - and Run all stopped at it every time.
    # What is missing is a mask to compare with in Review mode: said, not failed.
    excl_not_masked = []
    journal = LPAR.Journal(os.path.join(REPORT_DIR, f"resume_{args.marker}"))
    by_id = {r["id"]: r for r in index}

    def src_of(uid):
        return os.path.join(OVERVIEW_DIR, by_id[uid]["animal"],
                            chan.get(uid, args.marker), uid + "_DAPI.png")

    def key_of(uid):
        """What one section's mask depends on: its overview (size and time)
        and its scale. Nothing about the code, so a resume after an update
        reuses it."""
        return LPAR.roundtrip({"src": src_of(uid), "um_px": um_px.get(uid),
                               "inputs": LPAR.fingerprint([src_of(uid)])})

    def mask_one(uid):
        """Mask one section and journal what the summary needs from it.
        The mask goes first, each swapped in whole, so an entry always has
        its mask on disk."""
        src = src_of(uid)

        def fail(why):
            if not args.limit:
                drop_stale_mask(uid)
            journal.put(uid, {"why": why})

        if not os.path.exists(src):
            return fail("overview PNG missing")
        im = np.asarray(Image.open(src).convert("L")).astype(np.float32)
        tis = load_tissue(im)
        if tis is None:
            return fail("no tissue mask could be formed")
        mm_px = _RF.overview_um_px({"um_px": um_px.get(uid)}) / 1000.0
        mask, recs = detect(im, tis, mm_px)
        # Written per section rather than batched: this drive has dropped writes
        # mid-run before, and a partial run should cost minutes, not the lot.
        with IO.atomic_save(os.path.join(MASK_DIR, uid + "_artifact.png")) as tmp:
            Image.fromarray(mask).save(tmp, format="PNG")
        journal.put(uid, {"key": key_of(uid),
                          "recs": [{"label": int(x["label"]), "area_mm2": float(x["area_mm2"])}
                                   for x in recs],
                          "tissue_mm2": float(tis.sum()) * mm_px ** 2})

    if args.shard_file:
        # A worker started by the run below: mask its share and exit.
        sys.exit(LPAR.worker_loop(LPAR.shard_uids(args.shard_file), mask_one))

    if args.preview:
        # A look, not a run: the original loop, in this process, nothing kept.
        for i, r in enumerate(index):
            go, write_masks = run_plan(args.preview, len(previews))
            if not go:
                break
            uid = r["id"]
            src = os.path.join(OVERVIEW_DIR, r["animal"], chan.get(uid, args.marker), uid + "_DAPI.png")
            if not os.path.exists(src):
                (excl_not_masked if r["excluded"] else not_masked).append(
                    (uid, "overview PNG missing"))
                if write_masks and not args.limit:
                    drop_stale_mask(uid)
                continue
            im = np.asarray(Image.open(src).convert("L")).astype(np.float32)
            tis = load_tissue(im)
            if tis is None:
                (excl_not_masked if r["excluded"] else not_masked).append(
                    (uid, "no tissue mask could be formed"))
                if write_masks and not args.limit:
                    drop_stale_mask(uid)
                continue
            mm_px = _RF.overview_um_px({"um_px": um_px.get(uid)}) / 1000.0
            mask, recs = detect(im, tis, mm_px)

            # Written per section rather than batched: this drive has dropped writes
            # mid-run before, and a partial run should cost minutes, not the lot.
            if write_masks:
                with IO.atomic_save(os.path.join(MASK_DIR, uid + "_artifact.png")) as tmp:
                    Image.fromarray(mask).save(tmp, format="PNG")

            tissue_mm2 = float(tis.sum()) * mm_px ** 2
            rows.append(summary_row(uid, r, recs, tissue_mm2, satur, satur_raw))
            if args.preview and len(previews) < args.preview and recs:
                previews.append((uid, im, tis, mask))
            if (i + 1) % 100 == 0:
                print(f"\r  {i + 1}/{len(index)}", end="")
    else:
        # Resumable (ls_parallel): what a stopped run masked is reused.
        LPAR.consume_stop(MASK_DIR)         # a STOP left from before is not for this run
        old = journal.entries()
        ids = [r["id"] for r in index]

        def finished(uid):
            e = old.get(uid)
            return (e is not None and "why" not in e and e.get("key") == key_of(uid)
                    and os.path.exists(os.path.join(MASK_DIR, uid + "_artifact.png")))

        todo = [u for u in ids if not finished(u)]
        if len(todo) < len(ids):
            print(f"  resuming: {len(ids) - len(todo)} section(s) masked by an "
                  f"earlier run that was stopped")
        n_workers = LPAR.worker_count(args.workers, WORKER_RAM, len(todo))
        stopped = False
        if n_workers == 1:
            with LPAR.StopWatch(MASK_DIR) as sw:
                for i, uid in enumerate(todo):
                    if sw.requested():
                        stopped = True
                        break
                    mask_one(uid)
                    if (i + 1) % 100 == 0:
                        print(f"\r  {i + 1}/{len(todo)}", end="")
        else:
            shards = LPAR.balance([[u] for u in todo], n_workers)
            stopped = LPAR.run_shards(os.path.abspath(__file__),
                                      LPAR.strip_workers(sys.argv[1:]), shards, journal,
                                      MASK_DIR, len(ids) - len(todo), len(ids))
        if stopped:
            LPAR.consume_stop(MASK_DIR)
            print(LPAR.stopped_message(f"{args.marker} artifact masks", MASK_DIR))
            return 1
        entries = journal.entries()
        lost = [u for u in ids if u not in entries]
        if lost:
            print(f"!! {len(lost)} section(s) got no result (a worker failed - see "
                  f"above), e.g. {lost[0]}. Run this again to mask the rest.")
            return 1
        # Rows from the journal in index order, in both cases, so a section
        # masked before a stop and one masked now are written the same way.
        for r in index:
            e = entries[r["id"]]
            if "why" in e:
                (excl_not_masked if r["excluded"] else not_masked).append((r["id"], e["why"]))
            else:
                rows.append(summary_row(r["id"], r, e["recs"], e["tissue_mm2"],
                                        satur, satur_raw))
    print(f"\r  masked {len(rows)}/{len(index)} sections        ")
    # A preview that found no artifact in its first few sections reports; only
    # a full run with nothing masked is a missing-input error.
    if not rows and not args.preview:
        report_not_masked(not_masked + excl_not_masked)
        journal.clear()
        raise SystemExit("nothing masked - run 01_overviews.py first, or "
                         "04a_reformat.py when running without --include-excluded")

    if previews:
        overlay(previews)
        if args.preview:
            return

    out = output_path(args.marker, args.limit)
    IO.atomic_write_csv(out, rows, SUMMARY_KEYS)
    journal.clear()

    pct = np.array([r["artifact_pct_of_tissue"] for r in rows])
    aff = sum(1 for r in rows if r["n_compact"] or r["n_elongated"])
    print()
    print("=" * 74)
    print(f"{len(rows)} sections -> {out}")
    if args.limit:
        print(f"  (--limit trial: {os.path.basename(summary_csv(args.marker))} is "
              f"untouched; run without --limit to write it)")
    print(f"  masks written to {MASK_DIR}/<uid>_artifact.png  "
          f"(pixel values: 0 = clean, {LBL_COMPACT} = compact, {LBL_ELONGATED} = elongated)")
    print(f"  sections with >=1 artifact : {aff} ({100 * aff / len(rows):.0f}%)")
    print(f"  compact objects total      : {sum(r['n_compact'] for r in rows)}")
    print(f"  elongated objects total    : {sum(r['n_elongated'] for r in rows)}")
    print(f"  % of tissue masked         : median {np.median(pct):.3f}  "
          f"p95 {np.percentile(pct, 95):.3f}  max {pct.max():.2f}")
    print()
    print("The masked FRACTION is small, so densities per mm2 barely move. The")
    print("point is intensity: these are the brightest pixels in the section, and")
    print("an unmasked artifact skews normalisation for the WHOLE section, not")
    print("just its own area (Andhari et al. 2024). Apply the mask before")
    print("normalising, and use measurable_mm2 as the density denominator.")
    print()
    print("NOT masked here: tissue folds (no reliable signature at this")
    print("resolution) and channel-specific antibody aggregates (would need the")
    print("marker channel, which would break the blinding).")
    print("=" * 74)
    report_excluded_not_masked(excl_not_masked)
    # A SKIPPED SECTION FAILS THE RUN - 05c's rule. What was masked is
    # written and stays; the failure is what makes someone look at the list.
    # Printed last, because app/runner.py shows the last line printed as the
    # reason. A --limit trial counts only the sections it was told to do.
    if not_masked:
        report_not_masked(not_masked)
        print(f"!! {len(not_masked)} section(s) NOT MASKED (see above; "
              + ("a --limit trial left any earlier mask of theirs in place"
                 if args.limit else "any earlier mask of theirs was removed")
              + "): this stage is not complete. Fix the cause and run it again.")
        return 1


def drop_stale_mask(uid):
    """Remove `uid`'s mask from an earlier run, when this run could not redo it.

    Left in place it reads as this run's answer: 04a --mask-artifacts blanks
    it, 05c flags nuclei under it, and the summary - which no longer lists the
    section - is the only thing that disagrees. Gone, 04a reports the section
    as having no mask, which is the truth.

    A FULL run only. A --limit trial writes its summary beside the real one
    and app/workflow.py ignores trial records, so the stage still reads done
    on the real summary - which lists this section and expects its mask.
    """
    p = os.path.join(MASK_DIR, uid + "_artifact.png")
    if os.path.exists(p):
        os.remove(p)


def report_not_masked(not_masked):
    """Name the sections this run could not mask, and why."""
    if not not_masked:
        return
    print(f"  {len(not_masked)} section(s) could not be masked:")
    for uid, why in not_masked[:15]:
        print(f"    {uid:<24} {why}")
    if len(not_masked) > 15:
        print(f"    ... and {len(not_masked) - 15} more")


def report_excluded_not_masked(excl):
    """Name the EXCLUDED sections this run could not mask - not a failure.

    The section stays excluded and out of the analysis either way; what is
    missing is the mask Review mode would compare against. Worth saying, in
    words that cannot read as a kept section going unmasked (04a's
    report_excluded_failures, same rule).
    """
    if not excl:
        return
    print(f"  {len(excl)} excluded section(s) could not be masked for Review "
          f"mode (still excluded; nothing is lost from the analysis):")
    for uid, why in excl[:15]:
        print(f"    {uid:<24} {why}")
    if len(excl) > 15:
        print(f"    ... and {len(excl) - 15} more")


def overlay(previews):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n = len(previews)
    fig, ax = plt.subplots(1, n, figsize=(4.0 * n, 4.4))
    ax = np.atleast_1d(ax)
    for k, (uid, im, tis, mask) in enumerate(previews):
        v = im[tis]
        med = float(np.median(v))
        mad = float(np.median(np.abs(v - med))) * 1.4826 or max(float(v.std()), 1.0)
        disp = np.clip((im - (med - mad)) / max(5 * mad, 1e-6), 0, 1)
        rgb = np.dstack([disp] * 3)
        rgb[mask == LBL_COMPACT] = [1.0, 0.15, 0.10]
        rgb[mask == LBL_ELONGATED] = [0.20, 0.60, 1.00]
        ax[k].imshow(rgb)
        ax[k].set_title(f"{uid}\nred compact {int((mask == LBL_COMPACT).any() and (mask == LBL_COMPACT).sum())} px"
                        f" | blue elongated {int((mask == LBL_ELONGATED).sum())} px", fontsize=7)
        ax[k].axis("off")
    fig.suptitle("artifact mask - red = bubble/aggregate, blue = fibre/debris", fontsize=12)
    fig.tight_layout()
    path = os.path.join(REPORT_DIR, "overlay.png")
    with IO.atomic_save(path) as tmp:
        fig.savefig(tmp, dpi=112, format="png")
    plt.close(fig)
    print(f"wrote {path}")


if __name__ == "__main__":
    raise SystemExit(main())
