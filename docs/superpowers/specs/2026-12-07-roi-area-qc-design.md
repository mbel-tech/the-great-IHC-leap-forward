# ROI area quality control per atlas plate — design

Date: 2026-12-07. Status: draft, awaiting the user's OK.

## Intent

Hand-drawn ROIs are the least checked step in the pipeline: nothing tells the
operator that one outline of a region is three times the size of every other
outline of that region on the same atlas plate. Such a mistake (outline too
big, too small, wrong region label, wrong plate) changes a density without any
error message. The user wants an annotation quality check, at minimum on ROI
area across sections assigned to the same atlas plate.

## Decisions taken by the user (2026-12-07, decision cards)

1. **Where flags show:** both a QC report after the ROIs are measured AND a
   live badge in the ROI curator while drawing.
2. **What is compared:** same plate + same region, pooled across all animals,
   all markers and both sides (L+R; a left and a right outline count as two
   ROIs of the same region), with an optional switch to keep left and right
   separate. Each ROI is judged against the OTHER
   animals on that plate, never against its own animal.
3. **Outlier rule:** the robust rule recommended by Fable (below).
4. **Extra check:** left/right pair check on the same section. The disc-size
   check was offered and then dropped by the user ("drop the background disk
   size"): no disc check, background discs never enter the QC.

## Goals

- Flag polygon ROIs whose area is out of line with the same region on the same
  plate in other animals.
- Flag a section where the left and right outline of one region differ a lot.
- Show both in a report (CSV + figure) and live in the curator.
- Carry the flag into the ROI dataset so a with/without-flagged sensitivity
  analysis is one filter away.

## Non-goals

- No automatic exclusion, no blocking of any step: **warn only**. Region size
  may truly differ by treatment, so flags are computed blind to groups and the
  decision stays with the scientist.
- No atlas-referenced check (ROI centroid inside the atlas region, area vs the
  atlas polygon) in this version. Fable ranked it as a strong detector of wrong
  region / wrong plate; it can be a follow-up.
- No disc ROI checks (user's call), no background disc checks.
- No "reviewed, keep" acknowledgement store in this version (follow-up).

## Anti-goals

- Changing any measured number (areas, counts, densities) — failure even if
  the check works.
- Breaking a study already started: old configs, old curation exports, old
  dataset readers must keep working unchanged.
- Mentioning the user's own study in code, docs or tests (use made-up IDs such
  as `F01`, `F02`).

## The rule (Fable, chosen by the user)

Work on log(area) (area errors are multiplicative, so too big and too small
are symmetric).

Group = plate_id x region (side suffix stripped, so `X_left`/`X_right` pool to
`X`; a pooled region group such as the tuberal nuclei group is checked as the
pooled region it is measured as). Excluded sections, background discs,
`__`-prefixed regions, disc ROIs and sections without a plate are left out.

**Unit checked (Claude's call):** one region outline on one section and one
side, i.e. all lobes (`part`) of that region on that side summed. A pooled
region (tuberal group) sums its member outlines on that section. Left and
right are separate units, each treated as one ROI of the same region (a left
and a right Dl on one section are two Dl ROIs), and by default they are pooled
when they act as peers. Each 05a box row then gets its unit's result.

**Optional: keep left and right separate (user, 2026-12-07).** A switch
`qc.roi_area.split_sides` (default off, shown in Set up with the other QC
settings) makes a left ROI be compared only with left ROIs, and a right only
with right, on the same plate. Region outlines without a side are unaffected.
The L/R pair check runs either way.

For each unit:

- peers = the other animals that have this plate x region; each peer animal
  contributes the median of its own ROIs (so an animal with three sections on
  the plate counts once). reference = median of those per-animal medians.
  ratio = area / reference.
- "peers" counts peer ANIMALS (Claude's call, so one animal with many
  sections never inflates n). The median and the MAD are taken over the
  per-animal medians on the ln scale.
- fewer than 2 peer animals: no flag, status `too_few_peers`.
- 2-4 peer animals: ratio rule only: flag if ratio > 2.5 or < 0.4.
- 5+ peer animals: flag only if BOTH modified z > 3.5
  (z = 0.6745 * |ln a - median ln| / MAD, with MAD floored at 0.15 on the ln
  scale) AND ratio outside 0.5-2.
- severity: `check`; `strong` when ratio > 3 or < 0.33.
- a section whose plate is an interpolated suggestion (`plate_interpolated`=1)
  gets its flag marked low confidence (`plate_interpolated` column in the
  report). It is compared with its own plate like any other section.

Citations for the (i) button: Iglewicz & Hoaglin 1993 (modified z, 3.5 cut;
book, no DOI); Leys et al. 2013 doi:10.1016/j.jesp.2013.03.013 (median/MAD);
Rousseeuw & Croux 1993 doi:10.1080/01621459.1993.10476408 (MAD at small n).
DOIs to be verified before they go into scripts/ls_citations.json.

Left/right pair check: on one section, one region drawn on both sides
(`side` = left and right): flag if the larger area is more than 1.5x the
smaller. Shrinkage and cutting angle largely cancel within a section, so this
is the tightest check available.

All thresholds live in the study config under a new optional block
`qc.roi_area.*` with these defaults; a config without the block uses the
defaults and is never rewritten for it.

## Approaches considered

1. **(chosen) One shared Python rule + a report stage after 05a + a JS port of
   the same rule in the curator.** The report is authoritative (true µm² from
   05a); the curator gives early warning. Cost: the rule exists twice (Python
   and JS), kept in step by a shared test table of cases run against both.
2. Curator only. Cheap, but the curator works in a per-section resized frame,
   it only sees the sections its browser holds, and nothing reaches the data.
3. Report only, inside 06a. Simple, but flags would arrive only after hours of
   nucleus detection, too late to fix outlines cheaply.

## The how

### Area units (important)

The curator draws in a 256-unit grid per section: each section is cropped to
its tissue box and resized to the grid (see `05a_roi_geometry.section_frame` and `grid_to_overview`,
`04a_reformat.reformat`). So a curator area is NOT comparable across sections
until scaled. The report uses 05a's `area_um2` (already correct). For the live
badge, 04l embeds, per section, the area factor µm² per grid unit²
(|det A| of the 05a section-to-CZI affine times BASE_PX_UM², the same affine
05a uses) into the page data. A section without the factor (page built before
this change, or no reformat entry) gets no badge until the page is rebuilt.

### Report stage

New script `scripts/05d_roi_area_qc.py`, stage id `roi_area_qc`, label
"05d  Check ROI areas per atlas plate", group Quantification, needs and
made_from `roi_geometry`. It runs in seconds and before the long 05c
detection, so outlines can be fixed first. Optional for running Measure (it
never blocks 05c).

Inputs (Claude's call): every `roi_boxes_<MARKER>.csv` (area_um2) plus the
export 05a actually consumed (`roi_regions_used_<MARKER>.csv`, and the
roi_plates file found the way 05a finds it) - never simply "the newest
export", which may postdate the measured areas. To join reliably, 05a
APPENDS `plate_id`, `side`, `part` and `roi_n` columns to roi_boxes on its
next run (appended columns, no number changes). For boxes written before
that, 05d matches box rows to the consumed regions rows by scene_uid + base
region + sec_x/sec_y, and says in its summary how many it could not match.

Outputs (in `results/qc/`):
- `roi_area_qc.csv`, one row per box row (so 06a can join on marker +
  roi_index; all rows of one unit carry the unit's result): roi_index,
  scene_uid, animal, marker,
  plate_id, region, side, area_um2, n_peer_rois, n_peer_animals,
  reference_um2, ratio, mod_z, rule (`ratio`/`robust`/`too_few_peers`),
  flag (blank/`check`/`strong`), lr_ratio, lr_flag, plate_interpolated, reason
  (plain English).
- `roi_area_qc.png`: per region, a log-area strip plot by plate, points
  coloured by animal, flagged points ringed. Group labels never shown.
- a short console summary ("12 of 410 ROIs flagged; 3 strong").

The shared rule lives in `scripts/ls_area_qc.py` (pure functions, no I/O) so
05d, 06a and tests use one implementation.

### Dataset columns

06a appends `qc_area_flag` and `qc_area_ratio` (and `qc_lr_flag`) to each ROI
row, read from `results/qc/roi_area_qc.csv` when present; blank when 05d has
not run. Appended columns only; every reader indexes by header. No number in
the dataset changes.

### Live curator badge

`roi_curator_page.html` gets a JS port of the rule. Peers = every section the
browser store holds with a plate and the area factor. When the current
section has flagged ROIs: a small warning tag next to the ROI's label on the
canvas and a line in the section's side panel ("Area 2.8x the median of 6
other fish on this plate"), recomputed when an outline or a plate changes.
Same for the L/R check. Warn only; nothing in the exports changes.

### App

The Results screen lists the QC CSV/figure like other outputs. A new (i) on
the stage explains the rule with the citations above.

## Compatibility

- Old configs: no `qc` block -> defaults, nothing rewritten.
- Old curation exports without `side` or `plate_interpolated`: those checks
  just have nothing to say.
- Old curator pages: no area factor -> no badge, no error.
- Old datasets: new columns appended only.

## Left to the builder

Exact visual style of the badge, plot layout, wording of the reason text,
where in the Results screen the files appear, test layout. Coordinate with
open PR #182 (renames study IDs in tests/fixtures): use made-up IDs.
