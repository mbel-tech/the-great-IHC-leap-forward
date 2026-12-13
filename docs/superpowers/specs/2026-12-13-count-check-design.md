# Count check: validating nucleus detection against hand counts

Date: 2026-12-13. Status: approved (the operator chose all five ideas and the
in-app clicking page, and asked to build without further questions).

## Why

Nucleus counts per ROI come from StarDist's pretrained `2D_versatile_fluo`
model. That model has never been scored against human counts on the tissue
this software is used for (fish brain sections). The marker-own-channel route
(e.g. PCNA) has been tested on synthetic data only. The plateau method in 05b
(`ls_tune.pick_prob_thresh`) shows a count is *stable* across thresholds, not
that it is *right*. A reviewer will ask how well the detector matches a person.
The current advice (`docs/wiki/Measure.md`, user guide pilot step 4:
"hand-count about six regions") is too small and compares totals only, and
totals hide errors because misses and false detections cancel.

## Goals

1. **Count check page** (stage 05e). A blind, stratified sample of crops is
   drawn from every marker's ROI boxes plus a few background discs. Each crop
   is shown at native resolution with detections hidden. The operator clicks
   one point per nucleus. The page autosaves and exports the points.
   A second annotator can annotate the same sample under their own name.
2. **Count check report** (stage 06m). Points are matched to the label images
   that 05c (or 06i) already saved, so the report scores exactly what was
   measured. The report gives recall, precision, F1, merges and split
   candidates. It gives Bland-Altman agreement on the log count ratio, the
   detected/human ratio against human density (the bias that can distort group
   comparisons), bias by region and by marker, and inter-annotator agreement
   when two annotators did the same crops. The verdict uses acceptance
   criteria that were fixed when the sample was drawn.
3. **PCNA / own-channel markers.** These are in the sample like every other
   marker, and the report adds recall by nucleus-intensity tertile for each
   marker, highlighted for markers segmented on their own channel. Dim nuclei
   missed before the positivity cut show up here.
4. **Scale and threshold test** (stage 06n). On the annotated crops only,
   StarDist is re-run at native size and upsampled 1.5x and 2x (upsampling
   only, never downsampling). At each scale, every probability cut in
   `ls_tune.PROB_GRID` is scored with the same matcher. The report says
   whether the cut in force is within 0.02 F1 of the best, and whether
   upsampling would improve F1 by more than 0.03. That is advice for **new
   studies only**.
5. **Merged-nuclei flag per ROI** (in 06a). For each ROI, the flag gives the
   fraction of its nuclei that are unusually large (area above 2x the
   marker's study median) or irregular (solidity below 0.85, when 06l's
   `nucleus_features.csv` exists). It is flagged when that fraction is above
   0.15. These are new columns `qc_merge_frac` and `qc_merge_flag`. It is
   only a flag; the report from goal 2 says how well it tracks real merges.

## Non-goals / anti-goals

- Nothing here changes any count, threshold, cut or exported number that
  existing studies already have. All outputs are new QC files or new trailing
  columns. Re-running nothing is required.
- No retuning of studies from annotations. 06n advises; it never writes
  `detection.*` settings.
- No downsampling of image data anywhere. Display stretch to 8-bit for the
  page is display-only. Pixels stay 1:1 with the CZI (the page may zoom in
  with nearest-neighbour rendering).
- The page never shows group, treatment or detections. The sample never reads
  the group key.
- No mention of any specific study, animal or fish ID in code, docs or tests.
- No Otsu/watershed backend.

## Constraints

- Compatible with studies already started. New config keys have defaults
  through `ls_config.apply_defaults`. A study without the new block is
  never rewritten.
- Stage wiring must pass the existing stage/workflow tests (stage on a
  screen or hidden, `W.PLAIN`, pipeline-guide anchor, settings keys in SPEC,
  `needs` pointing backwards).
- New output files are registered in `docs/guides/file_formats.json`.
- The external repo that inspired this (`chrisoh-zip/nucleus-counter`) has no
  licence: no code is copied. The matching and metrics are standard methods
  (Caicedo et al. 2019, doi:10.1002/cyto.a.23863; Bland & Altman 1986,
  doi:10.1016/S0140-6736(86)90837-8; Schmidt et al. 2018,
  doi:10.1007/978-3-030-00934-2_30).

## Approaches considered

- **In-app clicking page (chosen).** The page follows the existing curator
  pattern (inline page, `ls_io.fill`, study-filed localStorage mirrored by
  `app/state.py`, Blob download caught by `CuratorView`). Blind by design,
  least work for the operator.
- Fiji multi-point export/import: less to build, but it means opening and
  saving each crop by hand, and staying blind depends on discipline.
  Rejected by the operator.
- Both: most work. Rejected.

## Design

### Sample (05e, `scripts/05e_count_check.py` + `scripts/ls_count_check.py`)

- Runs after 05c. Uses 05a's boxes (`roi_boxes_<marker>.csv`), 05c's
  `roi_nuclei.csv` (only to stratify by detected density, never shown) and
  the saved outlines (it only samples boxes that have outlines).
- Per marker: `count_check.crops_per_marker` (default 36) ROI crops and
  `count_check.background_crops` (default 4) background-disc crops. Stained
  sections only (reagent controls are excluded, as in 05b `tuning_sections`).
- Stratified round-robin over (animal, region, detected-density tertile),
  seeded by `count_check.seed` (default 1). Deterministic.
- A crop is a square window of `count_check.crop_um` (default 120 µm) at
  native pixels, placed inside the box with a margin of one nucleus diameter
  (`detection.nucleus_diameter_um`) from the box edge where the box allows.
  Otherwise it is centred and clamped. Its centre is inside the ROI shape.
- The sample is written once to `results/qc/count_check_sample.csv`, with a
  stable `crop_id` per crop. It records the acceptance criteria and the
  creation time in `results/qc/count_check_sample.json`. Re-running 05e
  keeps an existing sample unless `--new-sample` is given. If annotations
  already exist, it then refuses without `--force`.
- Crop images: 8-bit PNG at native pixels, from the plane 05c segments for
  that marker (nuclear plane, or own channel). The display stretch is the
  crop's own 1–99.8 percentiles. Stored under
  `count_check/crops/<crop_id>.png`.
- Page: `count_check/count_check.html`, built from an inline template like
  04k. It holds the crop list and the operator name. It never holds detections,
  group or treatment.

### Page

- Shows one crop at a time, zoom 1–8x (nearest neighbour), brightness and
  contrast sliders (display only), and a scale bar.
- Click adds a point; click on a point removes it; `Z` undoes. Arrows or
  buttons go to the next or previous crop. A "done" tick per crop. Progress
  "12 / 40 crops done".
- The rule is shown on the page: "Click the centre of every nucleus whose
  centre lies inside the frame. Include dim nuclei. Skip debris."
- The annotator name is required before clicking. Storage key
  `ls_count_check_v1`, filed per study via `ls_curation` / `openStore`, and
  added to `app/state.py:KEYS`.
- Export: `count_check_points_<annotator>_<DD.MM.YYYY_HH.MM>.csv` with
  columns `annotator, crop_id, x_px, y_px, crop_done`. `x_px` and `y_px` are
  in crop pixels (float).
- In the app it is a third Curate tab "Count check". It counts as decided
  when a points export exists (`W.DECISION_FILES`).

### Matching and report (06m, `scripts/06m_count_check_report.py`)

- Reads every export (newest per annotator) from the export folders, as 05a
  finds curator exports. It loads the sample and the labels per crop from
  `detection_outlines/<marker>/<uid>.npz` (`roi<NN>` boxes, origin check as
  in 06l). It crops the labels to the window.
- **Detected objects in a crop** are labels whose centroid lies inside the
  window. **Human points** are the clicks inside the window.
- **Matching** (`ls_count_check.match_points(labels, points, tol_px)`):
  - A point inside a label's mask is a candidate for that label.
  - A point in no mask goes to the nearest label centroid within
    `tol_px = count_check.match_tol_frac` (0.5) × nucleus diameter in pixels.
  - Each label takes at most one point as a true positive. Further points on
    the same label are **merges** (they count as misses, and the label as one
    merge).
  - Labels with no point are false positives. A false positive whose centroid
    is within one nucleus diameter of a matched label is a **split candidate**.
  - Points with no label are misses.
- Per crop: `n_human, n_detected, tp, fp, fn, merges, split_candidates`,
  plus density per mm².
- Aggregates per marker (and per region, and per annotator):
  - precision, recall, F1
  - Bland-Altman on `log(detected+0.5) - log(human+0.5)`: mean bias and 95%
    limits of agreement
  - OLS slope of the log ratio on the mean of the two densities,
    ((human + detected) / 2) / area, in 1000 nuclei/mm² (with SE and 95% CI),
    the density bias: `density_slope_per_1000`, `slope_ci_low_per_1000`,
    `slope_ci_high_per_1000`. Information, not a pass condition
  - 95% CIs of recall, precision and the mean log ratio (`bias_ci_low`,
    `bias_ci_high`): a percentile bootstrap over animals (2000 resamples,
    seeded by `count_check.seed`; for the bias, animals are resampled and the
    mean of their crops' log ratios is taken). Shown only with 6 or more
    animals; below that the CI columns are blank. Approximate. Pass or fail is
    judged on the point estimates
  - recall by intensity tertile. Intensity is the marker plane's mean in a
    disc of radius 0.3 × nucleus diameter around each human point, read from
    the CZI. Tertiles are within each marker. The intensity is divided by the median of
    the same over the human points of the crop (NaN, and left out of the
    tertiles, for a crop with fewer than 5 points); this removes
    between-section brightness by design, so it cannot show lower recall in
    globally dim sections.
  - background crops: false positives per mm²
- Inter-annotator agreement: where two annotators did the same crop, the same
  matcher runs point-to-point with `tol_px`. The report gives F1 between the
  humans and their Bland-Altman. It is labelled as the ceiling.
- Verdict per marker against criteria from `count_check_sample.json`
  (`count_check.accept.recall_min` 0.85, `.precision_min` 0.85,
  `.abs_log_bias_max` 0.10, `.density_slope_ci_excludes_zero` false = pass).
  The report shows pass/fail per criterion. If the config criteria differ
  from those fixed at sample time, it says so and uses the sample-time ones.
- Outputs: `results/qc/count_check_crops.csv` (per crop and annotator),
  `results/qc/count_check_summary.csv` (per marker, region and annotator),
  `results/qc/count_check_report.md`, and `results/qc/count_check_bland_altman.png`.
- `--by-group`: off by default. When on, it adds a per-group bias table using
  the sampling sheet, as 06b joins it. The report says it is unblinded.

### Scale and threshold test (06n, `scripts/06n_count_check_rerun.py`)

- Needs StarDist. It is `cli_only` if stardist is missing, like 05c.
- For each annotated crop: it reads the whole box plane as 05c did, normalises
  it as 05c did (`SG.stardist_input` with the recorded section range when the
  marker shares one), and upsamples by s ∈ {1.0, 1.5, 2.0} with order-1
  interpolation (`scipy.ndimage.zoom`). It runs `model.predict` once per
  scale. Then for each p in `ls_tune.PROB_GRID` it calls
  `_instances_from_prediction`, maps the window and points to the scaled
  coordinates, and matches with `tol_px × s`.
- Sanity check: at s=1 and the cut in force, the detected count per crop must
  equal the saved labels' count in the window. A mismatch is reported (it
  means the reproduction differs), and the test still reports.
- Outputs: `results/qc/count_check_rerun.csv` (marker, scale, prob_thresh,
  precision, recall, F1, log bias, density slope per 1000 nuclei/mm²) and a section appended to
  `results/qc/count_check_rerun.md` with the advice lines.

### Merged-nuclei flag (06a)

- Config `qc.merge.area_factor` 2.0, `qc.merge.solidity_min` 0.85,
  `qc.merge.frac_flag` 0.15, `qc.merge.enabled` true.
- `ls_merge_qc.roi_merge_fraction(rows, median_area, solidity_by_id)`.
- In 06a, per ROI (non-background), these are trailing columns after the qc_area
  columns: `qc_merge_frac` and `qc_merge_flag`. The median comes from all of the
  marker's nucleus-shaped, uncensored nuclei in the study. They are blank when
  the ROI has no nuclei.
- The 06m report adds: the mean merges per crop in flagged vs unflagged ROIs.

### Citations / (i)

These targets are added to `scripts/ls_citations.json`: `stage:count_check`,
`stage:count_check_report`, `stage:count_check_rerun` and the `qc.merge.*`
keys (Caicedo 2019, Bland & Altman 1986, Schmidt 2018). The merge flag is
marked "in-house method".

### Docs

- Replace the "hand-count about six regions" pilot (Measure wiki and user
  guide) with the count check.
- Add `{#stage-count_check}`, `{#stage-count_check_report}` and
  `{#stage-count_check_rerun}` to the pipeline guide.
- Register the new files in `file_formats.json` and regenerate the technical
  guide tables, config example and config reference.

## Left to the builder

- Exact page layout and styling, following 04k's look.
- Plot styling.
- Where in the Measure screen 06m and 06n appear. They are on-request (not in
  "Run all remaining") with an "Open report" button.
