# Stable region identity (Atlas curator, PR 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every atlas outline a stable id and make the ROI curator match drawn ROIs to outlines by id / region + part instead of by reading-order number, so later atlas edits cannot mark the wrong region done in a started study.

**Architecture:** Optional `poly_id` column in `polygons.csv` (atlas_polygons.py owns the format); `plate_view` passes it to the page as `pid` on each hull; the page's `usedRois` resolves a drawing to a hull through a new `hullFor`; custom ADD ROI hulls stop colliding; 04x refuses to overwrite a set that carries ids.

**Tech Stack:** Python 3 stage scripts, plain JS in `scripts/roi_curator_page.html`, Node suites via `tests/harness.js`, Python suites runnable via `tests/_plainrun.py`.

**Spec:** `docs/superpowers/specs/2026-12-15-atlas-curator-design.md` (sections 5, 6.1, 6.6).

## Global Constraints

- Studies already started must keep working: a study whose atlas copy has no `poly_id` column sees exactly today's numbers, done-ness and exports.
- Never re-encode or rewrite plate images; only CSVs change.
- Keep every existing element id, handler, storage key and export column in the curator page.
- No mention of any real study in code, tests or docs; generic names (A01, plate ids from the bundled sets are fine).
- `polygons.csv` stays readable by older code: new column appended at the end.

## Review Focus

1. A study copy without `poly_id`: page numbers, `usedRois` and the guided walk identical to today (pinned in Task 3).
2. A drawing stored with `pl` whose outline was deleted from the plate: must not mark some other region done (Task 3).
3. A drawing restored by 04q (no `pl`, no `pid`) after a new outline shifted numbers: counted done by region + part (Task 3).
4. A custom ADD ROI whose number now collides with an atlas outline: still shown and counted (Task 3).
5. Re-running 04x on a set with ids: refused without `--force`; with `--force` a backup is made first (Task 4).

---

### Task 1: `poly_id` in the polygon format

**Files:** Modify `scripts/atlas_polygons.py`; Test `tests/test_poly_ids.py`.

**Interfaces — Produces:**
- `KEYS` gains `"poly_id"` as last item.
- `read_polygons(path)` dicts gain `"poly_id": int | None`.
- `write_polygons(path, by_plate)` writes `poly_id` (blank when None).
- `ensure_poly_ids(by_plate) -> int`: fills missing ids per plate with max(existing on that plate, 0)+1, +2, … in list order; returns how many it assigned; never changes an existing id.
- `plate_view(...)`: each hull and seed carries `"pid"`: `str(poly_id)` for an original outline, `str(poly_id)+"m"` for its mirror, `""` when the outline has no id.

- [ ] Step 1: failing tests: `test_round_trip_keeps_ids`, `test_missing_column_reads_none`, `test_ensure_fills_only_missing` (plate with ids 1,4,None,None -> 1,4,5,6; returns 2), `test_plate_view_pid_and_mirror_pid` (`"3"` and `"3m"`), `test_plate_view_no_id_blank_pid`, `test_numbers_unchanged_by_ids` (same `roi` sequence with and without ids).
- [ ] Step 2: run `python tests/_plainrun.py tests/test_poly_ids.py` → FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: re-run → PASS; also `tests/test_region_aliases.py`, `tests/test_wullimann_atlas.py`, `tests/test_tilted_midline.py` still pass.
- [ ] Step 5: commit.

### Task 2: ids in the shipped sets and in every writer

**Files:** Modify `atlas/plates_wullimann/polygons.csv`, `atlas/plates_teleocichla/polygons.csv` (ids assigned once, in file order), `scripts/04v2_teleocichla_plates.py`, `scripts/ls_atlas_imagej.py`, `scripts/ls_atlas_import.py` (optional column: whole number, unique per plate, else error); Test `tests/test_poly_ids.py`.

**Interfaces — Consumes:** `ensure_poly_ids`.

- [ ] Step 1: failing tests: `test_bundled_sets_have_unique_ids` (every row of both shipped files has an id, unique per plate), `test_import_rejects_duplicate_poly_id`, `test_import_accepts_without_poly_id`.
- [ ] Step 2: run → FAIL.
- [ ] Step 3: writers call `ensure_poly_ids` before `write_polygons`; ids added to the two shipped files by a one-off run of `ensure_poly_ids` (images untouched; check `git diff --stat` lists CSVs only).
- [ ] Step 4: run Task 1+2 tests plus `tests/test_atlas_import.py`, `tests/test_atlas_imagej.py`, `tests/test_teleocichla_atlas.py`, `tests/test_atlas_bundle.py` → PASS.
- [ ] Step 5: commit.

### Task 3: the curator matches by id / region + part

**Files:** Modify `scripts/roi_curator_page.html`; Test `tests/plate_ids.test.js`.

**Interfaces — Consumes:** hull `pid` from Task 1. **Produces:** `hullFor(P, pg) -> hull | null`: 1) `pg.pid` and a hull with that `pid`; 2) a hull with `region === pg.region && part === pg.part` (i.e. `hullOf`); 3) a hull with `roi === pg.roi && region === pg.region`; else null.

- `usedRois(s)`: grouped-region rule first (unchanged); otherwise a polygon counts when `pg.pl` is absent or equals `P.id`, and `hullFor` finds a hull; it contributes that hull's `roi`. No hull: not counted (today a `pl` drawing counted its stored number).
- `commitPoly`: also stores `pid: h.pid` when non-empty (no export column added).
- `applyCustom`: a custom entry whose region now has an atlas hull on that plate is not added (the atlas hull answers it); otherwise, if its `roi` is taken, it gets max+1 for display (store untouched).

- [ ] Step 1: failing tests: `same numbers, same done set without pids` (fixture copied from today's behaviour), `new outline before a drawn one: still done by region+part`, `pl drawing on a deleted outline marks nothing`, `04q-restored drawing (no pl) after renumber counts`, `pid wins over region+part` (two Vl hulls, pid picks the second), `custom ROI collision keeps custom hull`, `custom name now on atlas uses atlas hull`, `commitPoly stores pid`.
- [ ] Step 2: `bash tests/run.sh` subset: `node tests/plate_ids.test.js` after the page build in run.sh → FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: plate_ids, guided, polygon, region_groups, roi_selection, background, lost_work, region_alias suites → PASS.
- [ ] Step 5: commit.

### Task 4: 04x cannot wipe edits

**Files:** Modify `scripts/04x_wullimann_polygons.py`; Test `tests/test_poly_ids.py`.

**Interfaces — Produces:** `edited_set(plate_dir) -> bool` (True when `polygons.csv` has any `poly_id` or `changes.csv` exists); `--force` flag; backup to `<plate_dir>/../_backups/<set>_<YYYY-MM-DD_HHMM>/polygons.csv` before a forced rebuild; `import_review` keeps ids of untouched plates and calls `ensure_poly_ids`.

- [ ] Step 1: failing tests: `test_rebuild_refused_on_edited_set` (exit code 2, message names the Atlas curator, file unchanged), `test_force_backs_up_first`, `test_import_review_assigns_ids`.
- [ ] Step 2–4: run → FAIL, implement, run → PASS.
- [ ] Step 5: commit.

### Task 5: docs + full suite + review

- [ ] Technical guide: one paragraph on `poly_id` and `hullFor` (docs/guides/technical-guide.md, polygon format section); spec status line.
- [ ] Full `bash tests/run.sh` once → all pass.
- [ ] Fable reviews the branch diff; fix real findings; push; PR body updated.
