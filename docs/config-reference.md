# Configuration reference

GENERATED from `SPEC` in `scripts/ls_config.py` by
`python scripts/ls_config.py --docs docs/config-reference.md`.
Edit the spec, not this file.

Every setting a study can carry. **Read by** names the stages that consume a
key; a key nothing reads says so, rather than looking like every other one.
A key marked *required* has to be present before any stage will run.

| Key | Type | Default | Read by | What it is |
|---|---|---|---|---|
| `schema_version` | int | `1` | `ls_config` | Config format version. Written by the app; do not edit by hand. |
| `study.name` | str | `""` | `app` | A short name for this study, shown in the app's study picker. |
| `source_dir` | path_dir | *required* | `00_manifest`, `00b`, `00d`, `01b_pick`, `01e`, `01h`, `01_overviews`, `05a`, `05c`, `06b`, `app` | The folder holding the .czi files. |
| `out_root` | path_dir_create | *required* | `every stage` | Where every result is written. Needs room - overviews alone run to several GB. |
| `atlas_pdf` | path_file |  | `04a_atlas_extract`, `04a2`, `04a4`, `app` | The atlas the plates and region seeds are extracted from. Empty means the salmon atlas shipped in the repository's atlas/ folder. |
| `export_dir` | path_dir_opt |  | `04l`, `05a`, `app/curator_view` | Where ROI annotation files its exports. Empty means <out_root>/exports. |
| `curator_backup_dir` | path_dir_opt |  | `04q`, `05a`, `app/curator_view` | A folder on this computer the ROI annotation page's exports were saved to when they could not be written to the output folder. Empty means none. |
| `source_files` | list_str_opt |  | `00_manifest`, `app/import_slides` | Optional allowlist of filenames to process. Empty means every file in source_dir. |
| `slide_naming.pattern` | regex | *required* | `00_manifest`, `app/slides` | Regex matching your slide filenames, with a named group 'subject'. Optional named groups 'slide' and 'replicate'; any others are carried through as manifest columns. |
| `slide_naming.example` | str | `""` | `app/slides` | One real filename, used by the app to preview the parse. |
| `slide_naming.case_insensitive` | bool | `true` | `00_manifest`, `app/slides` | Match filenames case-insensitively. |
| `section_order_convention` | str | `"S_scan_order"` | `00_manifest` | How serial section order is recovered from the scan. |
| `pixel_size_um` | float | *required* | `01c`, `01e`, `01f`, `01_overviews`, `05a`, `05c`, `06a` | Camera pixel size at the objective used, in micrometres. |
| `section_thickness_um` | float | *required* | `06a` | How thick the sections were cut, in micrometres. |
| `overview_target_um_per_px` | float | `5.2` | `01_overviews`, `01_overviews.groovy`, `04f`, `04g`, `04i` | Resolution the per-section overviews are exported at. |
| `curation_render.source` | str | `"czi"` | `04o` | Where the annotation composites take their pixels from. |
| `curation_render.um_per_px` | float | `2.6` | `04o` | Resolution of the annotation composites rendered from the CZI. |
| `scene_render.out_dir` | path_dir_opt |  | `01l` | Where the pictures of every scene go. Empty means <out_root>/scene_renders. |
| `scene_render.um_per_px` | float | `2.6` | `01l` | Resolution of the scene pictures, in micrometres per pixel. |
| `scene_render.source` | str | `"scan"` | `01l` | Where the scene pictures take their pixels from: `scan` is exact; `zeiss_preview` is about ten times faster and changes the pictures slightly, never what is measured. |
| `scene_render.range` | str | `"dataset"` | `01l` | How the scene pictures are brightened. |
| `scene_render.scale_bar` | bool | `true` | `01l` | Draw a white scale bar below every scene picture. |
| `cell_detection_renderings.style.positive` | overlay_colour | `"#ff00ff"` | `05c`, `06i` | Fill and outline of a counted nucleus whose median marker signal is above its section's positivity cut. |
| `cell_detection_renderings.style.censored` | overlay_colour | `"#ffffff"` | `05c`, `06i` | Outline of a positive nucleus that has clipped (saturated) marker pixels; its fill is the positive colour. |
| `cell_detection_renderings.style.negative` | overlay_colour | `"#00ffff"` | `05c`, `06i` | Outline of a counted nucleus whose median marker signal is at or below the cut. |
| `cell_detection_renderings.style.outside` | overlay_colour | `"#ffff00"` | `05c`, `06i` | Outline of a nucleus in the picture whose centre is outside the ROI. |
| `cell_detection_renderings.style.artifact` | overlay_colour | `"#ff8000"` | `05c`, `06i` | Outline of a nucleus on an artifact, not counted. |
| `cell_detection_renderings.style.off_tissue` | overlay_colour | `"#4080ff"` | `05c`, `06i` | Outline of a nucleus off the tissue, not counted. |
| `cell_detection_renderings.style.roi` | overlay_colour | `"#ffffff"` | `05c`, `06i` | The line around each ROI and background disc. |
| `cell_detection_renderings.style.tissue` | overlay_colour | `"#00ff00"` | `05c`, `06i` | The line along the edge of the tissue. |
| `roi_pictures.channels.counterstain` | bool | `true` | `04u` | Put the nuclear counterstain (DAPI) in the ROI pictures. |
| `roi_pictures.channels.marker` | bool | `true` | `04u` | Put the section's marker channel in the ROI pictures. |
| `roi_pictures.mode` | str | `"colour"` | `04u` | colour: each ticked channel in its display colour, in one picture. grey: one grey picture per ticked channel. |
| `roi_pictures.whole_section` | bool | `true` | `04u` | Write one picture of each whole favourite section. |
| `roi_pictures.roi_closeups` | bool | `false` | `04u` | Also write one close-up per ROI: its outline plus a margin, at scan pixels. |
| `roi_pictures.strip` | bool | `true` | `04u` | Put a black strip ABOVE each picture with the section's name, its plate, the colour key and the scale bar. The picture itself is not covered. |
| `roi_pictures.scale_bar` | bool | `true` | `04u` | Draw a white scale bar: in the strip when the strip is on, else in the picture's bottom-right corner. |
| `roi_pictures.labels` | bool | `true` | `04u` | Write each region's name beside its outline, in its colour. |
| `roi_pictures.tissue` | overlay_colour | `"#00ff00"` | `04u` | The tissue outline (checked in ROI annotation, else the automatic one). |
| `roi_pictures.line_um` | float | `3.0` | `04u` | Width of the ROI and tissue outlines, in micrometres. |
| `roi_pictures.closeup_margin_um` | float | `50.0` | `04u` | How much tissue around an ROI its close-up shows, in micrometres. |
| `roi_pictures.range.counterstain` | str_opt | `""` | `04u` | Display range of the counterstain: empty or auto for the same range across all favourites (1st to 99.8th percentile of their tissue), or two numbers 'low,high'. |
| `roi_pictures.range.marker` | str_opt | `""` | `04u` | Display range of the marker, per marker: empty or auto for the same range across all favourites of that marker, or 'low,high'. |
| `roi_pictures.region_colours` | raw |  | `04u` | Each region's outline colour, region -> #rrggbb. A region with none gets a colour-blind-safe colour, the same in every section. |
| `roi_pictures.by_group` | bool | `false` | `04u` | Sort the pictures into one folder per treatment group. |
| `roi_pictures.group_column` | str_opt | `""` | `04u` | Which treatment column of the sampling sheet the folders are split by. |
| `roi_pictures.real_group_names` | bool | `false` | `04u` | Name the treatment folders with the real treatment names instead of Group A, Group B... |
| `steps.mask_artifacts` | bool |  | `04a`, `04p`, `05a`, `05c`, `app` | Find bright objects inside the tissue (bubbles, aggregates, fibres), blank them in the analysis pictures and leave the nuclei on them out of the counts. |
| `steps.censor_clipped` | bool |  | `04a`, `04l`, `04m`, `04n`, `04p`, `05a`, `05c`, `app` | Set aside sections with 1% or more of their tissue at the camera's ceiling, and flag nuclei holding a clipped pixel so their intensity is not used. |
| `steps.propose_exclusions` | bool |  | `04a`, `04m`, `04p`, `app` | Exclude sections with no tissue worth the name or no nuclear detail, as 04f proposes them. |
| `steps.contact_sheets` | bool | `true` | `app` | Draw the contact sheets and gallery of every section (01d). |
| `steps.marker_identity` | bool | `true` | `app` | Check from the pictures which dye is which marker (00c). Reports only. |
| `steps.clipping_map` | bool | `true` | `app` | Draw the figure of where clipped pixels fall across the slides (01g). |
| `steps.reagent_screen` | bool | `true` | `app` | Look for sections stained without the primary antibody (01m). |
| `steps.tissue_outlines` | bool | `true` | `app`, `04r` | Draw an automatic tissue outline on every section ROI annotation carries (04r), to check and correct in the curator's Outline mode. |
| `roi_proposals.enabled` | bool | `false` | `04l`, `app` | Show proposed ROIs in ROI annotation: each plate's brain outline is fitted to the section's tissue outline (04r) and the chosen regions are drawn as dashed proposals to accept or fix. |
| `training.save_examples` | bool | `false` | `04s`, `04t`, `app` | Save each checked or corrected tissue outline as a training example (picture, mask, outline, plate and ROIs) under <out_root>/training when the outlines are exported (04s). |
| `training.share_url` | str | `""` | `04t`, `app` | The address of the upload relay that receives shared training examples. Empty means sharing is not set up. |
| `training.contributor_code` | str | `""` | `04t`, `app` | The short code the upload relay asks for, so only invited labs can add to the shared dataset. |
| `curation_coverage.sections_per_level` | int | `1` | `app` | How many annotated sections each animal should have at each brain level (atlas plate). The Annotate screen marks the animals and levels below it. |
| `acquisition.layout` | str | `"multiplex"` | `01_overviews`, `02_pair_passes`, `04a_reformat`, `05c`, `app` | How the markers were imaged: one multi-channel scan per section, or one scan per marker. |
| `acquisition.channels` | raw | `[]` | `01_overviews`, `05c`, `app` | What each CZI channel is: its name, what it is for, and how it is found in a file. |
| `acquisition.markers` | raw | `[]` | `01k_saturation_raw`, `04a_reformat`, `04g_artifact_mask`, `04j_censor_clipped`, `04l_roi_curator`, `04o_section_rgb`, `05a_roi_geometry` | The markers a `paired` study measures, in the order they should appear. Not used under `multiplex`. |
| `acquisition.marker_segmentation` | raw | `{}` | `05c`, `06a` | Per marker, how a `paired` study finds the objects it measures: `segment` (`nuclear` or `own`), and for `own` a `backend` and whether the objects are `nucleus_shaped`. A marker not listed here is measured inside the nuclear mask, as always. Not used under `multiplex`. |
| `display.composite` | raw | `[]` | `04l_roi_curator`, `04o_section_rgb` | Which markers are shown in the composite and the curator's Review pane, and in what order. What colour each one is drawn in is `display.colours`. |
| `display.colours` | raw | `{}` | `04l_roi_curator`, `04o_section_rgb` | What colour each marker is drawn in, as marker -> colour name or #rrggbb. The nuclear counterstain has its own key below. |
| `display.nuclear_colour` | str | `"blue"` | `04l_roi_curator`, `04o_section_rgb` | What colour the nuclear counterstain is drawn in. |
| `channels.dapi_index` | int | `0` | `05c` | Which CZI channel plane is the nuclear counterstain. |
| `channels.marker_index` | int | `1` | `05c` | Which CZI channel plane carries the marker. |
| `marker_identity` | raw |  | recorded here, read by no stage | Which fluorophore is which marker. Filled in by 00c_channel_identity.py or under 'What it stains' in the app's channel editor, then confirmed by the operator. |
| `detection.nucleus_diameter_um` | float | `7.0` | `05c` | Expected nucleus diameter. A recorded value, not a detection setting: 05c reads it but nothing uses it, and StarDist runs at the native pixel size whatever it says. |
| `detection.abercrombie.enabled` | bool | `true` | `06a` | Correct counted nuclear profiles to nuclei. |
| `detection.threshold.mad_k` | float | `3.0` | `05c` | How many robust standard deviations above the background median a pixel must be to count as signal, for the `threshold` backend. |
| `detection.threshold.min_area_um2` | float | `5.0` | `05c` | The smallest object the `threshold` backend will report, in square micrometres. |
| `detection.stardist.prob_thresh` | float |  | `05c` | StarDist's object-probability cut. Empty uses the tuned value from 05b, or the model's own (0.479) when nothing was tuned. |
| `detection.stardist.nms_thresh` | float |  | `05c` | StarDist's overlap threshold: how much two candidate nuclei may overlap before the weaker is dropped. Empty uses the model's own (0.3). |
| `detection.stardist.use_auto` | bool | `true` | `05c` | Use the detection settings 05b tuned from the slides' signal quality. |
| `detection.auto` | raw |  | `05c` | What 05b measured about each marker's signal and the detection settings it chose from that. |
| `atlas_source` | str | `"salmon"` | `04e`, `04k`, `04l`, `04w`, `04x` | Which atlas the run uses: salmon (the default), wullimann1996, teleocichla2025, or one you imported. |
| `atlas_rebuild_plates` | bool | `false` | `app` | Build the built-in atlas's plates again from its source instead of using the plates that ship with the app. |
| `atlas_polygon_mirror` | bool | `false` | `04l` | Draw the plate outlines on both sides of the brain in ROI annotation, numbered 1a/1b, 2a/2b... For an atlas whose outlines cover one hemisphere (Wullimann); greyed out for any other. |
| `atlas_region_groups.tuberal` | bool | `false` | `04l`, `06a`, `05d` | Treat the salmon atlas's four tuberal nuclei as one region, TN, in the ROI annotation and in the results. |
| `qc.roi_area.split_sides` | bool | `false` | `05d`, `04l` | In the ROI area check, compare a left outline only with left outlines and a right only with right ones, on the same plate. |
| `qc.roi_area.min_peer_animals` | int | `2` | `05d`, `04l` | Fewest other animals on the same plate and region before an ROI's area is judged at all. |
| `qc.roi_area.robust_min_animals` | int | `5` | `05d`, `04l` | Other animals from which the robust z rule is used instead of the ratio alone. |
| `qc.roi_area.ratio_small_hi` | float | `2.5` | `05d`, `04l` | With few other animals: flag an ROI larger than this many times their median. |
| `qc.roi_area.ratio_small_lo` | float | `0.4` | `05d`, `04l` | With few other animals: flag an ROI smaller than this fraction of their median. |
| `qc.roi_area.z_cut` | float | `3.5` | `05d`, `04l` | Robust rule: modified z score (median/MAD of ln area) above which an ROI may be flagged (Iglewicz & Hoaglin's 3.5). |
| `qc.roi_area.ratio_hi` | float | `2.0` | `05d`, `04l` | Robust rule: an ROI must also be larger than this many times the median to be flagged. |
| `qc.roi_area.ratio_lo` | float | `0.5` | `05d`, `04l` | Robust rule: or smaller than this fraction of the median. |
| `qc.roi_area.strong_hi` | float | `3.0` | `05d`, `04l` | A flagged ROI larger than this many times the median is marked strong. |
| `qc.roi_area.strong_lo` | float | `0.33` | `05d`, `04l` | A flagged ROI smaller than this fraction of the median is marked strong. |
| `qc.roi_area.mad_floor_ln` | float | `0.15` | `05d`, `04l` | Smallest spread (MAD of ln area) the robust rule assumes, so near-identical outlines do not flag a trivial difference. |
| `qc.roi_area.lr_ratio` | float | `1.5` | `05d`, `04l` | Flag a region whose left and right outline on one section differ by more than this factor. |
| `count_check.crops_per_marker` | int | `36` | `05e`, `06m`, `06n` | Crops drawn per marker for the count check. |
| `count_check.background_crops` | int | `4` | `05e`, `06m`, `06n` | Extra crops per marker placed outside the ROIs, to count false positives. |
| `count_check.crop_um` | float | `120.0` | `05e`, `06m`, `06n` | Side of a count-check crop, in micrometres. |
| `count_check.seed` | int | `1` | `05e`, `06m`, `06n` | Seed for drawing the count-check sample; the same seed gives the same crops. |
| `count_check.match_tol_frac` | float | `0.5` | `06m`, `06n` | A point with no nucleus under it still matches a detection whose centre is within this fraction of a nucleus diameter. |
| `count_check.accept.recall_min` | float | `0.85` | `05e`, `06m`, `06n` | Count check passes a marker when recall is at least this. |
| `count_check.accept.precision_min` | float | `0.85` | `05e`, `06m`, `06n` | Count check passes a marker when precision is at least this. |
| `count_check.accept.abs_log_bias_max` | float | `0.1` | `05e`, `06m`, `06n` | Count check passes a marker when the mean log ratio of detected to human counts is within this of zero. |
| `qc.merge.enabled` | bool | `true` | `06a` | Flag ROIs where many detections look like merged nuclei. |
| `qc.merge.area_factor` | float | `2.0` | `06a` | A detection whose area is above this many times the marker's median nucleus area across the study counts as a likely merge. The median uses nucleus-shaped, uncensored nuclei only. |
| `qc.merge.solidity_min` | float | `0.85` | `06a` | Any detection with solidity below this counts as a likely merge, whatever its area. Solidity is only read when the nucleus features file is there. |
| `qc.merge.frac_flag` | float | `0.15` | `06a` | Flag an ROI when the fraction of its detections that look merged is strictly above this. An ROI at exactly this fraction is not flagged. |
| `atlases` | raw | `{}` | `04e`, `04k`, `04l` | Atlases this study registered itself, beside the built-in salmon, wullimann1996 and teleocichla2025: {name: {set_dir, region_kind, ...}}. |
| `atlas_plate_set.dir` | str | `"plates_final"` | `04e`, `04k`, `04l` | Which plate set ROI annotation and the registration use. |
| `atlas_figure_sections.two_sections` | str_opt |  | `04a3b` | Inclusive figure-number range, as a string, of merged figures holding two sections each - e.g. "31-47". Empty leaves every figure at whatever 04a2 detected. |
| `atlas_figure_sections.drop_inset_boxes` | raw | `{}` | `04a3b` | Merged figure id -> the 1-based index of the box to drop, counted top to bottom. |
| `atlas_scope` | raw |  | `04l` | Which regions this study cares about: the ones the atlas already labels, and the ones still wanted. |
| `project` | raw |  | `app` | The app's record of this project: when it was made, what the CZI files said, what was decided and when, and which stages have run. |
| `curation` | raw |  | `app` | The annotation decisions (ROI polygons, which ROIs to draw, rotations, levels), kept inside the project file. |
| `sampling` | raw |  | `06b`, `app` | Which sampling-sheet column is the animal and which hold the treatment. |
| `groups.order` | list_str | `[]` | `04l`, `06c`, `06d` | Which treatment is the LEFT half of every Shotgun slide, and the order the halves are drawn in. |
| `groups.by_animal` | raw | `{}` | `04l`, `05c`, `06b`, `06c`, `06d` | Subject ID -> treatment, using exactly the labels in groups.order. |
| `shotgun.use` | raw |  | `04l`, `app` | Whether this study uses the Shotgun deck: true, false, or absent when the question has not been asked yet. |
| `shotgun.column` | raw |  | `app` | The treatment column of the sampling sheet the Shotgun deck is laid out by. |
| `shotgun.order` | list_str | `[]` | `04l` | The groups the Shotgun deck puts side by side, left to right. |
| `shotgun.by_animal` | raw | `{}` | `04l` | Subject ID -> its group in shotgun.column, for the groups in shotgun.order only. |
| `shotgun.labels` | raw | `{}` | `04l`, `app` | Group -> the blinded name the Shotgun deck shows for it ("Group A", "Group B"...). |
| `positivity.fp_target` | float | `0.01` | `05b`, `06a`, `app` | The false-positive rate on no-primary negative reagent controls the cut is checked against: 0.01 accepts 1 in 100 control nuclei called positive. |
| `positivity.cut_k` | raw | `{"*": 3.0}` | `05c`, `06a`, `06c`, `06i`, `app` | How many spreads above a section's own background median a nucleus must be to count as positive, per marker, with "*" for every marker not named. |
| `positivity.cut_k_source` | raw | `{"by": "default"}` | `06c`, `app` | Where positivity.cut_k came from: the default, the operator, or the negative reagent control check, and when. |
| `positivity.fp_min_nuclei` | int | `50` | `06a`, `app` | The fewest negative reagent control nuclei a false-positive rate is given for; below it the rate is left blank with a note, never 0. |
| `reagent_controls.declared` | str | `"no"` | `01m`, `app` | Whether this study has negative reagent controls: no, yes, or unsure. |
| `reagent_controls.whole_slides` | bool | `true` | `01m`, `app` | Negative reagent controls are whole slides: screen a few sections per slide first. |
| `reagent_controls.files` | raw | `{}` | `00`, `01`, `01b`, `01d`, `01m`, `02`, `04b`, `04c`, `04k`, `04n`, `05b`, `05c`, `06a`, `06c`, `06d`, `06k`, `app` | Slide files confirmed as negative reagent controls, by file name. |
| `reagent_controls.scenes` | raw | `{}` | `00`, `01`, `01b`, `01d`, `01m`, `02`, `04b`, `04c`, `04k`, `04n`, `05b`, `05c`, `06a`, `06c`, `06d`, `06k`, `app` | Scenes confirmed as negative reagent controls, by scene uid. |
| `reagent_controls.paired_with` | raw | `{}` | `05b`, `05c`, `06a`, `app` | Which stained scenes or files each negative reagent control is compared with. |
| `reagent_controls.rejected` | list_str | `[]` | `00`, `01m`, `app` | Scenes or files the operator said are NOT negative reagent controls. |
| `reagent_controls.extra_patterns` | raw | `[]` | `00`, `app` | Lab-specific file-name patterns that mark a negative reagent control. |

## Keys removed in schema v1

A config written before these were dropped is not broken and its author was not
confused. `python scripts/ls_config.py --check` reports them as removed, with
the reason, rather than as mistakes.

- `blinding` — a convention this file cannot enforce; the rule is recorded on groups.by_animal, and stage metadata is what marks the unblinding step
- `channels.exposure_ms` — exposures are read per file from the CZI metadata by 00_manifest, so a hand-copied duplicate could only go stale
- `detection.local_contrast_inner_factor` — the 03a calibration sweep is not a stage; StarDist replaced the local-contrast detector
- `detection.local_contrast_outer_factor` — the 03a calibration sweep is not a stage; StarDist replaced the local-contrast detector
- `detection.local_contrast_threshold` — the 03a calibration sweep is not a stage; StarDist replaced the local-contrast detector
- `detection_target_um_per_px` — 05c detects at pixel_size_um directly, without resampling
- `flatfield` — read only by 01a_flatfield.groovy, which is retired and NOT_LISTED
- `section_interval_um` — never read; the argument it carried is now in the detection.abercrombie note
- `triage_target_um_per_px` — no stage resamples for triage
