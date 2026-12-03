# Tissue outlines: made automatically, checked in the curator, kept as training labels

Date: 2026-12-03. Status: design, awaiting approval.

## Why

The user wants an outline of the brain tissue on every section they curate,
made automatically, checked and corrected by a person in the ROI curator, and
saved in micrometres as Fiji (ImageJ) ROIs and GeoJSON.

This is the first step of a bigger plan: a training dataset for a model that
recognises brain sections on a slide, rotates them, matches each one to an
atlas plate and places the ROIs. A corrected outline is the first label that
dataset needs. The rest of the labels (rotation, plate, ROIs) are already made
by hand in the curator, so a curated section with a checked outline is a
complete training example. The roadmap for the later steps is in
`docs/tissue-outlines-roadmap.md`.

## What exists today

- `04p_section_provenance.py --tissue-masks` ("Build tissue outlines" in the
  app) writes `tissue/<uid>_tissue.png`: a filled mask in the OVERVIEW frame,
  computed by `04a_reformat.tissue_mask` (log-space Otsu, closing, fill holes,
  opening, small pieces dropped) on a 400x400 squash of the 5.2 um/px
  overview, then stretched back with nearest neighbour. Effective resolution is
  about 20 um per pixel. It is used by Review mode to hide censoring on the
  PAP pen ring. This design does not change it.
- `04o_section_rgb.py` renders the curation pictures from the CZI, in the
  reformatted frame, at `curation_render.um_per_px` (2.6 by default), through
  05a's grid -> slide map. This is the picture the curator shows.
- The ROI curator (`04l_roi_curator.py` + `roi_curator_page.html`) already
  has polygon editing for ROI regions: corners can be dragged, added on an
  edge and removed, rings that cross themselves are refused, and every edit
  has undo. Curation state lives in the page, autosaves to the study, and
  leaves as CSV exports that the Python stages read.
- `05a_roi_geometry.py` owns the map from the canonical 256 grid back to the
  overview (`grid_to_overview`) and on to the slide; 04o borrows it. Anything
  that turns a curator coordinate into slide micrometres must borrow it too,
  including `curator_to_grid`'s half-pixel offset.
- TensorFlow is already bundled in the Windows and Mac apps (for StarDist).

## Decisions the user made (2026-12-03)

1. **Engine:** a sharper classic outline now, from the pipeline's own tissue
   rule, at curation resolution. No model is downloaded or shipped. A model of
   their own is trained later on the corrected outlines.
2. **Editing:** drag corners (as ROI polygons do today), plus **redraw a
   stretch**: click a new edge that starts and ends on the outline, and it
   replaces that part of the outline.
3. **Which sections:** only the sections being curated, meaning the sections
   the ROI curator page carries (worklist, analysis set or all, as the page
   was built). Other sections can come later behind a switch.
4. **Training data is opt-in in config, off by default.** Outlines are still
   made, checked and exported for everyone; only saving them as training
   examples needs the switch.
5. **Where training examples go:** inside each study's output folder, plus an
   app button that sends the finished (checked) examples to one shared
   dataset.
6. **Shared dataset:** a private Hugging Face dataset behind an upload relay
   (a Hugging Face Space). Contributing must be as easy as possible: one
   button, no account. It must be upload-only: contributors can never delete
   or overwrite.

## Goals

- An automatic outline for every curated section, about 8x finer than today's
  mask (2.6 um/px against about 20).
- Shown in the curator over the section; one key accepts it, and drag or
  redraw fixes it.
- Exported in slide micrometres as GeoJSON and as ImageJ ROIs that open on the
  original CZI in Fiji.
- When switched on, each checked outline becomes a versioned training example
  linked to its study, section uid, slide, scene, CZI, rotation, atlas plate
  and ROIs.

## Non-goals (this round)

- No machine-learning model, no new dependency in the app, nothing new in
  the installers. (The relay, which runs on Hugging Face, uses
  `huggingface_hub` and FastAPI there.)
- No outlines for sections outside the curator page.
- No holes. An outline is one or more outer rings; a ventricle inside the
  tissue stays inside the outline. (Holes can be added to the format later
  without breaking it: GeoJSON polygons already allow them.)
- No change to `tissue/<uid>_tissue.png`, 04g, 04j or Review mode.
- No change to how ROIs are measured. Outlines do not feed 05a or 05c.

## Anti-goals

- Losing detail: the outline is computed from the curation picture at its own
  resolution, never from a downscaled copy, and stored in micrometres, not on
  the 256 grid.
- A half-checked outline reaching the shared training set.
- Training data written anywhere when the switch is off.
- An outline that cannot be traced back to the exact picture, settings and
  software version it came from.

## Approaches considered

| Approach | Trade-off | Picked? |
|---|---|---|
| Classic outline at curation resolution (pipeline's log-Otsu rule on the curation picture) | Nothing to install, deterministic, fast; can be fooled by debris or the pen ring touching tissue, which is what the editing fixes | **Yes** (user's choice) |
| SAM-style promptable model (SAM 2.1 tiny / EfficientSAM via ONNX) boxed by the classic mask | Better on messy edges; adds onnxruntime and 40-150 MB of weights to both installers, 1-3 s per section on CPU; a general model, not tuned to these slides | No |
| Classic by default, SAM optional | Most flexible; most work and both costs above | No |

Editing: drag corners only (too slow for big errors), corners plus
redraw-a-stretch (**picked**), paint brush (fiddly for crisp edges).

Training storage: per study only, one shared folder only, per study plus a
share button (**picked**: the study keeps its own record, and only finished
outlines reach the shared set).

Shared dataset: synced folder (contributors need folder access and could
delete), Hugging Face with a token built into the app (not confirmed
limitable, and readable by anyone from the public app), Hugging Face behind
an upload relay (**picked**: upload-only by construction, no account).

## Design

### 1. Making the outlines: new stage `04r_tissue_outlines.py`

- **One outline per physical section (scene uid), not per marker.** Under the
  paired layout each marker is its own physical section with its own uid, so
  each gets its own outline. Under the multiplex layout the same uid appears
  once per marker in the page; it is one piece of tissue, so it has one
  outline, shared by every marker's view, and checking it under any marker
  checks it for all. Files are therefore keyed by uid only:
  `outlines/auto/<uid>.json`. (Builder's call, from how the page already keys
  state by uid.)
- **Which sections:** exactly the ones the curator page carries. `04l` writes
  the list it put in the page to `curation/curator_sections.json` (uid,
  marker, picture path) every time it builds the page, and 04r reads that
  list. 04r never re-derives the worklist / analysis-set / animal rules, so
  the two cannot disagree. (Builder's call.)
- **Input: the counterstain at curation resolution, 16-bit.** The composite
  cannot be trusted to give the counterstain back (a marker drawn in magenta
  or white puts signal into the blue channel), and the greyscale section image
  is the old 256 px picture. So 04r renders the counterstain plane itself
  through 04o's own CZI render path (same frame, same `curation_render`
  scale, same tile-field correction, no display stretch), keeping 16 bits.
  This is the same map that built the picture the curator shows, so the
  outline lands on it exactly; a check compares against the composite's blue
  channel where the nuclear colour is pure blue. The source recorded with the
  outline is the CZI path, scene and render settings, not a PNG digest.
  Where the CZI cannot be read (drive gone), 04r skips the section and says
  so; it never falls back to a smaller picture. (Builder's call.)
- Method: `04a_reformat.tissue_mask` (log-space Otsu suits the 16-bit data
  directly) applied at the render's own resolution, with its morphology sizes
  scaled from WORK_SIZE to the render so the rule means the same thing in
  micrometres. Pieces smaller than the existing `MIN_COMPONENT_FRACTION` of
  the largest are dropped, as today. Each kept piece is traced (marching
  squares) into a ring and simplified (Douglas-Peucker) to a tolerance of 1.5
  render pixels (about 4 um at 2.6), so a ring has tens to a few hundred
  corners, not thousands.
- Output: `outlines/auto/<uid>.json` with the rings in the curator's
  section-image pixel convention (the same convention ROI polygons use before
  export), the render size, um per render pixel, the method and its
  parameters, the source (CZI, scene, render settings) and the software
  version. Existing files are skipped unless `--force` or the render settings
  changed.
- **The page loads outlines when a section is opened**, by fetching
  `../outlines/auto/<uid>.json` (the curator is served over http, as for the
  Shotgun deck), so building outlines never requires rebuilding the page. A
  section with no file says "No automatic outline yet: draw one, or run Build
  tissue outlines". Under file:// the same message appears.
- In the app, 04r runs after the curator page is built, as an optional step
  (`steps.tissue_outlines`, on by default: it saves nothing as training data
  without the separate switch). It can also be run on its own.

### 2. Checking them in the curator: Outline mode

- A new mode, key `o` and a toolbar button "Outline", alongside Rotate and
  Background. Entering it shows the active section's outline in a colour not
  used by ROIs or plates, with corner handles.
- Each section's outline has a status: `auto` (not looked at), `checked`
  (accepted unchanged), `corrected` (edited, then accepted). Enter or the
  "Outline OK" button accepts. Any edit after acceptance drops it back to
  unaccepted until accepted again. The grid cell shows a small mark for
  checked/corrected sections, and a counter shows "outlines checked n / N".
- Drag corners: the existing `grabVertex` / `dropCorner` behaviour, applied to
  outline rings (drag a corner, click an edge midpoint to add one, delete key
  removes one, never below three, a ring that would cross itself is refused).
- Redraw a stretch: click on the outline (within the existing grab radius but
  not on a corner, or with Shift held anywhere near it) to start a new edge;
  click points; click on the outline again to finish. The new edge replaces
  one of the two arcs between its ends: the one that, together with the new
  edge, encloses the smaller area. Tab while drawing swaps to the other arc
  (shown live). Escape abandons. A result that crosses itself is refused with
  the existing wording style.
- Whole ring operations: "Delete piece" removes a ring under the cursor
  (debris); "Draw new piece" clicks out a new ring the same way ROI polygons
  are clicked out (a torn-off part the rule missed). "Reset to auto" restores
  the automatic outline.
- Everything goes through the existing undo stack and autosave. Outline edits
  are stored in the section's curation state with the frame stamp, so a
  re-rendered picture at a different size is handled by the same `syncFrame`
  scaling ROI polygons use.
- Rotate stays view-only and does not change outline coordinates.

### 3. Exporting them

- The curator's export writes `tissue_outlines.csv` beside `roi_plates.csv`
  and `roi_regions.csv`, with the same timestamp, one row per ring: study,
  uid, ring index, status, vertices on the canonical grid (divided by
  the render scale, as ROI polygons are), and whether it was edited.
- New stage `04s_export_outlines.py` reads the newest complete export (the
  same lookup 04q / 05a use, including the backup folder) and writes, per
  section:
  - `outlines/geojson/<uid>.geojson`: a FeatureCollection in slide
    micrometres (CZI stage coordinates, so the outline lines up with the slide
    in any viewer that uses the CZI's own coordinates), one Polygon feature per
    ring, properties: uid, slide, scene, status, method, version.
  - `outlines/imagej/<uid>.zip`: one ImageJ polygon ROI per ring in
    the CZI's native pixel coordinates for that scene, so it lands on the
    scene when the CZI is opened in Fiji at full resolution. Written with a
    small writer for the ImageJ ROI format in a new `scripts/ls_imagej_roi.py`
    (no new dependency), tested by reading back.
  - one `outlines/outlines.csv` index: uid, slide, scene, status,
    area in mm2, number of rings, files.
- The grid -> slide conversion borrows 05a: `curator_to_grid`, the reformat
  record, `grid_to_overview`, then the overview -> CZI scene mapping 04o uses
  (`czi_frame`). No copy of the transform is written.
- In the app, the stage runs when the user presses the curator's existing
  "Done: export and go to Measure" (and can be run on its own from the Run
  list).

### 4. Training examples (only when switched on)

Config (new keys in `ls_config`, shown in Set up under a "Training data"
heading with an (i) explaining it):

- `training.save_examples` (bool, default **false**). Off means nothing is
  saved and nothing can be shared.
- `training.share_url` (str): the upload relay's address. Defaults to the
  relay the owner runs (filled in once it exists); a lab can point it at its
  own.
- `training.contributor_code` (str, default empty): the short code the relay
  asks for, so strangers cannot fill the dataset.

When `save_examples` is true, 04s also writes, for each section whose outline
is `checked` or `corrected`:

`<out_root>/training/examples/<study_token>_<uid>/v<N>/`
- `example.json`: schema version, study id and token, uid, animal, slide,
  scene, the marker(s) it was viewed under, CZI file name and its SHA-256 (of
  the first 64 MB plus size, to stay quick), scene rectangle on the slide, um
  per pixel of the picture, outline status and rings (slide um), rotation
  (04a's angle and flip, plus the curator's view-only rotation), atlas set and
  plate id, the ROI polygons and background discs in slide um (from the same
  export), software version, export timestamp, and the transform from picture
  pixels to slide um. No full paths, no names of people: only the CZI's file
  name leaves the laptop.
- `image.png`: the curation picture the outline was checked on, unchanged
  bytes (copied, not re-encoded), one per marker under multiplex
  (`image_<marker>.png`).
- `counterstain.png`: the 16-bit counterstain render the outline was traced on.
- `mask.png`: the outline filled, same size as `image.png`.
- `outline.geojson`: the rings in slide um.

Version rule: a new `v<N+1>` is written only when the outline, plate or ROIs
differ from `v<N>`; identical content is not duplicated. Nothing is ever
overwritten or deleted. Also written: `<out_root>/training/index.csv`, one row
per example version.

### 4b. Sharing with the dataset (user's choice: Hugging Face via an upload relay)

The shared dataset is a **private Hugging Face dataset** in an organisation
the owner controls. Contributors never get a key to it. In front of it sits a
**relay**: a small Hugging Face Space (free tier) that holds the owner's
write token as a Space secret and can do exactly one thing with it: open a
pull request on the dataset that adds files. The owner reviews and merges.
Nobody but the owner can change or delete what is in the dataset.

Why not a token in the app: Hugging Face's documentation does not confirm
that a fine-grained token can be limited to opening pull requests on one
repository, and the app's source is public, so any key in it is readable by
anyone and would act as the owner.

App side:
- Button "Share with the dataset" on the curator bar (and in Run), greyed with
  the reason when `save_examples` is off, `share_url` or `contributor_code` is
  empty, or there is nothing new to share.
- Pressing it lists what will be sent (n examples, size, study) and asks
  once. It then packs every example version not yet shared into one zip and
  POSTs it to `<share_url>/contribute` with the contributor code, using
  Python's standard library (no new dependency). Large batches are split into
  zips under the relay's size cap.
- What was sent is recorded in `<out_root>/training/shared.csv` (example
  version, time, the PR link the relay returns), so a second press sends only
  what is new. A failed upload records nothing and can be retried.
- The reply's PR link is shown, so the contributor can see it arrived.

Relay (new folder `relay/` in this repo, deployed by the owner as a Space):
- FastAPI (or Gradio's underlying FastAPI) app with one endpoint,
  `POST /contribute`: checks the contributor code (one or more codes in a
  Space secret), size cap (default 200 MB per request), and that the zip only
  holds `examples/<study_token>_<uid>/v<N>/` folders with the five expected
  file types; validates each `example.json` against the schema; refuses paths
  that already exist in the dataset's main branch (never overwrite).
- Writes with `huggingface_hub.HfApi.create_commit(..., create_pr=True)`, one
  PR per request, titled with the study token and count, and returns the PR
  URL.
- A per-code rate limit (default 20 requests per hour).
- `relay/README.md`: step-by-step for the owner: create the organisation and
  private dataset, create the Space from `relay/`, set the token and codes as
  secrets, put the Space URL into `training.share_url`.
- The dataset gets a `README.md` (dataset card) template stating the citation
  rules (salmon atlas: Marco A. Vindas; zebrafish: Wullimann et al. 1996) and
  who may use the data.

Setting this up on Hugging Face is the owner's one-time job (account,
organisation, Space); the code and the instructions are delivered here.

### 5. Docs

- `docs/tissue-outlines-roadmap.md`: the longer plan (dataset -> outline model
  -> rotation -> plate matching -> ROI placement), what each step needs from
  the dataset, and the decisions above.
- The ROI curator guide gets an "Outline mode" section; the config reference
  gets the two `training.*` keys and `steps.tissue_outlines`.

## Testing

- 04r: synthetic section pictures (known disc and two-piece shapes) produce
  rings whose area is within 1% of truth; a tiny debris piece is dropped;
  rebuild only on digest change.
- Transform: an outline round-tripped grid -> slide um -> grid lands within
  0.1 grid px; a point on a 04o picture maps to the same slide position 05a
  uses for an ROI vertex.
- ImageJ writer: write, read back with our reader, and compare; a fixture
  checked once in Fiji is kept in `tests/data/`.
- Training: switch off writes nothing; switch on writes v1, an unchanged
  re-export writes nothing new, a changed outline writes v2.
- Sharing: against a local relay with a fake Hub client, a press sends each
  version once; a wrong code, an oversize zip, an unexpected file or a path
  that already exists is refused; a failed upload records nothing.
- Curator: the existing page tests (Playwright) gain Outline mode: accept,
  drag, redraw-a-stretch picks the smaller arc and Tab swaps, refuse a
  self-crossing result, undo, export row content.

## Left to the builder

- Exact colours, button placement and wording, within the page's existing
  style.
- Morphology scaling details, as long as the outline at WORK_SIZE agrees with
  today's mask on the same section (checked on a few real sections).
- The internal layout of the outline state in the page, as long as it rides
  the existing autosave, undo and study filing.
