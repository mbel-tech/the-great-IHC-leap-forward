# Cutting a scene that holds two sections ("scissors") - design

Date: 2026-12-04. Asked for by the study owner in the project thread
"Split overviews holding two tissue sections".

## Why

A hand-drawn CZI scan region sometimes holds two tissue sections lying close
together. The whole pipeline treats one scene as one section (`scene_uid` is
the primary key everywhere), so such a scene becomes one curation picture with
two brains in it: 04a tilts and crops it around both, it can carry only one
atlas plate, and its ROIs and results are pooled. `01i_multisection_review`
already finds candidate scenes, but nothing ever split them.

The owner wants to cut such a scene in the ROI curator, by tracing a line from
one edge of the picture to the other, so the two halves become two sections
that are curated independently (own tilt, plate, ROIs, place in the strip,
results), while detection and measurement still read the same CZI scene at
native resolution.

## Goals

- A scissors tool in the ROI curator: click points from one edge of the
  section picture to the other (two clicks = a straight cut; more clicks to
  go around e.g. a pituitary hanging into the neighbour). Edit/undo before
  applying.
- Applying a cut turns the scene into two sections, `<uid>-1` and `<uid>-2`,
  rebuilt from the CZI at the usual resolution, and the curator reloads with
  both in the strip.
- A cut can be undone ("Join back"), restoring the parent scene.
- ROIs placed on a half land on the parent scene's CZI pixels exactly as any
  ROI does today.

## Non-goals

- No automatic splitting. 01i stays a reviewer's aid (see "Left to the
  builder" for an optional badge).
- No carry-over of curation into the halves (owner's choice, below).
- No cutting into more than two in one go. A half can itself be cut again only
  if that falls out for free; not a goal.
- No change to the atlas, detection model, positivity or statistics.

## Anti-goals

- Losing resolution anywhere: halves are rendered from the CZI like every
  other section; the blanking is a mask, never a resample.
- Silently moving any existing section's geometry, ROIs or results. A study
  with no cuts must produce byte-identical outputs.
- A half whose neighbour's nuclei get counted in its ROIs.

## Compatibility with studies already started (owner requirement, 2026-12-04)

The owner asked that this be completely compatible with studies already
started. Concretely:

- A study with no cuts behaves exactly as before: same manifest, focus.csv,
  reformat index, pictures, curator page behaviour, exports (no new columns
  unless the study has at least one cut), results. No migration, no config
  rewrite, no question asked on open.
- `scene_splits.json` and the curator key `ls_roi_curator_v1_cuts` are optional;
  their absence means "no cuts". No new required config key.
- Existing curation (`ls_roi_curator_v1` and the other keys), backups and
  exports from older versions load unchanged; 04q imports old exports as today.
- Old uids still parse (the `-N` part is optional in `UID_RE`).
- Cutting a scene in a started study touches only that scene and its two
  halves; every other section's geometry, curation and results stay as they
  were (checked by a test).

## Decisions taken with the owner (decision cards, 2026-12-04)

1. **Existing curation on a cut scene: both halves start fresh.** The parent's
   curation (landmarks, plate, ROIs, flags, rotation, manual order) is set
   aside in a backup before the cut is applied, and restored if the cut is
   joined back. Nothing is mapped onto the halves.
2. **Build: each half is its own scene row** (approach A). It points at the
   same CZI file and scene index as the parent; its overview picture is the
   parent's with the other side blanked. Every later step already works one
   scene at a time, so it runs unchanged on the halves. The parent leaves the
   analysis. (Rejected: approach B, keeping one scene with "parts" inside it,
   which every stage from 04a to the result tables would have to learn.)
3. **Names: `<parent uid>-1` and `-2`**, e.g. `LS53_s02a_sc03-1`. Half 1 is the
   upper one on the slide, or the left one when the cut runs mostly
   top-to-bottom.

4. **Paired studies: the owner cuts each scan themselves.** The cut is not
   carried to the partner pass. Halves pair by position once both passes of
   that scene are cut (see 02 pairing below); 04i then runs between paired
   halves exactly as between paired sections.

Proposed to the owner and not contradicted: the line is a clicked polyline,
edge to edge.

## Approaches considered

- **A. Half = own scene row with the other side blanked (chosen).** Small,
  central change: one module that knows about cuts, hooks where scene rows and
  overviews are made, and blanking where pictures are rendered straight from
  the CZI. Everything keyed by uid (04a, 04g/04j, 04n, 04o, 04p, 04r/04s, 04u,
  05a, 05c, 06a-06l) works as is. CZI coordinates stay exact because the half
  shares the parent's scene rectangle and overview size.
- **B. Parts inside one scene.** Every stage would need a part dimension;
  ~30 scripts and many new ways to misplace a coordinate. Rejected.
- **C. A mask only, one section.** Does not give two plates or two result
  rows, which is the point. Rejected.

## Design

### The cut record

`manifest/scene_splits.json`, owned by a new module `scripts/ls_split.py`:

```json
{"version": 1,
 "cuts": {"LS53_s02a_sc03": {
     "line_overview_px": [[x, y], ...],      // parent overview pixels, edge to edge
     "overview_size": [w, h],
     "halves": ["LS53_s02a_sc03-1", "LS53_s02a_sc03-2"],
     "at": "2026-12-04T09:12:00Z",
     "backup": "curation/cut_backups/LS53_s02a_sc03_<stamp>.json"}}}
```

The line is stored in the **parent's overview frame** (not the 256 curator
frame), because that frame is fixed by the scene rectangle and does not move
when 04a's tilt, a manual rotation or the render settings change. The curator
records its clicks in canonical frame coordinates; the apply step maps them to
the overview with the same grid -> overview map 05a uses
(`05a.grid_to_overview` on the reformat report), then extends the first and
last segments as rays to the overview border so the polyline always splits the
rectangle into exactly two polygons.

`ls_split` provides:
- `load()` / `save()` (atomic, like the curation store);
- `halves_of(uid)`, `parent_of(uid)` (`None` for an uncut scene);
- `half_polygon(uid)` -> the half's polygon in overview pixels;
- `half_mask(uid, shape)` -> boolean mask at any raster aligned to the overview
  (overview size, 04a's WORK_SIZE, or a CZI-derived raster via a supplied
  affine), so every caller blanks with one rule;
- `expand_scene_rows(rows)` -> replaces each cut parent's row with its two
  halves (all columns copied, `scene_uid` swapped, new columns `split_of` and
  `split_part`), keeping file order.

Which side is half 1: the half whose polygon centroid is higher on the slide
(smaller y); if the line runs more vertical than horizontal, the left one.

### Names

`ls_naming.UID_RE` gains an optional part: `_sc(?P<scene>\d+)(?:-(?P<part>\d+))?$`.
`scene_uid()` gets an optional `part` argument. `split_uid()` returns `part`
(`None` for an uncut scene). The existing validity regex already allows `-`.

### Where cuts are honoured

1. **00_manifest**: after building `scene_rows`, `ls_split.expand_scene_rows`.
   Re-running 00 keeps the halves.
2. **01_overviews**: for a half, render the scene exactly as for the parent,
   then set the other side to background (0) in every channel PNG it writes
   (`<uid>_DAPI.png` and the marker PNGs). Its focus.csv and saturation rows
   are the parent's, copied (see the builder check).
3. **Apply step** (no 00/01 re-run needed): writes the halves' manifest and
   focus rows and their blanked overview PNGs directly from the parent's
   existing PNGs and rows (`ls_split.apply_cut`), with no CZI pass, then the
   normal stages run (see "Apply chain" below). 00/01 produce the same result
   if re-run later.
4. **Renders straight from the CZI** must blank the neighbour too, through
   `ls_split.half_mask` mapped into their raster: 04o (`curation_render.source:
   czi`), 01l scene pictures, 04u ROI pictures, 06i whole-scene renderings.
   Blanked pixels are 0 (black), the same as outside-tissue padding today.
5. **Parent leaves the analysis**: the parent uid no longer appears in
   manifest_scenes.csv / focus.csv, so 04a, 04n etc. never see it. Stale parent
   outputs (sections PNGs, rgb pictures, outlines) are left on disk but are no
   longer referenced; 04p/Review list the parent as "cut into -1 and -2".
6. **Pairing (02)**: see the builder check and the paired-study decision.

Detection needs no change: 05a builds the half's grid -> CZI map from the
half's overview (same size and scene rectangle as the parent), and 05c's
off-tissue rule uses the half's own `tissue_overview.png`, in which the
neighbour is background. An ROI crossing the cut line is warned about in the
curator and refused by 05a (see the builder check).

### The curator (roi_curator_page.html + 04l)

- A **Scissors** button in the Section card (key `x`). In scissors mode,
  clicks on the section picture add points; the line is drawn live; Backspace
  removes the last point; Esc leaves; a point near the picture edge snaps to it.
  The cut is valid when the first and last points are on (or snapped to) the
  edge and the line does not cross itself.
- **Apply cut** (enabled when valid) confirms: "Cut LS53_s02a_sc03 into two
  sections? Its regions, plate and flags will be set aside in a backup and both
  halves start blank." Then it saves the cut to a new curator key
  `ls_roi_curator_v1_cuts` (`{uid: [[u, v], ...]}`, canonical frame) and asks
  the app to apply it.
- The app (an "Apply cuts" button in the curator bar, like Done/Share, and
  the page's `applyCuts()` call) runs the apply chain listed in the builder
  check for all pending cuts and rebuilds the curator page. Progress shows in
  the app's usual runner. Outside the app, `python scripts/04y_split_scenes.py
  --apply` does the same.
- A cut half shows a small "cut from sc03" badge and a **Join back** button,
  which removes both halves (their curation is backed up first), restores the
  parent row and the parent's backed-up curation, and rebuilds.
- Manual section order (PR #174): the halves take the parent's place in the
  order (half 1 then half 2); the parent's order entry is dropped.
- Shotgun deck and Review grid show the halves as ordinary sections.

`ls_roi_curator_v1_cuts` is added to `app/state.py` KEYS (and QUIET_KEYS) so
it is filed per study like the other curator keys.

### Exports

Unchanged in shape: halves are rows with their own uid. Only in a study that
has at least one cut, two new columns in
`roi_regions` / `roi_plates` / sections exports: `split_of` (parent uid or empty)
and `split_part` (1/2 or empty), so a downstream reader can regroup by physical
scene. Importing an export (04q) that names a half whose cut no longer exists
refuses that row with a clear message.

## Fable's builder check (2026-12-04) and how each point is settled

Answered or settled as my call (marked "call"):

- **Vocabulary (call).** `app/cut_apply.py` already means the positivity
  "cut k". Code says *split*: module `scripts/ls_split.py`, columns
  `split_of` / `split_part`, stage `04y_split_scenes.py`. The curator's words
  stay "Scissors", "Cut in two", "Join back".
- **Where the cut record lives (call).** The curator key
  `ls_roi_curator_v1_cuts` is the source of truth, so it travels with the
  project file like all curation. After apply, each entry holds the
  canonical-frame clicks *and* the line in parent overview pixels, the halves
  and the backup. `manifest/scene_splits.json` is a derived copy the stages
  read; 04y rewrites it from the key.
- **Page side (call).** The page itself moves the parent's entry out of
  `ls_roi_curator_v1` into `ls_roi_curator_v1_cut_backups` before saving the
  cut, so the open page never writes the parent's curation back (Fable B5).
  A new state-bridge slot `applyCuts()` asks the app to run 04y; outside the
  app the curator shows the command to run.
- **Mapping clicks (call).** 04y rebuilds the parent's reformat report the
  way 05a.section_frame does and refuses the cut, with a message, if the
  recorded angle no longer reproduces (Fable B6).
- **Apply chain (call).** No new incremental 04a mode: 04a states on purpose
  that it writes the index only on a full pass. Applying runs the normal
  stages in their normal order, which skip finished work where they already
  do: 04y (rows, overviews, saturation row and clipped mask copied and
  blanked from the parent, focus row copied), then 02 (paired only), 04g/04j
  if switched on, 04a full pass per marker, 04i (paired only), 04m, 04n, 04o,
  04l page rebuild, 04r. With unchanged inputs those passes leave every other
  section as it was (test). Cuts can be drawn on several scenes and applied
  together in one run. Expect minutes, not seconds.
- **Focus/saturation rows (call).** Halves copy the parent's rows (8-bit PNGs
  cannot re-measure); 01 does the same for a half instead of re-measuring, so
  re-running 01 gives the same rows. Join back restores the parent's rows from
  the backup, no CZI pass (Fable B3).
- **01 --force display ranges (call).** The display-range sample is drawn
  from the pool with halves replaced by their parent, so cutting never changes
  any other section's overview (Fable B4).
- **Section order (call).** Halves keep the parent's `section_order`; the
  strip and exports sort by (`section_order`, `split_part`). No renumbering of
  later sections. If PR #174 (manual order, still a draft) lands first, the
  halves take the parent's manual slot.
- **02 pairing (call, follows the owner's paired-study answer).** Parents are
  paired exactly as today: the median-spacing, variant-count and centre
  matching use parent scenes only, so no other pairing, variant choice or
  `section_uid` changes. Then, when a pair's scenes are BOTH cut, each half
  pairs with the partner half whose polygon centroid (in slide microns,
  through 02's own offset) is nearest; a half's `section_uid` is the parent's
  plus `-1`/`-2`. When only one side is cut, its halves and the uncut partner
  are all left unpaired (listed as such, as 02 lists unmatched sections
  today), and the curator shows on both a note "partner scan not cut yet".
- **Reagent controls (call).** A control scene flagged by uid passes its
  status to both halves through `parent_of`.
- **ROI crossing the cut (call).** 05c's per-section stretch reads whole
  boxes, so an ROI crossing the cut line is a real error: the curator shows a
  warning on it, and 05a refuses to place an ROI on a half whose box reaches
  more than 5% into the other half.
- **Exports (answered).** `split_of` / `split_part` columns appear only in a
  study with at least one cut; 04q reads them when present.

Theirs (answered, decision 4 above).

## Left to the builder

- Whether 01's focus row for a half is re-measured or copied.
- Exact edge-snap distance and line styling.
- New stage number/name for the apply step (04y proposed) and its log text.
- Tests: `ls_split` geometry (ray extension, two polygons, which side is 1,
  mask at different rasters), UID round trip, `expand_scene_rows`, apply +
  join back round trip leaving a no-cut study byte-identical, and 05a placing
  an ROI on a half at the same CZI pixels as on the parent.
- Optional: a "may hold two sections" badge from 01i's review CSV.
