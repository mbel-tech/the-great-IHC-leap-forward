"""Stage 5c - count nuclei in every placed ROI, and measure the marker in them.

Reads the CZI at native resolution (pixel_size_um; 0.65 um/px on LS) over the
boxes `05a` computed, segments nuclei on DAPI, and measures the marker channel
inside each nuclear mask (a marker declared `segment: own` is the exception;
see below).

**Segment on DAPI, never on the marker.** Detecting on the marker channel would
define "number of pERK+ cells" by the threshold twice over: once to find the
object and again to call it positive, so the count and the cut could never be
varied independently. Nuclei come from the counterstain; the marker is measured
afterwards; positivity is decided last and can be changed without re-reading a
single CZI. The rest of the pipeline already leans on DAPI for the same reason -
`04a_reformat` decides all its geometry there because "the marker channel is a
sparse signal and a poor silhouette".

That is the DEFAULT, and it is what the live study does. A study may declare
`segment: own` on a marker whose objects are not nuclei at all - fibre
staining, processes, plaques - and then the argument above does not apply,
because there is no nuclear mask those objects could be measured inside. The
cost is exactly the one named above and is not avoidable for such a marker:
the count and the positivity cut both come off one channel. Which route each
marker took is recorded per row in `segmented_on` / `backend` /
`nucleus_shaped`, so a reader can tell them apart without the config that made
them.

**The one exception that is declared today: PCNA on the first study's slides.** The AF488
scans carry a DAPI plane that is noise at native resolution, so there is no
counterstain to segment. `acquisition.marker_segmentation` declares that marker
`segment: own` with StarDist, which is defensible only because PCNA is a
nuclear antigen: its objects ARE nuclei, which is what StarDist is trained on.
The costs of the argument above stand and are not hidden: there is no count of
all cells, so 06a withholds the fraction positive and the total cell density
for such a marker and reports positive density instead. And because the marker
is now the thing being segmented, each crop is NOT stretched to its own
percentiles (which would make a background disc's noise look like signal and a
bright zone's dim nuclei vanish): every crop of a section takes one intensity
range, recorded in `results/roi_normalisation.csv`.

**StarDist, not threshold-and-watershed.** Not a general preference: watershed
under-segments where nuclei touch, and Vv, Vd and POA are periventricular. The
error would be worst in exactly those ROIs and mild in Dm and Dl, and a
region-correlated counting bias survives into the results looking like an
anatomical finding.

**What a background disc is for.** It is measured by this stage identically to a
real ROI - same read, same segmentation, same statistics, distinguished only by
`roi_kind`. Two things come out of that: a per-section reference level measured
rather than inferred, and a false-positive rate, since the same detector runs
over tissue the operator called empty. It is NOT a negative control: the primary
antibody is on that tissue too, so it measures non-specific binding plus
autofluorescence, not zero.

Writes `results/roi_nuclei.csv`, one row per nucleus. That is the artefact that
matters - with per-nucleus intensities on disk the positivity cut becomes a
decision about a table rather than a reason to re-read 130 CZI scenes.

Beside it, `detection_outlines/<marker>/<uid>.npz`: every segmented box's label
image, keyed `roi<NN>` by the same roi_index the rows carry. The table keeps a
centroid per nucleus, not its shape, and 06i_detection_overlays.py draws
shapes - without these it would run StarDist over every box again to show
what was counted here. A box that found nothing is saved all zero; one never
segmented has no key. Nothing downstream counts from them.

**The renderings of cell detection, per ROI, are drawn here, as each section is measured.**
Once a section's rows, outlines and done-log line are on disk, its ROI and
background-disc crops are drawn from the marker planes this stage already read
(no second read of those pixels; only a box too small to segment is read, for
the shared brightness stretch, and only after the section is logged done) into `cell_detection_renderings/<marker>/<animal>/`,
exactly as 06i_detection_overlays.py draws them: the same functions, the
section's own cut by ls_overlay.section_cut (06a's rule), the same counts and
words. Encoding and writing run on one background thread, so StarDist goes on
with the next section; at most CROP_QUEUE section waits for it, and the run
waits for the last before it ends - except on Ctrl+C, which drops what is not
yet drawn (the section being drawn stops after its current crop). What was drawn is listed in
`cell_detection_renderings/index_05c.csv` - this stage's own list, never 06i's
index.csv - each row stamped with a fingerprint of what the crop was drawn
from; 06i keeps a crop as it is when that fingerprint and its counts and cut
still match 06a's tables, and redraws it otherwise. A crop that cannot be
drawn or written is one line on screen and an error row in that list, never a
failed section: the rows and the done log are the same with or without
pictures. `--no-overlays` draws none; `--force` replaces the redone sections'
crops only. Whole-scene pictures stay 06i's (the Results button).

Under the `threshold` backend, and only there, an ROI whose frame breaks that
backend's background assumption is written to
`qc/roi_background_assumption.csv` and counted at the end of the run. The
assumption is that most of a fluorescence frame is background, so its median
estimates it; past about half coverage the median lands inside an object, the
cut is derived from the object, and the ROI reports zero objects - which this
stage answers with `continue`, so it contributes no rows and 06a publishes
n = 0 and a density of 0.0 for it. That file is what makes such a zero
different from an empty ROI's. Nothing in the live study reaches it: both its
markers are `segment: nuclear`, which is StarDist.

Under `multiplex`, and only there, it also writes
`results/roi_colocalisation.csv`: which object of one marker contains which
object of another, both directions recorded. Under `paired` that file is not
written AT ALL, because paired markers are separate scans of different
sections and an empty file would read as "nothing overlaps" rather than "the
question does not apply". The live study is paired, so it has no such file.

Run:  python 05c_detect_rois.py
      python 05c_detect_rois.py --limit 5
      python 05c_detect_rois.py --qc            # also write overlay crops to
                                                # qc/roi_detections/ - green =
                                                # counted, red = outside the disc
      python 05c_detect_rois.py --no-overlays   # no crops in cell_detection_renderings/
      Every run also writes the outlines above, one .npz per section it
      measures, to detection_outlines/<marker>/; --force replaces only the
      sections it redoes.
"""

import argparse
import csv
import json
import hashlib
import datetime
import importlib.util
import io
import os
import sys
from collections import deque
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("_g5", os.path.join(_HERE, "05a_roi_geometry.py"))
G5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G5)

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_naming as NM  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import czi_read as CR  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_segment as SG  # noqa: E402
import ls_coloc as CO  # noqa: E402
import ls_jsonio  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_overlay as LO  # noqa: E402
# The study's rendering colours, for the crops drawn as sections are measured.
# ls_config has checked them; a picture never stops detection, so a value it
# let through that ls_overlay cannot read draws in the default colours.
try:
    LO.apply_style(CONFIG)
except ValueError as _exc:
    print(f"!! rendering colours: {_exc} - drawing in the default colours")
import ls_steps as ST  # noqa: E402

# The one shared ls_drive (None when it cannot be loaded, and then this stage
# behaves as it did before it existed): a section whose reads fail because the
# USB drive went away waits for it and is measured again from its first ROI.
DR = IO.drive_module()


def per_section(fn, *, label):
    """Run one section's self-contained measurement, redoing it after a dropped
    drive - also when the drive went during it without the unit failing
    (ls_drive's per_slide_settled)."""
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def wait_if_gone(label):
    """Wait while a watched folder is unreachable; 0.0 at once otherwise."""
    return DR.wait_if_gone(label) if DR is not None else 0.0


def present(path, label):
    """os.path.exists for a file on the drive (ls_drive's present): a mask
    absent because the drive has dropped - even for the one look, the drive
    back before anything polled - is waited for and looked for again. Read as
    absent, a section would be measured with no artifact or tissue test."""
    return DR.present(path, label) if DR is not None else os.path.exists(path)


def is_stop(exc):
    """True for ls_drive.Stopped, which an `except Exception` that only says
    "crops not drawn" must not swallow: the operator asked the stage to stop."""
    return DR is not None and isinstance(exc, DR.Stopped)
OUT_ROOT = G5.OUT_ROOT
REFORMAT_DIR = G5.REFORMAT_DIR
RESULTS = os.path.join(OUT_ROOT, "results")
NUCLEI_CSV = os.path.join(RESULTS, "roi_nuclei.csv")
QC_DIR = os.path.join(OUT_ROOT, "qc", "roi_detections")

#: Every segmented box's label image, one .npz per (marker, section) - see
#: save_outlines. roi_nuclei.csv keeps a centroid per nucleus, not its shape,
#: and 06i_detection_overlays.py draws shapes: without these it would have to
#: run StarDist over every box a second time to draw what this stage counted.
#: Written before the section's rows and dropped with them by --force.
OUTLINE_DIR = os.path.join(OUT_ROOT, "detection_outlines")

#: The ROIs whose frames broke the threshold backend's background assumption,
#: one row each, with the numbers behind the flag - see
#: ls_segment.background_check. Not a count and not an input to one: it is the
#: trace that says a zero in roi_nuclei.csv means "the estimate failed here"
#: rather than "nothing was stained here".
#:
#: WRITTEN ONLY WHEN SOMETHING FAILED. An empty file would read as "checked,
#: nothing found", and it would sit beside every StarDist run - which checks
#: nothing at all, because StarDist estimates no background. That is the same
#: distinction `paired` writes no roi_colocalisation.csv for. It is appended to
#: across resumes, and the rows of the sections a run is about to measure are
#: dropped first - on a resume as on --force - so it stays in step with
#: roi_nuclei.csv rather than accumulating rows about objects that have since
#: been re-segmented.
BACKGROUND_CSV = os.path.join(OUT_ROOT, "qc", "roi_background_assumption.csv")
BACKGROUND_COLUMNS = ["scene_uid", "roi_index", "marker", "segmented_on",
                      "backend", "n_objects", "cut", "above_cut",
                      "below_background"]

#: The sections measured with NO artifact mask, one row per (section, marker).
#: Without `<uid>_artifact.npy` every nucleus of the section is written with
#: artifact = 0 - the same value a clean section gets, so roi_nuclei.csv alone
#: cannot tell "checked, nothing there" from "never checked". The usual cause
#: is 04a_reformat.py run without --mask-artifacts. Unlike a missing tissue
#: mask this is not a skip: the counts are still counts, they just have not
#: had artifacts taken out.
#:
#: ALWAYS WRITTEN, header-only when nothing is missing: every run looks for the
#: mask, so an empty file is a true "none missing". Rewritten atomically each
#: run; the rows of the sections a run re-measures are replaced and every other
#: row (other markers, sections not redone) is kept, so it stays in step with
#: roi_nuclei.csv across resumes and --limit.
NO_ARTIFACT_CSV = os.path.join(OUT_ROOT, "qc", "roi_no_artifact_mask.csv")
NO_ARTIFACT_COLUMNS = ["scene_uid", "marker"]

#: The intensity range a marker-segmented section's crops were scaled by, one
#: row per (section, marker). Provenance for numbers that depend on it, kept in
#: a file of its own rather than as two more columns of roi_nuclei.csv: that
#: file is ~900,000 rows shared with 06g/06h, and widening its header is a
#: migration with no benefit over a table whose rows are per section. Written
#: only when a marker needs one, for the reason BACKGROUND_CSV is, and dropped
#: with the measurements it describes.
NORM_CSV = os.path.join(RESULTS, "roi_normalisation.csv")
NORM_COLUMNS = ["scene_uid", "marker", "segmented_on", "norm_lo", "norm_hi",
                "n_crops", "range_from"]

#: The shape each ROI was MEASURED ON, one row per (section, marker, ROI),
#: copied from the roi_boxes row 05c read. 06a joins nuclei to the CURRENT
#: roi_boxes file by position, and 05a rewrites that file from the newest
#: curator export - so a disc dragged or resized, or a polygon redrawn, after
#: detection keeps its index, kind and region, the resume below skipped the
#: section because it already had rows, and 06a divided the old count by the
#: new area. This record is what lets 06a see that - and what the resume
#: falls back on, for a section logged before DONE_LOG carried fingerprints,
#: to tell a changed section from an unchanged one. Per section rather than as
#: columns of roi_nuclei.csv for NORM_CSV's reason, and also because a disc
#: with no nuclei has no row there to carry it.
#:
#: Written for every section this run measures and dropped for the sections it
#: is about to measure, so it describes exactly the sections whose rows are in
#: roi_nuclei.csv. A section measured before this file existed has no row, and
#: 06a reports it as unverified rather than refusing it.
GEOMETRY_CSV = os.path.join(RESULTS, "roi_measured_geometry.csv")
#: The box columns that decide which nuclei are in an ROI and what it is
#: divided by: the shape as drawn, and the area 05a mapped it to.
GEOMETRY_FIELDS = ["roi_kind", "region", "sec_x", "sec_y", "sec_r", "sec_poly",
                   "area_um2"]
GEOMETRY_COLUMNS = ["scene_uid", "marker", "roi_index"] + GEOMETRY_FIELDS


def geometry_rows(uid, boxes):
    """GEOMETRY_CSV rows for one section's boxes, numbered as the ROI loop does.

    Every box, including one too small to read: its index is still taken, and
    06a still emits a row for it. `.get` because a box file written before
    polygons or before 05a wrote area_um2 has no such column; blank is then
    what 06a reads from the same file, so the two still agree."""
    return [[uid, b["marker"], bi] + [b.get(f, "") for f in GEOMETRY_FIELDS]
            for bi, b in enumerate(boxes, 1)]


#: What happened to each box, one row per (section, marker, ROI): whether it
#: was segmented at all, and how much of its outline is tissue a nucleus could
#: have been counted on.
#:
#: Both answer something roi_nuclei.csv cannot. A box that was NOT segmented
#: (under 8 px a side, a flat crop StarDist would abort on) writes no rows,
#: exactly as a box segmented and found empty does, and 06a published both as
#: n = 0 and a density of 0.0. And 06a drops every nucleus flagged artifact or
#: off_tissue while dividing by the whole outline, so a disc half on a
#: ventricle or under an artifact mask read at half its real density.
#: `usable_area_fraction` is the share of the outline that is on the tissue
#: and off the artifact mask, judged by the same masks and the same lookups
#: that flag the nuclei (see usable_area_fraction); 06a multiplies the area by
#: it.
#:
#: Written and dropped with GEOMETRY_CSV, section by section. A section
#: measured before this file existed has no row: 06a then divides by the whole
#: outline, as it always did, and says how many; --backfill-status adds the
#: area for those from the masks as they are now (`segmented` stays blank
#: there: it was not recorded).
STATUS_CSV = os.path.join(RESULTS, "roi_box_status.csv")
STATUS_COLUMNS = ["scene_uid", "marker", "roi_index", "segmented",
                  "not_segmented_reason", "usable_area_fraction",
                  "area_judged_on"]

#: At most this many sample points per box when the usable area is taken. A
#: 1.2 Mpx box is then sampled every 3 native px (2 um), against masks whose
#: cells are 8 native px or more.
AREA_SAMPLES = 250_000


def overview_hits(ov, X, Y):
    """overview_hit over arrays: the same rounding, the same bounds."""
    m, rx, ry, k = ov
    ix = np.rint((X - rx) / k).astype(np.int64)
    iy = np.rint((Y - ry) / k).astype(np.int64)
    ok = (iy >= 0) & (iy < m.shape[0]) & (ix >= 0) & (ix < m.shape[1])
    out = np.zeros(X.shape, bool)
    out[ok] = m[iy[ok], ix[ok]]
    return out


def grid_hits(m, gx, gy):
    """The measurement loop's `inb` over arrays: the 256-grid mask at each
    point's rounded cell, False off the grid or with no mask."""
    out = np.zeros(gx.shape, bool)
    if m is None:
        return out
    ix = np.rint(gx).astype(np.int64)
    iy = np.rint(gy).astype(np.int64)
    ok = (iy >= 0) & (iy < m.shape[0]) & (ix >= 0) & (ix < m.shape[1])
    out[ok] = np.asarray(m, bool)[iy[ok], ix[ok]]
    return out


def usable_area_fraction(b, Minv, tis, tis_ov, art, art_ov):
    """(fraction, judged_on): the share of box `b`'s ROI outline that is on
    the tissue and off the artifact mask, or (None, "") for a box with no
    pixels or no sample inside its shape.

    A nucleus is kept by 06a when it is not `off_tissue` and not `artifact`.
    This asks the same two questions of evenly spaced points over the box, by
    the rule the measurement loop asks them of a centroid: the overview-frame
    mask at the point's native position where there is one, the 256-grid copy
    where there is not. So the area a count is divided by is the area a
    nucleus could have been counted on, and not the glass, the ventricle or
    the masked fold the outline also covers.

    `judged_on` is "overview" when both questions were answered at the
    overview's resolution (no artifact mask counts: there is nothing coarser
    to fall back on), "grid" when either fell back to the 256 grid.
    """
    x0, y0 = int(b["czi_x0"]), int(b["czi_y0"])
    w, h = int(b["czi_w"]), int(b["czi_h"])
    if w < 1 or h < 1:
        return None, ""
    step = max(1, int(np.ceil(np.sqrt(w * h / AREA_SAMPLES))))
    off = (step - 1) / 2.0
    X, Y = np.meshgrid(x0 + off + np.arange(0, w, step, dtype=float),
                       y0 + off + np.arange(0, h, step, dtype=float))
    gx, gy = G5.apply_affine(Minv, X, Y)
    inside = np.asarray(grid_inside(b)(gx, gy), bool)
    n_in = int(inside.sum())
    if not n_in:
        return None, ""
    on_tis = (overview_hits(tis_ov, X, Y) if tis_ov is not None
              else grid_hits(tis, gx, gy))
    is_art = (overview_hits(art_ov, X, Y) if art_ov is not None
              else grid_hits(art, gx, gy))
    usable = int((inside & on_tis & ~is_art).sum())
    fine = tis_ov is not None and (art is None or art_ov is not None)
    return usable / n_in, "overview" if fine else "grid"


def status_rows(uid, boxes, not_segmented, Minv, tis, tis_ov, art, art_ov,
                segmented_known=True):
    """STATUS_CSV rows for one section's boxes, numbered as the ROI loop does.

    `not_segmented` is {roi_index: reason} for the boxes the loop skipped
    before segmenting. `segmented_known` False leaves that column blank: the
    backfill, which was not there when the section was measured."""
    out = []
    for bi, b in enumerate(boxes, 1):
        frac, how = usable_area_fraction(b, Minv, tis, tis_ov, art, art_ov)
        why = not_segmented.get(bi, "")
        out.append([uid, b["marker"], bi,
                    "" if not segmented_known else int(not why), why,
                    "" if frac is None else repr(round(frac, 6)), how])
    return out


def section_masks(uid, g):
    """(tis, tis_ov, art, art_ov) for one section, as the measurement loop
    reads them. `tis` None means the section has no tissue mask at all."""
    art = mask_at(uid, "artifact")
    art_ov = overview_artifact(uid, g) if art is not None else None
    tis = mask_at(uid, "mask")
    tis_ov = overview_tissue(uid, g) if tis is not None else None
    return tis, tis_ov, art, art_ov


def backfill_status(marker, uids, by_sec, geom):
    """Add STATUS_CSV rows for measured sections of `marker` that have none.

    Only the usable area, from the masks and boxes as they are NOW: whether a
    box was segmented was not recorded when these sections were measured, so
    that column is left blank and 06a goes on reporting such a box as it
    did. Reads no CZI and loads no model. Returns (added, skipped) section
    counts; a section with no tissue mask or no geometry row is skipped.
    """
    have = set()
    exists = os.path.exists(STATUS_CSV)
    if exists:
        check_header(STATUS_CSV, STATUS_COLUMNS)
        have = {r["scene_uid"] for r in G5.load_csv(STATUS_CSV)
                if r.get("marker") == marker}
    rows, added, skipped = [], 0, []
    for uid in sorted(set(uids) - have):
        g = geom.get(uid)
        tis, tis_ov, art, art_ov = section_masks(uid, g) if g else (None,) * 4
        if g is None or tis is None:
            skipped.append(uid)
            continue
        M = np.array([[float(g["m00"]), float(g["m01"]), float(g["m02"])],
                      [float(g["m10"]), float(g["m11"]), float(g["m12"])]])
        rows += status_rows(uid, by_sec[uid], {}, G5.invert_affine(M),
                            tis, tis_ov, art, art_ov, segmented_known=False)
        added += 1
    if rows:
        with open(STATUS_CSV, "a" if exists else "w", newline="",
                  encoding="utf-8") as fh:
            w = csv.writer(fh)
            if not exists:
                w.writerow(STATUS_COLUMNS)
            w.writerows(rows)
            fh.flush()
            os.fsync(fh.fileno())
    return added, skipped

BASE_PX_UM = CONFIG["pixel_size_um"]
DAPI_C = CONFIG["channels"]["dapi_index"]
MARK_C = CONFIG["channels"]["marker_index"]
NUC_UM = CONFIG["detection"]["nucleus_diameter_um"]

# ---- how each marker's objects are found -----------------------------------
#
# A study says this in its channel table: `segment: nuclear` measures the
# marker inside the nuclear mask - the route this stage has always taken - and
# `segment: own` segments the marker's own channel with a declared backend.
#
# THE LIVE STUDY HAS NO CHANNEL TABLE. It is `paired`, so it declares none by
# definition: each of its scans carries the counterstain plus one marker. Every
# helper below therefore has to answer from a fallback as well as from a
# channel, and the fallback is exactly what this stage did before any of this
# existed. `_BY_NAME` being empty is the normal case, not a fault.
_ACQ = CONFIG.get("acquisition") or {}
_CHANNELS = CH.parse(_ACQ.get("channels"))
_NUCLEAR = CH.nuclear(_CHANNELS)
_BY_NAME = {c.name: c for c in _CHANNELS}
# A paired study has no table, but may say per marker that its counterstain is
# unusable and the marker has to be segmented on its own channel. Entered here
# so every helper below answers from one place whichever layout declared it.
_BY_NAME.update({c.name: c for c in CH.paired_overrides(CONFIG)})

#: The declared nuclear channel's name, or None when there is no channel table.
NUCLEAR_NAME = _NUCLEAR.name if _NUCLEAR else None

#: What the `segmented_on` column records when the counterstain is real but
#: undeclared. A paired study's nuclear plane has no name to record - writing
#: an empty cell would leave a reader unable to tell "segmented on the
#: counterstain" from "this column was not filled in".
NUCLEAR_FALLBACK = "nuclear"

#: Which plane the counterstain is on. The channel table when there is one,
#: and the legacy `channels.dapi_index` when there is not.
NUCLEAR_C = int(_NUCLEAR.index) if (
    _NUCLEAR is not None and _NUCLEAR.index is not None) else DAPI_C

_THRESH = (CONFIG.get("detection") or {}).get("threshold") or {}
MAD_K = float(_THRESH.get("mad_k", 3.0))
MIN_AREA_UM2 = float(_THRESH.get("min_area_um2", 5.0))


#: StarDist's two thresholds, as the study sets them, and what 05b tuned.
_STARDIST = (CONFIG.get("detection") or {}).get("stardist") or {}
_AUTO = (CONFIG.get("detection") or {}).get("auto") or {}

#: The StarDist thresholds each marker's rows were measured with. One record
#: per marker, rewritten when a run starts: a resume compares against it and
#: refuses to add sections measured with different thresholds to the ones
#: already in roi_nuclei.csv - two definitions of "a nucleus" in one dataset
#: would be a difference between sections that no statistic downstream could
#: tell from biology. A file of its own for the reason NORM_CSV is.
SETTINGS_JSON = os.path.join(RESULTS, "detection_settings.json")


def stardist_settings(marker):
    """{prob_thresh, nms_thresh, source} for a marker StarDist segments.

    In order: a value set in detection.stardist, then the one 05b tuned for
    this marker (unless detection.stardist.use_auto is off), then None - the
    model's own, which is what every count before 05b was made with. 05b
    writes None for a cut it kept at the model's default, so tuning that
    changed nothing does not count as a change.
    """
    out, source = {"prob_thresh": None, "nms_thresh": None}, []
    tuned = {}
    if _STARDIST.get("use_auto", True):
        tuned = ((_AUTO.get(marker) or {}).get("chosen") or {})
    for k in ("prob_thresh", "nms_thresh"):
        if _STARDIST.get(k) is not None:
            out[k] = float(_STARDIST[k])
            source.append(f"{k} set in config")
        elif tuned.get(k) is not None:
            out[k] = float(tuned[k])
            source.append(f"{k} tuned by 05b")
    out["source"] = ", ".join(source) or "model defaults"
    return out


def _thresholds(marker):
    """The keyword arguments SG.segment takes for this marker's thresholds."""
    st = stardist_settings(marker) if backend_for(marker) == "stardist" else {}
    return {"prob_thresh": st.get("prob_thresh"),
            "nms_thresh": st.get("nms_thresh")}


def same_settings(a, b):
    return all((a.get(k) is None and b.get(k) is None)
               or (a.get(k) is not None and b.get(k) is not None
                   and abs(float(a[k]) - float(b[k])) < 1e-6)
               for k in ("prob_thresh", "nms_thresh"))


def recorded_settings(marker, measured):
    """The thresholds this marker's existing rows were made with, or None.

    No record but rows already measured means they predate the record, and
    then they were made with the model's own thresholds.
    """
    try:
        with open(SETTINGS_JSON, encoding="utf-8") as fh:
            rec = (json.load(fh).get("markers") or {}).get(marker)
    except (OSError, ValueError, AttributeError):
        rec = None
    if rec is None and measured:
        rec = {"prob_thresh": None, "nms_thresh": None, "source": "model defaults"}
    return rec


def record_settings(marker, settings):
    try:
        with open(SETTINGS_JSON, encoding="utf-8") as fh:
            rec = json.load(fh)
        if not isinstance(rec, dict):
            rec = {}
    except (OSError, ValueError):
        rec = {}
    rec.setdefault("markers", {})[marker] = dict(settings)
    os.makedirs(RESULTS, exist_ok=True)
    ls_jsonio.write_json_atomic(SETTINGS_JSON, rec)


def _segments_own(marker):
    """Whether this marker's objects come from its own channel.

    A marker that is in no channel table is NOT `own`. That is the live
    study's case, and its markers are measured inside nuclei.
    """
    c = _BY_NAME.get(marker)
    return c is not None and c.segment == CH.SEGMENT_OWN


def segment_plane_for(marker):
    """Which channel's pixels this marker's objects come from.

    `segment: nuclear` measures a marker inside the nuclear mask, so the
    objects are the nuclear channel's. `segment: own` segments the marker's own
    channel. A study with no nuclear channel has every marker on `own`, which
    ls_channels.parse already defaults for it.
    """
    if _segments_own(marker):
        return marker
    return NUCLEAR_NAME or NUCLEAR_FALLBACK


def backend_for(marker):
    """Which backend produces this marker's objects.

    A nuclear-segmented marker inherits the nuclear channel's segmentation,
    which is StarDist - that is the route this pipeline has always taken and
    the one the first study's numbers came from.
    """
    if not _segments_own(marker):
        return "stardist"
    return _BY_NAME[marker].backend or "stardist"


def nucleus_shaped_for(marker):
    """Whether this marker's objects are nucleus-shaped.

    Nuclear-segmented objects ARE nuclei, whatever the marker declares about
    itself - the shape belongs to the mask, not to the antibody. 06a's
    Abercrombie gate is the consumer: N = n * T/(T+h) assumes spherical,
    randomly positioned objects.
    """
    if not _segments_own(marker):
        return True
    return bool(_BY_NAME[marker].nucleus_shaped)


def needs_shared_norm(marker):
    """Whether this marker's crops must share one intensity range.

    True for a marker StarDist segments on its own channel. Stretching each
    crop to its own percentiles is right for a counterstain, where every crop
    has nuclei in it, and wrong for a marker: see ls_segment.percentile_range.
    The threshold backend measures its own background and has no use for one.
    """
    return _segments_own(marker) and backend_for(marker) == "stardist"


def plane_index_for(marker):
    """Which plane of the file this marker's pixels are on.

    `channels.marker_index` is ONE index for the whole study, which is right
    for `paired` - each scan carries the counterstain plus one marker - and
    wrong for `multiplex`, where every marker is a different plane of the same
    scan and reading them all off one index would measure the same pixels
    under several names.

    The declared index, not a resolution by `czi_name`: resolving by name needs
    the channel names the FILE reports, and this stage does not read a file's
    metadata. That is the fallback ls_channels.resolve() would have used
    anyway, and a multiplex study whose planes move between files needs
    czi_meta wired in here before this stage can be trusted with it.
    """
    c = _BY_NAME.get(marker)
    if c is not None and c.index is not None:
        return int(c.index)
    return MARK_C


# ---- co-localisation -------------------------------------------------------
#
# A is co-localised with B when A's centroid falls inside B's mask. That needs
# B's MASK, not just its centroid, so it cannot be done from roi_nuclei.csv
# afterwards, and persisting every object mask would cost far more disk than
# this pipeline uses. It is computed here, where the label images exist.
#
# THIS STAGE MEASURES ONE MARKER PER RUN (--marker), so "both markers' labels
# are already in memory" is not true: the partner's plane is read and segmented
# in the same pass, in the run of whichever marker is declared FIRST, so a pair
# is computed once rather than twice and mirrored.
#
# Under `paired` it is not computed at all and the file is not written. Those
# markers are separate physical scans of DIFFERENT sections, so their objects
# are not in one coordinate frame; an empty roi_colocalisation.csv would read
# as "nothing overlaps", which is a different claim from "the question does not
# apply".
LAYOUT = G5.LAYOUT
COLOC_CSV = os.path.join(RESULTS, "roi_colocalisation.csv")
COLOC_COLUMNS = ["scene_uid", "roi_index", "marker_a", "object_a",
                 "marker_b", "object_b", "a_centroid_in_b", "b_centroid_in_a"]


def coloc_applies(marker_a, marker_b):
    """Whether relating these two markers' objects means anything.

    Markers that are both `segment: nuclear` share the SAME nuclear objects,
    so every object would contain itself and the table would be a diagonal.
    That is what the plane comparison catches.
    """
    if marker_a == marker_b:
        return False
    if LAYOUT != CH.LAYOUT_MULTIPLEX:
        return False
    return segment_plane_for(marker_a) != segment_plane_for(marker_b)


def coloc_partners(marker):
    """The markers this marker's run is responsible for relating it to.

    Declared order decides ownership: the pair (A, B) is computed in A's run
    and B's run does nothing with it. Both runs would otherwise write the same
    relation, once as (A, B) and once as (B, A) - the same fact twice, in a
    table where a reader counting rows would double it.
    """
    order = list(G5.MARKERS)
    if marker not in order:
        return []
    return [m for m in order[order.index(marker) + 1:]
            if coloc_applies(marker, m)]


def objects_inside(labels, inside, Minv, x0, y0):
    """The label ids whose centroid maps back inside the ROI shape.

    The same membership rule the measurement loop applies to its own marker,
    for the PARTNER's objects: a co-localisation row must point at two rows
    that exist in roi_nuclei.csv, and an object outside the ROI is not one.
    """
    from skimage.measure import regionprops

    ids = set()
    for p in regionprops(labels):
        cy, cx = p.centroid
        gx, gy = G5.apply_affine(Minv, x0 + cx, y0 + cy)
        if inside(gx, gy):
            ids.add(int(p.label))
    return ids


def only(labels, ids):
    """`labels` with everything outside `ids` set to background."""
    if not ids:
        return np.zeros_like(labels)
    return np.where(np.isin(labels, list(ids)), labels, 0)


class _Rect:
    """czi_read takes a rectangle object; this file has loose coordinates."""

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h


def section_range(doc, boxes, marker, scene):
    """(low, high, crops used): one section's shared range for `marker`.

    Taken from EVERY box of that marker in the section - ROIs and background
    discs alike, each read whole - see ls_segment.percentile_range. Its own
    function so 05b_tune_detection.py tunes on the very range this stage
    stretches by; raises SegmentError for a flat or empty section.
    """
    crops = []
    for b in boxes:
        if b["marker"] != marker:
            continue
        crop_w, crop_h = int(b["czi_w"]), int(b["czi_h"])
        if crop_w < 8 or crop_h < 8:
            continue
        crops.append(CR.read_plane(
            doc, _Rect(int(b["czi_x0"]), int(b["czi_y0"]), crop_w, crop_h),
            plane_index_for(marker), scene=scene).astype(np.float32))
    lo, hi = SG.percentile_range(crops)
    return lo, hi, len(crops)


#: The pairing tiers a reagent control may borrow a stained section's range
#: under: never study-wide, which crosses batches (ls_reagent_report).
BORROW_TIERS = ("operator", "same_file", "same_animal")

#: What `range_from` says for a section stretched by its own range.
OWN_RANGE = "own"


def borrowed_from(uid, marker, by_sec, geom, lookup, cache=None):
    """(stained uid, pairing tier) a reagent control is detected at, or
    (None, tier or None) when it is detected at its own range.

    Only a `no_primary` control of a marker that shares one range per section
    (needs_shared_norm), and only under ls_reagent_report.pairing_for's
    operator / same_file / same_animal tiers. Of several paired stained
    sections the first in name order with boxes and geometry for this marker
    is taken, so the choice does not move between runs.

    WHY BORROW: stretched to its own range, a control's noise fills the scale
    and the model finds "nuclei" in it - the false detections it is there to
    measure would be overstated by the stretch. At its stained pair's range it
    is seen as the stained section would be seen without the primary. 05b
    measures the PCNA tuning constraint on the same footing.

    `lookup` empty (no confirmed controls) returns at once; `cache` is a dict
    kept across calls for the manifest rows and boxed sections.
    """
    if not lookup or not needs_shared_norm(marker):
        return None, None
    e = lookup.get((uid, marker))
    if not e or e.get("kind") != "no_primary":
        return None, None
    import ls_reagent_report as RR
    cache = {} if cache is None else cache
    if "rows" not in cache:
        cache["rows"] = RR.study_rows(CONFIG)
        cache["boxed"] = RR.boxed_sections(CONFIG)
    tier, stained = RR.pairing_for(uid, marker, lookup, cache["rows"], CONFIG,
                                   cache["boxed"])
    if tier not in BORROW_TIERS:
        return None, tier
    for s in stained:
        if s in by_sec and s in geom:
            return s, tier
    return None, tier


def borrowed_range(src, marker, by_sec, geom):
    """section_range of the stained section `src`, read off its own file."""
    from pylibCZIrw import czi as pyczi
    g = geom[src]
    path = os.path.join(CONFIG["source_dir"], g["czi_file"])
    with CR.open_czi(path, int(float(g.get("scene_w") or 0)) or None,
                     pyczi=pyczi) as sdoc:
        return section_range(sdoc, by_sec[src], marker, int(g["scene_index"]))


def range_sources(uids, marker, by_sec, geom, lookup):
    """{uid: stained uid} for the sections among `uids` that borrow a range.
    Empty, without reading anything, when no control is confirmed."""
    if not lookup or not needs_shared_norm(marker):
        return {}
    cache, out = {}, {}
    for uid in uids:
        if (uid, marker) in lookup:
            src, _tier = borrowed_from(uid, marker, by_sec, geom, lookup, cache)
            if src is not None:
                out[uid] = src
    return out


def section_range_for(uid, marker, doc, boxes, scene):
    """section_range as this stage takes it for section `uid`: a reagent
    control's borrowed from its stained pair (borrowed_from), every other
    section's from its own `boxes`. For a caller outside the measurement loop
    (06i re-segmenting a box), which has no box table of every section."""
    lookup = reagent_lookup()
    if (uid, marker) in lookup and needs_shared_norm(marker):
        G5.use_marker(marker)
        by_sec = {}
        for b in G5.load_csv(G5.BOX_CSV):
            by_sec.setdefault(b["scene_uid"], []).append(b)
        geom = ({g["scene_uid"]: g for g in G5.load_csv(G5.GEOM_CSV)}
                if os.path.exists(G5.GEOM_CSV) else {})
        src, _tier = borrowed_from(uid, marker, by_sec, geom, lookup)
        if src is not None:
            return borrowed_range(src, marker, by_sec, geom)
    return section_range(doc, boxes, marker, scene)


def recorded_range_from(marker):
    """{scene_uid: range_from} from roi_normalisation.csv for `marker`; a row
    written before the column existed was stretched by its own range."""
    if not os.path.exists(NORM_CSV):
        return {}
    with open(NORM_CSV, newline="", encoding="utf-8") as fh:
        return {r["scene_uid"]: (r.get("range_from") or OWN_RANGE)
                for r in csv.DictReader(fh) if r.get("marker") == marker}


def check_norm_header():
    """roi_normalisation.csv written before `range_from` is rewritten with
    range_from = own, which is what every such row was: before the column a
    section was only ever stretched by its own range."""
    header = header_of(NORM_CSV)
    old = [c for c in NORM_COLUMNS if c != "range_from"]
    if header == old:
        n = backfill_header(NORM_CSV, NORM_COLUMNS, {"range_from": OWN_RANGE})
        print(f"  {os.path.basename(NORM_CSV)} predates range_from - {n} rows "
              f"backfilled with range_from={OWN_RANGE!r}, the only range there was")
        return
    check_header(NORM_CSV, NORM_COLUMNS)


def segment_box(doc, b, scene, model, min_area_px, section_norm, partners=(),
                why=None):
    """Read one box and segment it, exactly as the measurement loop does.

    Returns {labels, seg_img, dapi, mark, planes, report, seg_on, backend,
    shaped}, or None where the loop skips the box before segmenting it: under
    8 px a side, a shared-range marker whose section has no range in
    `section_norm`, or planes that do not come back one 2-D shape.

    Its own function so 06i_detection_overlays.py can re-segment a box whose
    outlines were never saved and get the very labels this stage counted -
    the same read, the same plane, the same thresholds - rather than a second
    copy of this block drifting from the first. Everything it uses is passed
    in, so it runs without main().

    `why`, when given a list, takes the reason for a None: the measurement
    loop records it (STATUS_CSV), so 06a can tell a box that was not
    segmented from one segmented and found empty.
    """
    def refuse(reason):
        if why is not None:
            why.append(reason)
        return None

    x0, y0 = int(b["czi_x0"]), int(b["czi_y0"])
    bw, bh = int(b["czi_w"]), int(b["czi_h"])
    if bw < 8 or bh < 8:
        return refuse(f"the box is {bw} x {bh} px, under 8 px a side")
    marker = b["marker"]
    if needs_shared_norm(marker) and marker not in section_norm:
        return refuse("the section has no intensity range to share between "
                      "its crops")
    # One read call, so every plane of this ROI comes off the same scene
    # rectangle. A partner's plane is only in here when this run owns that
    # pair; for every study that exists it is not.
    want = {"dapi": NUCLEAR_C, "mark": plane_index_for(marker)}
    for other in partners:
        want["coloc_" + other] = plane_index_for(other)
    planes = CR.read_planes(doc, _Rect(x0, y0, bw, bh), want, scene=scene)
    dapi = planes["dapi"].astype(np.float32)
    mark = planes["mark"].astype(np.float32)
    if dapi.ndim != 2 or dapi.shape != mark.shape:
        return refuse(f"the planes did not come back one 2-D shape "
                      f"({dapi.shape} and {mark.shape})")
    # WHICH PLANE IS SEGMENTED is the study's declaration, and under
    # `segment: own` it is the marker's OWN channel - which is the plane
    # already read as `mark`, because the channel a marker is measured on and
    # the channel it segments itself on are the same channel by definition.
    # No second read: this is the one place a "segment on X, measure Y" study
    # would need one, and no such study exists.
    #
    # The tiling that makes StarDist tractable moved to
    # ls_segment.stardist_labels with the finding that justifies it; it is not
    # a tuning knob and does not belong at a call site.
    seg_img = mark if _segments_own(marker) else dapi
    seg_backend = backend_for(marker)
    report = {}
    try:
        labels = SG.segment(seg_img, seg_backend, model=model,
                            k=MAD_K, min_area_px=min_area_px,
                            report=report,
                            norm=section_norm.get(marker),
                            **_thresholds(marker))
    except SG.SegmentError as exc:
        # A flat crop (the plane at the 16-bit ceiling, or empty) is refused
        # before StarDist, whose NMS aborted the whole run on one. The box is
        # not segmented - like one under 8 px - rather than "measured, empty".
        print(f"  {b['scene_uid']} {b.get('roi_kind', 'roi')} {b.get('region', '')}: "
              f"not segmented - {exc}")
        return refuse(str(exc))
    return {"labels": labels, "seg_img": seg_img, "dapi": dapi, "mark": mark,
            "planes": planes, "report": report,
            "seg_on": segment_plane_for(marker), "backend": seg_backend,
            "shaped": int(nucleus_shaped_for(marker))}


def roi_inside(b):
    """`inside(gx, gy)`: is a grid-index point inside box `b`'s ROI shape?

    Which nuclei are actually IN the ROI. The shape is drawn on the 256 grid
    and is something else in CZI px - a circle becomes an ellipse, a polygon a
    differently-proportioned polygon - so membership is decided by mapping the
    centroid BACK to the grid and testing it there, never against a radius in
    CZI px.

    That is why a drawn region needs no new machinery: the test changes from
    "inside this circle" to "inside this ring", and everything either side of
    it stays as it was.

    The shape is moved into grid-index coordinates first, because `gx, gy` are
    grid indices and the curator stored pixel edges - see 05a's
    CURATOR_PX_OFFSET. Its own function so 06i draws a nucleus as counted by
    the same rule that counted it.
    """
    sx, sy = G5.curator_to_grid(float(b["sec_x"]), float(b["sec_y"]))
    sr = float(b["sec_r"] or 0)
    poly = G5.parse_poly(b.get("sec_poly", ""))
    if poly is not None:
        poly = np.column_stack(G5.curator_to_grid(poly[:, 0], poly[:, 1]))
        return lambda gx, gy: point_in_poly(gx, gy, poly)
    return lambda gx, gy: (gx - sx) ** 2 + (gy - sy) ** 2 <= sr * sr


def outline_path(marker, uid):
    """Where one section's nucleus outlines are kept - see OUTLINE_DIR."""
    return os.path.join(OUTLINE_DIR, marker, uid + ".npz")


def save_outlines(marker, uid, boxes):
    """Write a section's label images: `boxes` is {roi_index: (labels, x0, y0)}.

    Keys `roi<NN>` (uint32 labels) and `roi<NN>_origin` (int64 [czi_x0,
    czi_y0]) per box, NN being the rows' roi_index, plus `settings`, the
    StarDist thresholds as JSON. A box whose labels are all zero is saved all
    zero, so "measured, found nothing" stays different from "not measured"
    (no key). Through a .part file and one replace, so a run killed mid-write
    leaves the old file or none, never half of one.
    """
    path = outline_path(marker, uid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    arrays = {"settings": np.array(json.dumps(stardist_settings(marker),
                                              sort_keys=True))}
    for bi, (labels, x0, y0) in sorted(boxes.items()):
        arrays[f"roi{bi:02d}"] = np.asarray(labels).astype(np.uint32)
        arrays[f"roi{bi:02d}_origin"] = np.array([x0, y0], dtype=np.int64)
    tmp = path + ".part"
    # A file object, not a name: np.savez would append ".npz" to a name that
    # does not end in it.
    with open(tmp, "wb") as fh:
        np.savez_compressed(fh, **arrays)
    os.replace(tmp, path)


def forget_outlines(marker, uids):
    """Delete the saved outlines of sections whose rows are being replaced."""
    for uid in uids:
        try:
            os.remove(outline_path(marker, uid))
        except FileNotFoundError:
            pass


# ---- crops drawn as each section is measured ---------------------------------
#
# 06i_detection_overlays.py draws every ROI and background disc over its marker
# plane, to check the counts by eye. This stage already holds that plane for
# every box it segments, so it draws each section's crops as soon as its rows
# are on disk - with the functions 06i draws by, so the two cannot differ -
# rather than leave 06i to read every box out of the CZI again. Nothing here
# is measured: a crop that fails is noted and the run carries on, its rows and
# done log exactly what they would have been without it (--no-overlays).
#
# The cut a crop shows is the section's own, from its own rows, by
# ls_overlay.section_cut - 06a's rule. 06i keeps a crop drawn here only when
# what it is drawn from (data_fingerprint) and its counts and cut still equal
# 06a's tables, and redraws it otherwise.

#: The overlay pictures' folder, shared with 06i.
OVERLAY_DIR = os.path.join(OUT_ROOT, "cell_detection_renderings")


def crop_cut(rows, marker):
    """The cut a section's crops are coloured by: 06a's rule on its own rows,
    at the marker's positivity.cut_k (ls_overlay.cut_k).

    Only the crops' colours depend on it, so this stage does not track the key
    (workflow.NOT_TRACKED): a new cut_k changes 06a's cuts, and 06i redraws
    every crop whose cut no longer equals 06a's."""
    return LO.section_cut(LO.section_values(rows), LO.cut_k(CONFIG, marker))
#: This stage's own list of the crops it drew: 06i's index.csv columns plus the
#: data fingerprint and an error note. 06i reads it and never writes it; this
#: stage never writes index.csv or failures.csv.
INDEX_05C = os.path.join(OVERLAY_DIR, "index_05c.csv")
INDEX_05C_KEYS = LO.INDEX_KEYS + ["data_fingerprint", "error"]
MANIFEST_SCENES_CSV = os.path.join(OUT_ROOT, "manifest", "manifest_scenes.csv")
CROP_BAR_UM = 50
#: Sections handed to the drawing thread and not yet finished, at most: one
#: being drawn while the next is segmented. Each holds its boxes' planes and
#: label images; a deeper queue would only hold more of them, since drawing
#: one section takes about as long as detecting one. Past it, detection waits
#: for the drawing - and only then.
CROP_QUEUE = 1


def _poly_inside(gx, gy, v):
    """point_in_poly over arrays: the same even-odd test, the same
    comparisons, so a pixel is inside here exactly when a nucleus at that
    point would be counted. An edge with yi == yj never satisfies
    `(yi > y) != (yj > y)`, so it is skipped rather than divided by.

    An edge flips only points whose gy lies in [min(yi, yj), max(yi, yj)), so
    on a 2-D grid it is evaluated only over the rows whose gy reach that
    span - the rows outside it would give False by the very same comparisons
    - and the result is bit-identical to evaluating every edge everywhere,
    at a fraction of the cost (the 2-4 edges a row crosses, not all of them).
    """
    gx, gy = np.broadcast_arrays(np.asarray(gx, float), np.asarray(gy, float))
    inside = np.zeros(gx.shape, bool)
    rows = gy.ndim == 2 and gy.shape[0] > 1 and gy.size > 0
    if rows:
        row_lo, row_hi = gy.min(axis=1), gy.max(axis=1)
    n = len(v)
    j = n - 1
    for i in range(n):
        xi, yi = float(v[i][0]), float(v[i][1])
        xj, yj = float(v[j][0]), float(v[j][1])
        j = i
        if yi == yj:
            continue
        sl = slice(None)
        if rows:
            lo, hi = min(yi, yj), max(yi, yj)
            hit = np.flatnonzero((row_hi >= lo) & (row_lo < hi))
            if hit.size == 0:
                continue
            sl = slice(int(hit[0]), int(hit[-1]) + 1)
        sgx, sgy = gx[sl], gy[sl]
        cross = (yi > sgy) != (yj > sgy)
        inside[sl] ^= cross & (sgx < (xj - xi) * (sgy - yi) / (yj - yi) + xi)
    return inside


def grid_inside(b):
    """roi_inside(b), taking arrays: is each grid point inside the shape?

    The disc test is plain arithmetic and takes arrays already; the polygon
    test is a Python loop per point, which over the ~4 million pixels of a
    crop's shape mask takes minutes. The polygon goes through _poly_inside
    instead, the same rule vectorised (tests/test_detection_overlays.py checks
    the two agree point for point)."""
    poly = G5.parse_poly(b.get("sec_poly", ""))
    if poly is None:
        return roi_inside(b)
    poly = np.column_stack(G5.curator_to_grid(poly[:, 0], poly[:, 1]))
    return lambda gx, gy: _poly_inside(gx, gy, poly)


def shape_outline(b, Minv, x0, y0, h, w):
    """The 1-px outline of box `b`'s ROI shape over its h x w crop at
    (x0, y0), as a bool array: each pixel mapped to the grid and tested
    there, by the rule that counted the nuclei."""
    inside = grid_inside(b)

    def in_px(xs, ys):
        gx, gy = G5.apply_affine(Minv, x0 + xs, y0 + ys)
        return inside(gx, gy)

    return LO.shape_mask_outline(h, w, in_px)


def centroids(labels, x0, y0):
    """{label: (czi_x, czi_y)}: each label's centroid, as the loop computes it."""
    from skimage.measure import regionprops
    return {int(p.label): (x0 + p.centroid[1], y0 + p.centroid[0])
            for p in regionprops(np.asarray(labels))}


def section_kinds(outlines, rows_by_roi, cut):
    """({roi_index: {label: kind}}, {roi_index: counts}) over a section's
    outlines - ls_overlay.classify per box, `rows_by_roi` being
    {roi_index: {nucleus_id: row}} of the counted rows. A median that is not
    a number raises ValueError naming the box."""
    kinds_by_roi, counts_by_roi = {}, {}
    for bi, (labels, x0, y0) in sorted(outlines.items()):
        try:
            kinds_by_roi[bi], counts_by_roi[bi] = LO.classify(
                centroids(labels, x0, y0), rows_by_roi.get(bi, {}), cut)
        except ValueError as exc:
            raise ValueError(f"roi{bi:02d}: {exc}") from None
    return kinds_by_roi, counts_by_roi


def slides():
    """{scene_uid: slide} from 00's manifest, or {} when there is none."""
    if not os.path.exists(MANIFEST_SCENES_CSV):
        return {}
    with open(MANIFEST_SCENES_CSV, newline="", encoding="utf-8") as fh:
        return {r.get("scene_uid", ""): r.get("slide", "")
                for r in csv.DictReader(fh)}


def overlay_rel(path):
    """A picture's key in the overlay indexes: its path under OVERLAY_DIR."""
    return os.path.relpath(path, OVERLAY_DIR).replace(os.sep, "/")


def overlay_abs(rel):
    return os.path.join(OVERLAY_DIR, *rel.split("/"))


def crop_record(uid, marker, bi, b, ident, counts, how, fp, now):
    """The index row (strings) of box `bi`'s crop: identity from `ident`
    ({animal, slide, cut as printed}), `counts` as classify gives them plus
    pct_positive."""
    picture = "background" if b["roi_kind"] == "background" else "roi"
    name = LO.overlay_name(marker, uid, picture, bi, b["region"])
    path = os.path.join(LO.overlay_dir(OUT_ROOT, marker, ident["animal"]), name)
    rec = {"path": overlay_rel(path), "marker": marker, "animal": ident["animal"],
           "slide": ident["slide"], "scene_uid": uid, "picture": picture,
           "roi_index": bi, "region": b["region"], "cut": ident["cut"],
           "um_per_px": float(BASE_PX_UM), "outlines": how, "drawn_at": now,
           "fingerprint": fp}
    rec.update(counts)
    return {k: ("" if rec.get(k) is None else str(rec.get(k, "")))
            for k in LO.INDEX_KEYS}


def draw_crop(rec, b, labels, x0, y0, Minv, plane, kinds, lo, hi, tissue=None):
    """Draw and write the crop `rec` names: `plane` in grey (lo..hi), the
    tissue edge (`tissue`: tissue_inside's, or None), the nuclei by `kinds`,
    the shape, and the strip of its index row."""
    h, w = labels.shape
    LO.save_png(overlay_abs(rec["path"]),
                LO.crop_image(plane, labels, kinds, shape_outline(b, Minv, x0, y0, h, w),
                              lo, hi, LO.crop_lines(rec), float(BASE_PX_UM),
                              CROP_BAR_UM, tissue=LO.tissue_edge(tissue, x0, y0, h, w)))


def read_crop_index():
    if not os.path.exists(INDEX_05C):
        return {}
    with open(INDEX_05C, newline="", encoding="utf-8") as fh:
        return {r["path"]: r for r in csv.DictReader(fh)}


def forget_crops(marker, uids):
    """Delete the crops this stage drew of sections whose rows are being
    replaced, and their index_05c.csv rows - with or without --no-overlays,
    as the outlines go: they show nuclei no longer in the CSV. Only what
    index_05c.csv lists; 06i's pictures are 06i's."""
    uids = set(uids)
    index = read_crop_index()
    gone = [k for k, r in index.items()
            if r.get("marker") == marker and r.get("scene_uid") in uids]
    for k in gone:
        try:
            os.remove(overlay_abs(k))
        except FileNotFoundError:
            pass
        del index[k]
    if gone:
        IO.atomic_write_csv(INDEX_05C, [index[k] for k in sorted(index)],
                            INDEX_05C_KEYS)


class CropDrawer:
    """Draws each measured section's crops on ONE background thread, so
    StarDist goes on to the next section while the PNGs are encoded.

    submit() hands over what the loop already holds - the section's rows as
    written, its outlines and every box's marker plane - and waits first
    while CROP_QUEUE sections are still being drawn. Every failure is caught
    in the thread, printed on one line and written to index_05c.csv as an
    error row: it never reaches the loop. close() waits for the last one.
    """

    def __init__(self, marker):
        self.marker = marker
        self.slides = slides()
        self.index = read_crop_index()
        self.pool = ThreadPoolExecutor(1)
        self.pending = deque()
        # Crops drawn / not drawn (each has an error row); and whether
        # something went wrong that no error row records (the index itself
        # not written), so the summary points at the lines printed instead.
        self.n_drawn = self.n_failed = 0
        self.unlisted = False
        # Set on Ctrl+C: the section being drawn stops after the crop in hand.
        self.stop = threading.Event()

    def submit(self, uid, g, boxes, rows, outlines, marks, Minv):
        while len(self.pending) >= CROP_QUEUE:
            try:
                # In steps, so Ctrl+C reaches the main thread while it waits
                # (on Windows an untimed wait would hold it).
                self.pending[0].result(timeout=1)
            except FuturesTimeout:
                continue
            self.pending.popleft()
        # The rows as roi_nuclei.csv holds them, cell for cell: the cut and
        # the fingerprint are taken from the text 06a and 06i will read.
        buf = io.StringIO(newline="")
        csv.writer(buf).writerows(rows)
        text = list(csv.reader(io.StringIO(buf.getvalue(), newline="")))
        self.pending.append(self.pool.submit(
            self._draw, uid, g, boxes, text, outlines, marks, Minv))

    def close(self, cancel=False):
        """Wait for the drawing to finish. With `cancel` (Ctrl+C), sections
        not yet started are dropped and the one being drawn stops after its
        current crop; what was drawn is still listed. Never touches rows."""
        if cancel:
            self.stop.set()
            for f in self.pending:
                f.cancel()
        self.pool.shutdown(wait=True, cancel_futures=cancel)
        self.pending.clear()

    def summary(self):
        """The run's closing line about the crops."""
        line = f"{self.n_drawn} crops -> {OVERLAY_DIR}"
        if self.n_failed:
            line += f"; {self.n_failed} not drawn"
        if self.unlisted:
            line += " (see the lines above)"
        elif self.n_failed:
            line += f" (see {INDEX_05C})"
        return line

    def _draw(self, uid, g, boxes, text, outlines, marks, Minv):
        try:
            self._draw_section(uid, g, boxes, text, outlines, marks, Minv)
        except Exception as exc:  # noqa: BLE001 - a picture never stops detection
            self.unlisted = True
            print(f"\n  !! {uid}: crops not drawn - {type(exc).__name__}: {exc}")

    def _draw_section(self, uid, g, boxes, text, outlines, marks, Minv):
        marker = self.marker
        animal = boxes[0].get("animal", "") if boxes else ""
        ident = {"animal": animal, "slide": self.slides.get(uid, ""), "cut": ""}
        now = datetime.datetime.now().isoformat(timespec="seconds")
        recs, why = {}, ""
        try:
            rows = [dict(zip(COLUMNS, r)) for r in text]
            cut = crop_cut(rows, marker)
            ident["cut"] = "" if cut is None else str(round(cut, 1))
            rows_by_roi = {}
            for r in rows:
                rows_by_roi.setdefault(int(r["roi_index"]), {})[int(r["nucleus_id"])] = r
            kinds_by_roi, counts_by_roi = section_kinds(outlines, rows_by_roi, cut)
            fp = LO.data_fingerprint(text, cut, boxes, g, outline_path(marker, uid),
                                     animal, ident["slide"], tissue_source(uid))
            tissue = tissue_inside(uid, g)
            lo, hi = LO.stretch(np.concatenate([p.ravel() for p in marks.values()]))
        except Exception as exc:  # noqa: BLE001 - every crop gets the reason
            why = f"{type(exc).__name__}: {exc}"
        for bi, (labels, x0, y0) in sorted(outlines.items()):
            if self.stop.is_set():
                break
            b = boxes[bi - 1]
            if why:
                rec = crop_record(uid, marker, bi, b, ident, {}, "saved", "", now)
                rec.update(data_fingerprint="", error=why)
            else:
                counts = dict(counts_by_roi[bi])
                own = any(LO.own_channel(r) for r in rows_by_roi.get(bi, {}).values()
                          if r.get("artifact") != "1" and r.get("off_tissue") != "1")
                counts["pct_positive"] = LO.pct_of(LO.frac_positive(
                    counts["n_positive"], counts["n_counted"], cut, own))
                rec = crop_record(uid, marker, bi, b, ident, counts, "saved", "", now)
                rec.update(data_fingerprint=fp, error="")
                try:
                    draw_crop(rec, b, labels, x0, y0, Minv, marks[bi],
                              kinds_by_roi[bi], lo, hi, tissue)
                except Exception as exc:  # noqa: BLE001 - noted, not raised
                    rec["error"] = f"{type(exc).__name__}: {exc}"
            if rec["error"]:
                self.n_failed += 1
                print(f"\n  !! {uid} {os.path.basename(rec['path'])}: crop not "
                      f"drawn - {rec['error']}")
            else:
                self.n_drawn += 1
            recs[rec["path"]] = rec
        for k in [k for k, r in self.index.items()
                  if r.get("marker") == marker and r.get("scene_uid") == uid]:
            del self.index[k]
        self.index.update(recs)
        try:
            os.makedirs(OVERLAY_DIR, exist_ok=True)
            IO.atomic_write_csv(INDEX_05C, [self.index[k] for k in sorted(self.index)],
                                INDEX_05C_KEYS)
        except Exception as exc:  # noqa: BLE001 - said here; not a crop failure
            self.unlisted = True
            print(f"\n  !! {uid}: {os.path.basename(INDEX_05C)} not written - "
                  f"{type(exc).__name__}: {exc}")

COLUMNS = ["scene_uid", "animal", "marker", "roi_kind", "region", "seed_n",
           "roi_index", "nucleus_id",
           "czi_x", "czi_y", "sec_x", "sec_y",
           "area_um2", "equiv_diam_um",
           "dapi_mean", "marker_mean", "marker_median", "marker_p90",
           "censored", "artifact", "off_tissue",
           # How this object was produced. Recorded per row rather than left to
           # be re-derived from config, because a dataset outlives the config
           # that made it and 06a's Abercrombie gate depends on the answer.
           "segmented_on", "backend", "nucleus_shaped"]

#: What the three provenance columns mean when a file predates them, and the
#: EXACT strings they get filled in with - the same ones the emit loop writes
#: today for a nuclear-segmented marker, so an upgraded file is
#: indistinguishable from one written fresh.
#:
#: This is not a guess about old rows. Before the provenance columns existed
#: this stage had exactly one route: segment the counterstain with StarDist and
#: measure the marker inside the nuclear mask. Every object in such a file came
#: that way, so absence means nuclear - which is also how 06a's Abercrombie
#: gate reads a missing column, for the same reason.
#:
#: `segmented_on` is the counterstain's name AS THIS STUDY DECLARES IT, not the
#: literal "nuclear", so a backfilled row and a freshly appended one in the
#: same file say the same thing rather than two spellings of it. For the live
#: study that string IS "nuclear": it is paired, so it declares no channel
#: table and its counterstain has no declared name - which is what
#: NUCLEAR_FALLBACK exists for.
LEGACY_PROVENANCE = {"segmented_on": NUCLEAR_NAME or NUCLEAR_FALLBACK,
                     "backend": "stardist",
                     "nucleus_shaped": "1"}

#: The header of a roi_nuclei.csv written before the provenance columns: the
#: current columns with those three removed, in the order they were in.
LEGACY_COLUMNS = [c for c in COLUMNS if c not in LEGACY_PROVENANCE]


def min_area_px_for(min_area_um2=None, px_um=None):
    """The threshold backend's minimum object area, in pixels.

    At 0.65 um/px the default 5 um2 is 12 px. The arguments exist so the rule
    can be exercised at a value no config declares; both default to the
    study's.

    NEVER BELOW 1. `min_area_um2: 0` in a study config would otherwise ask for
    a minimum of zero, and the minimum is the only thing between "a stained
    region" and "a pixel that was noisy": at k=3 over a megapixel frame,
    hundreds of single pixels clear the cut by chance.

    The floor is a floor and not a filter, and it is worth being exact about
    which: an object of exactly one pixel has area 1, `1 < 1` is False, and it
    survives a minimum of 1 as it survives a minimum of 0. What the clamp
    guarantees is that the comparison keeps meaning something - a zero or
    negative minimum drops nothing at all and cannot be told apart from a
    minimum nobody configured.
    """
    um2 = MIN_AREA_UM2 if min_area_um2 is None else float(min_area_um2)
    px = BASE_PX_UM if px_um is None else float(px_um)
    return max(1, int(round(um2 / (px ** 2))))


def bg_row(uid, roi_index, marker, seg_on, backend, labels, report):
    """One row of BACKGROUND_CSV: which ROI, and the numbers behind the flag.

    `n_objects` is on it because the failure has two faces: the collapse to
    zero, and the biased count before it. A row saying 0 is the silent zero
    this file exists for; a row saying 40 is a count that was measured against
    a cut derived from the objects themselves.
    """
    return [uid, roi_index, marker, seg_on, backend, int(labels.max()),
            round(float(report.get("cut", 0.0)), 2),
            round(float(report.get("above_cut", 0.0)), 4),
            round(float(report.get("below_background", 0.0)), 4)]


MANIFEST_FILES_CSV = os.path.join(OUT_ROOT, "manifest", "manifest_files.csv")
#: What a file with no recorded ceiling is assumed to clip at - the same
#: fallback, with the same warning, as 01_overviews.ceiling_for().
DEFAULT_CEILING = 65535


def load_ceilings(path=None):
    """CZI file name -> the value its marker plane clips at, from the manifest.

    Recorded per file by 00_manifest rather than assumed: 65535 is right only
    while every channel of every file is genuinely 16-bit.
    """
    path = path or MANIFEST_FILES_CSV
    out = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                try:
                    out[r["file"]] = int(r["clip_ceiling"])
                except (KeyError, TypeError, ValueError):
                    continue
    if not out:
        print(f"  !! no clip_ceiling in {path} - assuming {DEFAULT_CEILING}; "
              f"re-run 00_manifest.py to record it")
    return out


def clipped(vals, ceiling):
    """Whether any of this object's own marker pixels sits at the ceiling.

    The `censored` flag, decided on the native 16-bit pixels under the object's
    mask, before any tile field. It used to be read off 04j's mask on the 256
    grid - about 31 um a cell against a 7 um nucleus, at one point per nucleus -
    which is why 06f had to re-derive it after every run. A nucleus is censored
    if its value is lost anywhere inside it: one clipped pixel already means its
    mean and p90 are lower bounds, not measurements.
    """
    return bool(np.size(vals)) and float(np.max(vals)) >= ceiling


def point_in_poly(px, py, v):
    """Is (px, py) inside the ring `v`, an (N, 2) array of canonical-grid points?

    Even-odd ray cast, in plain Python. It is called once per detected nucleus
    over a ring of a dozen or so vertices, which is nothing beside the
    segmentation that produced the nucleus, and keeping it here means the
    membership rule is one readable function rather than a matplotlib Path whose
    boundary convention would have to be looked up to be trusted.

    A nucleus exactly on the boundary is not worth a rule of its own: the ROI is
    drawn at 25 um per pixel and a nucleus is 7 um, so the boundary is thicker
    than the question.
    """
    inside = False
    n = len(v)
    j = n - 1
    for i in range(n):
        xi, yi = v[i][0], v[i][1]
        xj, yj = v[j][0], v[j][1]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def backfill_header(path, columns, legacy):
    """Rewrite `path` under `columns`, filling in the ones it does not have.

    EVERY row, not just the new ones. The alternative - accept the old header
    and let new rows carry the extra fields - produces a file whose rows are
    two different widths, and csv.DictReader hands the absent fields back as
    None rather than raising. None is falsy, so 06a would read
    `nucleus_shaped=None` on the 961,233 rows that are perfectly nuclear and
    withhold the Abercrombie correction from every one of them. That is the
    failure this rewrite exists to make impossible: after it, the file is one
    width and every row says what it is.

    Through a temp file and one atomic replace, for the reason `drop_rows`
    gives: this runs against a drive that has dropped writes, and a
    half-rewritten roi_nuclei.csv is the whole dataset. Columns are matched by
    NAME here rather than by position, because the point is to move rows from
    one header to another.

    Returns the number of rows rewritten.
    """
    tmp = path + ".tmp"
    n = 0
    with open(path, newline="", encoding="utf-8") as rf, \
            open(tmp, "w", newline="", encoding="utf-8") as tf:
        rd, tw = csv.reader(rf), csv.writer(tf)
        old = next(rd, None) or []
        at = {c: i for i, c in enumerate(old)}
        tw.writerow(list(columns))
        for row in rd:
            if not row:
                continue
            tw.writerow([row[at[c]] if c in at else legacy[c] for c in columns])
            n += 1
    os.replace(tmp, path)
    return n


def header_of(path):
    """The first row of `path`, or [] when it has none."""
    with open(path, newline="", encoding="utf-8") as rf:
        return next(csv.reader(rf), None) or []


def check_header(path, columns, legacy=None):
    """Refuse to append to a roi_nuclei.csv whose header is not `columns`.

    This stage appends positionally, and the file is shared across runs and
    both markers. COLUMNS gained `off_tissue` on 2026-09-02; a resume against a
    file written before that appended 21-field rows under a 20-field header,
    and nothing failed: csv.DictReader maps the extra field to key None, so in
    06a every NEW nucleus read `off_tissue` as None - the same as absent - and
    06g_flag_off_tissue.py cannot backfill a file that is half old and half
    new. Order is checked too, not just the set: a permuted header would take
    every appended row scrambled.

    `legacy` names the columns a file may be missing and what their absence
    means, and turns that one case from a refusal into a rewrite: the file is
    backfilled to `columns` in place, atomically, and the resume goes ahead.
    COLUMNS gained the three provenance columns on 2026-09-08, and refusing
    them cost more than the check was worth - the operator's live file holds
    961,233 rows and re-running the stage means re-segmenting all of them with
    StarDist. Nothing else is guessed at: the header must be exactly `columns`
    minus the legacy ones, in the same order.

    Callers that do NOT pass `legacy` are unchanged, and that is the safe
    default: a future append path that forgets it gets a refusal, never a file
    whose rows are two different widths.
    """
    header = header_of(path)
    if header == list(columns):
        return
    if legacy and header == [c for c in columns if c not in legacy]:
        # Said out loud, because it rewrites the operator's dataset - and
        # names what the filled-in values are, since "absence means nuclear"
        # is a claim about their data, not a formatting detail.
        print(f"  {os.path.basename(path)} predates "
              f"{', '.join(legacy)} - backfilling "
              f"{', '.join(f'{k}={v!r}' for k, v in legacy.items())}, which "
              f"is what every row in it already is: before those columns "
              f"existed this stage segmented the counterstain with StarDist "
              f"and had no other route.")
        n = backfill_header(path, columns, legacy)
        print(f"  {n} rows rewritten under the current header")
        return
    missing = [c for c in columns if c not in header]
    extra = [c for c in header if c not in columns]
    why = (f"missing {missing}" if missing else "") + \
          (f" extra {extra}" if extra else "") or "same columns, different order"
    raise SystemExit(
        f"!! {path} has a different header from the one this stage writes "
        f"({why}). Appending to it would give the new rows a different layout "
        f"from the old ones. If `off_tissue` is what is missing, run "
        f"06g_flag_off_tissue.py to backfill it first - which leaves the file "
        f"at the header 06h_backfill_provenance.py takes, so the two together "
        f"get an old file all the way to the current one. (06h is also the way "
        f"to add the provenance columns WITHOUT a detection run; this stage "
        f"backfills them itself when it resumes onto a file that predates "
        f"them.) Anything else - a permuted header, a column this stage does not "
        f"write - is not something to guess at: move the file aside and start "
        f"a new one.\n"
        f"   NOT --force: this check runs before the forced drop, so a "
        f"re-run cannot get past it either. The advice to try that was here "
        f"before the provenance columns were and was never true.")


#: Sections whose rows reached roi_nuclei.csv WHOLE, one `marker,scene_uid`
#: line each, written only after the rows were flushed and fsynced. "Any row of
#: the section is in the file" cannot tell a finished section from one a crash
#: or a drive dropout cut off inside writerows; this log can. A file written
#: before the log existed has none, and its rows are trusted as they always
#: were - the log is seeded from them on the first resume.
#:
#: PER MARKER. A `marker,*` line says that marker's sections are logged from
#: then on; without it the marker's rows predate the log and are trusted. An
#: absent marker must not read as "nothing logged", or the first resume of the
#: second marker after the log appeared would drop its whole dataset as torn.
#:
#: A third column, when there is one, is the section's box_fingerprint: what it
#: was measured on. A resume re-measures a section whose boxes no longer give
#: that fingerprint, and keeps every other.
DONE_LOG = os.path.join(RESULTS, "roi_nuclei_sections_done.csv")


def repair_torn_tail(path):
    """Cut a last line that has no newline back to the last whole line.

    A write cut off mid-row leaves a fragment, and the next run's first row
    would be appended onto it - one garbled row with shifted fields. Returns
    the number of bytes removed (0 when the file already ends on a newline).
    """
    size = os.path.getsize(path)
    if size == 0:
        return 0
    with open(path, "rb+") as fh:
        fh.seek(-1, os.SEEK_END)
        if fh.read(1) == b"\n":
            return 0
        step, pos = 1 << 16, size
        while pos > 0:
            start = max(0, pos - step)
            fh.seek(start)
            chunk = fh.read(pos - start)
            i = chunk.rfind(b"\n")
            if i >= 0:
                keep = start + i + 1
                fh.truncate(keep)
                return size - keep
            pos = start
        fh.truncate(0)
        return size


def read_done_log(path, marker):
    """The sections of `marker` logged as written whole, or None when that
    marker has no `marker,*` line (its rows predate the log)."""
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8") as fh:
        mine = {r[1] for r in csv.reader(fh) if len(r) >= 2 and r[0] == marker}
    if "*" not in mine:
        return None
    return mine - {"*"}


def start_done_log(fh, marker, trusted=()):
    """Begin logging `marker`: its sentinel, then the sections trusted as whole."""
    w = csv.writer(fh)
    w.writerow([marker, "*"])
    for u in sorted(trusted):
        w.writerow([marker, u])
    fh.flush()


def record_done(fh, marker, uid, fp=""):
    """Log `uid` as whole, with the box fingerprint it was measured on.

    The fingerprint is a third column, so every reader of the log that takes
    r[0] and r[1] (06a, the app) reads it as it always did."""
    csv.writer(fh).writerow(done_row(marker, uid, fp))
    fh.flush()


def done_row(marker, uid, fp=""):
    """The done log's line for `uid` (record_done's)."""
    return [marker, uid] + ([fp] if fp else [])


class Table:
    """One CSV main() appends to a section at a time, through a dropping drive.

    The tables are on out_root, on the USB drive that drops. A handle held for
    the whole run is dead after a drop on Windows even once the drive is back,
    so the next section's commit failed and the run ended as a failure. So no
    handle outlives a write: each `add` opens the file, appends, flushes,
    fsyncs and closes it, through `IO.retry`, which waits for a drive that is
    gone (no limit, Stop ends it) and backs off on anything else.

    A retried append must not add its rows twice, or half a row and then the
    row: the size the file had before the first attempt is kept, and each
    later attempt cuts the file back to it first. The bytes are the ones the
    old open-for-the-run handles wrote - the same csv writer, `newline=""`,
    UTF-8, the header only on a file this run starts.

    `mode` is what the run-long handle was opened with: "w" (a new file: the
    header goes first) or "a". `start()` does at run start what that open did
    (a "w" truncates and writes the header; an "a" creates an empty file
    that is not there); a table made lazily - the normalisation and
    background records - skips `start()`, and its first `add` does it.
    """

    def __init__(self, path, mode, header=None, begin=None):
        self.path, self.header, self.begin = path, header, begin
        self.fresh = mode == "w"            # header (or `begin`) still to write

    def _open_new(self, rows):
        with open(self.path, "w", newline="", encoding="utf-8") as fh:
            if self.begin is not None:
                self.begin(fh)
            elif self.header is not None:
                csv.writer(fh).writerow(self.header)
            csv.writer(fh).writerows(rows)
            fh.flush()
            os.fsync(fh.fileno())

    def start(self):
        """At run start, what opening the file for the run did."""
        def go():
            if self.fresh:
                self._open_new([])
            else:
                with open(self.path, "a", newline="", encoding="utf-8"):
                    pass
        IO.retry(go, self.path, 5)
        self.fresh = False

    def add(self, rows, fsync=True):
        """Append `rows`, once, the file closed again after."""
        rows = list(rows)
        if not rows and not self.fresh:
            return
        mark = [None]

        def go():
            if self.fresh:
                self._open_new(rows)
                return
            if mark[0] is None:
                mark[0] = os.path.getsize(self.path)
            elif os.path.getsize(self.path) > mark[0]:
                with open(self.path, "r+b") as raw:      # an attempt that half-wrote
                    raw.truncate(mark[0])
            with open(self.path, "a", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerows(rows)
                fh.flush()
                if fsync:
                    os.fsync(fh.fileno())
        IO.retry(go, self.path, 5)
        self.fresh = False


#: The columns of a box that decide what a section's rows are: the rectangle
#: read from the CZI, the shape nuclei are kept inside, the area 06a divides
#: by, and the fields copied onto every row. NOT the whole row, so a column
#: 05a adds or fills differently for every section (it has before) does not
#: read as every section's boxes having changed.
FINGERPRINT_BOX_FIELDS = ["animal", "marker", "roi_kind", "region", "seed_n",
                          "czi_x0", "czi_y0", "czi_w", "czi_h"] + \
    [f for f in GEOMETRY_FIELDS if f not in ("roi_kind", "region")]
#: The section's geometry row as main() reads it: the CZI and scene, the
#: affine that maps a nucleus back onto the grid, and the scene rectangle the
#: overview-frame masks are placed by.
FINGERPRINT_GEOM_FIELDS = ["czi_file", "scene_index", "scene_w", "m00", "m01",
                           "m02", "m10", "m11", "m12", "scene_x", "scene_y",
                           "overview_um_px", "native_um_px", "src_h", "src_w"]


def box_fingerprint(boxes, g):
    """A short hash of what one section of one marker is measured on.

    In box order, because the ROI loop numbers ROIs by it and roi_index is in
    every row: the same discs in a different order are different rows. Equal
    fingerprints mean a re-measure would read the same pixels into the same
    shapes, so the rows already in the file stand."""
    key = [[(g or {}).get(f, "") for f in FINGERPRINT_GEOM_FIELDS]] + \
        [[b.get(f, "") for f in FINGERPRINT_BOX_FIELDS] for b in boxes]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]


def read_done_prints(path, marker):
    """{uid: fingerprint} for `marker`'s sections logged with one.

    A section logged before fingerprints existed (two columns) is absent: what
    it was measured on is unknown here, and changed_sections decides it from
    the measured-geometry record or not at all. The last line wins, as a
    section re-measured is logged again after forget_done dropped the old."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.reader(fh):
            if len(r) >= 3 and r[0] == marker and r[1] != "*" and r[2]:
                out[r[1]] = r[2]
    return out


def changed_sections(measured, by_sec, geom, marker, prints, recorded):
    """(changed, unknown): which measured sections no longer match their boxes.

    A fingerprint decides when the log has one. A section measured before
    fingerprints falls back on GEOMETRY_CSV (`recorded`, its rows for this
    marker): a shape that differs from the one recorded is changed. With
    neither record nothing says what the section was measured on, and it is
    `unknown` - kept, as every resume before this kept it."""
    rec = {}
    for r in recorded:
        rec.setdefault(r["scene_uid"], []).append(
            [r.get(c, "") for c in GEOMETRY_COLUMNS])
    changed, unknown = set(), set()
    for u in measured:
        if u not in by_sec:
            continue
        if u in prints:
            if prints[u] != box_fingerprint(by_sec[u], geom.get(u)):
                changed.add(u)
        elif u in rec:
            now = [[str(v) for v in r] for r in geometry_rows(u, by_sec[u])]
            then = sorted(rec[u], key=lambda r: int(r[2] or 0))
            if now != then:
                changed.add(u)
        else:
            unknown.add(u)
    return changed, unknown


def torn_sections(measured, logged):
    """Sections with rows in the file but no log entry: cut off mid-write."""
    return set() if logged is None else set(measured) - logged


def forget_done(path, marker, uids):
    """Drop `marker`'s entries for `uids` from the log, atomically."""
    if not os.path.exists(path):
        return
    uids = set(uids)
    with open(path, newline="", encoding="utf-8") as fh:
        keep = [r for r in csv.reader(fh)
                if len(r) >= 2 and not (r[0] == marker and r[1] in uids)]
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(keep)
    os.replace(tmp, path)


def drop_rows(path, marker, uids, marker_col="marker"):
    """Rewrite `path` without the rows of `marker` whose scene_uid is in `uids`.

    THE ONLY PATH IN THE PIPELINE THAT DELETES MEASURED DATA, so it is exact:
    other markers' rows and this marker's other sections are kept as they are.
    `--force --limit N` used to drop EVERY row of the marker and then
    re-measure N sections, silently discarding the rest; the caller now passes
    its todo list and nothing outside it is touched.

    `marker_col` is which column names the owner of a row: `marker` in
    roi_nuclei.csv, `marker_a` in roi_colocalisation.csv, whose rows belong to
    the run of the first-declared marker of the pair. The two files are forced
    together and must be dropped by the same rule, or a re-run would leave a
    section's old relations beside its new measurements.

    It may also be a SEQUENCE of columns, and a row goes if the marker is
    named in any of them. That is what roi_colocalisation.csv needs: a row
    names two markers, ownership decides only which run computed it, and a
    marker whose objects have just been re-segmented and renumbered is stale on
    that row whichever side of it the marker sits. Keyed on `marker_a` alone,
    a forced re-run of the SECOND-declared marker of a pair dropped nothing.

    Through a temp file and one atomic replace, because this stage runs against
    a drive that has dropped writes and a half-written roi_nuclei.csv is the
    whole dataset. Returns (dropped, kept).
    """
    uids = set(uids)
    cols = [marker_col] if isinstance(marker_col, str) else list(marker_col)
    tmp = path + ".tmp"
    dropped = kept = 0
    with open(path, newline="", encoding="utf-8") as rf, \
            open(tmp, "w", newline="", encoding="utf-8") as tf:
        rd, tw = csv.reader(rf), csv.writer(tf)
        header = next(rd, None)
        absent = [c for c in cols if not header or c not in header]
        if not header or absent or "scene_uid" not in header:
            tf.close()
            os.remove(tmp)
            raise SystemExit(f"!! {path} has no {'/'.join(cols)}/scene_uid "
                             f"column - cannot tell whose rows to drop")
        tw.writerow(header)
        mis = [header.index(c) for c in cols]
        ui = header.index("scene_uid")
        for row in rd:
            if row and row[ui] in uids and any(row[i] == marker for i in mis):
                dropped += 1
                continue
            tw.writerow(row)
            kept += 1
    os.replace(tmp, path)
    return dropped, kept


def load_model():
    """StarDist's pretrained fluorescence model.

    Downloaded on first use, so the first run needs network access.

    `from_pretrained` finishes by creating a SYMLINK next to the extracted
    weights, and Windows refuses that without Developer Mode or elevation -
    WinError 1314, "a required privilege is not held by the client". The
    download and extraction have already succeeded by then, so the fallback
    below opens the extracted folder directly and needs no privilege at all.
    Same weights, same thresholds; only the convenience link is missing.
    """
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
    from stardist.models import StarDist2D
    print("loading StarDist 2D_versatile_fluo (downloads on first use)...")
    try:
        return StarDist2D.from_pretrained("2D_versatile_fluo")
    except OSError as exc:
        base = os.path.expanduser("~/.keras/models/StarDist2D/2D_versatile_fluo")
        extracted = os.path.join(base, "2D_versatile_fluo_extracted")
        if not os.path.exists(os.path.join(extracted, "weights_best.h5")):
            raise
        print(f"  ({exc.__class__.__name__}: {exc.strerror or exc}) "
              f"- loading the extracted weights directly")
        return StarDist2D(None, name="2D_versatile_fluo_extracted", basedir=base)


def reagent_lookup():
    """Which (scene_uid, marker) are reagent controls, from config over the
    manifest. Under `multiplex` every scene carries every marker."""
    every = CH.marker_names(CONFIG) if LAYOUT == CH.LAYOUT_MULTIPLEX else ()
    return RC.manifest_lookup(CONFIG, every)


def measure_order(todo, done, lookup, marker, order):
    """The order `todo` is measured in: this marker's reagent controls first,
    then the rest in `order` ("balanced": balanced_order; "uid": as given).

    Controls are few, and a run stopped part way should still have measured
    them. Which sections are controls comes from config
    (ls_reagent_controls.expand); the group key is not read for them.
    """
    controls, _rest = RC.reagent_order(todo, lookup, marker)
    first = set(controls)
    rest = [u for u in todo if u not in first]
    if order == "balanced":
        rest = balanced_order(rest, done)
    if controls:
        print(f"  {len(controls)} {marker} negative reagent control section(s) measured first")
    return controls + rest


def balanced_order(uids, done=()):
    """Alternate treatment and control, one section at a time.

    This is the same idea as `04n_roi_worklist.py` - an order chosen so that ANY
    PREFIX is a usable dataset - carried one step further. That stage balances
    across animals; this balances across groups too, so a run stopped half way
    has both arms measured to about the same depth rather than five control
    animals finished and every exercise animal untouched.

    Within a group it round-robins the animals, and within an animal it walks
    the sections in order, so the depth stays even at every level at once.

    **THIS READS THE GROUP KEY, and config.blinding says no stage before 06b
    may.** The exemption is narrow and worth stating: the group decides only the
    ORDER sections are measured in. Nothing downstream of it - not the
    segmentation, not the per-section threshold, not a single number in the
    output - depends on when a section was processed, and the finished dataset
    is identical whichever order was used. It is `--order uid` away from being
    blind again, and the run prints which order it used.
    """
    groups = CONFIG.get("groups") or {}
    by_animal = groups.get("by_animal") or {}
    if not by_animal:
        print("  no group key in config - falling back to plain uid order")
        return uids

    # animal -> its sections, in order
    per = {}
    for u in uids:
        per.setdefault(NM.subject_of(u), []).append(u)
    for v in per.values():
        v.sort()

    order = [g for g in (groups.get("order") or []) if g] or sorted(
        {by_animal.get(a, "") for a in per} - {""})
    arms = {g: [a for a in sorted(per, key=NM.natural_key)
                if by_animal.get(a) == g] for g in order}
    unknown = [a for a in per if by_animal.get(a) not in order]
    if unknown:
        print(f"  animals with no group: {unknown} - appended at the end")

    have = {g: sum(len(per[a]) for a in arms[g]) for g in order}

    # Count what a previous run already measured, so a RESUME corrects an
    # imbalance rather than preserving it. Strict alternation would only keep
    # the remainder even; taking from whichever arm is furthest behind keeps the
    # CUMULATIVE totals even, which is the property that actually matters when
    # the operator stops half way and looks at the numbers.
    cum = dict.fromkeys(order, 0)
    for u in (done or ()):
        g = by_animal.get(NM.subject_of(u))
        if g in cum:
            cum[g] += 1
    if any(cum.values()):
        # Counts only, largest first: the group names are the treatment, and
        # this log is read while the study is still blind.
        print(f"  already measured: {sum(cum.values())} sections across "
              f"{len(order)} groups ("
              + ", ".join(str(n) for n in sorted(cum.values(), reverse=True)) + ")")

    out = []
    cursor = {g: 0 for g in order}
    while any(per[a] for g in order for a in arms[g]):
        live_arms = [g for g in order if any(per[a] for a in arms[g])]
        g = min(live_arms, key=lambda x: (cum[x], order.index(x)))
        live = [a for a in arms[g] if per[a]]
        a = live[cursor[g] % len(live)]        # round-robin the animals within it
        cursor[g] += 1
        out.append(per[a].pop(0))
        cum[g] += 1
    for a in unknown:
        out.extend(per[a])
    print("  order: balanced - "
          + ", ".join(f"{g} {have[g]} to do ({len(arms[g])} animals)"
                      for g in order))
    return out


def section_dirs():
    """Every directory 04a may have written a section into, in marker order.

    One rule, borrowed from `04a.marker_paths` rather than written out again.
    The literal this replaces was `sections_AF568` then `sections`, which for
    any study whose markers are not AF568/AF488 is one directory that has never
    existed followed by one holding only the geometry source's sections - so
    every other marker's artifact, censor and tissue mask was invisible and
    every one of its ROIs was measured unmasked. That is a number, not an
    error.

    The unsuffixed directory stays on the end. Under `multiplex` every marker
    already answers `sections`, so it is a duplicate and is dropped; under
    `paired` it is the geometry source's, also already there. It is kept for
    the pre-rename layout, where that is the only section directory on the
    drive.
    """
    dirs = [G5.RF.marker_paths(m)["sections"] for m in G5.MARKERS]
    dirs.append(os.path.join(REFORMAT_DIR, "sections"))
    seen, out = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


#: Whether a nucleus holding a clipped pixel is flagged `censored`. With the
#: step off the column is 0 throughout, so 06a uses every nucleus's intensity.
#: Asked once per run, when the first nucleus is written (not at import: unset,
#: the answer is read from the output folder).
_CENSOR_ON = []


def censor_on():
    if not _CENSOR_ON:
        _CENSOR_ON.append(step_on("censor_clipped"))
    return _CENSOR_ON[0]


#: The optional step each 256-frame mask belongs to; the tissue mask to none.
_MASK_STEP = {"artifact": "mask_artifacts", "censor": "censor_clipped"}


def step_on(name):
    """Whether the study has optional step `name` on; True for no step at all."""
    return name is None or ST.enabled(CONFIG, name, OUT_ROOT)


def mask_at(uid, kind):
    """The 256-frame artifact or censor mask, or None.

    None too when the step that makes it is switched off for this study
    (ls_steps): a mask left by a run before the switch is passed by, not read.
    """
    if not step_on(_MASK_STEP.get(kind)):
        return None
    for d in section_dirs():
        p = os.path.join(d, f"{uid}_{kind}.npy")
        if present(p, uid):
            return np.load(p)
    return None


def has_mask(uid, kind):
    """Whether mask_at(uid, kind) would find a file, without loading it."""
    return step_on(_MASK_STEP.get(kind)) and any(present(os.path.join(d, f"{uid}_{kind}.npy"), uid)
               for d in section_dirs())


def overview_artifact(uid, g):
    """04g's artifact mask in its OWN frame, and the CZI -> mask-pixel map.

    Returns (mask, scene_x, scene_y, native px per mask px), or None when
    there is nothing finer than the 256 copy to read.

    The 256 copy is 04g's 5.2 um/px mask resized by nearest neighbour TWICE -
    to 04a's 400 working grid, then to the output grid - and sampled at the
    centroid's rounded cell, about 26-31 um on a section. A bubble or fleck a
    few overview pixels across can fall between the samples and vanish, or
    be the one sample its cell takes and claim every nucleus in it. 04g's
    mask in the scanned frame is one scale and one origin shift from CZI
    pixels (05a's `scale` and scene rectangle, recorded in the geometry row),
    so the centroid is looked up there with no resampling at all. That is as
    fine as the mask is made: 04g detects at 5.2 um/px, by design.

    Overview pixel p sits at CZI scene_x + p * scale - the same convention
    05a's matrix composes - so a centroid maps to (x - scene_x) / scale.
    """
    return overview_mask(os.path.join(OUT_ROOT, "artifacts", f"{uid}_artifact.png"), g)


def overview_tissue(uid, g):
    """04a's silhouette in the OVERVIEW frame - `overview_artifact` for
    `off_tissue`. Same return, same None.

    `<uid>_mask.npy` is that silhouette made on 04a's 400 working grid and
    carried through rotation, crop and pad onto the 256 grid, ~30 um a cell;
    a nucleus near the edge was judged by the cell its centroid landed in.
    04a also writes `<uid>_tissue_overview.png`: the same rule at the
    overview's 5.2 um/px, unrotated (see 04a.overview_silhouette). It is read
    from the directory the .npy was found in, so the two cannot come from
    different reformats.
    """
    for d in section_dirs():
        if present(os.path.join(d, f"{uid}_mask.npy"), uid):
            return overview_mask(os.path.join(d, f"{uid}_tissue_overview.png"), g)
    return None



def tissue_source(uid):
    """The file the tissue edge on a section's overlay pictures is drawn from,
    or None: today 04a's `<uid>_tissue_overview.png`, the mask `off_tissue`
    is judged by (overview_tissue). Hashed into the pictures' fingerprints."""
    for d in section_dirs():
        if present(os.path.join(d, f"{uid}_mask.npy"), uid):
            p = os.path.join(d, f"{uid}_tissue_overview.png")
            return p if present(p, os.path.basename(p)) else None
    return None


def tissue_inside(uid, g):
    """Where the tissue is, for the overlay pictures: `inside(xs, ys)` in CZI
    pixels (ls_overlay.tissue_edge draws its edge), or None for no edge.

    THE ONE PLACE to change when sharper tissue outlines exist (traced from
    the counterstain, stored in slide um): return an `inside` that tests those
    polygons instead, and point tissue_source at their file so every picture
    is redrawn. Until then it is the overview silhouette nuclei are flagged
    `off_tissue` by, looked up the same way (ls_overlay.mask_inside), so the
    edge drawn is the one they were judged against - in steps of the mask's
    own cells (overview_um_px, about 5 um)."""
    ov = overview_tissue(uid, g) if g is not None else None
    if ov is None:
        return None
    return LO.mask_inside(*ov)

def overview_mask(p, g):
    """A PNG mask in the overview frame, and the CZI -> mask-pixel map, or
    None when it is missing or not in this geometry row's frame."""
    try:
        rx, ry = float(g["scene_x"]), float(g["scene_y"])
        scale = float(g["overview_um_px"]) / float(g["native_um_px"])
        shape = (int(g["src_h"]), int(g["src_w"]))
    except (KeyError, TypeError, ValueError):
        return None
    if not present(p, os.path.basename(p)):
        return None
    from PIL import Image
    a = np.asarray(Image.open(p)) > 0
    # A mask of another size is not in this geometry's frame - 04g run against
    # a different export than 05a - and reading it would offset every lookup.
    if a.shape != shape:
        return None
    return a, rx, ry, scale


def overview_hit(ov, x, y):
    """Whether CZI pixel (x, y) is set in an `overview_mask` result. Off the
    mask's frame is False, as `inb` is off the grid's."""
    m, rx, ry, k = ov
    ix, iy = int(round((x - rx) / k)), int(round((y - ry) / k))
    return 0 <= iy < m.shape[0] and 0 <= ix < m.shape[1] and bool(m[iy, ix])


def record_no_artifact(path, marker, redone, missing):
    """Rewrite NO_ARTIFACT_CSV: this run's `redone` sections of `marker` get
    the rows in `missing` and nothing else; every other row is left alone.
    """
    redone = set(redone)
    rows = []
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as fh:
            rows = [r for r in csv.DictReader(fh)
                    if not (r.get("marker") == marker
                            and r.get("scene_uid") in redone)]
    rows += [{"scene_uid": u, "marker": marker} for u in missing]
    rows.sort(key=lambda r: (r["marker"], r["scene_uid"]))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    IO.atomic_write_csv(path, rows, NO_ARTIFACT_COLUMNS)


def warn_no_artifact(uids, when):
    """The operator-facing line for sections measured without an artifact mask."""
    if not uids:
        return
    print(f"!! {len(uids)} sections {when} with no artifact mask "
          f"(<uid>_artifact.npy) - every nucleus in them reads artifact=0 "
          f"unchecked: {uids[:5]}")
    print(f"   04a_reformat.py --mask-artifacts makes them; the list -> "
          f"{NO_ARTIFACT_CSV}")


def write_overlay(uid, bi, b, image, labels, kept):
    """One PNG per ROI: the SEGMENTED crop with the segmentation drawn on it.

    `image` is whichever plane produced `labels` - the counterstain under
    `segment: nuclear`, the marker's own channel under `segment: own`. Drawing
    boundaries over a plane they were not found on would make a correct
    segmentation look wrong and hide one that is.

    What this is for. The nucleus-diameter check in the docs says the
    segmentation is finding objects of about the right SIZE; it cannot say they
    are in the right PLACES, that touching nuclei were split rather than merged,
    or that a disc landed where the operator meant it to. Those are visual
    facts, and until now the only way to see one was to re-read the box in a
    notebook - so in practice nobody looked.

    Boundaries, not filled labels: a filled overlay hides the very thing being
    judged, which is whether the outline follows the nucleus.

    GREEN is a nucleus that was COUNTED. RED is one StarDist found inside the
    bounding box but outside the ROI itself, so it was dropped. Drawing the
    rejects is the point - a box that is mostly red means the shape is small or
    misplaced relative to what was segmented, and that is invisible in any
    table. It is the direct check on a drawn region too: a polygon traced off
    the anatomy shows as a crescent of red down one side.
    """
    lo, hi = np.percentile(image, (1, 99.8))
    g = np.clip((image - lo) / max(hi - lo, 1e-6), 0, 1)
    rgb = np.repeat((g * 255).astype(np.uint8)[:, :, None], 3, axis=2)

    # A boundary pixel is one whose label differs from a neighbour. Computed
    # with shifts rather than skimage.find_boundaries so this adds no import
    # that the frozen build would have to carry.
    lab = labels
    edge = np.zeros(lab.shape, bool)
    edge[:-1, :] |= lab[:-1, :] != lab[1:, :]
    edge[1:, :] |= lab[1:, :] != lab[:-1, :]
    edge[:, :-1] |= lab[:, :-1] != lab[:, 1:]
    edge[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    edge &= lab > 0

    keep_mask = np.isin(lab, list(kept)) if kept else np.zeros(lab.shape, bool)
    rgb[edge & keep_mask] = (0, 255, 0)
    rgb[edge & ~keep_mask] = (255, 0, 0)

    os.makedirs(QC_DIR, exist_ok=True)
    name = f"{uid}_roi{bi:02d}_{b['roi_kind']}_{b['region'] or 'na'}.png"
    name = name.replace(" ", "_").replace("/", "_")
    IO.save_image(rgb, os.path.join(QC_DIR, name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="only the first N sections")
    ap.add_argument("--order", choices=("balanced", "uid"), default="balanced",
                    help="balanced alternates treatment and control, one section "
                         "at a time, so a partial run is still a comparison; "
                         "uid is plain scene_uid order")
    ap.add_argument("--qc", action="store_true",
                    help="write one overlay PNG per ROI to qc/roi_detections: "
                         "DAPI with nucleus boundaries, green counted, red "
                         "found but outside the disc")
    # argparse does NOT validate a string default against `choices`, so a
    # hardcoded default here is not caught by the derived choices beside it: on
    # a study without that fluorophore, omitting --marker would run the
    # nucleus-measuring stage under a marker the study does not have, silently.
    # The first declared marker is what the rest of the pipeline already treats
    # as the default side.
    _default = G5.MARKERS[0] if G5.MARKERS else None
    ap.add_argument("--marker", choices=G5.MARKERS, default=_default,
                    help=f"which marker's boxes to measure (default {_default}). "
                         "Appends to the same roi_nuclei.csv - the markers "
                         "have disjoint sections.")
    ap.add_argument("--force", action="store_true", help="redo finished sections")
    ap.add_argument("--no-overlays", action="store_true",
                    help="do not draw the ROI and background-disc crops into "
                         "cell_detection_renderings/ as sections are measured "
                         "(06i can draw them later)")
    ap.add_argument("--backfill-status", action="store_true",
                    help="measure nothing: add the usable area of each ROI "
                         "(results/roi_box_status.csv) for sections measured "
                         "before this stage recorded it, from the masks as "
                         "they are now, so 06a divides their counts by the "
                         "tissue the outline covers and not the whole outline")
    args = ap.parse_args()

    G5.use_marker(args.marker)
    if not os.path.exists(G5.BOX_CSV):
        print(f"no {G5.BOX_CSV} - run 05a_roi_geometry.py --marker {args.marker} first")
        return 1
    print(f"marker: {args.marker}  ({os.path.basename(G5.BOX_CSV)})")
    unanswered = RC.warn_unanswered(CONFIG)
    if unanswered:
        print(unanswered)
    boxes = G5.load_csv(G5.BOX_CSV)
    # A multiplex box file from before 05a stamped the placed marker names the
    # first marker on every row, and the plane read below follows the row's
    # marker - so --marker Mk2 would measure Mk1's pixels and label them Mk1.
    G5.refuse_stale_markers(G5.BOX_CSV, args.marker, boxes)
    geom = {g["scene_uid"]: g for g in G5.load_csv(G5.GEOM_CSV)}
    os.makedirs(RESULTS, exist_ok=True)
    if args.qc:
        os.makedirs(QC_DIR, exist_ok=True)

    # Resume by section, because a section is the unit that costs something:
    # one CZI open and a model call per ROI in it.
    by_sec = {}
    for b in boxes:
        by_sec.setdefault(b["scene_uid"], []).append(b)

    # Resume by section, scoped to THIS MARKER. roi_nuclei.csv holds both once
    # the PCNA pass has run, and while scene uids are disjoint - so a raw
    # `done` set would still skip the right sections - the balanced-order
    # counter below counts what each arm has already had, and the other
    # marker's sections would inflate both arms and misdirect the ordering.
    exists = os.path.exists(NUCLEI_CSV)
    if exists:
        # Before anything else: appending to a file with a different header
        # corrupts it quietly (see check_header), and the check is one line.
        # LEGACY_PROVENANCE is passed here and NOWHERE ELSE: this is the only
        # path that appends to roi_nuclei.csv, so it is the only one that can
        # backfill it, and every other caller keeps the plain refusal.
        check_header(NUCLEI_CSV, COLUMNS, legacy=LEGACY_PROVENANCE)
        cut = repair_torn_tail(NUCLEI_CSV)
        if cut:
            print(f"  {NUCLEI_CSV} ended in a part-written line ({cut} bytes) "
                  f"from a run that was cut off - removed")
    elif os.path.exists(DONE_LOG):
        # A log with no dataset beside it describes rows that are gone.
        os.remove(DONE_LOG)

    # Which markers this run must relate its own objects to. Empty for every
    # study that exists: the first study is paired, and co-localisation is a multiplex
    # question. Decided from the box file's marker column rather than from
    # --marker so the loop below and this decision cannot disagree.
    coloc_by_marker = {m: coloc_partners(m) for m in {b["marker"] for b in boxes}}
    coloc_wanted = any(coloc_by_marker.values())
    coloc_exists = coloc_wanted and os.path.exists(COLOC_CSV)
    # A FORCED RE-RUN HAS TO CLEAN UP RELATIONS IT DOES NOT OWN. `coloc_wanted`
    # is false in the run of the SECOND-declared marker of a pair - ownership
    # belongs to the first, so this run neither computes the pair nor writes
    # it - but it does re-segment this marker's objects and renumber them, and
    # every row of roi_colocalisation.csv naming this marker still points at
    # the ids of the run before. So the drop below is decided by whether the
    # FILE exists, not by whether this run would append to it.
    coloc_present = os.path.exists(COLOC_CSV)
    if coloc_exists or (coloc_present and args.force):
        check_header(COLOC_CSV, COLOC_COLUMNS)
    measured = set()
    # This marker's sections with rows that are no longer in its boxes: taken
    # out of the curation since they were measured.
    gone = set()
    if exists:
        # Streamed with csv.reader, not load_csv: this needs one column and
        # load_csv would build a dict per row - about five million of them once
        # PCNA is in the file, on the resume of the run this stage exists to
        # make resumable. 06c reads the same file the same way for the same
        # reason.
        with open(NUCLEI_CSV, newline="", encoding="utf-8") as rf:
            rd = csv.reader(rf)
            mi = (next(rd, None) or COLUMNS).index("marker")
            # THIS MARKER'S ROWS ONLY, for `measured` as for `gone`. Under
            # `multiplex` every marker's rows name the same sections, and a
            # row of any marker used to count: on the first --marker Mk2 run
            # after Mk1, the done log (no Mk2 entry yet) was seeded with every
            # section Mk1 had measured, Mk2 was never measured, and 06a then
            # reported those sections as measured-and-empty for Mk2. Under
            # `paired` a section's rows are all one marker, so nothing changes.
            for row in rd:
                if not (len(row) > mi and row[mi] == args.marker):
                    continue
                if row[0] in by_sec:
                    measured.add(row[0])
                else:
                    gone.add(row[0])
    if exists:
        logged = read_done_log(DONE_LOG, args.marker)
        if logged is None:
            # Written before this marker was logged: trust its rows, as before.
            with open(DONE_LOG, "a", newline="", encoding="utf-8") as lf:
                start_done_log(lf, args.marker, measured)
        torn = torn_sections(measured, logged)
        if torn:
            dropped, _ = drop_rows(NUCLEI_CSV, args.marker, torn)
            measured -= torn
            print(f"  {len(torn)} {args.marker} section(s) were cut off mid-write "
                  f"({dropped} rows) - dropped, and measured again: "
                  + ", ".join(sorted(torn)[:5]) + (" ..." if len(torn) > 5 else ""))
    if exists and logged:
        # Logged with no rows: measured and found empty (see record_done's
        # call below). Done like any other, and under the thresholds it was
        # measured with, so it counts in the settings check too.
        measured |= logged & set(by_sec)
        gone |= logged - set(by_sec)
    # A RESUME RE-MEASURES THE SECTIONS WHOSE BOXES CHANGED, AND ONLY THOSE.
    # It used to skip every section with rows, so a disc moved after detection
    # kept the count made inside its old shape (06a's check_geometry refuses
    # that now) - and the app, to get the moved discs re-measured, ran this
    # stage with --force on every re-export: hours of StarDist over every
    # section to redo the handful a curator touched. Each section is logged
    # with a fingerprint of what it was measured on (box_fingerprint), and
    # one whose fingerprint differs now is measured again here.
    changed, unknown = set(), set()
    if exists and not args.force:
        recorded = []
        if os.path.exists(GEOMETRY_CSV):
            recorded = [r for r in G5.load_csv(GEOMETRY_CSV)
                        if r.get("marker") == args.marker]
        changed, unknown = changed_sections(
            measured, by_sec, geom, args.marker,
            read_done_prints(DONE_LOG, args.marker), recorded)
        if changed:
            print(f"  {len(changed)} {args.marker} section(s) have boxes that "
                  f"changed since they were measured - measured again: "
                  + ", ".join(sorted(changed)[:5])
                  + (" ..." if len(changed) > 5 else ""))
        if unknown:
            # Said, because a disc moved on one of these is not caught here;
            # 06a reports the same sections as unverified.
            print(f"  {len(unknown)} {args.marker} section(s) were measured "
                  f"before this stage recorded what they were measured on, so "
                  f"a box changed since cannot be seen - kept as they are. "
                  f"--force re-measures them.")
    # A SECTION WHOSE RANGE SOURCE CHANGED is measured again, and only it: a
    # control of a shared-range marker is detected at its stained pair's range
    # (borrowed_from), so a new pairing - or a pair whose boxes changed -
    # makes its rows ones made at another stretch. EVERY measured section is
    # compared, not just today's controls: a control since de-confirmed is a
    # stained section now, and its rows made at a borrowed range must go. With
    # no confirmed control and no borrowed range on record nothing is redone,
    # and nothing past roi_normalisation.csv is read.
    lookup = reagent_lookup()
    sources = range_sources(sorted(by_sec), args.marker, by_sec, geom, lookup)
    if exists and not args.force and needs_shared_norm(args.marker):
        rec_from = recorded_range_from(args.marker)
        if lookup or any(v != OWN_RANGE for v in rec_from.values()):
            repaired = sorted(
                (u for u in measured - changed if u in rec_from
                 and (rec_from[u] != sources.get(u, OWN_RANGE)
                      or sources.get(u) in changed)), key=NM.natural_key)
            if repaired:
                changed |= set(repaired)
                print(f"  {len(repaired)} {args.marker} section(s) now take their "
                      f"intensity range from a different section, or their own "
                      f"(a negative reagent control confirmed or de-confirmed, or "
                      f"re-paired) - measured again: " + ", ".join(repaired[:5])
                      + (" ..." if len(repaired) > 5 else ""))
    # SECTIONS TAKEN OUT OF THE CURATION lose their rows, so the dataset is
    # the sections the boxes name. Unless MOST of what was measured has gone:
    # 05a --limit writes a box file of its first N sections, and dropping the
    # rest would throw away hours of detection over a trial run. Those rows
    # stay, 06a joins only the sections that still have boxes, and the
    # sections are done again when a full box file comes back.
    if gone and len(gone) > len(measured):
        print(f"!! {len(gone)} {args.marker} measured sections are not in "
              f"{os.path.basename(G5.BOX_CSV)}, more than are still in it - "
              f"that looks like a partial 05a run (--limit), not a curation, "
              f"so their rows are KEPT. Re-run 05a in full.")
        gone = set()
    elif gone:
        print(f"  {len(gone)} {args.marker} section(s) are no longer in the "
              f"boxes - their rows are dropped: "
              + ", ".join(sorted(gone)[:5]) + (" ..." if len(gone) > 5 else ""))
    done = set()
    if exists and not args.force:
        done = set(measured) - changed
        print(f"resuming: {len(done)} {args.marker} sections already measured")
    if args.backfill_status:
        added, skipped = backfill_status(args.marker, measured - changed,
                                         by_sec, geom)
        print(f"{added} {args.marker} section(s) given their usable ROI area "
              f"-> {STATUS_CSV}")
        if changed:
            print(f"  ({len(changed)} section(s) whose boxes changed are not "
                  f"measured by this run and get no area from it: detection "
                  f"measures them again and records it then)")
        if skipped:
            print(f"!! {len(skipped)} section(s) have no tissue mask or no "
                  f"geometry row now, and were left out: {skipped[:5]}")
            return 1
        return 0
    todo = measure_order([u for u in sorted(by_sec) if u not in done], done,
                         lookup, args.marker, args.order)
    if args.limit:
        todo = todo[: args.limit]
    if not todo and not gone:
        print("nothing to do")
        return 0
    print(f"{len(todo)} sections, {sum(len(by_sec[u]) for u in todo)} ROIs")

    # THE SAME THRESHOLDS FOR EVERY SECTION OF A MARKER. Rows that will stay
    # in the file - every measured section on a resume, the ones outside
    # `todo` on a --force --limit - must have been made with the thresholds
    # this run would use, or the run is refused before anything is touched.
    settings = None
    if backend_for(args.marker) == "stardist":
        settings = stardist_settings(args.marker)
        # On a resume `todo` holds the changed sections as well as the new
        # ones, and their rows go before they are measured again.
        staying = measured - set(todo)
        before = recorded_settings(args.marker, measured)
        if before is not None and staying and not same_settings(before, settings):
            def show(st):
                return ", ".join(f"{k} {st.get(k) if st.get(k) is not None else 'model default'}"
                                 for k in ("prob_thresh", "nms_thresh"))
            print(f"!! REFUSED: {len(staying)} {args.marker} sections were "
                  f"measured with {show(before)} ({before.get('source', '?')}), "
                  f"and this run would use {show(settings)} "
                  f"({settings['source']}).")
            print("   Mixing the two would make 'a nucleus' mean different "
                  "things in different sections. Either re-measure every "
                  "section with the new settings (--force, no --limit), or go "
                  "back to the old ones (detection.stardist.use_auto off, or "
                  "set the thresholds in config).")
            return 1
        print(f"StarDist thresholds: prob_thresh "
              f"{settings['prob_thresh'] if settings['prob_thresh'] is not None else 'model default'}"
              f", nms_thresh "
              f"{settings['nms_thresh'] if settings['nms_thresh'] is not None else 'model default'}"
              f"  ({settings['source']})")
        if not _AUTO.get(args.marker):
            print(f"  (signal quality was not checked for {args.marker}; "
                  f"05b_tune_detection.py does that before detection)")

    # Said BEFORE anything is loaded or dropped, so an operator who meant to
    # mask artifacts can stop here and lose nothing. Only sections that will
    # actually be measured: one with no tissue mask is skipped below anyway.
    no_artifact = [u for u in todo
                   if has_mask(u, "mask") and not has_mask(u, "artifact")]
    if step_on("mask_artifacts"):
        warn_no_artifact(no_artifact, "will be measured")
    else:
        print("Artifact masking is switched off for this study (Set up > Optional "
              "steps): every nucleus is counted, none is dropped as on an artifact.")
    if not step_on("censor_clipped"):
        print("Censoring of clipped pixels is switched off for this study: no "
              "nucleus is flagged censored.")

    # The model is loaded only if something in this run needs it. A study whose
    # markers are all `segment: own` with the threshold backend has no use for
    # StarDist, and load_model() DOWNLOADS weights on first use - so making it
    # unconditional would put a network fetch in front of a run that never
    # calls it. Decided from the boxes rather than from --marker so a box file
    # naming a different marker cannot reach SG.segment with model=None.
    run_markers = {b["marker"] for u in todo for b in by_sec[u]}
    # A co-localisation partner is segmented in this run too, so its backend
    # decides whether the model is needed just as much as the run's own.
    run_markers |= {p for m in set(run_markers)
                    for p in coloc_by_marker.get(m, ())}
    model = (load_model()
             if any(backend_for(m) == "stardist" for m in run_markers)
             else None)
    from pylibCZIrw import czi as pyczi
    from skimage.measure import regionprops

    # --force MUST NOT TRUNCATE THE OTHER MARKER'S ROWS, NOR THE SECTIONS IT
    # IS NOT ABOUT TO REDO.
    #
    # roi_nuclei.csv is shared: the two markers have disjoint sections and
    # append to one file. Opening it "w" to redo one marker would discard the
    # other's entirely - `--marker AF488 --force` deleting ~895,000 pERK rows,
    # or a forced pERK re-run deleting the PCNA ones. Nothing would error; 06a
    # and 06c would just report the missing marker at 0 coverage. That is the
    # same hazard Phase 3.1 removed from 05a's box files, one stage later, and
    # here the cost is hours of irrecoverable detection.
    #
    # The same applied within the marker: `--force --limit 5` dropped every
    # section of the marker and re-measured five. So the drop is scoped to
    # `todo` - exactly the sections whose rows are about to be replaced - and
    # done after load_model(), so a model that fails to load leaves the file
    # as it was.
    #
    # A resume drops by the same rule for the sections whose boxes changed,
    # and for those taken out of the curation (`gone`), which are not measured
    # again. `redo` is every section whose rows are replaced or removed, and
    # each record below drops by it. Not on a plain resume with neither: the
    # rewrite is of the whole dataset, and there would be nothing to drop.
    redo = set(todo) | gone
    rewrite = args.force or bool(changed) or bool(gone)
    why = "--force" if args.force else "boxes changed"
    if exists and rewrite:
        dropped, kept = drop_rows(NUCLEI_CSV, args.marker, redo)
        print(f"  {why}: dropped {dropped} {args.marker} rows over {len(redo)} "
              f"sections, kept {kept}")
        forget_done(DONE_LOG, args.marker, redo)
    # The outlines go with the rows, by the same rule and at the same moment -
    # and on every run, not only a rewrite, because a section in `redo` that
    # is then skipped (its tissue mask gone) writes no new file, and an old
    # one left there would be outlines of a measurement no longer in the CSV.
    forget_outlines(args.marker, redo)
    # The crops drawn of those sections go with their outlines. A picture is
    # not a measurement: a crop that cannot be removed is said, not fatal.
    try:
        forget_crops(args.marker, redo)
    except Exception as exc:  # noqa: BLE001 - never stops detection
        print(f"  !! old crops of the sections redone not removed: "
              f"{type(exc).__name__}: {exc}")
    drawer = None
    if not args.no_overlays:
        try:
            drawer = CropDrawer(args.marker)
        except Exception as exc:  # noqa: BLE001 - never stops detection
            print(f"  !! crops will not be drawn this run: "
                  f"{type(exc).__name__}: {exc}")
    if settings is not None:
        record_settings(args.marker, settings)
    if coloc_present and rewrite:
        if not args.force and not coloc_exists:
            check_header(COLOC_CSV, COLOC_COLUMNS)
        # The relations of a section are derived from its measurements, so
        # they are dropped by the same rule and at the same moment. Leaving
        # them would pair the new objects of a re-measured section with the
        # old object ids of its partner.
        #
        # BOTH COLUMNS, because a row names two markers and this run has
        # renumbered this marker's objects whichever side it is on. The rows
        # that go as `marker_b` belong to another marker's run and are NOT
        # recomputed here: they come back when that marker is re-run, and
        # until then the pair is absent rather than wrong. Multiplex-only, so
        # no study today has a row for this to reach.
        dropped, kept = drop_rows(COLOC_CSV, args.marker, redo,
                                  marker_col=("marker_a", "marker_b"))
        print(f"  {why}: dropped {dropped} co-localisation rows naming "
              f"{args.marker} on either side, kept {kept}")
    # The same rule again for the background-assumption record: it describes
    # the frames of the sections being redone, and those frames are about to be
    # segmented again. A file whose header is not this one is started afresh
    # rather than refused - it is a QC trace, and refusing to detect 130
    # sections over the state of one is the wrong trade. roi_nuclei.csv, which
    # is the dataset, keeps its refusal.
    #
    # ON A PLAIN RESUME TOO, as for the normalisation record below. The frames
    # that fail this check are the ones that find nothing, a section that found
    # nothing has no row in roi_nuclei.csv and is not "done", and so every
    # resume segments it again - appending a second, third, ... copy of its
    # rows when the drop waited for --force.
    bg_exists = (os.path.exists(BACKGROUND_CSV)
                 and header_of(BACKGROUND_CSV) == BACKGROUND_COLUMNS)
    if bg_exists:
        dropped, _ = drop_rows(BACKGROUND_CSV, args.marker, redo)
        if dropped and args.force:
            print(f"  --force: dropped {dropped} background-assumption rows")

    # The normalisation record describes the sections about to be measured, so
    # those sections' rows go before the new ones are written - on a plain
    # resume as well as on --force, because a section that found no nuclei has
    # no row in roi_nuclei.csv, is not "done", and is segmented again here.
    norm_exists = os.path.exists(NORM_CSV)
    if norm_exists:
        check_norm_header()
        drop_rows(NORM_CSV, args.marker, redo)
    # Made on the first section with rows, and not before (see Table).
    norm_t = None
    no_norm = []

    # The measured-geometry record, by the same rule as the normalisation
    # record: the sections about to be measured lose their old rows first.
    geo_exists = os.path.exists(GEOMETRY_CSV)
    if geo_exists:
        check_header(GEOMETRY_CSV, GEOMETRY_COLUMNS)
        drop_rows(GEOMETRY_CSV, args.marker, redo)
    # Every table below is opened, appended to and closed again per section
    # (Table): a handle held for the run is dead after the drive drops.
    geo_t = Table(GEOMETRY_CSV, "a" if geo_exists else "w", GEOMETRY_COLUMNS)
    geo_t.start()

    # The box status record, by the same rule again.
    status_exists = os.path.exists(STATUS_CSV)
    if status_exists:
        check_header(STATUS_CSV, STATUS_COLUMNS)
        drop_rows(STATUS_CSV, args.marker, redo)
    status_t = Table(STATUS_CSV, "a" if status_exists else "w", STATUS_COLUMNS)
    status_t.start()
    total_unseg = 0

    nuclei_t = Table(NUCLEI_CSV, "a" if exists else "w", COLUMNS)
    # The done log is started (its `marker,*` line) when roi_nuclei.csv is.
    done_t = Table(DONE_LOG, "a" if exists else "w",
                   begin=lambda f: start_done_log(f, args.marker))
    done_t.start()
    nuclei_t.start()

    # Made on the first ROI that fails the check and not before - see
    # BACKGROUND_CSV for why an empty one would be a claim rather than a file.
    bg_t = None

    # Made only when something in this run has a partner, so a study that
    # cannot co-localise has no such file to explain. An EMPTY one would read
    # as "nothing overlaps", which is a different claim from "the question
    # does not apply to this layout".
    coloc_t = None
    if coloc_wanted:
        coloc_t = Table(COLOC_CSV, "a" if coloc_exists else "w", COLOC_COLUMNS)
        coloc_t.start()

    px_area = BASE_PX_UM ** 2
    min_area_px = min_area_px_for()
    ceilings = load_ceilings()
    total_nuc = 0
    total_rel = 0
    total_bg = 0
    no_tissue_mask = []
    art_on_grid = []
    tis_on_grid = []
    # Recorded before the loop rather than after it: a run that dies half way
    # has still written rows for the sections it reached, and those must not
    # go unlisted. A section listed but not reached has no rows yet and is
    # redone - and re-recorded - by the resume.
    record_no_artifact(NO_ARTIFACT_CSV, args.marker, redo, no_artifact)
    # The drawing thread is wound down whichever way the loop ends: on
    # Ctrl+C the sections not yet drawn are dropped, not drawn behind the
    # user's back. Rows and the done log are written per section above,
    # before any drawing, so neither depends on this.
    interrupted = False
    try:
        for n, uid in enumerate(todo, 1):
            g = geom[uid]
            M = np.array([[float(g["m00"]), float(g["m01"]), float(g["m02"])],
                          [float(g["m10"]), float(g["m11"]), float(g["m12"])]])
            Minv = G5.invert_affine(M)              # CZI px -> 256 grid
            ceiling = ceilings.get(g["czi_file"], DEFAULT_CEILING)
            path = os.path.join(CONFIG["source_dir"], g["czi_file"])
            # Before the masks are looked for: a mask "missing" because the
            # drive has dropped would measure the section with no tissue or
            # artifact test, or skip it.
            wait_if_gone(uid)

            # ONE SECTION'S ROIs ARE THE UNIT A DROPPED DRIVE REDOES. Each
            # attempt loads the masks, opens the CZI and reads and segments
            # every box from the first, into `sec` - a dict made afresh by
            # every attempt, never cleared, since the crop drawer keeps
            # references to a committed section's lists. Nothing reaches any
            # file or any run-wide list until the unit has returned; the
            # section is then committed once, below, by its own checkpoint (the
            # outlines, the records, the rows, fsync, the done log), exactly as
            # an uninterrupted run commits it. A read that fails with the
            # folders reachable is raised out of here as it always was. The QC
            # overlays are written atomically to their final names, so a redo
            # overwrites them.
            def unit(uid=uid, g=g, Minv=Minv, ceiling=ceiling, path=path):
                sec = {"rows": [], "coloc_rows": [], "bg_rows": [],
                       "norm_rows": [], "outlines": {}, "not_segmented": {},
                       "marks": {}, "no_norm": [], "tis": None, "tis_ov": None}
                # The .npy says WHETHER this section is masked - 04a writes it
                # only when --mask-artifacts was on and the mask was not
                # rejected on review - and 04g's own mask says WHERE. The grid
                # copy is the fallback only.
                art = mask_at(uid, "artifact")
                art_ov = overview_artifact(uid, g) if art is not None else None
                sec["art"], sec["art_ov"] = art, art_ov
                # The DAPI tissue silhouette 04a_reformat.py carried into this same 256
                # frame - the tissue definition every other stage and the curator use.
                # Without it there is no way to tell a nucleus on the section from one
                # on the glass, so a section with no mask is skipped rather than
                # measured: silently calling every nucleus on-tissue is the failure this
                # check exists to stop.
                tis = mask_at(uid, "mask")
                sec["tis"] = tis
                if tis is None:
                    return sec
                # The grid copy decides only when 04a's overview-frame silhouette is
                # missing (a study reformatted before 04a wrote it) or not this frame.
                tis_ov = overview_tissue(uid, g)
                sec["tis_ov"] = tis_ov
                rows = sec["rows"]
                coloc_rows = sec["coloc_rows"]
                bg_rows = sec["bg_rows"]
                norm_rows = sec["norm_rows"]
                section_norm = {}
                outlines = sec["outlines"]
                # {roi_index: why} for the boxes not segmented - see STATUS_CSV.
                not_segmented = sec["not_segmented"]
                # Each box's marker plane as read, for the crops (CropDrawer).
                marks = sec["marks"]
                # Keeping decoded tiles: neighbouring ROIs, the second read a shared
                # range takes, and the background discs all land on the same few tiles.
                with CR.open_czi(path, int(float(g.get("scene_w") or 0)) or None,
                                 pyczi=pyczi) as doc:
                    # ONE INTENSITY RANGE PER SECTION for a marker segmented on its own
                    # channel, taken from every crop of it - ROIs and background discs
                    # alike - before any of them is segmented. That is a second read
                    # of those crops, paid only by such a marker: the reads are local
                    # and small beside a StarDist call of seconds, and the alternative
                    # is holding every crop in memory at once.
                    for mk in sorted({b["marker"] for b in by_sec[uid]
                                      if needs_shared_norm(b["marker"])}):
                        # A reagent control borrows its stained pair's range
                        # (borrowed_from); every other section takes its own.
                        src = sources.get(uid) if mk == args.marker else None
                        try:
                            if src is not None:
                                lo, hi, n_crops = borrowed_range(src, mk, by_sec,
                                                                 geom)
                            else:
                                lo, hi, n_crops = section_range(
                                    doc, by_sec[uid], mk, int(g["scene_index"]))
                        except SG.SegmentError as exc:
                            # A section whose marker plane is flat or empty has no
                            # range to share. Skipped with the reason, never measured
                            # on a range made up for it.
                            sec["no_norm"].append((uid, mk, str(exc)))
                            continue
                        section_norm[mk] = (lo, hi)
                        norm_rows.append([uid, mk, segment_plane_for(mk), repr(lo),
                                          repr(hi), n_crops, src or OWN_RANGE])
                    for bi, b in enumerate(by_sec[uid], 1):
                        marker = b["marker"]
                        partners = coloc_by_marker.get(marker, ())
                        why_not = []
                        seg = segment_box(doc, b, int(g["scene_index"]), model,
                                          min_area_px, section_norm, partners,
                                          why=why_not)
                        if seg is None:
                            not_segmented[bi] = (why_not[0] if why_not
                                                 else "not segmented")
                            continue
                        x0, y0 = int(b["czi_x0"]), int(b["czi_y0"])
                        labels, seg_img = seg["labels"], seg["seg_img"]
                        dapi, mark, planes = seg["dapi"], seg["mark"], seg["planes"]
                        report, seg_on = seg["report"], seg["seg_on"]
                        seg_backend, seg_shaped = seg["backend"], seg["shaped"]
                        # Kept before the `continue` below, so an ROI StarDist found
                        # nothing in is saved all zero: "measured, empty", which 06i
                        # must be able to tell from a box that was never segmented.
                        outlines[bi] = (labels, x0, y0)
                        if drawer is not None:
                            marks[bi] = planes["mark"]
                        # BEFORE the `continue`, which is the whole point of it being
                        # here: the frames this fires on are usually the ones that
                        # report no objects, an ROI with no objects writes no rows, and
                        # so a background estimate that failed reached 06a as n = 0 and
                        # a density of 0.0 with nothing anywhere to say so. `report` is
                        # empty under StarDist, which estimates no background.
                        if report.get("failed"):
                            bg_rows.append(bg_row(uid, bi, marker, seg_on, seg_backend,
                                                  labels, report))
                        if labels.max() == 0:
                            continue

                        # Membership is decided on the 256 grid - see roi_inside.
                        inside = roi_inside(b)
                        props = regionprops(labels, intensity_image=mark)
                        dprops = {p.label: p for p in regionprops(labels, intensity_image=dapi)}
                        kept = set()
                        for p in props:
                            cy, cx = p.centroid
                            gx, gy = G5.apply_affine(Minv, x0 + cx, y0 + cy)
                            if not inside(gx, gy):
                                continue
                            kept.add(p.label)
                            vals = p.image_intensity[p.image]
                            ix, iy = int(round(gx)), int(round(gy))
                            inb = lambda m: (m is not None and 0 <= iy < m.shape[0]
                                             and 0 <= ix < m.shape[1] and bool(m[iy, ix]))
                            # Outside the silhouette, or off the frame entirely, means
                            # the nucleus is not on the section - glass, mounting
                            # medium, or a neighbouring scene. `inb` is False for an
                            # out-of-bounds index, so both cases land here. Recorded
                            # rather than dropped, the way `artifact` is: 06a decides,
                            # and the QC overlay can still show what was found.
                            #
                            # Both tests read the overview-frame mask at the centroid's
                            # native position when there is one, and the 256 copy only
                            # when there is not: a per-nucleus flag is not decided on
                            # a 30 um cell when a 5.2 um mask of the same thing exists.
                            off_tis = int(not (overview_hit(tis_ov, x0 + cx, y0 + cy)
                                               if tis_ov is not None else inb(tis)))
                            is_art = (overview_hit(art_ov, x0 + cx, y0 + cy)
                                      if art_ov is not None else inb(art))
                            rows.append([
                                uid, b["animal"], b["marker"], b["roi_kind"], b["region"],
                                b["seed_n"], bi, p.label,
                                round(x0 + cx, 1), round(y0 + cy, 1),
                                round(float(gx), 2), round(float(gy), 2),
                                round(p.area * px_area, 2),
                                round(2 * np.sqrt(p.area * px_area / np.pi), 2),
                                round(float(dprops[p.label].image_intensity[
                                    dprops[p.label].image].mean()), 1),
                                round(float(vals.mean()), 1),
                                round(float(np.median(vals)), 1),
                                round(float(np.percentile(vals, 90)), 1),
                                int(censor_on() and clipped(vals, ceiling)), int(is_art), off_tis,
                                seg_on, seg_backend, seg_shaped])

                        # CO-LOCALISATION, while both label images exist for this ROI.
                        #
                        # Both sides are cut down to the objects that are IN the ROI
                        # first, because a row of this table points at two rows of
                        # roi_nuclei.csv and an object outside the shape has none.
                        #
                        # THE ROI IS ASSUMED TO BE THE SAME ROI for both markers. Under
                        # multiplex the two markers are one scan of one section, so the
                        # box at index `bi` is the same region for both - but each
                        # marker has its OWN roi_boxes file, exported separately, and
                        # nothing here checks that the two exports agree. A multiplex
                        # study whose markers were curated to different boxes would
                        # join `object_b` to the partner's own run under a roi_index
                        # that means something else there. That is the first thing to
                        # check when a real multiplex study arrives.
                        for other in partners:
                            o_img = planes["coloc_" + other].astype(np.float32)
                            if o_img.shape != labels.shape:
                                continue
                            o_backend = backend_for(other)
                            o_report = {}
                            o_labels = SG.segment(o_img, o_backend, model=model,
                                                  k=MAD_K, min_area_px=min_area_px,
                                                  report=o_report,
                                                  **_thresholds(other))
                            # The partner's plane is segmented in this run, so its
                            # frames are this run's to report on too.
                            if o_report.get("failed"):
                                bg_rows.append(bg_row(uid, bi, other,
                                                      segment_plane_for(other),
                                                      o_backend, o_labels, o_report))
                            if o_labels.max() == 0:
                                continue
                            o_kept = objects_inside(o_labels, inside, Minv, x0, y0)
                            for rel in CO.pairs(only(labels, kept),
                                                only(o_labels, o_kept)):
                                coloc_rows.append([
                                    uid, bi, marker, rel["object_a"],
                                    other, rel["object_b"],
                                    int(rel["a_centroid_in_b"]),
                                    int(rel["b_centroid_in_a"])])

                        if args.qc:
                            write_overlay(uid, bi, b, seg_img, labels, kept)
                return sec

            sec = per_section(unit, label=f"{uid} ({g['czi_file']})")
            art, art_ov = sec["art"], sec["art_ov"]
            if art is not None and art_ov is None:
                art_on_grid.append(uid)
            tis, tis_ov = sec["tis"], sec["tis_ov"]
            if tis is None:
                no_tissue_mask.append(uid)
                continue
            if tis_ov is None:
                tis_on_grid.append(uid)
            no_norm.extend(sec["no_norm"])
            rows, coloc_rows, bg_rows = sec["rows"], sec["coloc_rows"], sec["bg_rows"]
            norm_rows, outlines = sec["norm_rows"], sec["outlines"]
            not_segmented, marks = sec["not_segmented"], sec["marks"]
            # The outlines first of all, then the geometry BEFORE the nuclei, so a
            # run that stops between any two leaves outlines or a record with no
            # nuclei - a section that is not done and is redone, outlines, record
            # and all - never nuclei with no record or no outlines.
            save_outlines(args.marker, uid, outlines)
            geo_t.add(geometry_rows(uid, by_sec[uid]))
            # With the geometry and before the nuclei, for the same reason:
            # never nuclei whose boxes say nothing about themselves.
            status_t.add(status_rows(uid, by_sec[uid], not_segmented, Minv,
                                     tis, tis_ov, art, art_ov))
            total_unseg += len(not_segmented)
            # On disk (fsync) before the section is logged as whole - see DONE_LOG.
            nuclei_t.add(rows)
            # A section with rows is done. So is one MEASURED and found empty -
            # it writes no rows, and without the entry the resume took it for
            # unmeasured and measured it again every run, and 06a, which reads
            # the log to tell "looked, found nothing" from "never looked", left it
            # out instead of reporting zeros. One skipped for want of a shared
            # range was not measured and is not logged: it is redone, and 06a
            # does not count it. (Its geometry row alone says nothing: one is
            # written for a section cut off before this line, too.)
            if rows or not any(u == uid for u, _, _ in no_norm):
                done_t.add([done_row(args.marker, uid, box_fingerprint(by_sec[uid], g))])
            if norm_rows:
                if norm_t is None:
                    IO.retry(lambda: os.makedirs(RESULTS, exist_ok=True), RESULTS, 5)
                    norm_t = Table(NORM_CSV, "a" if norm_exists else "w", NORM_COLUMNS)
                norm_t.add(norm_rows)
            if bg_rows:
                if bg_t is None:
                    bg_dir = os.path.dirname(BACKGROUND_CSV)
                    IO.retry(lambda: os.makedirs(bg_dir, exist_ok=True), bg_dir, 5)
                    bg_t = Table(BACKGROUND_CSV, "a" if bg_exists else "w",
                                 BACKGROUND_COLUMNS)
                bg_t.add(bg_rows)
                total_bg += len(bg_rows)
            if coloc_t is not None:
                # Written with the measurements, section by section, so a run that
                # stops half way leaves the two files describing the same sections.
                coloc_t.add(coloc_rows)
                total_rel += len(coloc_rows)
            # The crops share one brightness stretch over every box of the
            # section, as 06i's do - the boxes too small to segment included,
            # whose few pixels are read here (never read above). Here, after the
            # section is on disk and logged, so the read cannot delay or lose it;
            # one that fails costs this section its crops, nothing else.
            if drawer is not None and outlines:
                short = [(bi, b) for bi, b in enumerate(by_sec[uid], 1)
                         if bi not in marks and int(b["czi_w"]) >= 1
                         and int(b["czi_h"]) >= 1]
                if short:
                    # Its own unit, after the section is committed: a drop here
                    # redoes only these few reads, never the measurement.
                    def read_short(short=short, g=g, path=path):
                        got = {}
                        with CR.open_czi(path, None, pyczi=pyczi) as doc:
                            for bi, b in short:
                                got[bi] = CR.read_plane(
                                    doc, _Rect(int(b["czi_x0"]), int(b["czi_y0"]),
                                               int(b["czi_w"]), int(b["czi_h"])),
                                    plane_index_for(b["marker"]),
                                    scene=int(g["scene_index"]))
                        return got
                    try:
                        marks.update(per_section(
                            read_short, label=f"{uid} ({g['czi_file']}, crops)"))
                    except Exception as exc:  # noqa: BLE001 - never stops detection
                        if is_stop(exc):
                            raise
                        print(f"\n  !! {uid}: crops not drawn - {type(exc).__name__}: {exc}")
                        marks = None
            # Last, once the section is on disk and logged: drawing it can only
            # wait for the thread, never change what was written.
            if drawer is not None and outlines and marks is not None:
                try:
                    drawer.submit(uid, g, by_sec[uid], rows, outlines, marks, Minv)
                except Exception as exc:  # noqa: BLE001 - never stops detection
                    if is_stop(exc):
                        raise
                    print(f"\n  !! {uid}: crops not drawn - {type(exc).__name__}: {exc}")
            total_nuc += len(rows)
            print(f"\r  {n}/{len(todo)}  {uid}  {len(rows)} nuclei  "
                  f"({total_nuc} total)          ", end="")
    except KeyboardInterrupt:
        interrupted = True
        raise
    finally:
        if drawer is not None and interrupted:
            drawer.close(cancel=True)
        elif drawer is not None:
            # The normal end, or a crash: what is queued is drawn first.
            drawer.close()
    print(f"\n{total_nuc} nuclei -> {NUCLEI_CSV}")
    if drawer is not None:
        print(drawer.summary())
    if no_norm:
        print(f"!! {len(no_norm)} section/marker pairs SKIPPED for want of an "
              f"intensity range to share between their crops: "
              f"{[(u, m) for u, m, _ in no_norm[:5]]}")
        print(f"   first reason: {no_norm[0][2]}")
    if total_unseg:
        print(f"!! {total_unseg} ROI(s) were NOT SEGMENTED (too small, or a "
              f"crop with no intensity range). They are not counts of zero: "
              f"06a leaves them out. One row each, with the reason -> "
              f"{STATUS_CSV}")
    if coloc_wanted:
        print(f"{total_rel} co-localisation pairs -> {COLOC_CSV}")
    if total_bg:
        # Said once, at the end, rather than per ROI: this is a loop over
        # thousands of them and a line each would be a line nobody reads.
        print(f"!! {total_bg} ROI frames FAILED THE BACKGROUND CHECK - over "
              f"{SG.BACKGROUND_FAILED:.0%} of the frame lay below the median "
              f"the cut was derived from, so the median was inside an object "
              f"rather than in the background. Those ROIs' counts are biased, "
              f"and a zero among them means the estimate failed, NOT that "
              f"nothing was stained.")
        print(f"   one row each, with the numbers -> {BACKGROUND_CSV}")
    if no_tissue_mask:
        print(f"!! {len(no_tissue_mask)} sections SKIPPED for want of a tissue "
              f"mask in reformatted/: {no_tissue_mask[:5]}")
        print("   Run 04a_reformat.py for them before trusting any count.")
    if art_on_grid:
        print(f"!! {len(art_on_grid)} sections had artifacts decided on the 256 "
              f"grid (~30 um cells): no artifacts/<uid>_artifact.png from 04g "
              f"matching the scene in 05a's geometry: {art_on_grid[:5]}")
        print("   Rerun 04g_artifact_mask.py and 05a_roi_geometry.py, then this.")
    if tis_on_grid:
        print(f"!! {len(tis_on_grid)} sections had off_tissue decided on the 256 "
              f"grid (~30 um cells): no <uid>_tissue_overview.png from 04a "
              f"matching the scene in 05a's geometry: {tis_on_grid[:5]}")
        print("   Rerun 04a_reformat.py (and 05a_roi_geometry.py if its rows "
              "predate the scene rectangle), then this.")
    if step_on("mask_artifacts"):
        warn_no_artifact(no_artifact, "were measured")
    # A SKIPPED SECTION FAILS THE RUN. The app runs this stage in process and
    # shows it done on 0, so a run that left sections unmeasured - no tissue
    # mask, or no intensity range to share - used to look complete, with the
    # warnings above scrolled past. What was measured stays measured and
    # logged: nothing is rolled back, and the resume does only what is left.
    # ROIs not segmented inside a measured section are NOT counted here: their
    # section was measured, each has its row in STATUS_CSV, and 06a leaves
    # them out. Printed last, because app/runner.py shows the last line printed
    # as the failure message.
    unmeasured = set(no_tissue_mask) | {u for u, _, _ in no_norm}
    if unmeasured:
        print(f"!! {len(unmeasured)} section(s) NOT MEASURED (no tissue mask, "
              f"or no intensity range - see above): this stage is not "
              f"complete. Fix the cause and run it again; it measures only "
              f"what is left.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
