# Cutting a scene into two sections ("scissors") - Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the operator cut a CZI scene that holds two tissue sections into two sections (`<uid>-1`, `<uid>-2`) from the ROI curator, each curated and measured on its own against the parent's CZI pixels.

**Architecture:** A half is an ordinary scene row (same CZI file and scene index as its parent) whose overview PNGs have the other side blanked; every uid-keyed stage then runs unchanged. One module, `scripts/ls_split.py`, owns the geometry and the record; 00/01/02 honour it; a new stage `04y_split_scenes.py` applies and joins back cuts; the curator page draws the line and the app runs the normal Prepare chain afterwards.

**Tech Stack:** Python 3 (numpy, PIL, scipy already used), the curator page's plain JS (tests via node + tests/harness.js), PySide6 app.

**Spec:** `docs/superpowers/specs/2026-12-04-scene-cuts-design.md` (read it first; its "Fable's builder check" part holds most of the calls).

## Global Constraints

- A study with no cuts produces byte-identical outputs: manifest, focus.csv, saturation_raw.csv, pairs.csv, page, exports (no new columns), results. No migration, no new required config key, no prompt on open.
- Halves are named `<parent uid>-1` / `-2`. Half 1 = the half whose centroid is higher on the slide (smaller y); if the line runs more vertical than horizontal (|dx| < |dy| between its end points), the left one.
- Code vocabulary is *split* (`ls_split`, `split_of`, `split_part`, `04y_split_scenes.py`, `manifest/scene_splits.json`); the page says "Scissors", "Cut in two", "Join back". `app/cut_apply.py` is unrelated (positivity cut k) - do not touch it.
- Never resample to blank: blanking is a mask applied at the raster being written. Overview PNGs of a half keep the parent's full size (05a checks it at `05a_roi_geometry.py:765-768`).
- Cutting curation: the parent's curation goes to a backup, both halves start blank; join back restores it.
- Paired studies: each pass is cut by hand; halves pair only when both passes of that pair are cut.
- New Python tests: pytest-style, runnable as plain scripts via `tests/_plainrun.py` (CI has no pytest); `LS_CONFIG_STRICT=1` - tests write their own config (see `tests/_fixture.py`).

## Review Focus

1. **A study already in progress with no cuts** - every stage output and the page's exports stay byte-identical. Test in Task 1 (`expand_scene_rows` identity), Task 2 (01 rows/PNGs), Task 4 (pairs.csv), Task 7 (export headers).
2. **A cut line that does not reach the edge, crosses itself, or leaves one side with no tissue** - refused with a plain message, nothing written. Tests in Task 1 (geometry) and Task 3 (apply refuses empty half).
3. **The parent's reformat no longer reproducing** (masks changed since the picture) - 04y refuses that cut and keeps it pending. Test in Task 3.
4. **Re-running 00 / 01 / 01 --force after a cut** - halves survive, parent does not reappear, other sections' display ranges and PNGs do not move. Tests in Task 2.
5. **An ROI drawn across the cut line** - warned in the page, refused by 05a when > 5% of its box lies in the other half. Tests in Task 5 and Task 7.

---

### Task 1: `ls_split` geometry, record and names

**Files:**
- Create: `scripts/ls_split.py`
- Modify: `scripts/ls_naming.py:36-39` (`UID_RE`), `:112-124` (`scene_uid`), `:127+` (`split_uid`)
- Test: `tests/test_split_geometry.py`, extend `tests/test_slide_naming.py`

**Interfaces:**
- Produces:
  - `SPLITS_JSON = "manifest/scene_splits.json"` (relative to out_root); `CURATOR_KEY = "ls_roi_curator_v1_cuts"`; `BACKUP_KEY = "ls_roi_curator_v1_cut_backups"`.
  - `extend_to_edges(points: list[(float, float)], w: int, h: int) -> list[(float, float)]` - first/last segment extended as rays to the rectangle border; raises `SplitError` if the polyline crosses itself or has < 2 points.
  - `half_polygons(line, w, h) -> (poly1, poly2)` - the two polygons (overview px) of the rectangle, numbered by the half-1 rule.
  - `half_mask(poly, shape, to_poly=None) -> np.ndarray[bool]` - rasterised at `shape` (h, w); `to_poly` optional callable mapping raster pixel centres to the polygon's frame (for non-overview rasters); pixel centre convention (+0.5).
  - `load(out_root) -> dict` / `save(out_root, rec)` (atomic via `ls_io`); record shape as in the spec ("The cut record"), plus per cut `"parent_rows": {"manifest": {...}, "focus": {...}, "sat": {...}}` for join back.
  - `parent_of(uid) -> str | None`, `part_of(uid) -> int | None` (pure name functions via `ls_naming.split_uid`); `halves_of(rec, uid) -> list[str]`; `polygon_of(rec, uid)`.
  - `expand_scene_rows(rows, rec) -> list[dict]` - each cut parent row replaced by two half rows (`scene_uid` swapped, `split_of`, `split_part` added); **rows unchanged (same objects, no new keys) when `rec` has no cuts**.
  - `collapse_rows(rows) -> (parents: list[dict], halves_by_parent: dict)` - inverse used by 01 and 02.
  - `class SplitError(ValueError)`.
  - `ls_naming.scene_uid(parsed, scene_index, part=None)`; `split_uid` returns key `part` (`None` when uncut); `UID_RE` = `r"^(?P<subject>[^_]+)(?:_s(?P<slide>\d+)(?P<replicate>[A-Za-z]*))?_sc(?P<scene>\d+)(?:-(?P<part>\d+))?$"`.

- [ ] **Step 1: Write failing tests** in `tests/test_split_geometry.py`:
  - `test_straight_horizontal_cut`: w=100,h=80, line [(0,40),(100,40)] → two polygons; areas 4000 each ±1; half 1 polygon's centroid y < 40.
  - `test_vertical_cut_left_is_one`: line [(30,0),(30,80)] → half 1 centroid x < 30.
  - `test_short_line_extended`: line [(10,40),(90,42)] reaches x=0 and x=100 after `extend_to_edges`.
  - `test_polyline_detour`: 4-point line around a notch → mask areas sum to w*h exactly, no pixel in both.
  - `test_self_crossing_refused`: raises `SplitError`.
  - `test_expand_identity_without_cuts`: `expand_scene_rows(rows, {"version":1,"cuts":{}})` returns rows whose dicts equal the input and have no `split_of` key.
  - `test_expand_and_collapse_roundtrip`: one cut parent among three rows → 4 rows, order kept (halves where the parent was), `collapse_rows` gives the 3 parents back.
  - In `test_slide_naming.py`: `split_uid("LS53_s02a_sc03-1")["part"] == 1`, `split_uid("LS53_s02a_sc03")["part"] is None`, `scene_uid(parsed, 3, part=2) == "LS53_s02a_sc03-2"`.
- [ ] **Step 2: Run** `python tests/test_split_geometry.py` and `python tests/test_slide_naming.py` → fail (module missing / part key missing).
- [ ] **Step 3: Implement** `ls_split.py` and the naming change. Rasterise with `PIL.ImageDraw.polygon` on a supersampled grid only if needed; the exactness test requires both masks come from ONE rasterisation (mask2 = ~mask1 inside the rectangle).
- [ ] **Step 4: Run both** → `ALL PASS`.
- [ ] **Step 5: Commit** `feat(split): geometry, record and -N scene names`.

### Task 2: 00 manifest and 01 overviews honour cuts

**Files:**
- Modify: `scripts/00_manifest.py` (after `scene_rows` is complete, before `_write_csv(... manifest_scenes.csv ...)` at ~:1041), `scripts/01_overviews.py` (`display_sample` ~:407, `export` ~:604-770)
- Test: `tests/test_split_manifest_overviews.py`

**Interfaces:**
- Consumes: Task 1 `load`, `expand_scene_rows`, `collapse_rows`, `half_polygons`, `half_mask`.
- Produces: `01_overviews.write_halves(parent_uid, halves, out_dir, d8, m8, rgb, clipped, qc_row, sat_row) -> (qc_rows: dict, sat_rows: dict)` - blanks each half's PNGs (`_DAPI`, `_MARK`, `_RGB`) and its `qc/censor_raw/<half>_clipped.png`, returns the parent's measured rows copied with `scene_uid`, `section_order` (from the half's manifest row) swapped.

- [ ] **Step 1: Failing tests:**
  - `test_manifest_keeps_halves`: call the 00 hook function `apply_splits(scene_rows, out_root)` with a record cutting one uid → parent gone, two halves present with `split_of`/`split_part`.
  - `test_manifest_identity_without_record`: no `scene_splits.json` → returned list `==` input and no new keys.
  - `test_write_halves_blanks_other_side`: synthetic 80x100 planes all 200; after `write_halves`, half 1's `_DAPI.png` is 0 below the line and 200 above, full 80x100 size; half 2 the reverse; clipped masks likewise.
  - `test_display_sample_ignores_halves`: `display_sample(scenes_with_halves, lookup)` equals `display_sample(parents_only, lookup)` with each half pair standing for its parent (compare uid lists after mapping halves→parent).
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** In 01's `export`, iterate `collapse_rows(rows)`: read each scene once (as today); if it has halves, call `write_halves` instead of saving the parent's PNGs/rows. `display_sample` draws from `collapse_rows(scenes)[0]`. `refresh_identity` already drops rows whose uid left the manifest - leave it.
- [ ] **Step 4: Run** → `ALL PASS`; also run `python tests/test_manifest_checks.py tests/test_rescan_order.py` (existing) → pass.
- [ ] **Step 5: Commit** `feat(split): 00 and 01 write halves`.

### Task 3: Stage 04y - apply and join back

**Files:**
- Create: `scripts/04y_split_scenes.py`
- Modify: `app/stages.py` (new `Stage("split_scenes", "04y  Cut scenes in two", "Normalisation and curation", script="04y_split_scenes.py", argv=["--apply"], outputs=["manifest/scene_splits.json"], needs=["roi_curator"], blurb=...)`, never in Run all)
- Test: `tests/test_split_stage.py` (synthetic study via `tests/_fixture.py`; small overview PNGs + manifest/focus/sat/reformat_index rows)

**Interfaces:**
- Consumes: Task 1, Task 2 `write_halves` (for the PNG blanking, reading the parent's existing PNGs from disk instead of the CZI), `05a.section_frame`-equivalent rebuild: `05a_roi_geometry.grid_to_overview(rep)` after `04a_reformat.reformat(..., report=rep)` with the index's rotation/flip and current masks, angle checked as `section_frame` does (±0.06°).
- Produces:
  - CLI: `--apply` (all pending cuts in the curator key), `--join UID` (UID = parent or either half), `--list`.
  - Pending entry in `curation/ls_roi_curator_v1_cuts.json`: `{parent_uid: {"clicks": [[u,v],...], "status": "pending"}}`; after apply 04y rewrites it to `{"clicks":..., "status":"applied", "line_overview_px":..., "halves":[...], "at":...}`; on refusal `{"status":"refused","why":"..."}`.
  - `apply_cut(out_root, parent_uid, clicks) -> list[str]` (the halves) and `join_back(out_root, uid) -> str` (the parent).

- [ ] **Step 1: Failing tests:**
  - `test_apply_writes_rows_and_pngs`: after `apply_cut`, manifest_scenes.csv has the halves in the parent's position, focus.csv and saturation_raw.csv the copied rows, `overviews/<animal>/<marker>/<half>_DAPI.png` exist at parent size, `scene_splits.json` holds the overview line and `parent_rows`.
  - `test_apply_maps_clicks_through_reformat`: a horizontal click line at v=128 on a section whose index angle is 0 lands at the overview's middle row ±1 px.
  - `test_refuses_when_angle_moved`: index angle edited by 2° → `SplitError`, nothing written, entry status `refused` with a message naming the uid.
  - `test_refuses_empty_half`: a line along the tissue's edge leaves a half with < 1% tissue → refused.
  - `test_join_back_restores_bytes`: apply then join → manifest_scenes.csv, focus.csv, saturation_raw.csv byte-identical to before apply; halves' PNGs removed; parent's curation restored from `ls_roi_curator_v1_cut_backups`.
  - `test_other_sections_untouched`: after apply, every non-parent row of the three CSVs is identical.
- [ ] **Step 2: Run** → fail.
- [ ] **Step 3: Implement.** Write CSVs with `ls_io.atomic_write_csv` keeping the existing column order (no new columns in focus/sat; manifest gets `split_of`/`split_part` columns only when the record has cuts). Write `scene_splits.json` last so a crash leaves no half-applied record.
- [ ] **Step 4: Run** → `ALL PASS`.
- [ ] **Step 5: Commit** `feat(split): 04y applies and joins back cuts`.

### Task 4: Pairing (02) and reagent controls

**Files:**
- Modify: `scripts/02_pair_passes.py:330-450`, `scripts/ls_reagent_controls.py:~237` (uid lookup)
- Test: `tests/test_split_pairing.py`

**Interfaces:**
- Consumes: Task 1 `collapse_rows`, `polygon_of`.
- Produces: `02_pair_passes.expand_pairs(entries, rec, offset_um) -> entries` and section_uid numbering where expanded entries take the parent's position with `-1`/`-2` suffix (`LS53_sec005-1`); an uncut partner of a cut scene keeps `LS53_sec005`.

- [ ] **Step 1: Failing tests:**
  - `test_pairs_identical_without_cuts`: pairs.csv rows from a two-pass fixture equal the pre-change golden (write golden from the current code first, in the test's setup, by running on `collapse`-free input).
  - `test_both_cut_pair_by_nearest_centroid`: halves pair 1↔1, 2↔2 when the lines are similar; and cross-pair when pass B's line was drawn the other way (vertical vs horizontal) - by centroid in slide µm, not by part number.
  - `test_one_side_cut_unpaired`: halves `unmatched_<marker>`, partner `unmatched_<other>`, other sections' section_uids unchanged.
  - `test_control_status_inherited`: `RC.is_control(lookup, "X_sc03-1", m)` true when `"X_sc03"` is a listed control scene.
- [ ] **Step 2-4:** run → fail; implement (match on parents only, then expand); run → pass. Centroid in µm: `center_um + (px - w/2) * um_px` per axis, `um_px` from the manifest row's `width_um / overview_w`.
- [ ] **Step 5: Commit** `feat(split): pairing and controls follow halves`.

### Task 5: 05a refuses ROIs reaching into the other half

**Files:**
- Modify: `scripts/05a_roi_geometry.py` (`build`, where each ROI's box is placed, ~:785-979)
- Test: `tests/test_split_roi_guard.py`

**Interfaces:**
- Consumes: Task 1 `polygon_of`, `half_mask`.
- Produces: per-ROI refusal reason `"reaches into <other half uid> (N% of its box)"`, listed by `not_placed` like other refusals; threshold `SPLIT_SPILL_MAX = 0.05`.

- [ ] **Step 1: Failing tests:** an ROI wholly inside half 1 is placed with the same CZI box as on an uncut copy of the section (`test_half_roi_same_czi_box`); an ROI 20% over the line is refused with that reason (`test_spill_refused`); a section that is not a half is never checked (`test_uncut_not_checked` - monkeypatch `polygon_of` to raise if called).
- [ ] **Step 2-4:** fail → implement (fraction of the ROI's CZI box pixels, mapped to overview px, outside the half's polygon) → pass.
- [ ] **Step 5: Commit** `feat(split): 05a refuses ROIs over the cut`.

### Task 6: Renders straight from the CZI blank the neighbour

**Files:**
- Modify: `scripts/04u_roi_pictures.py` (section picture assembly), `scripts/06i_detection_overlays.py` (whole-scene render)
- Test: `tests/test_split_renders.py`

Note: 04o and 01l already blank outside the tissue silhouette read from the half's own (blanked) overview (`04o_section_rgb.frame_masks`, `01l_scene_renders.blank_outside`); add one assertion each that this holds for a half, no code change expected.

**Interfaces:** Consumes Task 1 `half_mask(poly, shape, to_poly)` with `to_poly` = CZI px → overview px for the scene (scale `um_px / BASE_PX_UM`, origin scene rect).

- [ ] **Step 1: Failing tests:** for a half, the 04u whole-section picture's pixels on the far side of the line are 0 (`test_roi_picture_blanks_neighbour`); 06i's whole-scene picture likewise (`test_rendering_blanks_neighbour`); for an uncut section both are byte-identical to before (`test_uncut_renders_unchanged`).
- [ ] **Step 2-4:** fail → implement → pass.
- [ ] **Step 5: Commit** `feat(split): CZI renders blank the other half`.

### Task 7: Curator page - scissors, apply, join back, warnings, exports

**Files:**
- Modify: `scripts/roi_curator_page.html` (Section card next to `rotBtn` at :514; mode handling like Rotate at :2124 and :3814; keydown at :4291; sort at :1406; exports), `scripts/04l_roi_curator.py` (section data: `split_of`, `split_part`, `split_line` in canonical frame for halves, `partner_uncut` note; study flag `HAS_SPLITS`)
- Test: `tests/scissors.test.js` (node, `tests/harness.js`), extend `tests/_curator_study.py` with an optional `SPLITS` constant (default empty so existing suites are unchanged)

**Interfaces:**
- Consumes: Task 3 key formats; `window.lsBridge.applyCuts()` from Task 8 (absent outside the app → the page shows "Run `python scripts/04y_split_scenes.py --apply`").
- Produces page behaviour:
  - Button `Scissors` (`id="cutBtn"`, key `x`): mode; click adds point; Backspace removes last; Esc leaves; points within 8 screen px of the picture edge snap to it.
  - `Cut in two` (`id="cutApply"`) enabled when first and last points are on the edge and the line does not self-cross; confirm text exactly: "Cut <uid> into two sections? Its regions, plate and flags will be set aside in a backup and both halves start blank."
  - On confirm: move `state[uid]` into `ls_roi_curator_v1_cut_backups[uid]`, delete it from `ls_roi_curator_v1`, save `ls_roi_curator_v1_cuts[uid] = {clicks, status:"pending"}`, then call `applyCuts()`.
  - A pending cut shows a "cut pending - press Apply cuts" note on the section; a refused one shows its `why`.
  - A half shows badge "cut from sc03" and `Join back` (`id="cutJoin"`), which saves `{status:"join"}` for the parent key and calls `applyCuts()`.
  - A half whose partner pass is not cut shows "partner scan not cut yet".
  - An ROI polygon crossing `split_line` gets a warning line in the Section card: "Region <name> crosses the cut line - it will not be measured".
  - Strip and review order: `(section_order, split_part)`.
  - Exports add `split_of`, `split_part` columns **only when `HAS_SPLITS`**.

- [ ] **Step 1: Failing tests** (`scissors.test.js`): mode toggles with `x`; two edge clicks enable Cut; a non-edge end disables it; confirm moves curation to the backup key and writes the pending entry; join writes `status:"join"`; export headers without splits equal the existing golden in `tests/golden/` and with splits carry the two columns; sort puts `-1` before `-2` with equal `section_order`; crossing warning shown.
- [ ] **Step 2: Run** `bash tests/run.sh` (page suites) → new suite fails, others pass.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `bash tests/run.sh` → all page suites pass.
- [ ] **Step 5: Commit** `feat(split): scissors in the ROI curator`.

### Task 8: App wiring

**Files:**
- Modify: `app/state.py:31-55` (add `ls_roi_curator_v1_cuts`, `ls_roi_curator_v1_cut_backups` to `KEYS`; backups also to `QUIET_KEYS`), state bridge (new `@Slot() applyCuts`, emitting a signal), `app/curator_view.py` (signal `cuts_requested`; curator-bar button "Apply cuts", visible when the cuts key holds any `pending`/`join` entry), `app/screens.py:~616` (connect like `share_requested`), `app/workflow.py` (function `split_chain(study) -> list[str]`: `["split_scenes"]` + the Prepare screen's stage ids from `pair` onward that are switched on for this study, + `["roi_curator", "tissue_outlines"]`)
- Test: `tests/test_split_app.py` (Qt offscreen, like `tests/test_apply_buttons_ui.py`)

**Interfaces:** Consumes Task 3's stage id `split_scenes`, Task 7's `applyCuts()`.

- [ ] **Step 1: Failing tests:** `split_chain` for a single-marker study starts `split_scenes` and contains no `pair`/`propagate_perk`; for a paired study contains both in Prepare order and ends `roi_curator`, `tissue_outlines`; skipped optional steps (`steps.*` off) are absent; the button is hidden with no pending cuts and shown with one; `applyCuts` from the bridge calls `run_stages(split_chain(study))`.
- [ ] **Step 2-4:** fail → implement → pass; also run `python tests/test_curation_save.py` (existing) → pass.
- [ ] **Step 5: Commit** `feat(split): Apply cuts runs the Prepare chain`.

### Task 9: Review/provenance, import, docs

**Files:**
- Modify: `scripts/04p_section_provenance.py` (parent listed as "cut into <h1> and <h2>"), `scripts/04q_import_curation.py` (accept `split_of`/`split_part` when present; refuse rows for a half with no applied cut, message names the uid), `docs/guides/user-guide.md` (ROI curator: "Two sections in one scan region"), `docs/guides/technical-guide.md` (04y stage, `scene_splits.json`, the two curator keys) and regenerate whatever `tests/test_technical_guide.py` checks
- Test: extend `tests/test_import_outlines.py` or new `tests/test_split_import.py`; run `python tests/test_technical_guide.py tests/test_guides_folder.py`

- [ ] **Step 1: Failing tests:** 04q imports an export with split columns; refuses an orphan half row; an export without split columns imports exactly as before; 04p lists the parent with the "cut into" status.
- [ ] **Step 2-4:** fail → implement + docs → pass.
- [ ] **Step 5: Commit** `feat(split): provenance, import and guides`.

### Task 10: Whole-branch check

- [ ] Run every Python suite: `for t in tests/test_*.py; do LS_CONFIG_STRICT=1 python "$t" || echo "FAIL $t"; done` → no FAIL lines.
- [ ] Run `bash tests/run.sh` → all page suites pass.
- [ ] Manual: build the curator page from `tests/_curator_study.py` with one cut and look at it in Chromium (screenshot for the PR).
