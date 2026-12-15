# ROI Proposals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The ROI curator proposes each selected region's ROI on a section by fitting the plate's brain silhouette to the section's tissue outline. The user accepts a proposal with one key or fixes it after accepting.

**Architecture:** 04l embeds a brain silhouette per plate, computed in Python once per plate set and cached. The page fits silhouette to tissue outline in JavaScript for the plate it shows, carries the region hulls or polygons through the fit, draws them dashed, and turns an accepted one into an ordinary polygon record with `src*` fields. The export adds trailing columns only when any ROI has a source.

**Tech Stack:** Python 3 (numpy, Pillow; already dependencies), the generated page `scripts/roi_curator_page.html` (plain JS), node test harness `tests/harness.js`, `tests/run.sh`.

**Spec:** `docs/superpowers/specs/2026-12-15-roi-proposals-design.md`

## Global Constraints

- Started studies keep working: existing records, configs, exports and imports read exactly as before; nothing changes until `roi_proposals.enabled` is true.
- No proposal is ever written to the curation record or an export unless accepted. Viewing a section or computing a proposal stores nothing.
- Works for seed atlases (hulls) and polygon atlases (incl. mirrored/micrograph-half plates), region groups and region renames, exactly as the page resolves them today (`hullFor`, `renamedOn`, alias map).
- New export columns are appended, written only when used: `roi_source`, `roi_source_score`, `roi_source_iou`.
- No study-specific names (fish ids, counts) in code, tests, docs or commit messages.
- New keys: `y` accept the selected proposal, `Y` (shift+y) accept all on the section, `j` proposals on/off. Every key gets a `KEYS` row (keys_table test).
- Config switch is `roi_proposals.enabled` (bool, default false). It is NOT a `steps.*` entry, because there is no stage. This deviates from the spec's wording on purpose.
- Python tests are pytest-style but must run as scripts via `tests/_plainrun.py` (CI has no pytest).

## Review Focus

1. A section in several torn pieces, or with one lobe missing: the trimmed fit must not drag the proposal onto the wrong piece. Expected: score drops and the proposal is marked low. Pinned in Task 2 (`torn piece`).
2. No 04r outline for a section, or the page opened from `file:`: no proposal, and the status line says to run Tissue outlines. No error. Pinned in Task 3.
3. A page built before this change, or a plate with no `sil`: proposals are silently absent and nothing else changes. Pinned in Tasks 1 and 3.
4. The outline frame differs from the picture frame (04r wrote at another size): rings are scaled with the same `k` that `outlineSetAuto` uses. Pinned in Task 3.
5. A polygon plate that draws one hemisphere beside a micrograph: the silhouette excludes the micrograph half and the fit uses `atlas_polygon_mirror` as the page does. Pinned in Task 1.

---

### Task 1: Plate silhouettes, embedded by 04l, behind a config switch

**Files:**
- Create: `scripts/ls_silhouette.py`
- Modify: `scripts/04l_roi_curator.py` (plate payload ~line 1115, template vars ~line 1560), `scripts/ls_config.py` (new Key next to `training.save_examples`)
- Test: `tests/test_silhouette.py`

**Interfaces:**
- Produces: `picture_silhouette(path: str) -> list[list[float]]` (one outer ring, plate fractions, holes filled, simplified to ~1.5 px, at most 200 points); `polygon_silhouette(polys: list[list[list[float]]], micrograph_half: str|None) -> list[list[float]]` (union outer ring in fractions; `micrograph_half` "left"/"right" drops that half); `silhouettes(set_dir: str, plates: list[dict]) -> dict[str, list]`, caching in `<set_dir>/silhouettes.json` keyed by plate id and plate fingerprint `fp`. Each plate dict in the page gains `"sil": ring` (or `[]`). The template gains `__PROPOSALS__` (bool from `roi_proposals.enabled`).

- [ ] **Step 1: Write failing tests** in `tests/test_silhouette.py`:
  - `test_picture_blob_with_hole`: a 400x300 white PNG with a dark ellipse (center 200,150, axes 120x80) and a white hole inside. The ring area as fraction is within 3% of the ellipse's area fraction (hole filled).
  - `test_polygon_union`: two touching squares give one ring whose area equals the sum within 1%.
  - `test_micrograph_half_dropped`: polygons only on x<0.5 plus `micrograph_half="right"`, and the ring's max x ≤ 0.5.
  - `test_cache_reused`: a second call with the same `fp` does not reopen the image (monkeypatch the open function to raise).
  - `test_page_without_switch`: building the page with a config lacking `roi_proposals` gives `__PROPOSALS__` false, and the build succeeds (use `tests/_curator_study.py` fixture).
- [ ] **Step 2: Run them to confirm they fail:** `python tests/_plainrun.py tests/test_silhouette.py`. Expected: ImportError / failures.
- [ ] **Step 3: Implement `ls_silhouette.py`.** Background = pixels near white (all channels > 235) after a 3 px median, flood-fill from the border, keep the largest component, fill holes, trace the outer boundary with `ls_outline.mask_to_rings` (reuse, don't re-implement), convert to fractions. Polygon union: rasterise at 1000 px on the long side, then the same path.
- [ ] **Step 4: Wire 04l.** Call `silhouettes()` once per build, add `"sil"` to each plate dict, and add the `roi_proposals.enabled` Key (bool, default False, label "Propose ROIs from the atlas", consumers ["04l"], note: "Off by default. Proposals are only shown; nothing is saved until you accept one."). Add `__PROPOSALS__` to the template map.
- [ ] **Step 5: Run the tests:** `python tests/_plainrun.py tests/test_silhouette.py`, then `bash tests/run.sh` to confirm the existing suites still pass. Expected: all pass.
- [ ] **Step 6: Commit** `git add scripts/ls_silhouette.py scripts/04l_roi_curator.py scripts/ls_config.py tests/test_silhouette.py && git commit -m "ROI proposals: plate silhouettes in the curator page"`

### Task 2: The fit (pure functions in the page)

**Files:**
- Modify: `scripts/roi_curator_page.html` (new block after `tpsApply`, ~line 3010)
- Test: `tests/proposals_fit.test.js`

**Interfaces:**
- Consumes: plate `sil` (Task 1); 04r rings as the page holds them (`AUTO_OUTLINE[uid].rings`, flat `[x,y,...]`, frame pixels).
- Produces:
  - `fitSil(sil: number[][], P: {w,h}, rings: number[][], opts: {rot: number}) -> {T: {kind:"affine", a:number[3], d:number[3]}, halves: [T,T]|null, score: number, low: boolean}|null`. T maps plate pixels to section pixels in the same `{a,d}` form `affine()` returns, so the existing apply code works.
  - `applyFit(F, px, py) -> [x, y]`: uses `halves[side]` when present, choosing the side by the fitted midline.
  - `densify(v: number[], step: number, cap: number) -> number[]`.
  - Constants: `PROP_RASTER = 256`, `PROP_TRIM = 0.2`, `PROP_MIN_SCORE = 0.6` (builder may tune; tests use the constants by name).

- [ ] **Step 1: Write failing tests** (`tests/proposals_fit.test.js`, `load()` the functions as in `outline.test.js`):
  - `known affine`: warp a two-lobe silhouette by scale 1.3, rotation 25°, shift (80, -40), and rasterise it as the "tissue" ring. `fitSil` recovers each plate corner within 3% of the plate diagonal, and `score > 0.85`.
  - `mirrored and upside down`: the same with x mirrored and rotated by 180°. Recovered within 3%.
  - `torn piece`: remove 25% of one lobe from the tissue. The fit is still within 5% on the intact lobe, and `score < ` the intact score.
  - `lobes apart`: move one lobe 15% outward. `halves` is non-null, and the corners of each lobe are within 4%.
  - `garbage`: tissue is a small square far from any brain shape. `low === true`.
  - `densify`: a 4-corner 300 px square with step 15 has ≥ 60 points, capped by `cap`.
- [ ] **Step 2: Run:** `node tests/proposals_fit.test.js` (after `bash tests/run.sh` builds the page). Expected: FAIL, functions undefined.
- [ ] **Step 3: Implement.** Rasterise both shapes on a `PROP_RASTER` grid in section space. Start candidates: the view rotation `rot` ±0/180°, each mirrored and not, from moments (centroid, main-axis angle, sqrt of area ratio). For each candidate, Nelder-Mead over 6 affine parameters maximising the trimmed overlap: Dice computed after dropping the `PROP_TRIM` fraction of tissue pixels farthest from the warped silhouette. Keep the best candidate. Then refit each side of the fitted midline separately, starting from the global fit, and keep the halves if the combined score improves by more than 0.02. `low = score < PROP_MIN_SCORE`.
- [ ] **Step 4: Run tests:** `node tests/proposals_fit.test.js`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "ROI proposals: silhouette-to-outline fit"` (plus `git add` of the test).

### Task 3: Proposals in the curator (show, accept, freeze plate)

**Files:**
- Modify: `scripts/roi_curator_page.html` (drawing in `drawSec`, keydown handler ~line 6927, `KEYS` ~line 7144, a "Proposals" tile in the Curate panel, (i) help text)
- Test: `tests/proposals.test.js`

**Interfaces:**
- Consumes: `fitSil`, `applyFit`, `densify` (Task 2); existing `plateAt`, `hullFor`, `sideOf`, `affine`/`tps` landmark fit, `ownPlate`, `undoMark`, `polysOf`, `save`.
- Produces: `proposalsFor(uid) -> [{region, part, roi, pid?, side, v:number[], src:"atlas_fit"|"landmarks", score, low}]` (cached per uid+plate id+outline frame in a page-level `PROPOSALS` map, never in `S`); `acceptProposal(uid, i)`; `acceptAllProposals(uid)`; `proposalsOn` (bool, starts at `__PROPOSALS__`, toggled by `j`, persisted under its own localStorage key `ls_roi_curator_v1_props`). Accepted record = the `commitPoly` record shape plus `src`, `src_score`, `src_v` (copy of `v` at acceptance).

- [ ] **Step 1: Write failing tests** (`tests/proposals.test.js`):
  - Viewing a section with a plate and an outline (`outlineSetAuto`) leaves `"polys" in st(uid)` false and `S[uid]` unchanged (`recJson` before and after are equal).
  - `proposalsFor` returns one entry per selected region per part on the shown plate, and none for unselected regions.
  - With 3 landmark pairs, `src === "landmarks"`.
  - `acceptProposal` adds a poly with `src`, `src_score`, `src_v`, `pl === plateAt(s).id`, and that region+side is no longer proposed.
  - On an interpolated section, accepting makes the plate owned (same assertion style as `interp_assigned.test.js`).
  - `undoLast()` after accept removes the poly.
  - With no outline: `proposalsFor` is `[]` and `status()` text mentions "Tissue outlines".
  - Outline written at 768 while the picture is 1536: proposal coordinates are in 1536 space (scaled by `k`).
  - A plate without `sil` (old page): `[]`, no throw.
  - `j` toggles `proposalsOn`; `y` accepts the selected proposal; `Y` accepts all. `keys_table.test.js` still passes.
- [ ] **Step 2: Run:** `node tests/proposals.test.js`. Expected: FAIL.
- [ ] **Step 3: Implement.** Region shapes come from the shown plate's hulls through `hullFor`'s name rules. Polygon plates use their polygons, and seed plates their convex hulls, mapped with the fit (`applyFit`) or the landmark transform, then `densify(…, 15*imgK(), 60)`. Draw proposals as dashed outlines in the region colour (alpha 0.4 when `low`). Clicking inside one selects it, smallest first, like Move mode does. Accepting goes through a function that mirrors `commitPoly`'s record building (refactor the shared part into `polyRecord(s, h, v)` instead of copying it). Accepting calls `ownPlate(s)` and `undoMark`.
- [ ] **Step 4: Run:** `node tests/proposals.test.js` and `bash tests/run.sh`. Expected: all pass.
- [ ] **Step 5: Commit** `git commit -am "ROI proposals: show and accept in the curator"`.

### Task 4: Export columns and import round-trip

**Files:**
- Modify: `scripts/roi_curator_page.html` (export rows ~line 7274 and the polygon row writer), `scripts/04q_import_curation.py`, `app/import_exports.py`
- Test: extend `tests/curator_exports.test.js`; create `tests/test_import_roi_source.py`

**Interfaces:**
- Consumes: poly fields `src`, `src_score`, `src_v` (Task 3).
- Produces: in `roi_regions.csv`, trailing columns `roi_source`, `roi_source_score`, `roi_source_iou`, present only when some poly has `src`. `roi_source_iou` = polygon IoU of `src_v` and the final `v` (1.0 untouched), computed by `polyIou(a, b)` on a raster of the union's bounding box (≥ 256 px on the long side).

- [ ] **Step 1: Write failing tests:** an export with no `src` anywhere has a header identical to today's (compare against the golden header in the existing test). With one accepted proposal, the three columns are last, the untouched ROI has `roi_source_iou` = 1, and an ROI with one corner moved 20% has a value < 1. In Python, 04q importing that CSV restores `src`/`src_score` on the poly, and importing an old CSV without the columns gives polys with no `src` key.
- [ ] **Step 2: Run:** `node tests/curator_exports.test.js` and `python tests/_plainrun.py tests/test_import_roi_source.py`. Expected: FAIL.
- [ ] **Step 3: Implement** the columns, following the `plate_interpolated` pattern (~line 7587), and the importer read with `row.get(...)`.
- [ ] **Step 4: Run** both suites and `bash tests/run.sh`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "ROI proposals: source columns in roi_regions and import"`.

### Task 5: Docs and a local benchmark

**Files:**
- Modify: `docs/guides/user-guide.md` (curator section), `docs/guides/technical-guide.md` (04l, roi_regions columns, config key), the page's (i) text for the Proposals tile
- Create: `scripts/bench_roi_proposals.js` (node; not a stage, not run by CI)

**Interfaces:**
- Consumes: a study's `curation/ls_roi_curator_v1.json` (study key `_studies`), the built page script from `tests/build/`, `outlines/auto/*.json`.
- Produces: a printed table of per-region IoU between proposals and the hand-drawn polygons. Usage: `node scripts/bench_roi_proposals.js <out_root> [--limit N]`.

- [ ] **Step 1:** Write the docs. Say what proposals are, that they're off by default, the `y`/`Y`/`j` keys, that nothing is saved until accepted, and what the new columns mean. Keep it generic, with no study names.
- [ ] **Step 2:** Write the benchmark. Load the page script with the harness stub, then for each section with hand polygons call `proposalsFor` and score each region against the union of hand polygons on that plate. Print the mean, the median and the count.
- [ ] **Step 3:** Check that the docs drift test and `bash tests/run.sh` still pass.
- [ ] **Step 4: Commit** `git commit -am "ROI proposals: docs and local benchmark"`.
