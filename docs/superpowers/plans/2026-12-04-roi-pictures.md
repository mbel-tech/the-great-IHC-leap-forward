# ROI pictures for articles (04u) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A view-only stage 04u that draws the curator's favourite sections at full scan resolution with outline-only ROIs, for articles, before detection.

**Architecture:** Pure drawing/config helpers in `scripts/ls_roi_pictures.py` (testable without a CZI); the stage `scripts/04u_roi_pictures.py` reuses 04q's export lookup, 05a's `section_frame` and 04s's `rois_um`/`outlines_for`/`rings_um`, reads the CZI in bands like 06i and writes PNGs with `ls_overlay.PngRows`. App: one Stage, one Results part before "Check detection", one Set up card.

**Tech Stack:** Python 3, numpy, Pillow, pylibCZIrw (via czi_read), PySide6.

**Spec:** docs/superpowers/specs/2026-12-04-roi-pictures-design.md

## Global Constraints

- Favourites only (`favorite == "1"` in roi_plates); said in the part title, blurb, tooltip, Set up card, first log line.
- Native CZI pixels; nothing resampled; lossless PNG with pHYs pixel size.
- Outlines only, no fill; region colour fixed across sections; background discs never drawn.
- One display range per channel across all favourites (p1, p99.8 of tissue pixels, sampled), or `lo,hi` from config; recorded in index.csv.
- Scale bar ON by default; white.
- Treatment folders: off by default; blinded `Group A`... unless `real_group_names`.
- Not in run order; never writes outside `<out_root>/roi_pictures/`.

## Review Focus

- A favourite with no plate / no ROIs: still drawn (tissue + strip), listed as "no ROIs".
- A favourite that cannot be placed (`section_frame` None): skipped with reason, run still succeeds.
- Grey mode with both channels ticked: one picture per channel, names suffixed `_counterstain` / `_<marker>`.
- Group column chosen but no workbook / animal not in sheet: `ungrouped/` folder, listed.
- Region names with `/` or spaces: safe file names.

---

### Task 1: ls_roi_pictures helpers
**Files:** Create `scripts/ls_roi_pictures.py`; Test `tests/test_roi_pictures.py`
**Produces:** `settings(cfg) -> dict`, `region_colours(regions, cfg) -> {region: (r,g,b)}`, `PALETTE`, `parse_range(text)`, `combine(planes: {name: uint8}, colours) -> RGB`, `draw_polylines(band, polys_px, r0, colour, width_px)`, `label_tag(text, colour, size)`, `corner_bar(img, um_px, labels)`, `picture_name(marker, uid, kind, roi_index, region, channel)`, `group_folder(name)`, `strip(width, lines, key, um_px, bar)`.
- [ ] tests: defaults (scale_bar True, by_group False, real_group_names False, line_um 3, closeup_margin_um 50); palette stable by sorted region; config override; combine uses MAX; polyline band continuity (two bands == one whole); names sanitised.
- [ ] implement; tests pass; commit.

### Task 2: config keys
**Files:** Modify `scripts/ls_config.py` (keys under `roi_pictures.*`), `config.example.json` regenerate if a test checks it.
- [ ] keys: channels.counterstain/marker (bool), mode (choice colour|grey), whole_section, roi_closeups, strip, scale_bar, labels (bool), tissue (overlay_colour, #00ff00), line_um, closeup_margin_um (float, min), range.counterstain / range.marker (str_opt), region_colours (raw, custom UI), by_group (bool), group_column (choice from sampling.group_columns), real_group_names (bool). consumers ["04u"].
- [ ] test_config_example passes.

### Task 3: stage 04u
**Files:** Create `scripts/04u_roi_pictures.py`; Test `tests/test_roi_pictures_stage.py` (fake CZI doc, patched `section_frame` as test_export_outlines does).
- [ ] tests: only favourites written; ROI pixel lands where `to_czi` says; range shared across two sections and in index.csv; grey+two channels → two files; close-ups when ticked; by_group blinded vs real folder names; no favourites → exit 1 with message; rerun unchanged skips (mtime).
- [ ] implement; pass; commit.

### Task 4: app wiring
**Files:** `app/stages.py` (Stage roi_pictures), `app/workflow.py` (RESULTS part before Check detection, VIEW_ONLY, Set up card "ROI pictures for articles", Open pictures), `app/config_dialog.py` (group_column choices from cfg sampling.group_columns; region colour rows from the newest export).
- [ ] existing app tests (stages/workflow consistency, technical-guide drift) pass; commit.

### Task 5: docs + review
- [ ] user-guide section; regenerate generated tables if a drift test demands.
- [ ] Fable review of the branch; fix; draft PR.
