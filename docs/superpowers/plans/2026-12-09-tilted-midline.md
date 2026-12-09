# Tilted midline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** plates may carry a tilted symmetry line and a micrograph on either side.
**Architecture:** geometry in `scripts/atlas_polygons.py`; callers in 04l and 04e; registry field; importer checks.
**Tech Stack:** Python 3 stdlib + numpy (04e only).
**Spec:** docs/superpowers/specs/2026-12-09-tilted-midline-design.md

## Global Constraints
- Plates without `midline_top_frac`+`midline_bottom_frac` give byte-identical output.
- `micrograph_side` default "right".

## Review Focus
- Only one of the two end columns filled: treat as vertical at `midline_frac`, importer warns/errors.
- Top == bottom: identical to the vertical path (no float drift).
- Blank strings in the new columns (csv from Excel): ignored.
- Left-side micrograph with vertical line: crop `[:x0]`, affine shift 0.
- Tilted line on a non-square plate: mirror of a mirror returns the original.

### Task 1: geometry (atlas_polygons)
- [ ] Test `tests/test_tilted_midline.py`: `midline({"midline_frac":"0.5"})==0.5`; tuple when ends differ; float when equal; blank ends ignored; mirror twice == identity on a 600x300 plate with (0.4,0.6); point on the line maps to itself; float path equals old formula.
- [ ] Implement `midline(plate) -> float|tuple|None`, `mirror(polys, midline, size=None)`, `plate_view(..., size=None)`, `registration_seeds(..., size=None)`.
- [ ] Commit.

### Task 2: registry + 04l + 04e + importer
- [ ] Tests: Entry has `micrograph_side`, builtins "right", custom "left" accepted, bad value raises; 04e `micrograph_window` vertical-right returns today's x0; left returns (0, x0); tilted returns a keep mask whose pixels left/right of the line are correct; importer accepts end columns, rejects only one.
- [ ] Implement; run existing atlas tests (test_atlas_registry, test_wullimann_registration, test_atlas_import, test_roi_curator_plates, test_atlas_mirror_setting).
- [ ] Commit.
