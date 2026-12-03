"""Stage 4n - order the ROI curation queue so it can be stopped early.

`04l_roi_curator.py --marker AF568 --analysis-set` loads all 454 measurable pERK
sections in `(animal, section_order)` order. Worked through front to back that
means finishing LS105 entirely before LS120 is touched, so stopping half way
leaves five animals complete and six untouched - which supports no comparison at
all. The sections are the same either way; what changes is what a *prefix* of the
queue is worth.

This writes `roi_worklist.csv`, the same 454 sections in an order chosen so that
**any prefix is a usable dataset**: every animal advanced to roughly the same
fraction of its own series, and within each animal the sections spread across the
whole rostrocaudal range rather than marching along it.

Two orthogonal properties, both needed:

  * **Between animals** - each animal is advanced in proportion to how many
    sections it has, so after any number of sections every animal sits at about
    the same fraction of its own series. Equal *counts* per animal would finish
    the small animals early and leave the large ones sparse; equal *fractions*
    keeps them comparable, which is what a matched-level comparison needs.

  * **Within an animal** - farthest-point ordering over `section_order`: take the
    two ends, then repeatedly whichever section is furthest from everything
    already taken. The first handful therefore span the brain instead of
    clustering at one end, and coverage refines evenly as you go.

Tiers come first, order second. A section's tier says whether it belongs in the
main job at all:

    core                 421   paired, from an animal that can carry an estimate
    unpaired_unchecked    30   no partner in the geometry-source pass - and the
                               only analysis-set rows whose rotation was never
                               checked against anything
    animal_underpowered    3   LS85, which contributes too few to estimate from

Nothing is deleted. The excluded tiers are written into the same file with their
reason, so restoring them is a filter change rather than a re-run, and so the
count they represent stays visible.

**Reagent controls go first, and are never held out.** A confirmed reagent
control (no primary, isotype, unstained ...; from config through
ls_reagent_controls) is in `core` at the head of the queue, whatever its
animal's count or its pairing: it is not part of any per-animal estimate, so
`--min-sections` says nothing about it, and its report needs it measured. A
control file often carries a made-up animal ID with a handful of sections, and
held out as `animal_underpowered` at the end it was never curated, so never
measured. Controls are counted in their own series (animal + "#rc"), never in
their donor animal's.

**`pair_confidence` is deliberately not used for ordering.** It describes how
well a pERK section matched its *PCNA partner*; ROI curation landmarks a pERK
section against an *atlas plate*, which the partner plays no part in. A low value
is worth knowing at unblinding and is carried through as a column, but it is not
a reason to curate a section later. For the same reason the censoring columns are
not used either: inside `analysis_set` they are near zero by construction
(max 0.011 in tissue), so they rank nothing.

Run:  python 04n_roi_worklist.py
      python 04n_roi_worklist.py --tier core   # writes roi_worklist.core.csv
"""

import sys
import argparse
import csv
import importlib.util
import json
import os
from collections import defaultdict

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
import ls_channels as CH  # noqa: E402
import ls_paths as LP  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import ls_steps as ST  # noqa: E402

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")

# The queue is over the MEASURED pass - the one 04m's table has a row per - so
# the marker is the one that is not the geometry source. Asked of ls_paths
# rather than derived as MARKERS[0]: the geometry source is the SECOND declared
# marker, and every copy of that rule this repo wrote by hand came out inverted.
MARKERS = list(CH.marker_names(CONFIG))
LAYOUT = (CONFIG.get("acquisition") or {}).get("layout", CH.LAYOUT_MULTIPLEX)
NAMES = LP.for_config(CONFIG)
PARTNER = LP.geometry_source(MARKERS, LAYOUT)
MARKER = next((m for m in MARKERS if m != PARTNER), PARTNER)


def dataset_csv():
    """04m's table. `read()`, so the operator's `perk_sections_dataset.csv` is
    still found after 04m started writing `sections_dataset_<marker>.csv`."""
    return NAMES.read("sections_dataset", MARKER)


def index_csv():
    return NAMES.read("index", MARKER)


MANIFEST_CSV = os.path.join(OUT_ROOT, "manifest", "manifest_scenes.csv")


def multiplex_rows():
    """The analysis set of a multiplex study, shaped like 04m's rows.

    04m is paired-only - it joins a section's two passes, and a multiplex scan
    has no partner - so there is no `sections_dataset.csv` to read. The same
    set is the sections the marker's final reformat kept (its index) that 04j
    left in the analysis set. No partner, so every row is `paired` and the
    partner columns stay blank.
    """
    # Censoring switched off (ls_steps): 04j is not part of the study, nothing
    # is set aside, and a set left by an earlier run is not consulted.
    censoring = ST.enabled(CONFIG, "censor_clipped", OUT_ROOT)
    needed = [(index_csv(), "04a (reformat, final)"), (MANIFEST_CSV, "00 (manifest)")]
    if censoring:
        needed.insert(1, (NAMES.read("analysis_set", MARKER), "04j (censor clipped)"))
    for path, made_by in needed:
        if not os.path.exists(path):
            raise SystemExit(f"{path} not found - run {made_by} first")
    with open(index_csv(), newline="", encoding="utf-8") as fh:
        kept = {r["id"] for r in csv.DictReader(fh) if r["kind"] == "section"}
    keep = kept
    if censoring:
        with open(NAMES.read("analysis_set", MARKER), newline="", encoding="utf-8") as fh:
            keep = {r["scene_uid"] for r in csv.DictReader(fh)
                    if r["in_analysis_set"] == "1"}
    with open(MANIFEST_CSV, newline="", encoding="utf-8") as fh:
        scenes = [r for r in csv.DictReader(fh) if r["scene_uid"] in kept & keep]
    return [{"scene_uid": r["scene_uid"], "animal": r["animal"],
             "section_order": r["section_order"], "paired": "1",
             "pair_confidence": ""} for r in scenes]


OUT_CSV = os.path.join(REFORMAT_DIR, "roi_worklist.csv")


def output_path(tier):
    """Where this run's queue goes: `roi_worklist.csv`, or for `--tier X`
    `roi_worklist.X.csv` beside it.

    The full queue is the record 04l --worklist and 04o read, and both filter
    it by tier themselves (`--tier core` there). A one-tier run written over it
    used to drop every other tier from that record - the held-out sections and
    the count they stand for vanished, and the stage still showed as done. The
    one-tier file is for looking at; the app's done check does not name it.
    """
    if not tier:
        return OUT_CSV
    root, ext = os.path.splitext(OUT_CSV)
    return f"{root}.{tier}{ext}"
COLUMNS = ["rank", "tier", "tier_reason", "scene_uid", "partner_scene_uid",
           "animal", "section_order", "rotation_unchecked", "pair_confidence",
           "pair_align_iou", "partner_focus_score", "partner_n_pieces",
           "partner_largest_piece_mm2"]

# An animal with fewer than this many measurable sections cannot support a
# per-animal estimate, so its sections are held out of the main job rather than
# spending curation time on a number nothing can be concluded from. Only LS85
# (3) falls under it; the next smallest is LS138 at 16.
MIN_SECTIONS_PER_ANIMAL = 10


def farthest_point_order(values):
    """Indices of `values` ordered so any prefix spreads across their range.

    Both ends first, then repeatedly whichever point is furthest from every
    point already chosen. For serial sections that means the first few span the
    brain and later ones bisect the gaps, so stopping early still leaves the
    rostrocaudal range covered instead of one end of it.
    """
    n = len(values)
    if n <= 2:
        return list(range(n))
    remaining = set(range(n))
    lo = min(remaining, key=lambda i: values[i])
    hi = max(remaining, key=lambda i: values[i])
    order = [lo, hi]
    remaining -= {lo, hi}
    while remaining:
        nxt = max(remaining, key=lambda i: min(abs(values[i] - values[j]) for j in order))
        order.append(nxt)
        remaining.discard(nxt)
    return order


def interleave_proportional(groups):
    """Merge per-animal queues so each advances at the same fraction of itself.

    Largest-remainder: at each step take from whichever animal has fallen
    furthest behind the fraction of its own list it should have consumed. An
    animal with 70 sections is therefore drawn from more often than one with 16,
    and both finish at the same time rather than the small one finishing first.
    """
    queues = {k: list(v) for k, v in groups.items() if v}
    taken = {k: 0 for k in queues}
    totals = {k: len(v) for k, v in queues.items()}
    out = []
    while queues:
        # the animal whose consumed fraction is currently smallest
        k = min(queues, key=lambda k: (taken[k] / totals[k], k))
        out.append(queues[k].pop(0))
        taken[k] += 1
        if not queues[k]:
            del queues[k]
    return out


def main():
    ap = argparse.ArgumentParser()
    # choices, because the tier is now part of a file name (output_path).
    ap.add_argument("--tier", default=None,
                    choices=["core", "unpaired_unchecked", "animal_underpowered"],
                    help="only write this tier (core / unpaired_unchecked / animal_underpowered)")
    ap.add_argument("--min-sections", type=int, default=MIN_SECTIONS_PER_ANIMAL,
                    metavar="N",
                    help="animals with fewer than N measurable sections are held out "
                         f"of core (default {MIN_SECTIONS_PER_ANIMAL}). Pass 0 to keep "
                         "every animal, which puts its sections in the main queue "
                         "interleaved rather than appended at the end")
    args = ap.parse_args()
    min_sections = args.min_sections

    if PARTNER is None:
        rows = multiplex_rows()
        col_uid = col_focus = col_pieces = col_largest = None
    else:
        rows, (col_uid, col_focus, col_pieces, col_largest) = paired_rows()
    _write(rows, col_uid, col_focus, col_pieces, col_largest, args, min_sections,
           reagent_uids())


def reagent_uids():
    """The sections that are a confirmed reagent control: under `paired` for this
    queue's marker, under `multiplex` for any marker (one scan, curated once)."""
    if PARTNER is None:
        return {u for u, _m in RC.manifest_lookup(CONFIG, MARKERS)}
    return {u for u, m in RC.manifest_lookup(CONFIG) if m == MARKER}


def paired_rows():
    """04m's analysis-set rows, and its partner columns resolved by name."""
    dataset = dataset_csv()
    if not os.path.exists(dataset):
        raise SystemExit(f"{dataset} not found - run 04m_sections_dataset.py first")
    with open(dataset, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        fields = list(rd.fieldnames or [])
        rows = [r for r in rd if r["status"] == "analysis_set"]

    # THE PARTNER COLUMNS, RESOLVED ONCE AGAINST THE HEADER - not per row, and
    # never with `.get()`. `num(r, k)` below used to do exactly that, so the day
    # 04m renamed `pcna_focus_score` this stage would have written a worklist
    # with the right number of rows, the right columns and an empty string in
    # every partner cell - a blank that is indistinguishable from a section
    # whose partner genuinely had no score. `pick_column` refuses instead, with
    # both spellings in the message.
    what = os.path.basename(dataset)
    col_uid = IO.pick_column(fields, "partner_scene_uid", "pcna_scene_uid",
                             what=what)
    col_focus = IO.pick_column(fields, "partner_focus_score",
                               "pcna_focus_score", what=what)
    col_pieces = IO.pick_column(fields, "partner_n_pieces", "pcna_n_pieces",
                                what=what)
    col_largest = IO.pick_column(fields, "partner_largest_piece_mm2",
                                 "pcna_largest_piece_mm2", what=what)

    # Every uid must have a reformatted image or the curator cannot show it.
    with open(index_csv(), newline="", encoding="utf-8") as fh:
        have_image = {r["id"] for r in csv.DictReader(fh) if r["kind"] == "section"}
    missing = [r["scene_uid"] for r in rows if r["scene_uid"] not in have_image]
    if missing:
        raise SystemExit(f"{len(missing)} analysis-set sections have no "
                         f"{MARKER} image: {missing[:5]}")
    return rows, (col_uid, col_focus, col_pieces, col_largest)


def _write(rows, col_uid, col_focus, col_pieces, col_largest, args, min_sections,
           reagent=frozenset()):
    """Tier, order and write the queue. A column of None is blank in every row.

    `reagent`: the uids that are confirmed reagent controls - core, first."""
    def series(r):
        return r["animal"] + (RC.RC_SERIES if r["scene_uid"] in reagent else "")

    per_animal_total = defaultdict(int)
    for r in rows:
        per_animal_total[series(r)] += 1

    def tier_of(r):
        if r["scene_uid"] in reagent:
            return "core"
        if per_animal_total[r["animal"]] < min_sections:
            return "animal_underpowered"
        if r["paired"] == "0":
            return "unpaired_unchecked"
        return "core"

    reason = {
        "core": "",
        "unpaired_unchecked": "no partner in the geometry-source pass; "
                              "rotation never checked against anything",
        "animal_underpowered": f"animal has <{min_sections} measurable sections",
    }
    rc_reason = ("negative reagent control: queued first and never held out, so its report "
                 "can be measured")

    def why(tier, r):
        if r["scene_uid"] not in reagent:
            return reason[tier]
        if r["paired"] == "0":
            return rc_reason + "; " + reason["unpaired_unchecked"]
        return rc_reason

    # order within each tier independently, so a tier is self-contained; the
    # reagent controls ahead of the rest of core, each series spread as usual
    ordered = []
    for tier in ("core", "unpaired_unchecked", "animal_underpowered"):
        tier_rows = [r for r in rows if tier_of(r) == tier]
        for part in ([r for r in tier_rows if r["scene_uid"] in reagent],
                     [r for r in tier_rows if r["scene_uid"] not in reagent]):
            by_animal = defaultdict(list)
            for r in part:
                by_animal[series(r)].append(r)
            queues = {}
            for animal, rs in by_animal.items():
                orders = [int(r["section_order"]) for r in rs]
                queues[animal] = [rs[i] for i in farthest_point_order(orders)]
            ordered.extend((tier, r) for r in interleave_proportional(queues))

    def num(r, k):
        # `k` is a column name that came out of pick_column above, so it is
        # present in the header. The blank this can still return is a blank
        # CELL, which is a real answer; a missing column is no longer one of
        # the ways to reach it.
        if k is None:                   # multiplex: there is no partner column
            return ""
        v = r.get(k, "").strip()
        return v if v not in ("", "nan") else ""

    # Built in full, then swapped in through ls_io: an in-place write truncated
    # the previous worklist first, so a run killed partway left a half-ranked
    # queue that still parsed, and 04l --worklist curated from it.
    rows = []
    for tier, r in ordered:
        if args.tier and tier != args.tier:
            continue
        rows.append(dict(zip(COLUMNS, [
            len(rows) + 1, tier, why(tier, r), r["scene_uid"], num(r, col_uid),
            r["animal"], r["section_order"],
            1 if r["paired"] == "0" else 0,
            r["pair_confidence"], num(r, "pair_align_iou"),
            num(r, col_focus), num(r, col_pieces), num(r, col_largest)])))
    out_csv = output_path(args.tier)
    IO.atomic_write_csv(out_csv, rows, COLUMNS)

    counts = defaultdict(int)
    for tier, _ in ordered:
        counts[tier] += 1
    print(f"wrote {out_csv}")
    if out_csv != OUT_CSV:
        print(f"  (--tier {args.tier}: {os.path.basename(OUT_CSV)} is untouched; "
              f"run without --tier to write it)")
    for tier in ("core", "unpaired_unchecked", "animal_underpowered"):
        if counts[tier]:
            note = f"  - {reason[tier]}" if reason[tier] else ""
            print(f"  {tier:22} {counts[tier]:4}{note}")
    n_rc = sum(1 for _t, r in ordered if r["scene_uid"] in reagent)
    if n_rc:
        print(f"  of core, {n_rc} negative reagent control section(s) first - never held out")
    print(f"  {'total':22} {sum(counts.values()):4}")


if __name__ == "__main__":
    main()
