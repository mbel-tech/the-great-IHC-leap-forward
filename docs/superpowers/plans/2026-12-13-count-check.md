# Count check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let an operator hand-annotate a blind sample of native-resolution crops and score the app's saved nucleus detections against them. Add a scale and threshold test on those crops, and a per-ROI merged-nuclei flag.

**Architecture:** The pure logic lives in `scripts/ls_count_check.py` (crop placement, stratified sampling, point-to-label matching, agreement statistics) and `scripts/ls_merge_qc.py`. Three new stages use it:
- 05e builds the sample, the crop PNGs and the page.
- 06m scores the annotations against the saved `detection_outlines` npz.
- 06n re-runs StarDist on the annotated crops.

06a gains two trailing columns.

**Tech Stack:** Python 3 (numpy, scipy, scikit-image, matplotlib, PIL), StarDist/csbdeep (06n only), a vanilla-JS inline page like 04k, PySide6 app wiring.

**Spec:** `docs/superpowers/specs/2026-12-13-count-check-design.md`

## Global Constraints

- Never change an existing count, threshold, cut or exported value. New outputs are new files or trailing columns only.
- Never downsample image data. Upsampling is allowed in 06n only. The PNG 8-bit stretch is display-only, at 1:1 native pixels.
- The page and the sample never read or show group/treatment or detections.
- No study-specific names (animal or fish IDs, study names) in code, tests or docs. Use generic IDs in fixtures (for example `A1_01a`).
- Copy no code from `chrisoh-zip/nucleus-counter` (it has no licence).
- Config defaults (exact):
  - `count_check.crops_per_marker`=36
  - `count_check.background_crops`=4
  - `count_check.crop_um`=120.0
  - `count_check.seed`=1
  - `count_check.match_tol_frac`=0.5
  - `count_check.accept.recall_min`=0.85
  - `count_check.accept.precision_min`=0.85
  - `count_check.accept.abs_log_bias_max`=0.10
  - `qc.merge.enabled`=true
  - `qc.merge.area_factor`=2.0
  - `qc.merge.solidity_min`=0.85
  - `qc.merge.frac_flag`=0.15
- Scales tested in 06n: (1.0, 1.5, 2.0). Advice thresholds: the cut in force is "fine" if within 0.02 F1 of the best. Upsampling is "worth considering for new studies" if it improves F1 by more than 0.03.
- Tests are plain scripts (`python tests/test_x.py`, local `chk()`); JS pages via `bash tests/run.sh` (`build_page` + `harness.load`). Run Python with `LS_CONFIG_STRICT=1`.

## Review Focus

1. **A box smaller than the crop window** (a small nucleus ROI). The window should be clamped to the box, and the crop should still be valid and recorded with its real size. Test in Task 1 (`place_window`).
2. **A crop whose npz is missing or whose origin/shape no longer matches the box** (05c re-run after the sample was drawn). That crop should be skipped with a reason, never scored against the wrong labels. Test in Task 3.
3. **Two annotators, or one annotator exporting several times.** Use only the newest export per annotator. Inter-annotator stats only cover crops both marked done. Test in Task 3.
4. **Crops not marked done, or with zero points but marked done** (a genuinely empty crop). A not-done crop is excluded. A done crop with zero points is a valid crop with n_human=0. Test in Task 3.
5. **A study measured before 06l ran** (no `nucleus_features.csv`). The merge flag falls back to area only, and an old 06a output keeps working. Test in Task 5.

---

### Task 1: Core logic and config keys

**Files:**
- Create: `scripts/ls_count_check.py`
- Modify: `scripts/ls_config.py` (new Keys next to the `qc.roi_area.*` block; consumers `["05e","06m","06n"]` for `count_check.*`, `["06a"]` for `qc.merge.*`), then regenerate `config.example.json` and `docs/config-reference.md` the way `tests/test_config_example.py` expects.
- Test: `tests/test_count_check_core.py`

**Interfaces (Produces):**
- `place_window(box: dict, side_px: int, margin_px: int, inside: Callable[[float, float], bool]) -> tuple[int,int,int,int]`. Returns `(x0, y0, w, h)` in CZI pixels, inside the box (`czi_x0, czi_y0, czi_w, czi_h`), with `w=min(side, czi_w)` and `h=min(side, czi_h)`. It prefers the centre position whose window centre satisfies `inside` and keeps `margin_px` from the box edge. If no margin fits, it centres the window.
- `stratified_sample(rows: list[dict], n: int, keys: tuple[str,...], seed: int) -> list[dict]`. Deterministic round-robin over animals (`keys[0]`) first, then over the other strata: one seeded shuffled stratum order shared by all animals, each animal starting at its own offset into it, so regions and tertiles balance across animals. Rows within a stratum are shuffled by `seed`.
- `density_tertile(values: list[float]) -> list[int]`. Returns 0/1/2 per value.
- `match_points(labels: np.ndarray, points: list[tuple[float,float]], tol_px: float, window: tuple[int,int,int,int]) -> dict`. `labels` covers the window's frame, and points are in that frame (x, y). Returns `{"n_human","n_detected","tp","fp","fn","merges","split_candidates","matched": list[(point_idx,label)], "missed": list[point_idx], "false": list[label]}`. Detected objects are labels whose centroid lies in the window. The rules are those in the spec, under "Matching".
- `match_point_sets(a: list, b: list, tol_px: float) -> dict`. Greedy nearest one-to-one pairing within `tol_px`. Returns `{"tp","fp","fn"}` (b treated as "detected").
- `prf(tp, fp, fn) -> tuple[float,float,float]`. Returns precision, recall, F1. NaN when the denominator is 0.
- `log_ratio(detected: int, human: int) -> float`. Computes `log(d+0.5) - log(h+0.5)`.
- `bland_altman(ratios: list[float]) -> dict`. Returns `{"bias","loa_low","loa_high","n"}` (1.96 SD).
- `mean_density_per_1000(detected, human, area_mm2) -> float`. The mean of the two counts per area, in 1000 nuclei/mm². NaN without an area.
- `bootstrap_prf(units, reps, seed) -> dict` and `bootstrap_mean(units, reps, seed) -> dict`. Percentile bootstrap 95% CIs over animals (recall and precision; the mean log ratio). NaN below `MIN_ANIMALS` (6) animals.
- `density_slope(ratios, densities) -> dict`. The stages pass `mean_density_per_1000`, so the slope is per 1000 nuclei/mm². OLS; returns `{"slope","se","ci_low","ci_high","n"}`. NaN when n<3.
- `verdict(summary: dict, criteria: dict) -> dict[str, bool]`. Keys are `recall`, `precision` and `bias`.

- [ ] **Step 1: Write the failing tests.** Each assertion below uses a hand-built `labels` array.
  - `test_place_window_small_box`: a box 50×40 px with side 200 returns `w==50, h==40`, inside the box.
  - `test_place_window_margin`: a big box gets a window that stays ≥ margin from the edges.
  - `test_match_basic`: 3 labels, 3 points (one inside each) gives tp 3, fp 0, fn 0.
  - `test_match_merge`: 2 points in one label gives tp 1, fn 1, merges 1.
  - `test_match_tolerance`: a point 2 px outside a mask with tol 5 matches, and with tol 1 it misses.
  - `test_match_split_candidate`: an extra label adjacent to a matched one gives fp 1, split_candidates 1.
  - `test_match_centroid_outside_window_ignored`: a label whose centroid is outside the window is not counted as detected.
  - `test_stratified_deterministic`: the same seed gives the same list, every stratum is represented before any repeats, and no row is ever picked twice.
  - `test_prf_nan`: `prf(0,0,0)` gives all NaN.
  - `test_bland_altman`: ratios [0,0,0] give bias 0 and loa 0.
  - `test_density_slope`: perfectly linear data gives slope exactly, with se≈0.
  - `test_config_defaults`: `ls_config.SPEC` has every key with the Global Constraints values.
- [ ] **Step 2: Run** `LS_CONFIG_STRICT=1 python tests/test_count_check_core.py`. Expect failures (import error).
- [ ] **Step 3: Implement** the module and the config keys. Use `scipy.ndimage` / `skimage.measure.regionprops` for centroids.
- [ ] **Step 4: Run** the test and also `python tests/test_config_example.py`. All should pass.
- [ ] **Step 5: Commit** with `add count-check core: window placement, sampling, point matching, agreement stats`.

### Task 2: Stage 05e: sample, crops and page

**Files:**
- Create: `scripts/05e_count_check.py`. The inline `PAGE` template follows `scripts/04k_level_curator.py`: `IO.fill`, study-filed `openStore` via `ls_curation`, and a `--out` argument.
- Modify:
  - `app/state.py` (add `ls_count_check_v1` to `KEYS`)
  - `app/stages.py`: `Stage("count_check", "05e  Count check", <05c's group>, script="05e_count_check.py", curator="count_check/count_check.html", needs=("detect",), operator=True, outputs=("results/qc/count_check_sample.csv",), blurb=…)`, placed after 05d
  - `app/workflow.py` (`W.curators` adds `count_check`; `DECISION_FILES` adds `count_check_points_*` pattern; `PLAIN["count_check"]`)
  - `app/screens.py` (the Curate screen StageRows list adds `count_check`)
  - `tests/run.sh` (`build_page 05e_count_check.py count_check`)
  - `docs/guides/pipeline-guide.md` (`{#stage-count_check}` section)
- Test: `tests/test_count_check_sample.py`, `tests/count_check.test.js`

**Interfaces:**
- Consumes: Task 1 (`place_window`, `stratified_sample`, `density_tertile`). From 05b, load as in 05b: `sample_sections`/`tuning_sections` (reagent controls out). From 05c (as D5): `plane_index_for`, `NUCLEAR_C`, `_segments_own`, `outline_path`, `roi_inside`, `_Rect`, `G5`. From czi_read: `open_czi`, `read_plane`.
- Produces:
  - `results/qc/count_check_sample.csv` columns `crop_id, marker, scene_uid, animal, region, roi_kind, roi_index, x0, y0, w, h, um_per_px, segmented_on, density_tertile`. `crop_id` = `cc_<marker>_<NNN>`, and `roi_index` is the 1-based index within the section as 05c counts it, background boxes included.
  - `results/qc/count_check_sample.json` `{"created": iso, "criteria": {...}, "seed": int, "crop_um": float, "nucleus_diameter_um": float}`.
  - `count_check/crops/<crop_id>.png` (uint8, native pixels).
  - `count_check/count_check.html`.
  - Page export `count_check_points_<annotator>_<DD.MM.YYYY_HH.MM>.csv` with columns `annotator,crop_id,x_px,y_px,crop_done`. A done crop with no points writes one row with empty x/y.
  - Page JS exports for tests: `{toCsv(state), addPoint(state, cropId, x, y), removeNear(state, cropId, x, y, r), undo(state), progress(state)}`.

- [ ] **Step 1: Write the failing tests.**
  - Python, using `tests/_fixture.temp_study` and the `FakeOpenCzi` pattern from `tests/test_detect_outlines.py`, with box CSVs, roi_nuclei.csv and npz files in a temp out_root:
    - `test_sample_counts`: gives 36 roi crops and 4 background crops per marker, capped by what exists.
    - `test_sample_stable`: a second run without `--new-sample` leaves the CSV byte-identical.
    - `test_new_sample_refuses_with_annotations`: if a points export exists, `--new-sample` without `--force` exits non-zero.
    - `test_crop_png_native`: the PNG shape equals the window (h, w).
    - `test_page_has_no_detections_or_groups`: the HTML contains no `nucleus_id`, no group column name and no label data.
    - `test_controls_excluded`: a reagent-control section is never sampled.
  - JS: `count_check.test.js` covers add, remove-near and undo, and that `toCsv` writes the done-but-empty row, and progress counts.
- [ ] **Step 2: Run** them and confirm they fail.
- [ ] **Step 3: Implement** the stage and the page as in the spec, under "Page". In the page, zoom 1–8 uses `image-rendering: pixelated`; it has brightness and contrast sliders, a scale bar, and requires an annotator name before clicking. Wire the app.
- [ ] **Step 4: Run** the new tests, then `python tests/test_stages.py` and `python tests/test_workflow.py`. All should pass.
- [ ] **Step 5: Commit** with `add 05e count check: blind crop sample and annotation page`.

### Task 3: Stage 06m: report (matching, agreement, PCNA intensity recall)

**Files:**
- Create: `scripts/06m_count_check_report.py`
- Modify:
  - `app/stages.py`: `Stage("count_check_report", "06m  Count check report", <06 group>, script=…, needs=("count_check",), outputs=("results/qc/count_check_summary.csv",))`
  - `app/workflow.py`: `PLAIN`, `ON_REQUEST`, `REPORTS` entry pointing at `results/qc/count_check_report.md`, and add it to the Measure parts list
  - `docs/guides/pipeline-guide.md`: an anchor section for it
- Test: `tests/test_count_check_report.py`

**Interfaces:**
- Consumes: Task 1 functions and Task 2 file formats. 06l's `load_outlines(marker, uid)` and `check` (load 06l via importlib, as 06l loads 05c). Export discovery uses the same places 05a/04q search (`export_places`/glob over export_dir, backup_dir and the page folder).
- Produces:
  - `results/qc/count_check_crops.csv`: `annotator, crop_id, marker, region, scene_uid, n_human, n_detected, tp, fp, fn, merges, split_candidates, human_per_mm2, log_ratio, roi_merge_flag`
  - `results/qc/count_check_summary.csv`: `annotator, marker, region, crops, animals, precision, precision_ci_low, precision_ci_high, recall, recall_ci_low, recall_ci_high, f1, bias, bias_ci_low, bias_ci_high, loa_low, loa_high, density_slope_per_1000, slope_ci_low_per_1000, slope_ci_high_per_1000, recall_dim, recall_mid, recall_bright, bg_fp_per_mm2, segmented_on, pass_recall, pass_precision, pass_bias`. Here `region` = `ALL` for the marker row.
  - `results/qc/count_check_report.md` and `results/qc/count_check_bland_altman.png`
  - helper `load_annotations(paths) -> dict[annotator, dict[crop_id, {"done": bool, "points": list]}]` (newest export per annotator)

- [ ] **Step 1: Write the failing tests** with a synthetic out_root (sample CSV + npz + points CSVs; CZI faked for intensity):
  - `test_scores_known_case`: 2 crops with known tp/fp/fn produce the expected crops CSV rows.
  - `test_newest_export_per_annotator`: an older export of the same annotator is ignored.
  - `test_not_done_excluded_empty_done_kept`
  - `test_stale_npz_skipped`: an origin mismatch means the crop is skipped and reported in the md under "Skipped".
  - `test_inter_annotator`: two annotators produce an "Agreement between annotators" section with F1.
  - `test_criteria_from_sample_time`: when the config criteria changed after sampling, the md says so and uses the sample-time values.
  - `test_intensity_tertiles_present_for_own_channel_marker`
  - `test_by_group_off_by_default`: the md has no group table unless `--by-group` is passed.
- [ ] **Step 2: Run** them and confirm they fail.
- [ ] **Step 3: Implement.** Intensity is the mean of the marker plane in a disc of radius 0.3 × nucleus diameter (px) around each human point, read once per crop window from the CZI. `roi_merge_flag` is read from 06a output when present, else left blank.
- [ ] **Step 4: Run** the new tests plus `test_stages.py` and `test_workflow.py`. All should pass.
- [ ] **Step 5: Commit** with `add 06m count check report: recall, precision, merges, density bias, annotator agreement`.

### Task 4: Stage 06n: scale and threshold test

**Files:**
- Create: `scripts/06n_count_check_rerun.py`
- Modify:
  - `app/stages.py`: `Stage("count_check_rerun", "06n  Count check: threshold and scale test", …, needs=("count_check_report",), cli_only=<same stardist-missing reason as 05c>)`
  - `app/workflow.py`: `PLAIN`, `ON_REQUEST`, `REPORTS`
  - the pipeline-guide anchor
  - `scripts/ls_tune.py`: add `instances_by_threshold(model, x, thresholds, nms_thresh, n_tiles) -> dict[float, np.ndarray]`, which keeps labels. `count_curve` stays unchanged in behaviour.
- Test: `tests/test_count_check_rerun.py` (skips if stardist is missing; uses a `FakeModel` whose `predict` returns prob/dist and whose `_instances_from_prediction` returns labels thresholded on prob, as in `tests/test_tune_detection.py`).

**Interfaces:**
- Consumes: Task 1 `match_points`/`prf`/`log_ratio`/`density_slope`; Task 3 `load_annotations`; 05c `load_model`, `stardist_settings`, `needs_shared_norm`, and the section range from `results/roi_normalisation.csv`; `ls_segment.stardist_input`, `tiles_for`; `ls_tune.PROB_GRID`.
- Produces:
  - `results/qc/count_check_rerun.csv`: `marker, scale, prob_thresh, crops, precision, recall, f1, bias, density_slope_per_1000, in_force`
  - `results/qc/count_check_rerun.md`: advice lines, plus the reproduction check (`reproduced: k of n crops`)

- [ ] **Step 1: Write the failing tests:**
  - `test_upsample_only`: the scales used are exactly (1.0, 1.5, 2.0), and no input is ever smaller than native.
  - `test_points_scaled`: at scale 2 the matching uses points×2 and tol×2.
  - `test_advice_lines`: a fake where scale 2 gives F1 +0.05 produces the "worth considering for new studies" line; a cut in force within 0.02 of best produces the "fine" line.
  - `test_reproduction_mismatch_reported`
  - `test_never_writes_config`: the study config is byte-identical after the run.
- [ ] **Step 2: Run** them and confirm they fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the new tests, `python tests/test_tune_detection.py` (unchanged behaviour), `test_stages.py` and `test_workflow.py`. All should pass.
- [ ] **Step 5: Commit** with `add 06n count check rerun: StarDist threshold grid and upsampling test on annotated crops`.

### Task 5: Merged-nuclei flag in 06a

**Files:**
- Create: `scripts/ls_merge_qc.py`
- Modify: `scripts/06a_roi_dataset.py` (trailing columns after the qc_area columns, following `load_area_qc`/`area_qc_columns`)
- Test: `tests/test_merge_qc.py`

**Interfaces:**
- Produces:
  - `marker_median_area(rows) -> dict[marker, float]`, over nucleus-shaped, uncensored rows
  - `roi_merge_fraction(nuclei: list[dict], median_area: float, solidity: dict[int, float] | None, area_factor: float, solidity_min: float) -> float | None`
  - `merge_columns(roi_key, …) -> {"qc_merge_frac": str, "qc_merge_flag": "0"|"1"|""}`
- 06a columns `qc_merge_frac`, `qc_merge_flag`. Blank when `qc.merge.enabled` is false or the ROI has no nuclei.

- [ ] **Step 1: Write the failing tests:**
  - `test_fraction_area_only` (no features): 1 of 4 nuclei above 2× median gives 0.25.
  - `test_fraction_with_solidity`: a nucleus with low solidity counts even when its area is normal.
  - `test_flag_threshold`: 0.15 is not flagged, 0.16 is flagged.
  - `test_06a_columns_trailing_and_old_columns_unchanged`: run 06a on the existing fixture and check the old columns are identical in order and values, with the two new columns last.
  - `test_disabled_blank`
- [ ] **Step 2: Run** them and confirm they fail.
- [ ] **Step 3: Implement.** Register the columns in `docs/guides/file_formats.json`.
- [ ] **Step 4: Run** the new test plus the existing 06a tests (`ls tests | grep -i 06a\|roi_dataset\|area_qc_06a`). All should pass.
- [ ] **Step 5: Commit** with `add per-ROI merged-nuclei flag (qc_merge_frac, qc_merge_flag) to 06a`.

### Task 6: Docs, citations, generated tables

**Files:**
- Modify:
  - `docs/wiki/Measure.md:57` and `docs/guides/user-guide.md` (pilot step 4): replace the six-region hand count with the count check
  - `docs/guides/pipeline-methods.md`: a short "Validation against hand counts" subsection
  - `docs/guides/file_formats.json`: all new files from Tasks 2 to 4
  - `scripts/ls_citations.json`: targets `stage:count_check`, `stage:count_check_report`, `stage:count_check_rerun`, `key:qc.merge.area_factor` (in_house true). Cite Caicedo 2019 `10.1002/cyto.a.23863`, Bland & Altman 1986 `10.1016/S0140-6736(86)90837-8`, and Schmidt 2018 `10.1007/978-3-030-00934-2_30`, reusing existing registry ids if present.
  - Run `python docs/make_technical_tables.py`
- Test: existing `tests/test_technical_guide.py`, `tests/test_citations.py`, `tests/test_wiki.py`, `tests/test_config_example.py`

- [ ] **Step 1: Edit** the docs and the registry.
- [ ] **Step 2: Regenerate** the tables.
- [ ] **Step 3: Run** the four tests above. All should pass.
- [ ] **Step 4: Run** the full suite once: `bash tests/run.sh`. Report the failures with their output.
- [ ] **Step 5: Commit** with `docs: count check replaces the six-region hand-count pilot; citations and tables`.
