# ROI proposals from the atlas outline fit

Status: design, awaiting the owner's approval. 2026-12-15.

## Why

Drawing every ROI by hand in the ROI curator is the slowest step of a study. The
owner wants the curator to draw the ROIs for them, with region shapes that follow the
atlas closely (more corners than the 4-6 corner shapes drawn by hand), and to check
and fix them rather than draw from scratch. Sections whose plate is interpolated must
get proposals too.

## Goals

- For every section with a plate (assigned, interpolated or kept), offer one proposed
  polygon per selected region and lobe, placed on the section from the atlas.
- Accepting a proposal is one key or one click; fixing it uses the existing Move and
  Reshape tools.
- Record how much each accepted proposal was edited, so the method can be judged and a
  model can later be trained on the study's own fluorescence sections.

## Non-goals

- No model training in this work. No segmentation model (see Approaches).
- No automatic plate assignment (measured to fail; see 04l's docstring).
- No change to how ROIs are measured (05a/05c) or what counts as an ROI.

## Anti-goals (would make this a failure even if it works)

- **An ROI nobody accepted reaches an export or a measurement.** 04l once warped every
  seed onto the section and the untouched ones were exported as if measured; that was
  removed. Proposals are never stored in the curation record and never exported.
- A started study changes behaviour, loses curation, or needs its files rewritten.
- Section images leave the computer without the user saying so, for that study.

## Constraints

- Every change must keep started studies working: existing curation, configs, exports
  and imports read exactly as before.
- Must work for every atlas kind: seed-dot atlases (salmon, regions as seed hulls) and
  polygon atlases (Wullimann, Teleocichla, imported ones), including mirrored halves.
- The public repository must not name the owner's own study (fish ids, counts).
- Runs on a laptop CPU. No GPU needed.

## What was tested first (2026-12-15, 12 sections, 35 hand ROIs)

Overlap (IoU) with the hand-drawn ROIs:

| Proposal | Mean IoU |
|---|---|
| Hand ROI moved by a rough fit error (shift/scale up to ~12%, rotation up to 8°) | 0.68 |
| Same, then refined by SAM 3 (box, points or mask prompt) | 0.42-0.66 |
| SAM 3 with a perfect box around the hand ROI | 0.44 (the box alone: 0.55) |
| SAM 3 with one point | 0.13 |
| Claude, blind, from plate + section (8 sections) | 0.24 |

SAM 3 segments what has visible edges (lobes, tissue pieces, stitching tiles). Dl, Dm,
POA and TN have no visible border in the staining, so it moves a good outline away
from the region. Claude placed regions in the right strip on intact sections
(centres 0.1-0.5 mm off) and failed on torn or folded ones.

## Approaches

1. **Atlas outline fit (chosen).** Fit the plate's brain silhouette to the section's
   tissue outline (04r), carry the region outlines through the fit, offer them as
   proposals. Cheap, offline, repeatable, works with any atlas, and the landmark fit
   the curator already has takes over when the user places landmarks.
2. **Vision model guess (deferred by the owner).** Claude sees section, plate
   with regions, and the atlas proposal, and returns corrected polygons. Costs API use
   and sends pictures off the computer, so it is opt-in.
3. **Segmentation model (SAM 3 or similar).** Rejected for now by the test above.
   Revisit only fine-tuned on accepted ROIs (Colab), which this design collects.
4. **Intensity registration (04e elastix).** Rejected: stays QC only; plates are Nissl
   drawings and sections fluorescence, and it was never shown to work on this data.

The owner picked 1 + 2 on 2026-12-15, then deferred 2.

## Design

### A. Where the fit runs: in the curator page (builder-check ruling)

The fit runs in the page's JavaScript, for the plate the page is showing. Reasons:
the section's plate (assigned, kept or interpolated) only exists live in the page
(interpolation, hand order and PR #201's auto-assign live there and reach disk only at
export); the page already fetches 04r's tissue outline per section; and the browser
route (`serve_curators.py`) cannot run a stage. So proposals follow the plate slider
and interpolation live, work in the app and in a plain browser, and need no new
stage for the atlas part.

Inputs per section:
- the tissue outline `outlines/auto/<uid>.json` (04r), already fetched by the page;
  no outline -> no proposal, and the page says to run Tissue outlines;
- the plate the page shows for the section (never one it is not showing);
- the study's selected regions, with region groups applied as today;
- region shapes the page already has: seed hulls (`region_hulls`) for seed atlases,
  polygons for polygon atlases, per lobe/part, names through the alias map;
- each plate's brain SILHOUETTE, computed by 04l at page build and embedded with the
  plates: polygon atlases from the union of their outlines (micrograph half
  excluded); seed atlases from the plate picture (non-background pixels, holes
  filled), simplified to a ring in plate fractions. Cached per plate set under
  `<out_root>/atlas/<set>/silhouettes.json`; a started study gets it at its next
  Build page (the existing "page made by an older version" notice covers this).

Fit, on small rasters (~256 px), in curator picture pixels:
1. Start from the section's view rotation (`rot`, set by the user in the Prepare
   step) and try both mirror states and 0/180 degrees.
2. Similarity start from silhouette moments (centroid, main axis, area ratio).
3. Refine an affine by maximising a trimmed (robust) overlap of the two silhouettes,
   so a torn-off or missing piece does not pull the fit.
4. Fit each half (left/right of the fitted midline) separately as an affine and keep
   it when it scores better, because the two telencephalic lobes are often apart.
5. If the section has 3+ landmark pairs, use the page's existing landmark transform
   (affine below 6 pairs, TPS from 6) instead.
6. Score = trimmed overlap. Below a threshold the proposals are marked low confidence.

The result is cached per section+plate in memory (and optionally in localStorage under
its own key, never in the curation record). Region rings are densified to a corner
every ~15 px (cap ~60) so Reshape has corners to grab. Switch: a page toggle
"Proposals", plus `steps.roi_proposals` in the study config read at page build; off by
default, so a started study looks the same until switched on.

### B. Curator page

- Draws each proposal for the shown plate as a dashed outline in its region colour;
  low-confidence ones fainter. Hidden for a region+side already drawn on that section.
- Accept: click a proposal then the accept key, or "Accept all" for the section. An
  accepted proposal becomes an ordinary polygon in the record, plus `src`
  (`atlas_fit` or `landmarks`), `src_score` and `src_v` (the proposal's
  corners as accepted, kept to measure edits). From then on it is the user's ROI.
- Accepting counts exactly like drawing an ROI on the shown plate (PR #201 rules:
  it freezes an interpolated plate). Merely viewing a section, or the proposal being
  computed, never stores anything (guards the plate-overwrite bug fixed in PR #195).
- New keys go in the page's `KEYS` table and its shortcut popup test.
- Export: `roi_regions.csv` gains trailing `roi_source`, `roi_source_score` and
  `roi_source_iou` (overlap of `src_v` with the final shape, 1.0 if untouched),
  written only when any ROI has a source (same pattern as `plate_interpolated`).
  04q and the app's Bring in keep `src*` when present and ignore their absence.

### C. Vision guess: deferred

The owner chose atlas proposals plus a Claude guess, then (2026-12-15) said to skip
Claude for now. Not built. Kept compatible: `src` already allows a future `vision`
source, and the open question (whose API key and route) stays open.

### D. Measuring the method as it is used

`roi_source_iou` (section B) tells us, study by study, how good the proposals are,
without a separate test. Feeding proposals into the training examples (04s, relay
schema 1) is a FOLLOW-UP, not part of this work: today 04s writes an example only
for a checked tissue outline, and the deployed relay accepts schema 1 only.

## Compatibility

- Nothing changes until `steps.roi_proposals` is switched on.
- New files only (`atlas/<set>/silhouettes.json`); no
  existing file rewritten. The record gains optional fields on polygons only.
- Exports add trailing columns only when used. Older readers see what they always saw.

## Tests

- Fit: warp a plate silhouette by a known affine (and tear a piece off), recover the
  transform within tolerance; mirrored and 180° cases; per-half fit.
- Seed and polygon atlases, region groups, renamed regions.
- Page (tests/*.test.js): proposal shown, hidden when drawn, accept/accept all,
  `src` stored, plate frozen, export columns present only when used, old record reads.
- A local benchmark script that reproduces the IoU table above on a study (results
  stay out of the repository).

## Owner decisions

- Vision guess: skipped for now (2026-12-15).

## Left to the builder

Thresholds, densify spacing, the trimmed-score details, key letters (no collisions),
dash styles, how many neighbouring plates to precompute, file layout inside the
proposals JSON.
