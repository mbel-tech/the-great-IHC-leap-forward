# ROI area quality control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Warn-only check of hand-drawn ROI areas against the same region on the same atlas plate in other animals, plus a left/right pair check, shown in a report after 05a, live in the ROI curator, and as columns in the 06a dataset.

**Architecture:** One pure rule module (`scripts/ls_area_qc.py`) used by a new stage 05d and by 06a; a JS port of the same rule in `scripts/roi_curator_page.html`, held in step by one shared case table run by both a Python and a JS test. 05a appends join columns to roi_boxes; 04l embeds a per-section area factor (µm² per curator grid unit²) so curator areas are comparable.

**Tech Stack:** Python 3 (numpy, matplotlib already used by stages), plain browser JS (node test harness `tests/harness.js`), PySide6 app stage registry (`app/stages.py`).

**Spec:** `docs/superpowers/specs/2026-12-07-roi-area-qc-design.md`

## Global Constraints

- Warn only: no stage refuses, no number in any existing output changes (areas, counts, densities, existing columns).
- Fully compatible with studies already started: configs without `qc.roi_area` use defaults and are never rewritten; old exports/boxes/pages keep working; new CSV columns are APPENDED only.
- No mention of the user's study: test IDs are made up (`F01`, `F02`, `F01_s01a_sc00`), no real fish IDs, counts or names.
- Never lose image detail/resolution (nothing here touches pictures).
- Defaults (config `qc.roi_area.*`): `min_peer_animals` 2, `robust_min_animals` 5, `ratio_small_hi` 2.5, `ratio_small_lo` 0.4, `z_cut` 3.5, `ratio_hi` 2.0, `ratio_lo` 0.5, `strong_hi` 3.0, `strong_lo` 0.33, `mad_floor_ln` 0.15, `lr_ratio` 1.5, `split_sides` false.
- Peers are counted in ANIMALS other than the ROI's own; each peer animal = median of its own unit areas; median and MAD over those per-animal medians, on ln(area).
- Unit = one region on one section on one side (blank side = its own unit), lobes (`part`) summed; region name after side suffix stripped (`X_left`/`X_right` -> `X`) and after `ls_regions.pooled_name` when the tuberal group is on.
- Left out: `roi_kind` background, regions starting `__`, `roi_shape` disc, excluded sections, rows with no plate_id.

## Review Focus

1. A section with a region drawn as two lobes on one side must be summed, not flagged lobe by lobe — test in Task 1 (`units_sum_parts`).
2. One animal with many sections on a plate must count once as a peer — test in Task 1 (`peer_animal_counts_once`).
3. Identical peer areas (MAD = 0) must not produce infinite z or a flag for a tiny difference — test in Task 1 (`mad_floor`).
4. Boxes written before this change (no `plate_id`/`side` columns) must still be checked via the consumed export — test in Task 3 (`old_boxes_matched`).
5. A curator page whose section has no area factor must show no tag and throw nothing — test in Task 6 (`no_factor_no_tag`).

---

### Task 1: The shared rule

**Files:**
- Create: `scripts/ls_area_qc.py`
- Create: `tests/area_qc_cases.json` (shared case table, also read by Task 6)
- Test: `tests/test_area_qc_rule.py`

**Interfaces:**
- Produces:
  - `DEFAULTS: dict` (the values in Global Constraints, keys without the `qc.roi_area.` prefix)
  - `settings(config: dict) -> dict` — DEFAULTS overlaid with `config.get("qc", {}).get("roi_area", {})`, unknown keys ignored.
  - `base_region(region: str) -> tuple[str, str]` — `("X", "left")` for `X_left`, `("X","right")`, else `(region, "")`.
  - `Unit` = dict with keys `key` (tuple scene_uid, region, side), `scene_uid`, `animal`, `marker`, `plate_id`, `region`, `side`, `area_um2` (float), `plate_interpolated` (bool).
  - `units(rows: list[dict]) -> list[dict]` — rows carry scene_uid, animal, marker, plate_id, region, side, area_um2, plate_interpolated; sums rows with the same (scene_uid, marker, plate_id, region, side).
  - `judge(units: list[dict], s: dict) -> dict[key, dict]` — per unit: `n_peer_rois`, `n_peer_animals`, `reference_um2`, `ratio`, `mod_z` (None if not robust), `rule` in {`too_few_peers`,`ratio`,`robust`}, `flag` in {`""`,`check`,`strong`}, `reason` (plain English), `lr_ratio` (None or float >=1), `lr_flag` (`""`/`check`), `low_confidence` (bool = plate_interpolated).
- Peer pool of a unit: same plate_id + region; other animals only; if `s["split_sides"]`, also same side (blank side matches only blank). L/R: same scene_uid + marker + region with both `left` and `right` units; lr_ratio = max/min; flag if > `lr_ratio`; both sides get it.

- [ ] **Step 1: Write the case table** `tests/area_qc_cases.json`: a list of `{name, settings, units:[{scene_uid, animal, marker, plate_id, region, side, area_um2, plate_interpolated}], expect:{"<scene_uid>|<region>|<side>": {rule, flag, n_peer_animals, ratio(3 dp), lr_flag}}}`. Cases (all IDs made up): `too_few_peers` (1 peer animal -> rule too_few_peers, flag ""); `ratio_rule_flags` (3 peer animals at 100, unit 260 -> ratio 2.6, rule ratio, flag check); `ratio_rule_strong` (unit 31 vs 100 -> 0.31, strong); `robust_needs_both` (6 peers 100,105,95,110,90,100; unit 190 -> ratio <2 so no flag even if z>3.5); `robust_flags` (same peers, unit 230 -> robust, check); `mad_floor` (5 peers all exactly 100, unit 120 -> robust, flag ""); `peer_animal_counts_once` (animal F02 with 5 sections at 300 and F03,F04 at 100; unit of F05 at 100 -> n_peer_animals 3, reference 100, no flag); `units_sum_parts` (two lobes 60+40 on one side vs peers 100 -> ratio 1.0); `split_sides_on` (split_sides true, left peers 100, right peers 300, a right unit at 300 not flagged; with split_sides false the same unit with mixed peers gives ratio 3.0 strong — two cases); `lr_pair` (left 100, right 160 on one section -> lr_ratio 1.6, lr_flag check on both); `interpolated_low_conf`.
- [ ] **Step 2: Write `tests/test_area_qc_rule.py`** that loads every case, runs `units` then `judge(…, settings({"qc":{"roi_area":case.settings}}))` and compares to `expect`; plus `chk(base_region("Dl_left"), ("Dl","left"))` and `settings({})==DEFAULTS`. Script-style like `tests/test_region_groups.py` (exit 1 on failure).
- [ ] **Step 3: Run** `python tests/test_area_qc_rule.py` — expect ImportError.
- [ ] **Step 4: Implement `scripts/ls_area_qc.py`** (no I/O, stdlib + math only). Modified z = 0.6745*|ln a - med| / max(MAD, mad_floor_ln). Robust rule applies when n_peer_animals >= robust_min_animals: flag iff z > z_cut AND (ratio > ratio_hi or ratio < ratio_lo). Ratio rule when min_peer_animals <= n < robust_min_animals: flag iff ratio > ratio_small_hi or < ratio_small_lo. Severity strong iff flagged and (ratio > strong_hi or ratio < strong_lo). `reason` e.g. "2.6x the median of 3 other animals on plate_020". Module docstring cites Iglewicz & Hoaglin 1993, Leys et al. 2013, Rousseeuw & Croux 1993.
- [ ] **Step 5: Run** the test — PASS.
- [ ] **Step 6: Commit** `feat(qc): shared ROI area rule + case table`.

### Task 2: Config keys and Set up

**Files:**
- Modify: `scripts/ls_config.py` (new `Key`s near `atlas_region_groups.tuberal`)
- Modify: `app/workflow.py` (a Set up section entry and BASIC membership for `qc.roi_area.split_sides`)
- Test: `tests/test_area_qc_config.py`

**Interfaces:**
- Produces: config keys `qc.roi_area.<name>` for every DEFAULTS name, types float/int/bool, `default=` from `ls_area_qc.DEFAULTS`, consumers `["05d","04l","06a"]`. `split_sides` label "Keep left and right separate in the ROI area check".

- [ ] **Step 1: Test**: a config dict without `qc` validates with the existing validator in `ls_config` and `ls_area_qc.settings(cfg)==DEFAULTS`; every `qc.roi_area.*` Key's default equals `DEFAULTS[name]`; `split_sides` is in a Set up section's key list in `workflow`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Add the Keys** (with `note=` explaining the rule in plain words) and a Set up section `("qc", "Quality checks", "Warn-only checks of the curation. Nothing measured changes.", [...all qc.roi_area keys...])`; only `split_sides` in BASIC.
- [ ] **Step 4: Run** the test and `python tests/test_region_groups.py` (touches the same lists) — PASS.
- [ ] **Step 5: Commit** `feat(qc): qc.roi_area settings`.

### Task 3: 05a join columns and the section area factor

**Files:**
- Modify: `scripts/05a_roi_geometry.py` (box row dict ~line 965; `section_frame` ~709)
- Test: `tests/test_area_qc_05a.py`

**Interfaces:**
- Produces:
  - roi_boxes rows gain APPENDED keys `plate_id`, `side`, `part`, `roi_n`, `plate_interpolated` (copied from the consumed regions row / plates row; blank when absent). Write them after `sec_poly`.
  - `section_rep(uid, focus, man, index) -> tuple[dict|None, str|None]` — the reformat part of `section_frame` (returns `{"f","m","ix","rep","extra","um_px"}` or a reason); `section_frame` calls it (behaviour unchanged).
  - `area_factor(rep: dict, um_px: float) -> float` — µm² per grid unit² = |det| of grid->overview linear map × um_px². Compute via `affine_from(grid_to_overview(rep))` determinant times um_px² (no CZI needed).
  - `area_factor_from_geometry(row: dict) -> float` — |m00*m11 - m01*m10| * native_um_px² for a roi_geometry row.

- [ ] **Step 1: Tests**: (a) `area_factor` on a synthetic `rep` equals `area_factor_from_geometry` of the matrix 05a would write for it (build M as `section_frame` does with a fake rect, scale=um_px/BASE); (b) for a disc box row, `area_um2 ≈ pi*sec_r² * area_factor` within 1% when anisotropy is 1; (c) `old_boxes_matched` lives in Task 4; here only assert the new columns exist and come after the old ones in the written header when `build()` runs on the synthetic study from `tests/_curator_study.py` (use the existing 05a test pattern in `tests/curator_exports.test.js`/`tests/test_atomic_stage_writes.py` to find how 05a is run on a fixture).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement**; check every existing column value is byte-identical before/after on the fixture.
- [ ] **Step 4: Run** the new test plus `python tests/test_atomic_stage_writes.py` and `python tests/test_roi_dataset.py` — PASS.
- [ ] **Step 5: Commit** `feat(05a): carry plate/side/part to roi_boxes; section area factor`.

### Task 4: Stage 05d report

**Files:**
- Create: `scripts/05d_roi_area_qc.py`
- Modify: `app/stages.py` (Stage after `roi_geometry`), `scripts/ls_citations.json` (3 entries, target `stage:roi_area_qc` and `key:qc.roi_area.z_cut`), `scripts/run_all.sh` if it lists stages
- Test: `tests/test_area_qc_stage.py`

**Interfaces:**
- Consumes: Task 1 `units/judge/settings/base_region`; Task 3 columns; 05a `resolve_paths(marker)`, `used_copy_csv(marker)`, `find_regions_csv`, `MARKERS`; `ls_regions.pooled_name` with the study's tuberal switch exactly as 06a does (06a ~line 728).
- Produces: `results/qc/roi_area_qc.csv` with columns `scene_uid, marker, roi_index, animal, plate_id, region, side, area_um2, unit_area_um2, n_peer_rois, n_peer_animals, reference_um2, ratio, mod_z, rule, flag, lr_ratio, lr_flag, plate_interpolated, reason` — one row per box row (roi_index = 1-based position within (scene_uid, marker) in that marker's box file, as 06a numbers it), every row of one unit carrying the unit's result; skipped rows (background, disc, `__`, excluded, no plate) are NOT written. `results/qc/roi_area_qc.png` (one panel per region with any unit, x = plate, y = log area, colour by animal, flagged ringed; no group labels). Console summary `N of M ROIs flagged (K strong); L left/right pairs flagged`. Stage: `Stage("roi_area_qc", "05d  Check ROI areas per atlas plate", "Quantification", script="05d_roi_area_qc.py", outputs=["results/qc/roi_area_qc.csv"], needs=["roi_geometry"], made_from=["roi_geometry"], settings=[all qc.roi_area keys, "atlas_region_groups.tuberal"], blurb=...)`; it must not be in 05c's `needs`.
- Row source: box rows with Task-3 columns used as-is; otherwise match to the consumed regions copy by scene_uid + base region + (sec_x, sec_y) equal after rounding to 2 dp; plates (excluded, plate_interpolated) from the roi_plates file 05a used. Unmatched rows are counted and named in the summary, never guessed.

- [ ] **Step 1: Test** on a temp study (`tests/_fixture.use_temp_study`) with hand-written `roi_boxes_<M>.csv`, consumed regions and plates CSVs for animals F01–F06: one obvious outlier is flagged `check`/`strong`; an excluded section is absent; a background disc absent; `old_boxes_matched`: the same study with the Task-3 columns removed from boxes gives the same flags; the PNG exists; a second marker's rows pool into the same groups; exit code 0 even with flags.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** the script (atomic writes via the project's existing helper used by 05a/06a outputs) and register the stage + citations (verify the two DOIs resolve at doi.org before adding; Iglewicz & Hoaglin as `in_house: false` with no DOI, matching how bookish entries are stored in the registry if any; otherwise cite the two DOI papers only).
- [ ] **Step 4: Run** the test, `python tests/test_headless.py`, and any stage-registry test (`grep -l "stages" tests/test_*.py`) — PASS.
- [ ] **Step 5: Commit** `feat(05d): ROI area check per atlas plate`.

### Task 5: Dataset columns in 06a

**Files:**
- Modify: `scripts/06a_roi_dataset.py` (ROI row dict ~line 1066)
- Test: extend `tests/test_area_qc_stage.py` or new `tests/test_area_qc_06a.py`

**Interfaces:**
- Consumes: `results/qc/roi_area_qc.csv` (Task 4), joined on (scene_uid, marker, roi_index).
- Produces: APPENDED dataset columns `qc_area_flag`, `qc_area_ratio`, `qc_lr_flag` (blank when no QC file or no row). The QC file does not put 06a out of date unless present; add `roi_area_qc` to 06a's `made_from` only if the registry supports optional inputs, else leave as is and note it.

- [ ] **Step 1: Test**: run 06a on the existing 06a fixture (see `tests/test_roi_dataset.py`) with and without a QC CSV; all pre-existing columns identical; new columns appended last; flagged row carries `check`.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** test + `python tests/test_roi_dataset.py` + golden tests `tests/_cut_k_golden.py` path used by run.sh — PASS (goldens only gain blank trailing columns; if a golden compares headers, update it and say so in the commit).
- [ ] **Step 5: Commit** `feat(06a): carry ROI area QC flags into the dataset`.

### Task 6: Live curator tag

**Files:**
- Modify: `scripts/04l_roi_curator.py` (section dict ~line 1296 gains `aq`), `scripts/roi_curator_page.html`
- Create: `tests/area_qc.test.js`; add it to `tests/run.sh`

**Interfaces:**
- Consumes: Task 3 `section_rep`, `area_factor`, `area_factor_from_geometry`; Task 1 case table; `qc.roi_area` settings embedded as `__AREAQC__` (from `ls_area_qc.settings(CONFIG)`).
- Produces: per-section `aq` (float or null). Source order: cached `reformatted/section_area_factor.csv` (scene_uid, area_factor, angle) -> roi_geometry rows of any marker -> computed with `section_rep`+`area_factor` and appended to the cache. A section that fails gets null. JS: `areaQcUnits()` builds units from the store `S` (every section with a plate, not excluded, factor known; polygon area = `polyArea` × aq; same skip rules), `areaQcJudge(units, settings)` = port of `judge`, `areaQcFor(uid)` -> results for the current section. UI: in the "ROIs PLACED" card a line per flagged unit ("Dl left: 2.6x the median of 3 other animals on this plate" / "Dl: left and right differ 1.6x"), and a small amber "!" next to that ROI's label on the canvas; recomputed on outline commit/edit/delete, plate assign/change, and section switch; nothing exported changes.

- [ ] **Step 1: JS test** `tests/area_qc.test.js`: run every case in `tests/area_qc_cases.json` through `areaQcJudge` and compare to `expect` (same table as Task 1); `no_factor_no_tag`: a section with `aq` null yields no units and no exception; an export after drawing an outlier is byte-identical to one without the tag code path (compare `exportCsv` output with QC on vs. a stubbed-off judge).
- [ ] **Step 2: Run** `bash tests/run.sh` (or the single suite as run.sh invokes it) — FAIL.
- [ ] **Step 3: Implement** 04l embedding + JS port + UI.
- [ ] **Step 4: Run** the new suite and the existing curator suites (`bash tests/run.sh`) — PASS. Take one screenshot of the page with a flagged ROI (Playwright, synthetic study) for the PR.
- [ ] **Step 5: Commit** `feat(curator): live ROI area warning`.

### Task 7: Docs

**Files:**
- Modify: `docs/guides/user-guide.md` (Measure section: what 05d does, how to read the flags, the switch), `docs/guides/technical-guide.md` (rule, files, columns), `docs/roi_curator_guide/ROI_curator_guide.md` (the amber tag).
- [ ] Write, no study mentions; run any docs drift test (`grep -l "technical-guide" tests/*`) — PASS. Commit `docs: ROI area check`.
