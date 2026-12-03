# Tissue Outlines Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatic per-section tissue outlines at curation resolution, checked and corrected in the ROI curator, exported in slide um (GeoJSON + ImageJ ROIs), and, when switched on, saved as versioned training examples that one button sends to a private Hugging Face dataset through an upload relay.

**Architecture:** A geometry module (`ls_outline.py`) traces and simplifies masks; stage `04r` makes the automatic outlines from the counterstain at curation resolution; the curator page gains an Outline mode and a `tissue_outlines.csv` export; stage `04s` turns the newest export into slide-um files and (opt-in) training examples; stage `04t` packs unshared examples and POSTs them to a relay (`relay/`), which opens a pull request on the dataset.

**Tech Stack:** Python 3 (numpy, scipy, scikit-image, Pillow, stdlib urllib/zipfile), browser JS in `scripts/roi_curator_page.html` (Node harness tests), PySide6 app, FastAPI + huggingface_hub (relay only).

**Spec:** `docs/superpowers/specs/2026-12-03-tissue-outlines-design.md`

## Global Constraints

- No new dependency in the app or installers. The relay alone uses FastAPI and huggingface_hub, in `relay/requirements.txt`.
- `training.save_examples` defaults to **false**; with it off, no `training/` folder is created and nothing can be shared.
- One outline per scene uid (not per marker). Files keyed by uid.
- Outlines are computed at the curation render's own resolution; never from a downscaled copy; never fall back to the 256 px greyscale.
- Simplification tolerance 1.5 render pixels.
- Nothing is overwritten or deleted in `training/` or the dataset; a changed example is `v<N+1>`.
- Shared payloads carry the CZI file name only, never full paths or people's names.
- Relay defaults: 200 MB per request, 20 requests per hour per contributor code.
- Existing behaviour of `tissue/<uid>_tissue.png`, 04g, 04j, 05a, 05c unchanged.

## Review Focus

1. A section whose tissue breaks into several pieces (torn section): every piece above `MIN_COMPONENT_FRACTION` becomes its own ring, and all rings survive edit, export and training.
2. The curator picture at a size other than the one the outline was computed for (re-rendered at 1.3 um/px, or the 256 fallback): the outline must be lifted by `syncFrame` like ROI polygons, never drawn in the top-left corner.
3. Re-running 04s on the same export: writes no new training version; running after one outline changed: exactly one new version.
4. Share pressed twice, or after a failed upload: each version is sent exactly once; a failure records nothing.
5. A multiplex study: one outline per uid, shown under both markers, checked once, one training example with one picture per marker.

---

### Task 1: Outline geometry module

**Files:**
- Create: `scripts/ls_outline.py`
- Modify: `scripts/04a_reformat.py` (`tissue_mask` gains `scale=1.0`)
- Test: `tests/test_outline_geometry.py`

**Interfaces:**
- Produces:
  - `RF.tissue_mask(v, light_background, scale=1.0) -> np.ndarray|None`: structuring elements become odd sizes `max(3, round(7*scale)|1)` and `max(1, round(3*scale)|1)`, min mask sum `200*scale**2`. `scale=1.0` is byte-identical to today.
  - `ls_outline.mask_to_rings(mask: np.ndarray, tol: float = 1.5) -> list[list[tuple[float,float]]]`: outer rings only, (x, y) in pixel-edge convention (pixel i spans [i, i+1], same as the curator), counter-clockwise, each ring >= 3 corners, largest first.
  - `ls_outline.rings_to_mask(rings, shape) -> np.ndarray[bool]`
  - `ls_outline.ring_area(ring) -> float` (shoelace, absolute)
  - `ls_outline.ring_crosses(ring) -> bool`
  - `ls_outline.outline_from_counterstain(v: np.ndarray, render_side: int) -> list[ring]|None`: `scale = render_side / RF.WORK_SIZE`; `RF.tissue_mask(v, False, scale)`; `mask_to_rings`.

- [ ] Step 1: tests: `test_default_scale_unchanged` (tissue_mask on a fixture array, scale omitted vs 1.0, arrays equal); `test_disc_area_within_1pct` (disc r=300 in 1000x1000 -> one ring, area within 1% of pi*300^2); `test_two_pieces_two_rings`; `test_debris_dropped` (piece < MIN_COMPONENT_FRACTION of largest -> not returned); `test_round_trip_mask` (rings_to_mask(mask_to_rings(m)) IoU > 0.98); `test_no_self_crossing` on all outputs; `test_corner_count` (disc gives between 20 and 400 corners).
- [ ] Step 2: run `python -m pytest tests/test_outline_geometry.py -q`, expect FAIL.
- [ ] Step 3: implement (skimage.measure.find_contours on a 1-px zero-padded mask at level 0.5, shift +0.5 to edge convention, skimage.measure.approximate_polygon with `tol`).
- [ ] Step 4: tests pass; also `python -m pytest tests/test_reformat*.py -q` unchanged.
- [ ] Step 5: commit.

### Task 2: 04o keeps the counterstain; 04l lists the curated sections

**Files:**
- Modify: `scripts/04o_section_rgb.py` (`render_from_czi`, `_sample_planes`, `CziSource.render`, `build_one.save`)
- Modify: `scripts/04l_roi_curator.py` (`main`)
- Test: `tests/test_czi_render.py` (extend), `tests/test_curator_sections_list.py`

**Interfaces:**
- Produces:
  - `render_from_czi(..., keep_raw=False)`: with `keep_raw=True` returns `(dapi8, mark8, dapi_raw_float32)`; default return unchanged.
  - 04o (CZI route) writes `<rgb_dir>_nuc/<uid>.png`, uint16, `np.clip(np.rint(raw), 0, 65535)`, same size as the composite, saved before the journal entry like the thumbnail.
  - 04l writes `<out_root>/curation/curator_sections.json`: `{"version": 1, "sections": [{"uid", "marker", "img", "rgb": bool}]}`, one entry per page row, atomically (`IO.atomic_save`).
- [ ] Step 1: tests: `test_keep_raw_shape_and_default` (default 2-tuple unchanged; keep_raw 3-tuple, raw shape == dapi8 shape); `test_curator_sections_written` (temp_study fixture as in `tests/roi_curator_study.test.js` / `_curator_study.py`; after 04l main the json lists exactly the page's uids).
- [ ] Step 2: run, expect FAIL. Step 3: implement. Step 4: run plus `tests/test_czi_render.py` whole file. Step 5: commit.

### Task 3: Stage 04r makes the automatic outlines

**Files:**
- Create: `scripts/04r_tissue_outlines.py`
- Modify: `scripts/ls_config.py` (`steps.tissue_outlines`, bool, default true), `scripts/ls_steps.py` if steps are enumerated there, `app/stages.py` (Stage `tissue_outlines`, "04r  Tissue outlines", needs `roi_curator`, argv `[]`), `app/workflow.py` (add to the curation screen's parts after `roi_curator`)
- Test: `tests/test_tissue_outlines_stage.py`

**Interfaces:**
- Consumes: Task 1 `outline_from_counterstain`, `mask_to_rings`; Task 2 `curator_sections.json`, `<rgb_dir>_nuc/`.
- Produces: `<out_root>/outlines/auto/<uid>.json`:
  `{"version":1,"uid","rings":[[[x,y],...]],"size":[w,h],"um_per_px","source":"counterstain16"|"composite_blue","source_file","method":"log-otsu","params":{"scale","tol":1.5},"software":<ls version>}`. `um_per_px` read from `<rgb_dir>_render.csv` (`um_per_px` column) for the uid, empty when the section came from the overview route.
  - Source rule: `_nuc/<uid>.png` if present; else the composite's blue channel when `CH.nuclear_colour(CONFIG) == (0,0,1)` and no marker colour has a non-zero blue component; else skip with reason "no counterstain picture: run Make curation pictures (04o) again with --force for this section".
  - Multiplex: one file per uid; the first listed marker's picture is used.
  - Skip when the file exists with the same `source_file` mtime+size recorded in it, unless `--force`.
  - Prints `outlines: N written, M already there, K skipped` and lists skipped uids with reasons (first 25).
- [ ] Step 1: tests (synthetic study with two uids, one with `_nuc`, one with only a composite): writes two files with the right `source`; a magenta marker colour makes the composite-only uid skipped with the reason; second run writes nothing; `--force` rewrites; multiplex duplicate uid written once.
- [ ] Steps 2-5: fail, implement, pass, commit.

### Task 4: Curator Outline mode

**Files:**
- Modify: `scripts/roi_curator_page.html`, `scripts/04l_roi_curator.py` (pass `__OUTLINEDIR__` = `"../outlines/auto"`)
- Test: `tests/outline.test.js` (+ add to `tests/run.sh`)

**Interfaces:**
- Section state: `s.outline = {rings: [[x,y,x,y,...], ...], status: "auto"|"checked"|"corrected", edited: bool, src: "auto"|"drawn"}` in the same image-pixel frame as `s.polys`; `syncFrame` lifts it like polys (and counts it as something to lift).
- Loading: on `select(uid)`, if `s.outline` is absent, `fetch(OUTLINE_DIR + "/" + uid + ".json")`, scale `rings` by `secImg.naturalWidth / json.size[0]`, store with `status: "auto"`. Under `file:` or 404: no outline, status line says "No automatic outline yet: draw one, or run Tissue outlines (04r)".
- Functions (exported for tests): `toggleOutlineMode()`, `outlineAccept()`, `outlineReset()`, `outlineGrab(ix,iy)`, `outlineDropCorner(ix,iy)`, `outlineStretchStart(ix,iy)`, `outlineStretchAdd(ix,iy)`, `outlineStretchFinish(ix,iy)`, `outlineStretchSwap()`, `outlineDeletePiece(ix,iy)`, `outlineNewPiece()`, `spliceStretch(ring, iA, iB, pts, useOther) -> ring`.
- Key `t` toggles Outline mode (free today; `o` is the region picker). In the mode: Enter accepts, Tab swaps the arc while redrawing, Escape abandons the stretch, Delete removes a corner, `p` starts a new piece, Shift+Delete deletes the piece under the cursor, `z`/`u` undo via `undoMark`.
- Redraw rule: clicking on an edge (not a corner) starts a stretch at the nearest point on that edge (inserted as a corner); clicks add points; a click within `closeR()` of the outline ends it at the nearest edge point. `spliceStretch` replaces the arc between the two ends whose polygon with the new stretch has the smaller area; `useOther` picks the other. A resulting ring that crosses itself is refused with "NOT CHANGED - the new edge would make the outline cross itself. Press Tab for the other side, or Escape."
- Status: any edit sets `edited = true` and `status = "auto"` until accepted; accept sets `"corrected"` if `edited` else `"checked"`. Grid cell gets class `outlineok` when checked/corrected. Counter "outlines checked n / N" in the status bar.
- Rotate stays view-only; the outline is drawn through the same canvas transform as polys.
- [ ] Step 1: tests: mode toggles with `t`; accept sets "checked"; drag then accept sets "corrected"; `spliceStretch` on a square with a stretch across one corner replaces the small side and `useOther` the large one; a crossing result is refused and the ring unchanged; delete corner never below 3; new piece adds a ring; undo restores; outline lifted when the image width changes (256 -> 768).
- [ ] Steps 2-5: fail, implement, pass (`node tests/outline.test.js` after `bash tests/run.sh` builds `tests/build/curator.js`), commit.

### Task 5: Export and re-import the outlines

**Files:**
- Modify: `scripts/roi_curator_page.html` (`exportCsv`), `scripts/04q_import_curation.py`
- Test: `tests/outline.test.js` (export rows), `tests/test_import_outlines.py`

**Interfaces:**
- `tissue_outlines.csv` written by `exportCsv` with the same stamp/folder as the other three, columns: `study,scene_uid,ring,status,edited,src,poly` where `poly` is `x1 y1;x2 y2;...` on the canonical grid (divided by the section's own frame / SEC_GRID exactly as `sec_poly` is). Sections with no outline write no rows. The file is always written (header only when empty).
- 04q: `tissue_outlines` is an optional part (not in `PARTS`); when present beside the chosen export, rows are folded into the seed as `s.outline` in the 256 frame (`frame` stays as the record's; mirror how `sec_poly` is rebuilt).
- [ ] Step 1: tests: export has one row per ring with canonical coordinates (768 picture point 300 -> 100.0); import of that CSV restores rings, status and edited.
- [ ] Steps 2-5.

### Task 6: ImageJ ROI writer

**Files:**
- Create: `scripts/ls_imagej_roi.py`
- Test: `tests/test_imagej_roi.py`

**Interfaces:**
- `polygon_roi_bytes(xs, ys, name: str) -> bytes` (ImageJ ROI format v228, type polygon=0, subpixel float coordinates included, name in the header-2 name field).
- `read_polygon_roi(data: bytes) -> (xs, ys, name)` (for tests; integer and float paths).
- `write_roi_zip(path, rois: list[(name, xs, ys)])` (zip of `<name>.roi`, atomic).
- [ ] Step 1: tests: round trip exact for float coordinates within 1e-4; integer coordinates equal `floor` relative to bounds; zip contains the names in order; header magic `Iout`.
- [ ] Steps 2-5.

### Task 7: Frame map shared with 05a

**Files:**
- Modify: `scripts/05a_roi_geometry.py` (extract `section_frame(uid, focus, man, index, rect_cache, placing) -> (dict|None, reason)` from the loop at ~lines 755-855; loop calls it)
- Test: existing 05a suites unchanged; `tests/test_section_frame.py`

**Interfaces:**
- `section_frame` returns `{"M": 2x3 grid->CZI abs px, "rect": (rx,ry,rw,rh), "czi": file, "scene": si, "rep": rep, "um_px": overview um/px, "extra": manual rotation, "flip": bool}` or `(None, reason)` with the reasons the loop records today, verbatim.
- [ ] Step 1: test that the geometry rows of an existing fixture run are identical before/after (run the existing 05a tests: `python -m pytest tests -q -k "roi_geometry or curator_offset or censor_membership"`).
- [ ] Steps 2-5.

### Task 8: Stage 04s exports outlines (and training examples when on)

**Files:**
- Create: `scripts/04s_export_outlines.py`
- Modify: `scripts/ls_config.py` (`training.save_examples` bool default false, `training.share_url` str default "", `training.contributor_code` str default ""; labels and notes for Set up), `app/stages.py` (Stage `export_outlines`, "04s  Export tissue outlines", needs `import_curation`), the curator's "Done: export and go to Measure" sequence to run it after 04q
- Test: `tests/test_export_outlines.py`

**Interfaces:**
- Consumes: 04q `find_export`, `export_places`; Task 5 CSV; Task 6 writer; Task 7 `section_frame`; `GEO.curator_to_grid`.
- Produces:
  - `outlines/geojson/<uid>.geojson` (FeatureCollection, coordinates in slide um = CZI abs px * `pixel_size_um`, properties `uid, slide, scene, status, method, software, ring`), `outlines/imagej/<uid>.zip` (ring i named `<uid>_tissue_<i>`, coordinates = CZI abs px - (rx, ry)), `outlines/outlines.csv` (`scene_uid,slide,scene,status,rings,area_mm2,geojson,imagej`).
  - When `training.save_examples`: for each uid with status checked/corrected, `training/examples/<token>_<uid>/v<N>/{example.json,image.png|image_<marker>.png,counterstain.png,mask.png,outline.geojson}` and `training/index.csv` (`example,version,uid,status,plate,written`). `example.json` keys exactly as the spec lists, plus `"schema": 1` and `"picture_to_slide_um"` (2x3). Content hash = sha256 of canonical JSON of (rings um, plate, ROIs um); a new version only when it differs from the latest version's stored hash. Images copied byte for byte (`shutil.copyfile`); `counterstain.png` only when `_nuc` exists.
  - CZI digest: sha256 of first 64 MiB + size, cached in `training/czi_digests.csv` by (name, size, mtime).
- [ ] Step 1: tests (fixture with a stub `section_frame`): geojson coordinates equal M applied to canonical points times pixel size; ImageJ zip reads back to scene-relative pixels; switch off -> no `training/`; on -> v1; rerun -> no v2; changed ring -> v2; `example.json` has no absolute path (no string starting with `/` or a drive letter).
- [ ] Steps 2-5.

### Task 9: Share stage and app button

**Files:**
- Create: `scripts/04t_share_training.py`
- Modify: `app/stages.py` (Stage `share_training`, "04t  Share with the training dataset", operator-pressed, not in Run all), `app/curator_view.py` (button "Share with the dataset" beside the backup button; greyed with tooltip reason when off / no url / no code; runs the stage through the same runner the other bar buttons use)
- Test: `tests/test_share_training.py`

**Interfaces:**
- `pending(out_root) -> list[(example, version, path)]` (in `training/index.csv`, not in `training/shared.csv`).
- `pack(items, limit_bytes=190*2**20) -> list[bytes]` (zip, arcnames `examples/<example>/v<N>/<file>`).
- `send(url, code, blob, opener=urllib.request.urlopen) -> dict` (POST `<url>/contribute`, multipart with field `code` and file `bundle`, 120 s timeout; returns the JSON `{"pr": url, "files": n}`; raises `ShareError` with the relay's message on non-200).
- `main(--yes)`: prints the list and size and asks y/n unless `--yes` (the app passes `--yes` after its own confirm dialog); appends `training/shared.csv` (`example,version,sent,pr`) only after a successful send.
- [ ] Step 1: tests with a fake opener: two pending -> one zip -> recorded; second run -> nothing pending; opener raising -> nothing recorded; oversize split into two zips; switch off -> exits with "Training data is switched off in Set up".
- [ ] Steps 2-5.

### Task 10: Upload relay

**Files:**
- Create: `relay/app.py`, `relay/contrib.py`, `relay/requirements.txt` (`fastapi`, `uvicorn`, `huggingface_hub`, `python-multipart`), `relay/README.md` (owner set-up steps), `relay/DATASET_CARD.md` (citations, terms), `relay/Dockerfile` (HF Docker Space)
- Test: `tests/test_relay.py` (skipped when fastapi is not installed)

**Interfaces:**
- `contrib.check(zip_bytes, codes: set[str], code: str, existing: set[str], max_bytes) -> list[(arcname, bytes)]`, raising `Refused(msg)` for: bad code, too large, path outside `examples/<id>/v<N>/`, file name not in `{example.json, image.png, image_<marker>.png, counterstain.png, mask.png, outline.geojson}`, `example.json` missing or without `schema == 1`, any path already in `existing`.
- `contrib.RateLimit(per_hour=20).allow(code) -> bool`.
- `app.py`: `POST /contribute` (form `code`, file `bundle`) -> `HfApi(token=HF_TOKEN).create_commit(repo_id=DATASET, repo_type="dataset", operations=[CommitOperationAdd...], commit_message=..., create_pr=True)`; returns `{"pr": pr_url, "files": n}`. Env: `HF_TOKEN`, `DATASET`, `CONTRIBUTOR_CODES` (comma separated), `MAX_MB` (200). `existing` = `HfApi.list_repo_files` of main, cached 5 minutes.
- [ ] Step 1: tests for every refusal, a good bundle passes, rate limit trips at 21; app endpoint with TestClient and a fake HfApi returns the PR url and calls create_pr=True.
- [ ] Steps 2-5.

### Task 11: Docs and wiring checks

**Files:**
- Modify: `docs/roi_curator_guide/ROI_curator_guide.md` (Outline mode section), `docs/config-reference.md` (new keys), `docs/tissue-outlines-roadmap.md` (link to relay README), `LOGS.md` entry
- [ ] Step 1: `python -m pytest tests -q -k "config or stages or workflow"` passes (stage tables, config example, docs drift tests).
- [ ] Step 2: full `bash tests/run.sh` once at the end.
- [ ] Step 3: commit.
