"""Stage 6a - per-nucleus measurements to a per-ROI dataset. Still blind.

Reads `results/roi_nuclei.csv` and decides three things.

**Where the positivity cut comes from.** Each section's own background discs -
tissue the operator judged to carry no real signal - give a robust upper bound:

    cut = median(background) + k * 1.4826 * MAD(background)

k is the marker's positivity.cut_k (ls_overlay.cut_k), 3 unless the study sets
it. The reagent k check (results/reagent_cut_check.csv) tests k against the
study's no-primary reagent controls; it never changes k by itself.

Per section, because this is a high-baseline marker and the background level
moves from section to section. **The earlier reason given here was wrong and is
corrected:** it claimed the background level "splits the animals into two groups
far apart" and called that a staining batch effect. A later check overturned
that reading - restricted to clip-free sections the two groups were the same,
and the gap was *produced by* clipped pixels pinned at 65,535 dragging the mean up. That is
information loss, not a gain difference. The per-section cut is still the right
choice; the reason is section-to-section variation, not two batches.

Robust rather than a percentile: a percentile would fix the false-positive rate
by construction. With a spread based cut, how many background nuclei land above
it is at least not set by the rule. **But it is not independent, and this text
used to say it was:** the cut is fitted to those same nuclei, so the share above
it (`false_positive_rate`) is IN-SAMPLE - the tail of the distribution the cut
came from. The independent check is the leave-one-disc-out rate
(`loo_false_positive_rate`): each background disc counted against the cut the
section's OTHER background discs give, by the same rule. It needs two discs of
at least CUT_MIN_NUCLEI usable nuclei each and is blank otherwise - and a cut
itself can rest on as few as CUT_MIN_NUCLEI (5) nuclei; `section_bg_nuclei` in
roi_measurements.csv is how many a section's cut was taken from.

**What the background discs then report.** The same detector over tissue called
empty is a false-positive rate, per section and per animal - in-sample and, where
it can be formed, out of sample. It is not a negative control - the primary
antibody is on that tissue - so it measures non-specific binding plus
autofluorescence, not zero.

**Abercrombie.** Sections are 14 um and imaged in one plane, so what is counted
is nuclear PROFILES: a section of thickness T contains a profile of every
nucleus whose centre lies within T + h of it, so profile counts overestimate
nuclei by (T + h)/T (Abercrombie 1946). That holds for every single section,
whether or not its neighbours are counted. N = n * T/(T + h), with h MEASURED
here per region and marker from the segmentation rather than taken from the
7.0 um in config - the factor moves from 0.74 to 0.58 across a plausible range,
and an assumed h would bury that in every density.

**And only where the objects are nuclei.** N = n * T/(T+h) assumes spherical,
randomly positioned objects; a threshold region on a fibre-stained channel is
neither, so a study declaring `nucleus_shaped: false` for a marker gets the raw
count, a factor of 1.0, and a `abercrombie_withheld_reason` saying so in the
row itself rather than in a config a reader would have to go and find. A
roi_nuclei.csv with no such column is read as nuclear, which is what every row
written before 2026-09-08 is. No study declares `nucleus_shaped: false` today,
so nothing in the withheld path has met real data.

**Reagent controls** (no primary, isotype, unstained ...; ls_reagent_controls,
from config, per section x marker) are detected like any section and then kept
out of everything above: no row in the two files below or in
positivity_cuts.csv, and none of their nuclei in h or its fallbacks. They are
reported on their own instead (ls_reagent_report): per control x marker x
region, the rule's call under the control's OWN cut (A), and beside the paired
stained sections, the level ratio and the control scored against each paired
section's own cut (B, empty under study-wide pairing). A background disc is
still not a reagent control.

Writes, all still keyed by animal only:
    results/roi_measurements.csv       one row per placed ROI
    results/detector_specificity.csv   what the background discs found
    results/reagent_controls.csv       the reagent controls, when there are any
    results/roi_corrected.csv          the rate corrected for the paired no_primary
                                       controls' false-positive rate, when one is
                                       measured (ls_reagent_report.corrected_rows)

Run:  python 06a_roi_dataset.py
"""

import sys
import collections
import csv
import importlib.util
import os
import statistics as st
from array import array

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("_g5", os.path.join(_HERE, "05a_roi_geometry.py"))
G5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G5)

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_overlay as LO  # noqa: E402
import ls_regions as RG  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import ls_reagent_report as RR  # noqa: E402
import ls_merge_qc as MQ  # noqa: E402
OUT_ROOT = G5.OUT_ROOT
RESULTS = os.path.join(OUT_ROOT, "results")
NUCLEI_CSV = os.path.join(RESULTS, "roi_nuclei.csv")
MEAS_CSV = os.path.join(RESULTS, "roi_measurements.csv")
SPEC_CSV = os.path.join(RESULTS, "detector_specificity.csv")
#: 06l's per-nucleus shape table. Optional: the merged-nuclei flag uses its
#: solidity when it is there and area alone when it is not.
FEATURES_CSV = os.path.join(RESULTS, "nucleus_features.csv")
#: 05d's ROI area check (warn only). Read when present, to append its verdict
#: to each ROI row; absent, the file this stage writes is the one it always did.
QC_CSV = os.path.join(RESULTS, "qc", "roi_area_qc.csv")
#: The cut each section was counted against, at full precision (repr, so it
#: reads back as the same float). roi_measurements.csv carries it rounded to
#: 0.1 for reading; a nucleus whose median sits on that rounded value may be
#: on either side of the real one, and 06i_detection_overlays.py colours each
#: nucleus by the cut it was counted by. A file of its own rather than a
#: column, so the spreadsheets and R scripts reading roi_measurements.csv see
#: the table they always have.
CUTS_CSV = os.path.join(RESULTS, "positivity_cuts.csv")
CUTS_COLUMNS = ["scene_uid", "marker", "cut"]
#: reagent_control_cuts.csv: a control's own cut and the k it was formed at
#: (positivity.cut_k for the marker when 06a ran), so 06c states the k the
#: report was made with, not one set since. positivity_cuts.csv is unchanged.
RC_CUTS_COLUMNS = CUTS_COLUMNS + ["k"]
#: The same, for reagent-control sections (their own cut), which never enter
#: positivity_cuts.csv. 06i reads both.
RC_CUTS_CSV = os.path.join(RESULTS, "reagent_control_cuts.csv")
#: What 05c recorded about the shape each ROI was measured on (05c's
#: GEOMETRY_CSV), and where this stage lists the sections whose shape has
#: changed since. See check_geometry.
GEOMETRY_CSV = os.path.join(RESULTS, "roi_measured_geometry.csv")
GEOMETRY_CHANGED_CSV = os.path.join(RESULTS, "roi_geometry_changed.csv")
#: 05c's log of the sections it finished (05c's DONE_LOG). A section measured
#: and found empty has no nucleus rows, and this is the only place it shows.
DONE_LOG = os.path.join(RESULTS, "roi_nuclei_sections_done.csv")
#: 05c's record of what happened to each box (05c's STATUS_CSV): whether it
#: was segmented, and the share of its outline that is usable tissue. See
#: load_status.
STATUS_CSV = os.path.join(RESULTS, "roi_box_status.csv")


def load_status(path):
    """{(scene_uid, marker, roi_index): (segmented, fraction, reason)} from
    05c's box status record; {} when there is none.

    `segmented` is False only where 05c says the box was not segmented. Such
    a box wrote no nuclei for the same reason an empty one does, and is not a
    count of zero: the emit loop leaves it out. Blank (a backfilled row) reads
    as segmented, which is what this stage assumed of every box before.

    `fraction` is the share of the outline on the tissue and off the artifact
    mask, or None where 05c could not say. The nuclei dropped above as
    artifact or off_tissue were on the rest of the outline, so the count is
    divided by this share of the area and not by all of it.
    """
    if not os.path.exists(path):
        return {}
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            f = r.get("usable_area_fraction", "")
            out[(r["scene_uid"], r.get("marker", ""), int(r["roi_index"]))] = (
                r.get("segmented") != "0",
                float(f) if f not in ("", None) else None,
                r.get("not_segmented_reason", ""))
    return out


def measured_empty(path, have):
    """(scene_uid, marker) pairs 05c logged done that have no rows in `have`.

    Those are sections 05c measured and found nothing in: it logs them, and
    not one it skipped for want of a shared intensity range or one a crash cut
    off - both of which leave a measured-geometry row too, so that record is
    not proof of a measurement and this log is. `have` is the (uid, marker)
    pairs with rows. No log, or none for a marker, is no such section.
    """
    if not os.path.exists(path):
        return set()
    with open(path, newline="", encoding="utf-8") as fh:
        logged = {(r[1], r[0]) for r in csv.reader(fh)
                  if len(r) >= 2 and r[1] != "*"}
    return logged - set(have)

T_UM = CONFIG["section_thickness_um"]
#: The false-positive rate the k check holds the cut to (positivity.fp_target).
FP_TARGET = float((CONFIG.get("positivity") or {}).get("fp_target", 0.01))
#: ...and the fewest nuclei it gives a rate from (positivity.fp_min_nuclei).
FP_MIN_NUCLEI = int((CONFIG.get("positivity") or {}).get("fp_min_nuclei",
                                                          RR.FP_MIN_NUCLEI))
AB = CONFIG["detection"].get("abercrombie", {})
AB_ON = bool(AB.get("enabled"))
BASE_PX_UM = CONFIG["pixel_size_um"]
#: The merged-nuclei flag (qc.merge.*), warn only: two trailing columns.
_MERGE = (CONFIG.get("qc") or {}).get("merge") or {}
MERGE_ENABLED = bool(_MERGE.get("enabled", True))
MERGE_AREA_FACTOR = float(_MERGE.get("area_factor", 2.0))
MERGE_SOLIDITY_MIN = float(_MERGE.get("solidity_min", 0.85))
MERGE_FRAC_FLAG = float(_MERGE.get("frac_flag", 0.15))

# The intensity a nucleus is judged on. The median over its own pixels, so one
# bright speck inside a nucleus cannot carry it over the line.
STAT = "marker_median"


#: The cut's arithmetic and the reading of `nucleus_shaped` live in ls_overlay,
#: which 05c draws its crops by: one rule for what is counted and what is drawn.
mad = LO.mad
reads_nucleus_shaped = LO.reads_nucleus_shaped


def abercrombie_reason(segmented_on, nucleus_shaped, enabled=True):
    """Why the correction is withheld, or "" when it applies.

    A string rather than a boolean, because the output has to say WHY. A reader
    six months from now finds a density that is not corrected and needs to know
    whether that was a decision or an omission.

    `enabled` is the study's own switch, and it is here so that a blank cell
    means one thing only: the correction was applied. Otherwise a study with
    `detection.abercrombie.enabled: false` would emit factor 1.0 beside an
    empty reason, which reads as "corrected, and the factor happened to be 1".
    """
    if not enabled:
        return ("detection.abercrombie.enabled is false for this study, so no "
                "count is corrected; the densities here are of nuclear "
                "profiles, not of nuclei")
    if nucleus_shaped:
        return ""
    return (f"objects segmented on {segmented_on} are not nucleus-shaped; "
            f"Abercrombie assumes spherical, randomly positioned objects and "
            f"does not hold for them, so counts here are raw")


def denominator_reason(own, segmented_on):
    """Why a marker's fraction and total cell density are withheld, or "".

    Blank means a denominator exists: the objects are nuclei found on the
    counterstain, and `n_nuclei` is a count of all cells that was never decided
    by the marker. NOT blank means the objects were found on the marker's own
    channel, so `n_nuclei` is "objects the marker lit up" - the numerator's own
    population - and a fraction of it, or a "cell density" built from it, would
    be a number that reads as a statement about cells and is not one.

    The positive count and the positive density are NOT withheld: those are
    what such a marker can honestly say. A string rather than a boolean for the
    reason denominator_reason's sibling gives - the output has to say why.
    """
    if not own:
        return ""
    return (f"objects segmented on {segmented_on} itself; with no nuclear "
            f"counterstain there is no count of all cells, so the fraction "
            f"positive and the total cell density are withheld")


def abercrombie_factor(h, apply=True):
    """T/(T+h), or 1.0 when the correction does not apply.

    1.0 rather than blank so that the corrected column is always a number and
    always comparable; the withheld_reason column is what says it was not
    corrected. A blank would make every consumer handle a missing value, and
    the ones that forgot would silently drop the row.
    """
    if not apply or not h:
        return 1.0
    return T_UM / (T_UM + float(h))


def roi_area_um2(b):
    """The area of the ROI on the slide, in um^2, as 05a measured it.

    `area_um2` is the answer for either shape - pi*a*b for a disc, the shoelace
    over the mapped vertices for a drawn region - and is preferred wherever it
    is present. Falling back to the two semi-axes keeps a roi_boxes file written
    before 05a computed the area readable; a POLYGON has no semi-axes and leaves
    those columns blank, so the fallback is for old disc files only.

    Never pi*r^2 in canonical pixels either way: the map is not a similarity."""
    a = b.get("area_um2", "")
    if a not in ("", None):
        return float(a)
    return np.pi * float(b["axis_a_um"]) * float(b["axis_b_um"])


def split_by_marker(boxes):
    """One section's boxes, split per marker, each group keeping its own order.

    THE JOIN KEY IS (scene_uid, marker, roi_index), NOT (scene_uid, roi_index).
    05c_detect_rois numbers `roi_index` within THAT MARKER'S OWN box file,
    from 1, and 05a.all_boxes() concatenates every marker's file. Under
    `paired` the uids are disjoint - all_boxes() proves it - so a section has
    exactly one group here and this returns the same list in the same order:
    the join is byte-for-byte what it was.

    Under `multiplex` the markers ARE one scan of one section, so all_boxes()
    hands over both markers' boxes for the SAME uid and they interleave. A
    section with 2 discs per marker gets positions 1..4, while `roi_index` only
    ever runs 1..2 - so without this split the second marker's discs would be
    unreachable and its nuclei would be pooled onto the first marker's. That
    is the silent, plausible, wrong number the `paired` uid guard exists to
    prevent, and relaxing that guard for `multiplex` moved the problem here.
    """
    out = {}
    for b in boxes:
        out.setdefault(b.get("marker", ""), []).append(b)
    return out


def check_join(nuc, box_by):
    """The nucleus-to-disc join is POSITIONAL. Check it before trusting it.

    A nucleus names its disc by `roi_index`, the row position of that disc in
    roi_boxes_<marker>.csv for its section, and the emit loop in main()
    enumerates the same list in the same order. 05a rewrites that file from
    the newest curator export, so a disc inserted or removed on a section after
    05c ran shifts every later index on it: the background disc's nuclei would
    be summed under an ROI, with a count and a density that look fine. The
    nuclei rows also carry roi_kind and region, so for every (section, marker,
    index) the box at that position must agree on both - a mismatch means the
    boxes changed under the measurements.

    The MARKER is part of that key, and has to be: see split_by_marker. A
    nucleus whose marker has no boxes on its section is fatal for the same
    reason a shifted index is - the emit loop would otherwise report zero
    nuclei for that marker while its nuclei were counted under another's disc.

    Sections present in the nuclei but absent from every box file are the
    other case: a stale row, or a box file regenerated without them. Those are
    skipped by the emit loop already; they are returned and reported, not
    fatal.
    """
    seen, bad, orphan = set(), {}, set()
    split = {u: split_by_marker(bs) for u, bs in box_by.items()}
    for r in nuc:
        uid = r["scene_uid"]
        mk = r.get("marker", "")
        key = (uid, mk, r["roi_index"])
        if key in seen:
            continue
        seen.add(key)
        groups = split.get(uid)
        if not groups:
            orphan.add(uid)
            continue
        boxes = groups.get(mk)
        if not boxes:
            bad.setdefault(uid, f"nuclei for marker {mk!r} but this section's "
                                f"boxes are {sorted(groups)}")
            continue
        i = int(r["roi_index"])
        if not 1 <= i <= len(boxes):
            bad.setdefault(uid, f"roi_index {i} but only {len(boxes)} boxes"
                                f" for {mk}")
            continue
        b = boxes[i - 1]
        if b["roi_kind"] != r["roi_kind"] or b["region"] != r["region"]:
            bad.setdefault(uid, f"roi_index {i}: nuclei say {r['roi_kind']}/"
                                f"{r['region']}, box is {b['roi_kind']}/{b['region']}")
    if orphan:
        print(f"  !! {len(orphan)} sections in roi_nuclei.csv have no boxes in any "
              f"roi_boxes_<marker>.csv and are skipped: {sorted(orphan)[:8]}")
    if bad:
        lines = "\n".join(f"    {u}  {why}" for u, why in sorted(bad.items()))
        raise SystemExit(
            f"!! roi_boxes disagree with roi_nuclei.csv on {len(bad)} sections:\n"
            f"{lines}\n"
            f"  The boxes were regenerated after detection, so the positional "
            f"join is shifted. Either restore the roi_boxes file the nuclei "
            f"were measured against, or re-run 05c_detect_rois.py --force for "
            f"those sections.")
    return orphan


def _same_value(a, b):
    """Whether two CSV cells hold the same value: as numbers where both are,
    so "128" and "128.0" agree, and as text otherwise (region, sec_poly)."""
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return (a or "") == (b or "")


def check_geometry(nuc, box_by, recorded, report_path):
    """The shape each ROI was measured on must still be the shape it has.

    check_join() proves every index still names a disc of the same kind and
    region. It cannot see a disc that was MOVED: dragged, resized, a polygon
    redrawn, then re-exported. 05a rewrites roi_boxes from that export, 05c's
    resume skips the section because it already has rows, and the emit loop
    then divided the nuclei counted in the old shape by the area of the new
    one - a plausible density, from two different discs.

    `recorded` is 05c's GEOMETRY_CSV: per (section, marker, roi_index), the box
    columns membership and area depend on, as 05c read them. Any of those that
    differs now, or a different number of ROIs, is FATAL for the section, as a
    shifted join is - the count has to be measured again on the shape it will
    be divided by. The sections are written to `report_path` as well as named,
    because the fix is per section and the list can be long.

    A section with nuclei and NO record was measured before 05c kept one. That
    cannot be checked either way, so it is returned and reported, not fatal:
    refusing would make every existing dataset unusable until re-detected.
    """
    rec, fields = {}, []
    if recorded:
        fields = [c for c in recorded[0]
                  if c not in ("scene_uid", "marker", "roi_index")]
        for r in recorded:
            rec.setdefault((r["scene_uid"], r["marker"]), {})[
                int(r["roi_index"])] = r
    split = {u: split_by_marker(bs) for u, bs in box_by.items()}
    changed, unverified = {}, set()
    for uid, mk in sorted({(r["scene_uid"], r.get("marker", "")) for r in nuc}):
        boxes = split.get(uid, {}).get(mk)
        if not boxes:
            continue                    # check_join's case, reported there
        then = rec.get((uid, mk))
        if not then:
            unverified.add(uid)
            continue
        if len(then) != len(boxes):
            changed[(uid, mk)] = (f"measured on {len(then)} ROIs, the boxes "
                                  f"now have {len(boxes)}")
            continue
        for i, b in enumerate(boxes, 1):
            old = then.get(i, {})
            # Compared under the name 05c recorded, not a region group's
            # pooled one (main), which is a renaming, not a moved disc.
            if "atlas_region" in b:
                b = dict(b, region=b["atlas_region"])
            diff = [f for f in fields
                    if not _same_value(old.get(f, ""), b.get(f, ""))]
            if diff:
                changed[(uid, mk)] = f"roi_index {i}: " + ", ".join(
                    f"{f} {old.get(f, '')!r} -> {b.get(f, '')!r}" for f in diff)
                break
    if unverified:
        print(f"  !! {len(unverified)} sections were measured before 05c "
              f"recorded ROI geometry, so a disc moved since detection cannot "
              f"be caught on them: {sorted(unverified)[:8]}")
    if not changed:
        # A list from an earlier refusal must not outlive the problem it named.
        if os.path.exists(report_path):
            os.remove(report_path)
        return unverified
    IO.atomic_write_csv(report_path,
                        [{"scene_uid": u, "marker": m, "reason": why}
                         for (u, m), why in sorted(changed.items())],
                        ["scene_uid", "marker", "reason"])
    shown = sorted(changed.items())[:10]
    lines = "\n".join(f"    {u} [{m}]  {why}" for (u, m), why in shown)
    if len(changed) > len(shown):
        lines += f"\n    ... and {len(changed) - len(shown)} more"
    redo = " and ".join(f"05c_detect_rois.py --marker {m} --force"
                        for m in sorted({m for _, m in changed}))
    raise SystemExit(
        f"!! {len(changed)} sections have ROIs whose shape changed after "
        f"their nuclei were counted:\n{lines}\n"
        f"  Their counts belong to the old shapes and the areas to the new "
        f"ones, so no density from them is right. All of them are listed in "
        f"{report_path}. Re-measure them on the current shapes ({redo}), or "
        f"restore the curator export they were measured with and re-run "
        f"05a_roi_geometry.py.")


class _Disc:
    """One disc's nuclei, as the few numbers the emit loop reads off them.

    roi_nuclei.csv used to be read whole, a dict per nucleus with eight more
    keys added - about 2 KB a row, several GB once PCNA's ~5 million rows are
    in the file. Every decision here is per section, per disc or per (marker,
    region), so this keeps, per disc, the intensity, diameter, censored and
    own-channel flag of each nucleus in compact arrays (the medians need the
    values themselves, not a running sum), and the provenance answers the emit
    loop takes off a disc's rows. A nucleus costs ~18 bytes here, not ~2 KB.

    The stream keeps file order, so every "first row that says X" below is
    the same row the old list gave, and every mean and median is taken over
    the same values: statistics.mean sums exactly and median sorts, so
    neither depends on the order the values arrive in.

    `kind` and `region` are the first row's. They are the disc's own - 05c
    writes them off the box - and check_join() has checked them against it.
    """
    __slots__ = ("kind", "region", "v", "d", "cen", "own", "shaped",
                 "segon_unshaped", "segon_own", "area", "nid")

    def __init__(self, kind, region):
        self.kind, self.region = kind, region
        self.v, self.d = array("d"), array("d")
        self.area, self.nid = array("d"), []    # for the merged-nuclei flag
        self.cen, self.own = bytearray(), bytearray()
        self.shaped = True              # all(nucleus_shaped) over the rows
        self.segon_unshaped = None      # segmented_on of the first unshaped row
        self.segon_own = None           # ...and of the first own-channel row


def leave_one_disc_out(discs, k=LO.CUT_K):
    """(false positives, nuclei) counted out of sample, or None.

    `discs` is one section's background discs for one marker (a _Disc each,
    or None for a disc with no kept nuclei). The section's cut is fitted to
    its own background nuclei, so how many of THOSE land above it describes
    the tail of the distribution the cut came from - an in-sample number. This
    is the independent one: each disc in turn is left out, the cut is formed
    from the usable values of every OTHER disc by the same rule
    (ls_overlay.section_cut), and the left-out disc's nuclei are counted
    against it with the same positivity rule the in-sample rate uses. Summed
    over discs. `k` is the marker's multiplier (ls_overlay.cut_k), the one the
    section's own cut is formed at.

    "Usable" is what the cut is taken from - kept and not censored. A
    censored nucleus is still positive by LO.is_positive and still a nucleus,
    so it is in the left-out disc's numerator and denominator exactly as it is
    in the in-sample rate.

    A disc is left out only when it holds CUT_MIN_NUCLEI usable values of its
    own, and the rate needs two such discs, so that every disc left out is
    counted against a cut that includes at least one disc which could have
    given a cut on its own - not one stitched together from slivers. A
    thinner disc still feeds the cuts the others are counted
    against - its values are as usable there as in the in-sample cut.

    The counting itself is ls_overlay.leave_one_disc_out, which the reagent
    k check (ls_reagent_report.cut_check_rows) counts stained discs by too.
    """
    return LO.leave_one_disc_out(
        [list(zip(d.v, d.cen)) if d else None for d in discs], k)


#: Why a confirmed reagent control has no measurement for a marker yet.
WHY_NO_BOXES = ("05a has placed no ROIs on it for this marker - curate it in the ROI "
                "curator (04l) and run 05a; a section excluded in stage 04, or held out "
                "of the analysis set by 04j, gets none")
WHY_NOT_DETECTED = ("it has ROIs but 05c has not measured it - run 05c, which measures "
                    "negative reagent controls first")


def reagent_report(lookup, rc_nuc, rc_bg, areas, by_idx, cuts, measured,
                   factors=None, stained_areas=None, boxed=None):
    """results/reagent_controls.csv's rows (ls_reagent_report.report_rows).

    Each measured control's own cut is taken from its own background discs by
    the same rule as every section's (ls_overlay.section_cut); the stained
    sections' cuts are the ones this stage counted by. The stained nuclei are
    streamed off by_idx, only for the sections a control is paired with.

    A confirmed control with nothing measured for a marker - no 05a boxes, or
    not detected yet - still gets a row, every measure blank, its note saying
    why (ls_reagent_report.not_measured_rows): it never just disappears.

    `boxed`: {(scene_uid, marker)} 05a placed boxes on; the default pairing
    tiers consider only those (ls_reagent_report.pairing_for).

    Returns (rows, {(uid, marker): own cut}) - the cuts for
    reagent_control_cuts.csv, never positivity_cuts.csv.
    """
    todo = sorted(k for k in lookup if k in measured)
    missing = sorted((k for k in lookup if k not in measured),
                     key=lambda k: RR.row_order({"scene_uid": k[0], "marker": k[1], "region": ""}))
    if not todo and not missing:
        return [], {}
    scene_rows = RR.study_rows(CONFIG)
    pairing = {k: RR.pairing_for(k[0], k[1], lookup, scene_rows, CONFIG, boxed)
               for k in todo}
    files = {}
    for r in scene_rows:
        files.setdefault(r["scene_uid"], os.path.basename(
            str(r.get("file", "")).replace("\\", "/")))
    late = RR.not_measured_rows(
        missing, lookup, files,
        {k: (WHY_NOT_DETECTED if boxed and k in boxed else WHY_NO_BOXES)
         for k in missing})
    if not todo:
        return late, {}
    meta = {k: {"file": files.get(k[0], ""), "kind": lookup[k].get("kind", "")}
            for k in todo}
    own_cuts = {}
    for k, bg in rc_bg.items():
        c = LO.section_cut(bg, LO.cut_k(CONFIG, k[1]))
        if c is not None:
            own_cuts[k] = c
    needed = {(s, m) for (_u, m), (_kind, us) in pairing.items() for s in us}

    def stained():
        for (uid, mk, _i), disc in by_idx.items():
            if disc.kind != "roi" or (uid, mk) not in needed:
                continue
            for v, c, o in zip(disc.v, disc.cen, disc.own):
                yield {"scene_uid": uid, "marker": mk, "region": disc.region,
                       "roi_kind": "roi", "marker_median": v, "censored": c,
                       "own": o}

    rows = RR.report_rows(rc_nuc, stained(), {**cuts, **own_cuts}, pairing,
                          meta=meta, areas={k: v for k, v in areas.items()
                                            if (k[0], k[1]) in pairing},
                          factors=factors or {},
                          stained_areas={k: v for k, v in (stained_areas or {}).items()
                                         if (k[0], k[1]) in needed})
    rows = sorted(rows + late, key=RR.row_order)
    return rows, {k: c for k, c in own_cuts.items() if k in pairing}


def corrected_report(lookup, rc_nuc, rc_cuts, rows, st_areas, st_pab, rc_areas,
                     measured, boxed=None, rc_factors=None):
    """results/roi_corrected.csv's rows (ls_reagent_report.corrected_rows), or
    [] when no no_primary reagent control is measured.

    The stained side is pooled from the rows roi_measurements.csv is written
    from (ROI discs only), per (section, marker, region): their n_nuclei and
    n_positive, blank when any disc had no cut; the usable ROI area (st_areas)
    and sum(n_positive x that row's Abercrombie factor) over the rows
    (st_pab), so pos_ab / area is the pooled positive_density_per_mm2.
    Nothing is added to those rows. A control's density uses the factor the
    report gives it (rc_factors). Each stained section's controls are the report's
    pairing tiers from the stained side (ls_reagent_report.controls_for:
    operator, same file, same animal; never study-wide), each counted against
    its own cut (rc_cuts).
    """
    np_keys = sorted(k for k in lookup
                     if k in measured and (lookup[k] or {}).get("kind") == "no_primary")
    if not np_keys:
        return []
    scene_rows = RR.study_rows(CONFIG)
    np_lookup = {k: lookup[k] for k in np_keys}
    stained = {}
    for r in rows:
        if r["roi_kind"] != "roi":
            continue
        key = (r["scene_uid"], r["marker"], r["region"])
        s = stained.setdefault(key, {"n": 0, "pos": 0, "own": False,
                                     "area": st_areas.get(key, 0.0),
                                     "pos_ab": st_pab.get(key, 0.0)})
        s["n"] += r["n_nuclei"]
        s["pos"] = "" if (s["pos"] == "" or r["n_positive"] == "") else s["pos"] + r["n_positive"]
        s["own"] = s["own"] or bool(r["denominator_withheld_reason"])
    # Every confirmed control stays in the lookup, so pairing_for never takes
    # one for a stained section. The operator's pin is looked for over all of
    # them: a section pinned to a control not measured yet is blank, saying
    # so (RR.PAIRED_UNMEASURED), never corrected by a fallback tier instead.
    # The default tiers see a no_primary control not measured yet as a
    # control with nothing to give (`unmeasured` is not no_primary), so a
    # measured one further out still corrects the section, as before.
    unmeasured = {k: dict(v or {}, kind="unmeasured") for k, v in lookup.items()
                  if k not in np_lookup and (v or {}).get("kind") == "no_primary"}
    default_lookup = {**lookup, **unmeasured}
    cache, cache_d, sets = {}, {}, {}
    for u, m in {(k[0], k[1]) for k in stained}:
        tier, got = RR.controls_for(u, m, lookup, scene_rows, CONFIG, boxed, cache)
        if tier == "operator":
            done = [c for c in got if (c, m) in np_lookup]
            sets[(u, m)] = ("operator", done) if done else (RR.PAIRED_UNMEASURED, got)
        else:
            sets[(u, m)] = RR.controls_for(u, m, default_lookup, scene_rows, CONFIG,
                                           boxed, cache_d)
    return RR.corrected_rows(stained, rc_nuc, rc_cuts, sets, fp_min_nuclei=FP_MIN_NUCLEI,
                             control_areas={k: v for k, v in rc_areas.items()
                                            if (k[0], k[1]) in np_lookup},
                             control_factors=rc_factors or {})


def cut_check_controls(lookup, rc_nuc, rc_bg):
    """The k check's controls: {(uid, marker): {"bg", "roi", "own", "kind"}}
    for every measured no_primary control. `bg` is its usable background
    values (rc_bg), `roi` its ROI nuclei as (median, censored). isotype,
    preadsorbed and unstained controls are never used here."""
    out = {}
    for r in rc_nuc:
        key = (r["scene_uid"], r["marker"])
        if (lookup.get(key) or {}).get("kind") != "no_primary":
            continue
        c = out.setdefault(key, {"bg": list(rc_bg.get(key, ())), "roi": [],
                                 "own": False, "kind": "no_primary"})
        if r["roi_kind"] == "roi":
            c["roi"].append((r["marker_median"], r["censored"]))
            c["own"] = c["own"] or bool(r["own"])
    return out


def cut_check_lines(rows, st_discs, lookup, rc_nuc, rc_bg):
    """Two lines per marker: the suggested k, and whether the stained
    sections' disc rate agrees with the controls' at the k in force (checked
    at that k itself when it is not on the grid)."""
    out = []
    for mk in sorted({r["marker"] for r in rows}):
        m = [r for r in rows if r["marker"] == mk]
        sug = [r for r in m if r["suggested"] == 1]
        if sug:
            r = sug[0]
            out.append(f"[{mk}] suggested k {r['k']}: control false-positive rate "
                       f"{r['control_fp'] * 100:.1f}% (95% {r['control_fp_lo'] * 100:.1f}-"
                       f"{r['control_fp_hi'] * 100:.1f}%) on {r['n_control_nuclei']} "
                       f"nuclei of {r['n_control_sections']} control section(s); "
                       f"never applied by itself (positivity.cut_k)")
        elif RR.NO_K_MEETS in m[0]["note"]:
            out.append(f"[{mk}] {RR.NO_K_MEETS} ({FP_TARGET:g}): the control rate is "
                       f"{m[-1]['control_fp'] * 100:.1f}% even at k {m[-1]['k']}")
        else:
            out.append(f"[{mk}] no suggested k: {m[0]['note']}")
        k = LO.cut_k(CONFIG, mk)
        here = [r for r in m if r["k"] == k]
        if not here:
            here = [r for r in RR.cut_check_rows(
                cut_check_controls(lookup, rc_nuc, rc_bg),
                {key: d for key, d in st_discs.items() if key[1] == mk},
                FP_TARGET, ks=(k,), fp_min_nuclei=FP_MIN_NUCLEI) if r["marker"] == mk]
        said = RR.agreement(here[0]) if here else None
        if said:
            r = here[0]
            out.append(f"[{mk}] at the k in force ({k}): {said} (discs "
                       f"{r['disc_fp'] * 100:.1f}% vs controls "
                       f"{r['control_fp_lo'] * 100:.1f}-{r['control_fp_hi'] * 100:.1f}%)")
        else:
            out.append(f"[{mk}] at the k in force ({k}): cannot compare - no disc rate "
                       f"or no control rate")
    return out


def load_area_qc(path):
    """{(scene_uid, marker, roi_index): 05d row}, or None when 05d has not run.

    Keyed as this stage numbers its rows. Each row carries the area 05d judged,
    so a row that no longer matches its box (05a placed again since 05d ran)
    can be told from a current one and left off rather than pinned on the
    wrong outline.
    """
    if not os.path.exists(path):
        return None
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                out[(r["scene_uid"], r.get("marker", ""), int(r["roi_index"]))] = r
            except (KeyError, ValueError):
                continue
    return out


def area_qc_columns(qc, uid, mk, i, region, outline):
    """The three qc_* values for one row: blank unless 05d judged this outline."""
    r = qc.get((uid, mk, i)) if qc else None
    blank = {"qc_area_flag": "", "qc_area_ratio": "", "qc_lr_flag": ""}
    if r is None:
        return blank
    try:
        judged = float(r.get("area_um2") or "nan")
    except ValueError:
        return blank
    if not (abs(judged - outline) <= 0.15 + 1e-6 * abs(outline)):
        return blank
    return {"qc_area_flag": r.get("flag", ""), "qc_area_ratio": r.get("ratio", ""),
            "qc_lr_flag": r.get("lr_flag", "")}


def main(argv=None):
    # argv is accepted and ignored: this stage has no flags, and taking it
    # lets 06e call every stage the same way instead of branching on a label.
    del argv
    if not os.path.exists(NUCLEI_CSV):
        print(f"no {NUCLEI_CSV} - run 05c_detect_rois.py first")
        return 1
    box_by = {}
    # EVERY marker's boxes. roi_nuclei.csv holds both once the PCNA pass has
    # run, and the cut is per section and h is per (marker, region), so one
    # run covers both without pooling anything across them.
    # REGION GROUPS (ls_regions): a study that pools the salmon tuberal
    # nuclei as TN reports them as TN, whatever name they were curated under -
    # one of the four (before the switch, or with it off) or TN itself. Applied
    # here and to every nucleus row below, the same way, so the positional join
    # still compares like with like, and h, areas and counts pool per region.
    # The name as curated is kept in `atlas_region`.
    pool = RG.active(CONFIG)
    area_qc = load_area_qc(QC_CSV)
    for b in G5.all_boxes():
        b["atlas_region"] = b["region"]
        b["region"] = RG.pooled_name(b["region"], pool)
        box_by.setdefault(b["scene_uid"], []).append(b)

    # ONE STREAMING PASS over the nuclei, building every index at once.
    #
    # This used to re-scan the whole table for each of three things: the cut
    # filtered all of it per section, h did the same per (marker, region), and
    # by_idx did it once more per section. At 883,078 nuclei that is hundreds of
    # millions of comparisons. 06c_excel_dataset.py already hit exactly this and
    # records what it cost - a rebuild that ran long enough to be killed
    # part-written, leaving an xlsx openpyxl could not reopen. PCNA is roughly
    # six times this file, so the shape matters more than the current runtime.
    #
    # And it is a STREAM: no row outlives its own iteration. What is kept is
    # per disc (see _Disc) and per section, so the table never sits in memory
    # as rows - which it did, a dict each, until PCNA made that several GB.
    #
    # Artifact pixels are not tissue and leave the analysis entirely. Censored
    # ones are RIGHT-censored - value lost, but at least the ceiling - so they
    # stay in the count and are excluded only from the intensity statistics.
    # Reversing those two would bias positive rates down in exactly the
    # brightest-staining animals.
    #
    # `off_tissue` joins the artifact side, for the same reason and more
    # bluntly: the nucleus is not on the section at all. 05c accepted a nucleus
    # on disc membership alone, so a disc overhanging the silhouette - or, in
    # one case, sitting 2.6 mm off the scanned scene entirely - contributed
    # objects found on glass. Those are worst in a BACKGROUND disc, where they
    # enter median + k*1.4826*MAD and drag the positivity cut down, making a
    # section look more positive than it is.
    n_all = n_art = n_off = n_kept = 0
    # Every section 05c MEASURED, taken before the drop: one whose nuclei were
    # all on an artifact or off the tissue was still looked at, and its discs
    # are a count of 0, not missing.
    uids = set()
    # The first row of each (section, marker, roi_index), every row included:
    # all that check_join() and check_geometry() read, since both look at one
    # row per disc and skip the rest. One row per disc, not per nucleus.
    firsts = {}
    # (uid, marker, roi_index) -> that disc's kept nuclei. roi_index is what
    # ties a nucleus to the disc it was found in - 05c numbers the discs in the
    # order roi_boxes_<marker>.csv lists them for a section, WITHIN THAT
    # MARKER, and the emit loop below enumerates the same per-marker list in
    # the same order. The marker is in the key because it is in 05c's
    # numbering; see split_by_marker.
    by_idx = {}
    # (uid, marker) -> background values. PER MARKER: under `multiplex` both
    # markers' background discs sit on the one scene_uid, and pooling them put
    # one antibody's background into the other's cut (see the cut below).
    bg_by = collections.defaultdict(lambda: array("d"))
    # (marker, region) -> diameters
    diam_by = collections.defaultdict(lambda: array("d"))
    d_by_marker = collections.defaultdict(lambda: array("d"))
    # marker -> areas of its nucleus-shaped, uncensored, kept nuclei: the
    # median the merged-nuclei flag compares each detection to.
    area_by = collections.defaultdict(lambda: array("d"))
    uids_by_marker = collections.defaultdict(set)   # kept nuclei's sections
    # marker -> (segmented_on, nucleus_shaped), for a disc that has no nuclei
    # of its own to read it off. Not-nucleus-shaped wins over nucleus-shaped:
    # one config cannot produce both for one marker, and if a file somehow
    # carries both the correction is the thing to withhold, not to apply.
    shape_by = {}
    own_by = {}                                # marker -> segmented on itself
    # REAGENT CONTROLS, per (section, marker), from config over the manifest
    # (ls_reagent_controls; never a file name or the manifest's display column).
    # Their nuclei go here and nowhere else: not to by_idx, bg_by, diam_by,
    # d_by_marker or uids_by_marker, so a control never reaches
    # roi_measurements.csv, detector_specificity.csv, positivity_cuts.csv, h or
    # the Abercrombie fallbacks. They stay in `firsts` and `uids`, so the join
    # and geometry checks still cover them. Under `multiplex` a scene that is a
    # control for one marker is stained for the others, and those rows stay.
    rc_lookup = RR.study_lookup(CONFIG)
    rc_nuc = []                                 # the controls' kept nuclei
    rc_bg = collections.defaultdict(lambda: array("d"))
    with open(NUCLEI_CSV, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            n_all += 1
            if pool:
                r["region"] = RG.pooled_name(r["region"], pool)
            uid = r["scene_uid"]
            uids.add(uid)
            firsts.setdefault((uid, r.get("marker", ""), r["roi_index"]), r)
            v = float(r[STAT])
            cen = r["censored"] == "1"
            art = r["artifact"] == "1"
            # .get, because a roi_nuclei.csv written before 2026-09-02 has no
            # such column. Absent reads as False, which reproduces the old
            # behaviour exactly rather than silently reinterpreting an old
            # file - run 06g_flag_off_tissue.py to backfill it.
            off = r.get("off_tissue") == "1"
            d = float(r["equiv_diam_um"])
            if art:
                n_art += 1
                continue
            if off:
                n_off += 1
                continue
            n_kept += 1
            mk = r["marker"]
            # What KIND of object this row is, which decides whether
            # Abercrombie applies to it. Read off the row rather than
            # re-derived from config, because a dataset outlives the config
            # that made it. Absent means nuclear - see reads_nucleus_shaped.
            shaped = reads_nucleus_shaped(r.get("nucleus_shaped"))
            segon = r.get("segmented_on") or "the nuclear channel"
            # NUCLEI found on the marker's own channel (PCNA with no usable
            # DAPI). Read off the row, like the shape: a nuclear-route row says
            # "nuclear" (or the counterstain's name), never the marker's, and
            # an old file with no column is False. Nucleus-shaped only: a fibre
            # or plaque marker is also segmented on itself, but its objects are
            # regions, not a cell population, and what 06a does for those - raw
            # counts, with the Abercrombie reason saying so - is older than this
            # and unchanged.
            own = (bool(r.get("segmented_on"))
                   and r["segmented_on"] == mk and shaped)
            if RC.is_control(rc_lookup, uid, mk):
                rc_nuc.append({"scene_uid": uid, "marker": mk,
                               "region": r["region"], "roi_kind": r["roi_kind"],
                               "marker_median": v, "censored": cen, "own": own})
                if r["roi_kind"] == "background" and not cen:
                    rc_bg[(uid, mk)].append(v)
                continue
            key = (uid, mk, int(r["roi_index"]))
            disc = by_idx.get(key)
            if disc is None:
                disc = by_idx[key] = _Disc(r["roi_kind"], r["region"])
            disc.v.append(v)
            disc.d.append(d)
            disc.cen.append(cen)
            try:
                a_um2 = float(r["area_um2"])
            except (KeyError, TypeError, ValueError):
                a_um2 = float("nan")
            disc.area.append(a_um2)
            disc.nid.append(r.get("nucleus_id", ""))
            if shaped and not cen and a_um2 == a_um2:
                area_by[mk].append(a_um2)
            disc.own.append(own)
            if not shaped:
                disc.shaped = False
                if disc.segon_unshaped is None:
                    disc.segon_unshaped = segon
            if own and disc.segon_own is None:
                disc.segon_own = segon
            d_by_marker[mk].append(d)
            uids_by_marker[mk].add(uid)
            seen = shape_by.get(mk)
            if seen is None or (seen[1] and not shaped):
                shape_by[mk] = (segon, shaped)
            own_by[mk] = own_by.get(mk, False) or own
            if r["roi_kind"] == "background":
                if not cen:
                    bg_by[(uid, mk)].append(v)
            elif not own:
                diam_by[(mk, r["region"])].append(d)

    # Measured and found empty: discs with a count of 0, like the sections
    # above whose every nucleus was dropped. Only where it still has boxes -
    # the emit loop has nothing to write for one that has none - and checked
    # against the geometry it was measured on like any other: 0 counted on
    # the old shape of a moved disc is not 0 on the new one.
    empty = {(u, m) for u, m in measured_empty(
                 DONE_LOG, {(k[0], k[1]) for k in firsts})
             if u in box_by}
    uids |= {u for u, _ in empty}
    # MEASURED IS PER MARKER. Under `multiplex` every marker's boxes share the
    # section's uid, so a uid in `uids` says only that SOME marker was looked
    # at there. A marker 05c has not run on it yet has no rows and no log
    # entry, and must stay absent as an unmeasured section does - not report
    # zeros, which read as "looked and found none". Under `paired` a section
    # has one marker and this is the uid test above unchanged.
    measured = {(k[0], k[1]) for k in firsts} | empty
    print(f"{n_all} nuclei over {len(uids)} sections"
          + (f" ({len(empty)} measured with none found)" if empty else ""))
    check_join(firsts.values(), box_by)
    check_geometry(list(firsts.values())
                   + [{"scene_uid": u, "marker": m} for u, m in sorted(empty)],
                   box_by,
                   G5.load_csv(GEOMETRY_CSV) if os.path.exists(GEOMETRY_CSV)
                   else None,
                   GEOMETRY_CHANGED_CSV)
    del firsts
    print(f"  dropped {n_art} on an artifact, {n_off} off the tissue "
          f"-> {n_kept} nuclei quantified")

    # ---- the per-section cut, from that section's own background discs
    # (ls_overlay.section_cut: median + k * 1.4826 * MAD, none under 5 values;
    # k is the marker's positivity.cut_k, 3.0 when the study sets none.)
    #
    # PER (SECTION, MARKER). Under `paired` a section has one marker and this
    # is the per-section cut unchanged. Under `multiplex` both markers share
    # the section's uid, and a cut keyed by uid alone pooled their background
    # nuclei: with one marker's background near 100 and the other's near
    # 5,000 the pooled cut came out above 13,000 and called nuclei of BOTH
    # markers negative - a complete, plausible, wrong dataset. A cut is a
    # property of one antibody's background on one section, never of two.
    cuts, bgstat = {}, {}
    for key, bg in bg_by.items():
        got = LO.background_stats(bg)
        if got is None:
            continue
        cuts[key] = LO.section_cut(bg, LO.cut_k(CONFIG, key[1]))
        bgstat[key] = got

    # ---- h for Abercrombie, measured per region and marker
    #
    # For a marker segmented on its OWN channel the objects are not "all the
    # nuclei": StarDist on a marker also outlines dim, unspecific blobs, and
    # Abercrombie's h is the size of the thing being COUNTED. So h comes from
    # the objects that are counted as positive - above their section's cut, or
    # censored - in real ROIs. A section with no cut contributes nothing: its
    # objects are not counted either.
    pos_by_marker = collections.defaultdict(lambda: array("d"))
    for (uid, mk, _), disc in by_idx.items():
        if disc.kind == "background" or (uid, mk) not in cuts:
            continue
        cut = cuts[(uid, mk)]
        for v, d, c, o in zip(disc.v, disc.d, disc.cen, disc.own):
            if o and LO.is_positive(v, c, cut):
                diam_by[(mk, disc.region)].append(d)
                pos_by_marker[mk].append(d)
    hs = {k: st.mean(v) for k, v in diam_by.items() if v}

    # THE FALLBACK IS PER MARKER TOO, and it is not an edge case: background
    # discs carry region "__background__", which is never a key in diam_by, so
    # EVERY background row takes it - 586 of 2,069 today. A single pooled mean
    # would let PCNA, at roughly six times the pERK volume, set the Abercrombie
    # factor on pERK's background rows. The number would change, driven entirely
    # by the other antibody, and nothing would error.
    # ---- the merged-nuclei flag (qc.merge.*). The median is per marker over
    # every nucleus-shaped, uncensored kept nucleus in the study. The fraction
    # is over ALL of the ROI's kept nuclei - the set n_nuclei counts, censored
    # ones included, since clipping affects intensity, not outline - and is
    # blank for a marker that is not nucleus-shaped (no median) and for
    # background discs. 06l's solidity is used when its table exists.
    merge_median = {m: float(st.median(v)) for m, v in area_by.items() if len(v)}
    solidity_by = collections.defaultdict(dict)
    if MERGE_ENABLED and os.path.exists(FEATURES_CSV):
        with open(FEATURES_CSV, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                try:
                    solidity_by[(r["scene_uid"], r["marker"], int(r["roi_index"]))][
                        r["nucleus_id"]] = float(r["solidity"])
                except (KeyError, ValueError):
                    continue

    def merge_cols(b, here, uid, mk, i):
        # The two columns, as 06m and file_formats.json name them.
        assert tuple(MQ.merge_columns([], None, None, 1, 1, 1, False)) == (
            "qc_merge_frac", "qc_merge_flag")
        if b["roi_kind"] != "roi" or here is None or not here.shaped:
            return MQ.merge_columns([], None, None, MERGE_AREA_FACTOR,
                                    MERGE_SOLIDITY_MIN, MERGE_FRAC_FLAG, MERGE_ENABLED)
        nuclei = [{"nucleus_id": n, "area_um2": a}
                  for n, a in zip(here.nid, here.area) if a == a]
        return MQ.merge_columns(nuclei, merge_median.get(mk),
                                solidity_by.get((uid, mk, i)), MERGE_AREA_FACTOR,
                                MERGE_SOLIDITY_MIN, MERGE_FRAC_FLAG, MERGE_ENABLED)

    h_by_marker = {}
    for mk, d in d_by_marker.items():
        if own_by.get(mk):
            # The same population as the per-region h above; every object of
            # the marker only if none was positive, so a marker with no
            # positives still gets a factor rather than none.
            d = pos_by_marker.get(mk) or d
        if d:
            h_by_marker[mk] = st.mean(d)
    # Every kept diameter, once. statistics.mean sums exactly, so this is the
    # mean the old single list gave, whatever order the markers come in.
    d_all = array("d")
    for d in d_by_marker.values():
        d_all.extend(d)
    h_all = st.mean(d_all) if d_all else 0.0
    del d_all

    status = load_status(STATUS_CSV)
    not_segmented, no_fraction = [], 0
    rows, spec = [], []
    rc_areas = collections.Counter()   # (uid, marker, region) -> usable mm2
    st_areas = collections.Counter()   # the same for stained sections
    st_discs = {}                      # (uid, marker) -> background discs
    st_pab = collections.Counter()     # (uid, marker, region) -> sum n_pos x factor
    for uid in sorted(uids):
        # PER MARKER, so `i` restarts at 1 for each one - which is how 05c
        # numbered them. Under `paired` there is exactly one group per section
        # and this is the old single loop unchanged.
        for mk, mboxes in split_by_marker(box_by.get(uid, [])).items():
            if (uid, mk) not in measured:
                continue
            if RC.is_control(rc_lookup, uid, mk):
                # A reagent control writes no row here, not even a zero. Only
                # the area its ROI nuclei could have been counted on, for the
                # report, by the same rule as below.
                for i, b in enumerate(mboxes, 1):
                    segmented, usable_frac, _ = status.get((uid, mk, i),
                                                           (True, None, ""))
                    if b["roi_kind"] != "roi" or not segmented:
                        continue
                    outline = roi_area_um2(b)
                    rc_areas[(uid, mk, b["region"])] += (
                        outline * (usable_frac if usable_frac is not None else 1.0)) / 1e6
                continue
            # This marker's cut and background on this section - see the cut.
            cut = cuts.get((uid, mk))
            bgs = bgstat.get((uid, mk))
            for i, b in enumerate(mboxes, 1):
                here = by_idx.get((uid, mk, i))
                segmented, usable_frac, why_not = status.get(
                    (uid, mk, i), (True, None, ""))
                if not segmented:
                    # NOT A ZERO. 05c did not segment this box (too small, a
                    # crop with no intensity range), so there is no count to
                    # report; a row with n = 0 would be averaged into its
                    # animal as an empty region.
                    not_segmented.append((uid, mk, i, b["region"], why_not))
                    continue
                outline = roi_area_um2(b)
                # THE AREA A NUCLEUS COULD HAVE BEEN COUNTED ON. Nuclei on an
                # artifact or off the tissue were dropped above, so dividing
                # what is left by the whole outline reads a disc half over a
                # ventricle at half its density. No record (measured before
                # 05c kept one) is the whole outline, as it always was.
                if usable_frac is None:
                    no_fraction += 1
                area = (outline * usable_frac if usable_frac is not None
                        else outline)
                if b["roi_kind"] == "roi":
                    st_areas[(uid, mk, b["region"])] += area / 1e6
                n_nuc = len(here.v) if here else 0
                usable = ([v for v, c in zip(here.v, here.cen) if not c]
                          if here else [])
                # A censored nucleus counts as POSITIVE and is still dropped from
                # `usable`. That is not an inconsistency: 04j_censor_clipped.py
                # defines a censored pixel as right-censored at the 16-bit ceiling,
                # so it is unambiguously above any cut, while including a ceiling
                # value in a median would bias the intensity statistic. 04j states
                # both halves outright - censoring "MUST NOT be excluded from
                # detection or from positivity" and MUST be excluded from any
                # intensity statistic. Do not "fix" this to drop them.
                n_pos = (sum(1 for v, c in zip(here.v, here.cen) if LO.is_positive(v, c, cut))
                         if here else 0) if cut is not None else ""
                h = hs.get((b["marker"], b["region"]),
                           h_by_marker.get(b["marker"], h_all))
                # ABERCROMBIE APPLIES WHERE THE OBJECTS ARE NUCLEI. N = n *
                # T/(T+h) assumes spherical, randomly positioned objects; a
                # threshold region on a fibre-stained channel is neither, and
                # correcting it would put a made-up number into a density.
                #
                # This disc's own nuclei answer first. A disc with none falls
                # back to the marker's other rows, and a marker with no rows at
                # all to nucleus-shaped - which is what every file written
                # before the provenance columns is, the first study's included.
                shaped = here.shaped if here else None
                if shaped is None:
                    seg_on, shaped = shape_by.get(b["marker"],
                                                  ("the nuclear channel", True))
                else:
                    seg_on = (here.segon_unshaped
                              if here.segon_unshaped is not None else "")
                why = abercrombie_reason(seg_on, shaped, enabled=AB_ON)
                ab = abercrombie_factor(h, apply=not why)
                # Whether this disc's objects were found on the marker itself:
                # its own nuclei answer first, the marker's other rows if it
                # has none - the same two-step the shape uses above.
                own = (any(here.own) if here
                       else own_by.get(b["marker"], False))
                no_denom = denominator_reason(
                    own, (here.segon_own if here and here.segon_own is not None
                          else b["marker"]))
                row = {
                    "scene_uid": uid, "animal": b["animal"], "marker": b["marker"],
                    "roi_kind": b["roi_kind"], "region": b["region"],
                    "seed_n": b["seed_n"], "roi_index": i,
                    "plate_id": "", "sec_x": b["sec_x"], "sec_y": b["sec_y"],
                    "roi_area_um2": round(area, 1),
                    "roi_area_mm2": round(area / 1e6, 6),
                    # The outline as drawn, and the share of it the two areas
                    # above are: blank where 05c recorded none and the area is
                    # the whole outline.
                    "roi_outline_area_um2": round(outline, 1),
                    "roi_usable_area_fraction": (
                        round(usable_frac, 4) if usable_frac is not None
                        else ""),
                    "n_nuclei": n_nuc,
                    "n_positive": n_pos,
                    "frac_positive": LO.frac_positive(n_pos, n_nuc, cut,
                                                      no_denom),
                    "profile_density_per_mm2": round(n_nuc / (area / 1e6), 1) if area else "",
                    "abercrombie_factor": round(ab, 4),
                    # EVERY row carries this key, blank included. There is no
                    # COLUMNS constant here - the header is the first emitted
                    # row's keys (see the write below) - so a key present on
                    # some rows and absent from others either vanishes from the
                    # header or raises in the writer.
                    "abercrombie_withheld_reason": why,
                    "mean_nucleus_diam_um": round(h, 2) if h else "",
                    "cell_density_per_mm2": (round(n_nuc * ab / (area / 1e6), 1)
                                             if (area and not no_denom) else ""),
                    # Blank where a denominator exists. EVERY row carries the
                    # key, as abercrombie_withheld_reason does, because the
                    # header is the first emitted row's keys.
                    "denominator_withheld_reason": no_denom,
                    "positive_density_per_mm2": (round(n_pos * ab / (area / 1e6), 1)
                                                 if (cut is not None and area) else ""),
                    "marker_median_of_roi": (round(st.median(usable), 1)
                                             if usable else ""),
                    "section_bg_level": round(bgs[0], 1) if bgs else "",
                    "section_bg_spread": round(bgs[1], 1) if bgs else "",
                    "section_bg_nuclei": bgs[2] if bgs else 0,
                    "section_positivity_cut": round(cut, 1) if cut is not None else "",
                    "n_censored": sum(here.cen) if here else 0,
                }
                if pool:
                    # The name as curated, beside the pooled one. Only while a
                    # group is on - then on every row, as the header needs - so
                    # a study that pools nothing writes the file it always did.
                    row["atlas_region"] = b["atlas_region"]
                if area_qc is not None:
                    # 05d's warn-only verdict on this outline. Only once 05d
                    # has run - then on every row, as the header needs - and
                    # LAST, so every column before them is where it was.
                    row.update(area_qc_columns(area_qc, uid, mk, i,
                                               b["region"], outline))
                # The merged-nuclei flag: LAST, after the qc_area columns, on
                # every row (blank where off, background, or no nuclei).
                row.update(merge_cols(b, here, uid, mk, i))
                rows.append(row)
                if b["roi_kind"] == "roi" and n_pos != "":
                    # Beside the row, never in it: the header is the first
                    # row's keys. Summed per row, so the pooled density is the
                    # sum of these rows' positive_density_per_mm2 numerators.
                    st_pab[(uid, mk, b["region"])] += n_pos * ab

            # what the background discs report about the detector, per
            # section and marker: this marker's discs only, against this
            # marker's cut. Under `multiplex` a section's other marker has
            # background discs of its own, and lumping them in would report
            # one antibody's false positives under the other's name.
            bgrows = [r for r in rows if r["scene_uid"] == uid
                      and r["marker"] == mk and r["roi_kind"] == "background"]
            if bgrows and cut is not None:
                tot_n = sum(r["n_nuclei"] for r in bgrows)
                tot_p = sum(r["n_positive"] for r in bgrows)
                tot_a = sum(r["roi_area_mm2"] for r in bgrows)
                dens = [r["profile_density_per_mm2"] for r in bgrows
                        if r["profile_density_per_mm2"] != ""]
                no_denom = bgrows[0]["denominator_withheld_reason"]
                # The out-of-sample rate, over the same discs the in-sample
                # one sums, and withheld where it is: see leave_one_disc_out.
                bgdiscs = [by_idx.get((uid, mk, r["roi_index"])) for r in bgrows]
                loo = (None if no_denom else leave_one_disc_out(
                    bgdiscs, LO.cut_k(CONFIG, mk)))
                if not no_denom:
                    # The same discs, for the reagent k check's disc rate at
                    # every k on its grid (ls_reagent_report.cut_check_rows).
                    st_discs[(uid, mk)] = [list(zip(d.v, d.cen)) if d else None
                                           for d in bgdiscs]
                spec.append({
                    "scene_uid": uid, "animal": bgrows[0]["animal"],
                    "marker": bgrows[0]["marker"],
                    "n_discs": len(bgrows), "bg_nuclei": tot_n,
                    "bg_area_mm2": round(tot_a, 6),
                    "bg_nuclei_per_mm2": (round(tot_n / tot_a, 1)
                                          if tot_a else ""),
                    "bg_false_positives": tot_p,
                    # The rate's denominator is every object the detector
                    # chose to find in empty tissue. For a counterstain that
                    # is "nuclei", whatever their brightness; for a marker
                    # segmented on itself it is "blobs StarDist outlined on
                    # noise", which depends on how sensitive StarDist happens
                    # to be and not on the antibody. So the rate is withheld
                    # there, and the per-area count of false positives -
                    # which has no such denominator - stands in.
                    #
                    # IN-SAMPLE: these nuclei are the ones the cut was fitted
                    # to. The loo_ columns after it are the out-of-sample
                    # check; blank with fewer than two background discs of
                    # CUT_MIN_NUCLEI usable nuclei each.
                    "false_positive_rate": (round(tot_p / tot_n, 4)
                                            if (tot_n and not no_denom)
                                            else ""),
                    "loo_false_positives": loo[0] if loo else "",
                    "loo_nuclei": loo[1] if loo else "",
                    "loo_false_positive_rate": (round(loo[0] / loo[1], 4)
                                                if loo and loo[1] else ""),
                    "bg_false_positives_per_mm2": (round(tot_p / tot_a, 1)
                                                   if tot_a else ""),
                    "denominator_withheld_reason": no_denom,
                    "bg_level": round(bgs[0], 1),
                    "bg_spread": round(bgs[1], 1),
                    "positivity_cut": round(cut, 1),
                    # Disagreement between discs on one section is
                    # heterogeneous autofluorescence, and is worth seeing
                    # before it is averaged.
                    "disc_density_spread": (round(max(dens) - min(dens), 1)
                                            if len(dens) > 1 else 0),
                })

    real = [r for r in rows if r["roi_kind"] == "roi"]
    # One row per (section, marker) that was counted against a cut, from the
    # emitted rows, so it describes exactly the sections roi_measurements.csv
    # does. Header only when no section has a cut; gone with the rest below
    # when there is nothing at all.
    exact = sorted({(r["scene_uid"], r["marker"]) for r in rows
                    if (r["scene_uid"], r["marker"]) in cuts})
    # Beside whichever roi_measurements.csv is written, so the two always
    # describe the same run.
    cuts_csv = os.path.join(os.path.dirname(MEAS_CSV), os.path.basename(CUTS_CSV))
    if rows:
        IO.atomic_write_csv(cuts_csv,
                            [{"scene_uid": u, "marker": m, "cut": repr(cuts[(u, m)])}
                             for u, m in exact], CUTS_COLUMNS)
    elif os.path.exists(cuts_csv):
        os.remove(cuts_csv)
    # The Abercrombie factor 06a's own rows would carry for each control
    # region, from STAINED nuclei only (hs, h_by_marker, shape_by), so the
    # report's positive density reads like positive_density_per_mm2.
    # The same h lookup and reason the emit loop uses for a disc, so a
    # control's density and its paired sections' read like those rows.
    rc_factors = {}
    for _u, mk, rg in rc_areas:
        h = hs.get((mk, rg), h_by_marker.get(mk, h_all))
        if not h:
            continue
        rc_factors[(mk, rg)] = abercrombie_factor(
            h, apply=not abercrombie_reason(
                *shape_by.get(mk, ("the nuclear channel", True)), enabled=AB_ON))
    # Which (section, marker) 05a placed boxes on: the pairing considers only
    # those, and a control without any is reported as not measured, saying so.
    boxed = {(u, mk) for u, bs in box_by.items() for mk in split_by_marker(bs)}
    rc_rows, rc_cuts = reagent_report(rc_lookup, rc_nuc, rc_bg, rc_areas, by_idx,
                                      cuts, measured, rc_factors, st_areas, boxed)
    # The k check: the no_primary controls' own cuts at every k on the grid,
    # beside the stained sections' leave-one-disc-out rate at the same k.
    kc_rows = RR.cut_check_rows(cut_check_controls(rc_lookup, rc_nuc, rc_bg), st_discs,
                                FP_TARGET, fp_min_nuclei=FP_MIN_NUCLEI)
    kc_csv = os.path.join(os.path.dirname(MEAS_CSV), RR.CUT_CHECK_CSV)
    # The corrected rate, per stained section x marker x region, beside the
    # raw one (which is unchanged): only when a no_primary control is measured.
    corr_rows = corrected_report(rc_lookup, rc_nuc, rc_cuts, rows, st_areas, st_pab,
                                 rc_areas, measured, boxed, rc_factors)
    corr_csv = os.path.join(os.path.dirname(MEAS_CSV), RR.ROI_CORRECTED_CSV)
    rc_csv = os.path.join(os.path.dirname(MEAS_CSV), RR.REPORT_CSV)
    # A control's own cut, at full precision, for 06i to draw it by - in a file
    # of its own, never positivity_cuts.csv (which lists stained sections only).
    rc_cuts_csv = os.path.join(os.path.dirname(MEAS_CSV), os.path.basename(RC_CUTS_CSV))
    for path, data, cols in ((rc_csv, rc_rows, RR.COLUMNS),
                             (rc_cuts_csv,
                              [{"scene_uid": u, "marker": m, "cut": repr(c),
                                "k": repr(float(LO.cut_k(CONFIG, m)))}
                               for (u, m), c in sorted(rc_cuts.items())], RC_CUTS_COLUMNS),
                             (kc_csv, kc_rows, RR.CUT_CHECK_COLUMNS),
                             (corr_csv, corr_rows, RR.ROI_CORRECTED_COLUMNS)):
        if data:
            IO.atomic_write_csv(path, data, cols)
        elif os.path.exists(path):
            # No control measured (or none confirmed any more): a stale report
            # would switch 06c's limitation text, a stale cut colour 06i's
            # pictures, a stale k check offer a multiplier, and a stale
            # corrected rate correct by, controls this run does not have.
            os.remove(path)
    for path, data in ((MEAS_CSV, rows), (SPEC_CSV, spec)):
        if not data:
            # An EMPTY result must not leave the previous run's file standing.
            # detector_specificity.csv is read by plot_roi_figures.R to caption
            # every positivity figure with a false-positive rate; a stale one
            # would put a number from an earlier dataset on a new figure and
            # look entirely current. Skipping the write was the quiet option.
            if os.path.exists(path):
                os.remove(path)
                print(f"  nothing to write - removed the previous {os.path.basename(path)}")
            continue
        IO.atomic_write_csv(path, data, list(data[0].keys()))

    print("=" * 72)
    print(f"{len(real)} ROIs and {len(rows) - len(real)} background discs -> {MEAS_CSV}")
    if not_segmented:
        print(f"  !! {len(not_segmented)} ROI(s) were not segmented by 05c and "
              f"are LEFT OUT, not reported as zero: "
              + "; ".join(f"{u} [{m}] roi {i} {reg}: {why}"
                          for u, m, i, reg, why in not_segmented[:5])
              + (" ..." if len(not_segmented) > 5 else ""))
    if no_fraction:
        print(f"  !! {no_fraction} of {len(rows)} discs have no recorded "
              f"usable area, so their densities are over the WHOLE outline, "
              f"tissue or not. Run 06j_backfill_roi_area.py (in the app: "
              f"Measure > Repairs for older results), then this stage again.")
    print(f"{len(spec)} sections -> {SPEC_CSV}")
    if rc_rows:
        late = [r for r in rc_rows if r["note"].startswith(RR.NOT_MEASURED)]
        print(f"{len({(r['scene_uid'], r['marker']) for r in rc_rows})} negative "
              f"reagent control section(s) x marker, {len(rc_rows)} rows -> {rc_csv} "
              f"(kept out of every file above)")
        if late:
            print(f"  !! {len(late)} confirmed negative reagent control section(s) x marker not "
                  f"measured yet, listed there with blank measures: "
                  + "; ".join(f"{r['scene_uid']} [{r['marker']}]: "
                              f"{r['note'][len(RR.NOT_MEASURED) + 2:] or 'reason unknown'}"
                              for r in late[:5])
                  + (" ..." if len(late) > 5 else ""))
    if corr_rows:
        done = [r for r in corr_rows if r["frac_positive_corrected"] != ""
                or r["positive_density_corrected"] != ""]
        paired = [r for r in corr_rows if r["fp_rate_source"] != RR.NO_PAIR_SOURCE]
        print(f"corrected positive rate (provisional until validated; assumes "
              f"sensitivity 1, so a lower-bound adjustment) -> {corr_csv}: "
              f"{len(paired)} of {len(corr_rows)} stained section x marker x region "
              f"have a same-slide or same-animal no_primary control, {len(done)} "
              f"corrected")
    if kc_rows:
        print(f"k check against no_primary negative reagent controls (provisional until "
              f"validated; fp_target {FP_TARGET:g}) -> {kc_csv}")
        for line in cut_check_lines(kc_rows, st_discs, rc_lookup, rc_nuc, rc_bg):
            print("  " + line)
    # ONE BLOCK PER MARKER. This stage runs once for both, and all three of
    # these numbers are per marker. An h RANGE spanning two markers is not a
    # range of anything - pERK 9.4 and PCNA 6.0 would print as "6.0-9.4" and
    # destroy the check that a large deviation means the h grouping changed -
    # and the false-positive rate is the number the operator is told to stop and
    # read before building any figure on the cut. It is filtered on the figure;
    # pooling it in the console would put the two in disagreement.
    markers = sorted({r["marker"] for r in rows}) or [""]
    for mk in markers:
        m_uids = uids_by_marker.get(mk, set())
        m_cuts = [u for u, m in cuts if m == mk and u in m_uids]
        m_hs = {k: v for k, v in hs.items() if k[0] == mk}
        m_spec = [s for s in spec if s["marker"] == mk]
        head = f"  [{mk}] " if len(markers) > 1 else "  "
        print(f"{head}sections with a cut : {len(m_cuts)} of {len(m_uids)}"
              f"   (needs >=5 background nuclei)")
        if AB_ON and m_hs:
            # The console must not print a factor this stage did not apply.
            # h is still measured for a withheld marker - it is a property of
            # the objects - but quoting the factor beside it would contradict
            # the 1.0 in every one of that marker's rows.
            m_why = abercrombie_reason(*shape_by.get(
                mk, ("the nuclear channel", True)), enabled=AB_ON)
            lo, hi = min(m_hs.values()), max(m_hs.values())
            if m_why:
                print(f"{head}Abercrombie         : WITHHELD - {m_why} "
                      f"(measured h {lo:.1f}-{hi:.1f} um)")
            else:
                print(f"{head}Abercrombie         : T={T_UM} um, measured h "
                      f"{lo:.1f}-{hi:.1f} um -> factor "
                      f"{T_UM/(T_UM+hi):.3f}-{T_UM/(T_UM+lo):.3f}")
        fp = [s["false_positive_rate"] for s in m_spec
              if s["false_positive_rate"] != ""]
        fpd = [s["bg_false_positives_per_mm2"] for s in m_spec
               if s["bg_false_positives_per_mm2"] != ""]
        if not fp and fpd and own_by.get(mk):
            # Withheld for a marker segmented on itself - see the spec row. The
            # per-area count has no such denominator and is what to read.
            print(f"{head}false positives     : median {st.median(fpd):.1f} "
                  f"per mm2 of background (the RATE is withheld: no count of "
                  f"all cells)")
        if fp:
            print(f"{head}false-positive rate : median {st.median(fp)*100:.1f}%, "
                  f"range {min(fp)*100:.1f}-{max(fp)*100:.1f}%   "
                  f"(measured on {sum(s['bg_nuclei'] for s in m_spec)} "
                  f"background nuclei; IN-SAMPLE, the cut is fitted to them)")
            # Beside it, the out-of-sample one, and on how many sections:
            # it needs two background discs of CUT_MIN_NUCLEI usable nuclei,
            # so it can be on far fewer sections than the rate above.
            fp_loo = [s["loo_false_positive_rate"] for s in m_spec
                      if s["loo_false_positive_rate"] != ""]
            print(f"{head}leave-one-disc-out  : "
                  + (f"median {st.median(fp_loo)*100:.1f}%, "
                     if fp_loo else "")
                  + f"on {len(fp_loo)} of {len(fp)} sections   (needs >=2 "
                  f"background discs of >={LO.CUT_MIN_NUCLEI} usable nuclei)")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
