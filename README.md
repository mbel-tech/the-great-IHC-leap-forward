<p align="center"><img src="app/assets/logo-256.png" alt="The Great IHC Leap Forward logo: two origami koi, one orange and one blue" width="160"></p>

# The Great IHC Leap Forward

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24305481.svg)](https://doi.org/10.5281/zenodo.24305481)
[![Tests](https://github.com/mbel-tech/the-great-IHC-leap-forward/actions/workflows/tests.yml/badge.svg)](https://github.com/mbel-tech/the-great-IHC-leap-forward/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/mbel-tech/the-great-IHC-leap-forward)](https://github.com/mbel-tech/the-great-IHC-leap-forward/releases/latest)

A desktop app and pipeline for blinded, atlas-guided quantification of immunofluorescence in
whole-brain sections of fish, from Zeiss CZI whole-slide scans to per-region cell densities.

It reads every section of a study, builds browsable contact sheets and QC, lets an operator
assign atlas plates and draw anatomical regions (ROIs) in a browser-based annotation page, puts those
regions back on the native-resolution scan, segments nuclei with StarDist and measures each
marker in them. Two atlases ship ready to use (Atlantic salmon, Vindas; zebrafish, Wullimann
1996) and your own can be imported from Fiji ROIs. Windows and Mac installers bring everything
with them; the same stages run from the command line.

**Current state (v2.3, November 2026).** Every stage runs from the app or the command line, is
resumable and fails honestly: a run that skipped work says so and exits non-zero rather than
showing as done, and partial or trial runs never replace a complete output. Hand decisions made
in the annotation pages are kept across re-runs. Detection is on the CPU. The R figure steps are switched
off in the app for now (see [Quantification](#quantification)). See
[What's new](https://github.com/mbel-tech/the-great-IHC-leap-forward/releases) and `LOGS.md`.

**Citing:** see [How to cite](#how-to-cite) and [`CITATION.cff`](CITATION.cff).

## Download

**[Download the Windows installer](https://github.com/mbel-tech/the-great-IHC-leap-forward/releases/latest)**:
on that page, under *Assets*, get `The-Great-IHC-Leap-Forward-Setup-<version>.exe`.

Run it and start **The Great IHC Leap Forward** from the Start menu. It installs for your
user only, needs no administrator rights, and brings everything with it: Python and every
library and StarDist's model (Measure works offline). Installing a
newer version over it upgrades in place, and your studies (in `%USERPROFILE%\.ls-pipeline`)
are kept. Windows 10 or 11, 64-bit. Detection runs on the CPU.

**Updates come from inside the app.** It checks for a newer release each time it starts (offline
it just carries on), and **Help > Check for updates** checks on demand. A release that changes
only code installs in place: the app closes, swaps the new code in, checks it and starts again,
and **Help > Undo last update** goes back one version. A release that changes the libraries,
Python or R needs the new installer, and the app says so and links it. Studies, settings and
results are never touched. See [packaging/windows/README.md](packaging/windows/README.md#updates-from-inside-the-app).

**Mac** (Apple Silicon M1 or later, macOS 14 or newer): from the same page get
`The-Great-IHC-Leap-Forward-<version>-mac.dmg`, open it and drag the app onto Applications.
The app is not signed with a paid Apple developer certificate, so the first time macOS
refuses to open it: click Done, then **System Settings > Privacy & Security > Open Anyway**.
After that it opens normally. Everything else is as on Windows, except that R is not included
(the R figures are switched off anyway; see [Quantification](#quantification)) and a new version
comes as a new disk image: the app still checks, and when one is out it links the `.dmg`. See
[packaging/macos/README.md](packaging/macos/README.md).

Releases are built by GitHub Actions from a version tag; see
[packaging/windows/README.md](packaging/windows/README.md) and
[packaging/macos/README.md](packaging/macos/README.md). To run from source instead, see
[Desktop app](#desktop-app).

## Starting a study

**File > New project...** asks for very little:

- **Two folders**: the slides (CZI files, read only, nothing is moved) and an output folder.
  Everything the study makes goes in the output folder, including the study file itself
  (`study.json`), so a whole study is one folder you can move or copy.
- **Section thickness**, the one number a CZI cannot know.
- **Which atlas**: salmon (Vindas) or zebrafish (Wullimann 1996), both shipped ready-made, or
  your own, added afterwards in Set up > Atlas.
- **Marker names** for each marker channel the slides name (AF568, AF488), so folders and
  workbooks say pERK rather than a dye. Optionally the **sampling workbook**, checked straight
  away instead of at unblinding (Set up > Slides > **Check workbook** checks it again later).

The rest is read from the slide headers: pixel size, channels and marker colours, how the
files are named. **Set up > What the slides say...** shows everything the headers hold and flags
slides that disagree (exposure, bit depth, objective). If the file names need a rule, the
**file-name guide** asks for one example name, suggests which part is the animal, the slide and
the replicate, writes the pattern itself and checks it against every file in the folder,
explaining in plain words any that do not fit. Set up shows only the basic settings; the
technical ones are behind **Show advanced settings**.

**File > Export settings...** writes the study's settings to a JSON file you choose what goes
into, and **File > Import settings...** reads one into the open study: it lists every setting
it would change, refuses one that does not validate, and copies the study file aside first.
That is how a second study starts from the first one's settings.

The step-by-step guide for a newcomer is [docs/guides/user-guide.md](docs/guides/user-guide.md), also under
**Help > User guide** in the app; **Help > Wiki** opens short question-led pages
([docs/wiki/](docs/wiki/)).
**Start the tutorial** on the Project screen (or **Help > Tutorial…**) walks through a whole study
on a small demo study, with practice in ROI annotation checked against an expert's outlines.

## Blinding

Analysis is **blinded by construction** — every output is keyed by animal ID, and the group key
reaches the numbers only at 06b.

Two stages read it earlier, both deliberately and neither in a way that touches a measurement:
`05c` uses it to choose the ORDER sections are measured in, so any prefix of a long run is a
balanced dataset (`--order uid` makes it blind again, and the finished file is identical either
way), and `04l`'s Shotgun deck uses it to lay slides out by treatment, which is not something a
group comparison figure can be built without. Both are documented at `config.groups`, and
leaving `by_animal` empty disables both. In the app the key is loaded by answering the Shotgun
question Set up asks when the sampling sheet is matched; the deck's own column and groups are kept
in `config.shotgun`, and answering "I am not using Shotgun" loads nothing.

## How to cite

If you use this software in research, cite the archived release you used. Each GitHub release is
deposited on Zenodo, which gives every version its own DOI plus one concept DOI that always
resolves to the latest version:

> Bellio, M. (2026). *The Great IHC Leap Forward* (Version 2.9) [Computer software]. Zenodo.
> https://doi.org/10.5281/zenodo.24305481

This concept DOI always resolves to the latest version. Each version also has its own DOI, listed
on the Zenodo record, for citing the exact one you used: v2.9 (2026-12-04) is
[10.5281/zenodo.24818520](https://doi.org/10.5281/zenodo.24818520), and v2.3 is
[10.5281/zenodo.24305482](https://doi.org/10.5281/zenodo.24305482). The same metadata is in
[`CITATION.cff`](CITATION.cff), so GitHub's **Cite this repository** button (top right of the
repository page) gives it in APA and BibTeX.

```bibtex
@software{bellio_great_ihc_leap_forward,
  author    = {Bellio, Martina},
  title     = {The Great IHC Leap Forward},
  year      = {2026},
  version   = {2.9},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.24305481},
  url       = {https://github.com/mbel-tech/the-great-IHC-leap-forward}
}
```

### The atlases

The atlas plates ship in [`atlas/`](atlas/README.md), so a new study loads them with no extraction
step: the first time a study needs a plate set it does not have, the app copies it into
`<out_root>/atlas/`. If you use either atlas in research, cite it as well:

- **Salmon atlas** — written by **Marco A. Vindas**, otherwise unpublished. Marco A. Vindas must be
  cited in any research that uses it: *Vindas, M. A. Atlantic salmon brain atlas. Unpublished.*
- **Wullimann zebrafish atlas** — Wullimann, M. F., Rupp, B., & Reichert, H. (1996). *Neuroanatomy of
  the Zebrafish Brain: A Topological Atlas*. Basel: Birkhäuser Verlag. ISBN 3-7643-5120-9.
  https://doi.org/10.1007/978-3-0348-8979-7

### Methods the pipeline relies on

Nuclei are found with **StarDist**; cite it if you report counts: Schmidt, U., Weigert, M.,
Broaddus, C., & Myers, G. (2018). Cell detection with star-convex polygons. *MICCAI 2018*.
https://doi.org/10.1007/978-3-030-00934-2_30. [`REFERENCES.md`](REFERENCES.md) lists every method
the pipeline uses, and `docs/software_versions.md` the library versions for a methods section.

### Icons

The button icons are [Material Symbols](https://fonts.google.com/icons) (Rounded) by Google,
from [google/material-design-icons](https://github.com/google/material-design-icons), used under the
[Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). The app ships a cut-down copy of
the font in [`scripts/icons/`](scripts/icons/); its licence and notice are in
[`scripts/icons/NOTICE.txt`](scripts/icons/NOTICE.txt).

---

## Reader architecture

Three CZI readers were benchmarked. **The ranking on speed is not the ranking that matters.**

| | open | per section | raw tiles | Python |
|---|---|---|---|---|
| Bio-Formats (Fiji) | ~56 s | ~9 s | yes | JVM |
| **pylibCZIrw** 6.1.0 — Zeiss, official | 0.25 s | 0.26 s | no | 3.13 |
| czifile 2026.6.12 — Gohlke, third-party | 0.00 s | 0.04 s | yes | 3.14 |

> **The rule: if a number derived from a pixel appears in a figure or table, that pixel was read
> by pylibCZIrw.** czifile characterises the *instrument* — illumination profile, tile geometry —
> never the *specimen*.

czifile is faster and is the only library exposing raw per-tile pixels, but it reimplements a
format specification its own documentation describes as confidential. pylibCZIrw is
vendor-maintained. For data that ends up in a paper, provenance outranks 0.2 s per section.

czifile is retained because pylibCZIrw deliberately abstracts subblocks away, and per-tile
illumination correction needs raw tiles. The only other route to them is the Bio-Formats path,
which silently corrupted sections during development (see `LOGS.md`).

Every script records its reader in a `reader` column, so provenance is auditable rather than
remembered. Bio-Formats is retired from the data path; it survives only for bUnwarpJ/BigWarp
registration, which operate on overview PNGs.

### Environments

```bash
# main (Python 3.14)
python -m pip install -r requirements.txt

# pylibCZIrw needs its own environment: no cp314 wheel exists yet
py -3.13 -m venv work/czienv
work/czienv/Scripts/python -m pip install -r requirements-czi.txt
```

---

## Pipeline

```bash
cp config.example.json config.json     # fill in the three absolute paths
bash scripts/run_all.sh                # or: bash scripts/run_all.sh from 9
```

Every stage is resumable — re-running skips completed work.

Without the window, `python -m app --list study.json` shows each stage's state, and
`python -m app --stage <id> study.json [--opt key=value] [--force] [--unblind]` runs one
stage exactly as its Run button does and records it in the study (`--run <screen>` runs a
screen's Run all remaining). Exit status: 0 ran, 1 failed, 2 refused, 130 Ctrl+C.

```bash
python -m app --list D:\MyStudy\output\study.json
python -m app --stage overviews D:\MyStudy\output\study.json --opt limit=3
```

`--list` prints each stage's id, group, title and state. `--stage` refuses (exit 2, with the window's
reason) a stage the window would hold, such as one whose earlier stages are not done; `--force` overrides
only those waits. A stage the study does not use, one the app does not run, an annotation page stage (its page
path is printed instead, to open in a browser) and an unblinding without `--unblind` are refused
whatever you add. In the installed Windows app the same thing is `ihc --list study.json`: an app updated
from inside itself writes `ihc.cmd` on its next start, and typing `ihc` from any folder needs the
installer's *Add the ihc command to PATH* task (or the install folder added to Path by hand).

**If the slides or output drive drops.** The stages that read slides wait instead of failing, and so
do their writes to the output folder (and the run record in the study file). After 10 seconds the window shows an amber banner and a
notification saying which folder is unreachable and which step is paused; on a terminal the same
appears as one line, and another when the drive is back. When the drive reappears the run carries on by
itself, redoing only the section or file it was on, so nothing needs pressing. To give up instead, press
**Stop now** on the banner (or Ctrl+C at a terminal); the run is recorded as stopped while the drive was
disconnected. If the drive comes back under a different letter, the wait cannot find it: stop, change the
folder in Set up, and run again, which skips what is done.

| Stage | Script | What it does |
|---|---|---|
| 0 | `00_manifest.py` | Parses all CZI headers **without extracting**, reconstructs the slide layout, renders slide maps under five candidate mounting conventions |
| 0b | `00b_verify_extraction.py` | Verifies extracted CZIs against the zip central directories; content (CRC, cached) by default, `--size-only` for sizes alone; slides found only inside a zip are extracted first (loose CZIs, zips, or both are accepted; `--no-unpack` leaves them zipped) |
| 0c | `00c_channel_identity.py` | Infers which fluorophore carries which marker from spatial signature |
| 1 | `01_overviews.py` | Exports every section at exactly 5.20 µm/px with a frozen display range, plus per-section QC and the raw clipping masks `04j` censors from |
| 1b | `01e`, `01f`, `01c`, `01g`, `01h` | Tile geometry, illumination field, artifact measurement, saturation mapping |
| 1k | `01k_saturation_raw.py` | Backfill: raw-plane clipping for sections exported before `01` wrote it, plus the native-resolution dilution check |
| 1c | `01d_contactsheets.py` | Per-animal montages in rostro-caudal order, plus an HTML gallery |
| 2 | `02_pair_passes.py` | Pairs the two marker passes onto the same physical sections via stage coordinates |
| 4a | `04a_atlas_extract.py` | Extracts labelled plates and region seed points from the atlas PDF |
| 4w | `04w_wullimann_plates.py` | Alternative atlas: arranges the Wullimann 1996 cross sections into a plate set, ids sorting rostral to caudal |
| 4x | `04x_wullimann_polygons.py` | Alternative atlas: turns each plate's region outlines into numbered polygons; `--review` writes the page where they are named |

With the salmon or Wullimann atlas the plates ship in `atlas/`, so 4a to 4a4, 4w and 4x show as
*Not needed* in the app. They run again only with `atlas_rebuild_plates` on, to rebuild a plate
set from the source PDF.

The 04-series annotation chain is not in `run_all.sh`: it needs the operator between the steps —
assigning plates, placing ROIs — so there is nothing to batch.

### A second atlas: Wullimann 1996 (zebrafish)

`atlas_source` in `config.json` picks the atlas the run uses: `salmon` (the default, unchanged) or
`wullimann1996`. The Wullimann ids (`wplate_NNN`) are not salmon ids, and the importers already
verify a stored plate by id and image fingerprint, so an annotation made against the other atlas is reported
rather than silently restored.

The Wullimann plates carry no colour-coded dots. Each region is drawn as a closed outline, so the outline
is the area: `04x` finds the enclosed regions and `04l` shows them as numbered, shaded polygons, in the
reading order it already numbers ROIs in, as the guide when you draw the region on a section.

```bash
python scripts/04w_wullimann_plates.py          # plate set from atlas/wullimann1996/
python scripts/04x_wullimann_polygons.py        # outlines -> polygons.csv (OCR names them)
python scripts/04x_wullimann_polygons.py --review   # polygon_review.html in the plate set
python scripts/04x_wullimann_polygons.py --import-review polygons_review.csv
```

**Names are guesses until reviewed.** OCR names about half the regions on the real plates, and a label with
a leader line can sit inside the wrong cell, so `04l` shows only polygons marked *reviewed*
(`--use-auto-polygons` overrides, for a trial). The review page lists each plate's legend; click a polygon,
click its legend entry, `Enter` confirms an OCR name. Regions the drawing does not outline (Dl and Dm on
some plates share one cell) are split by drawing the two polygons and deleting the merged one.

Things that differ from salmon, so they are not a surprise later:

- Sections are numbered 23 to 363 and are not evenly spaced (steps of 8 to 21). `04k` interpolates a
  section's level on that number, not on its position in the list.
- Each plate draws one hemisphere beside the micrograph of the other. `atlas_polygon_mirror: true`
  reflects the outlines about the plate midline to give the guide on both sides.
- `04e --from-landmarks` registers the **micrograph half** only (the drawing has no tissue texture to match). Landmarks
  and seeds stay in the full-plate frame; only the image is cropped, and a coverage mask keeps the metric off the part
  of the section the micrograph does not cover. Each reviewed polygon contributes one point, **mirrored onto the
  micrograph half**, and that is the region position written to `roi_regions_refined.csv`. `--whole-plate` restores the
  old behaviour for comparison. On a synthetic exact-affine case the elastic stage moved the point 4.7 px from a truth
  that the landmark fit alone had to 0.35 px, and the whole plate did the same, so it is the elastic stage, not the
  crop. On real stippled zebrafish micrographs against salmon sections it is untested: compare
  `roi_regions_refined.csv` with the annotation page's `roi_regions.csv` before trusting it.
- Needs tesseract for the name proposals: `requirements-wullimann.txt`.
- The plates ship in `atlas/plates_wullimann/` (with the 04x outlines, not yet reviewed) and the cut-out cross sections in
  `atlas/wullimann1996/`; `04v` cuts them out of the book's PDF again if needed. Cite the book - see
  [How to cite](#how-to-cite).

### Using an atlas of your own

**The simple way:** draw the regions on each plate in Fiji's ROI Manager, save each plate's ROIs as
`<plate>.zip` beside it, and run `python scripts/ls_atlas_imagej.py FOLDER --name mouse`. Step by step:
[docs/adding-your-own-atlas.md](docs/adding-your-own-atlas.md).

An atlas the pipeline can use is a **plate set**: a folder of plate images plus the tables that say where
the regions are on them. If you already have one (from another species, or drawn by hand), nothing needs
extracting; it only needs checking and filing. It needs three things:

| file | columns | what it holds |
|---|---|---|
| `plates.csv` | `plate_id`, `image_file`, `px_w`, `px_h` (+ `midline_frac` if each plate draws the atlas beside a micrograph) | one row per plate; `image_file` is a path inside the folder and the size must match the image |
| `polygons.csv` | `plate_id`, `roi_number`, `region`, `status`, `label_conf`, `vertices` | closed outlines, `vertices` as `x y;x y;...` in **fractions of the plate** (0 to 1); only `reviewed` outlines are shown |
| `seeds.csv` (instead of `polygons.csv`) | `plate_id`, `region`, `x_frac`, `y_frac` | one dot per sample of a region, grouped into regions by `04l` |

```bash
python scripts/ls_atlas_import.py PLATE_SET_DIR --kind polygons --check             # judge only
python scripts/ls_atlas_import.py PLATE_SET_DIR --kind polygons --name mouse_brain  # check, copy, register
```

or **Tools > All settings... > Import atlas...** in the app (Set up > Atlas has **Add atlas from
Fiji...** for the simple way), which asks the same questions and runs the same check.
The folder is judged first and nothing is copied unless it passes; each problem is named with its file and
line (a vertex off the plate, an image whose size disagrees with `plates.csv`, a polygon on a plate that is
not listed, and so on). A passing folder is copied to `<out_root>/atlas/plates_<name>/` and registered under
`atlases` in the study's config, after which `atlas_source: "<name>"` works in every stage.

Nothing is ever overwritten: a name that is already registered, or a folder that already exists, is refused,
because annotation made against a plate set is keyed to its images. Give plates ids of your own (`mouse_001`,
not `plate_001`) so they are not mistaken for the salmon plates, and number them so they sort in atlas order.
`--micrograph-half` is for plates that draw the atlas beside a micrograph of the same section (registration then
reads only that half) and `--mirror` for outlines that cover one hemisphere.

### The pictures the annotation pages show, and what they lose

Measurement never loses resolution: `05c` reads the CZI at its native 0.65 µm/px, 16-bit. The
pictures the operator places ROIs on are another matter. The old route built them from the 01
overview: 5.20 µm/px (64x fewer pixels), 8-bit through a display range that clips the top 0.5%,
squashed square by 04a and resampled three times, shown at about 8 µm per pixel.

`04o_section_rgb.py` now renders the ROI annotation page's composites **from the CZI** by default: the
16-bit planes, tile field applied, sampled once through the same grid-to-slide map 05a uses, at
`curation_render.um_per_px` (2.6 by default, 1.3 at the finest: a whole section at the native
0.65 would be one picture of 10,000+ px a side, more than a laptop renders or a browser shows
comfortably). The CZI is read in bands, so memory stays at a few hundred MB at either setting. The frame is unchanged, so
landmarks already placed stay where they are; the annotation page scales them to the larger picture.
Existing composites are kept until it runs with `--force`:

```bash
work/czienv/Scripts/python.exe scripts/04o_section_rgb.py --marker AF568 --all --force
```

**Zoom in ROI annotation** to see that detail: the mouse wheel zooms about the cursor, the middle or
right button drags to pan, `+` / `-` zoom about the centre and `0` fits the section again. The zoom is
only a view; it changes nothing that is stored or exported.

`--source overview` (or `curation_render.source: "overview"`) is the old route. What no
software step can undo is the scan's own JPEG-XR tile compression, fixed at acquisition.

### Reviewing the decisions made before ROI annotation

Four stages decide a section's fate before it reaches ROI annotation, which loads only the
survivors — so without a review step **every exclusion and artifact mask would be invisible
from the tool the operator works in.**

```bash
python scripts/04p_section_provenance.py     # one row per SCANNED section
python scripts/04l_roi_curator.py --marker AF568 --analysis-set --rgb --worklist
```

The annotation page's **Review** button opens a grid of every scanned section — in the analysis or
excluded, all renderable — grouped by animal and slide, with the cell vocabulary 04d already uses: a
dashed amber border is a proposal the program made, a solid red one a decision a person made.
Clicking one shows the whole chain, from the CZI scene onward: what 04f proposed, what the
operator decided and why, what 04g masked, whether 04a reformatted it, what 04j censored, and
what was measured in it.

**`m` cycles masked / unmasked / mask in red.** All three are the same picture in the same
frame — the section as scanned — so flicking between them isolates the masking and nothing
else. Masking is applied in the browser rather than shown as a second file, because 04g's mask
lives in the overview frame while the reformatted image is rotated and cropped; comparing those
two would change the framing along with the masking.

Three actions, each with a reason: **Reinstate** a section the pipeline excluded, **Drop** one
it kept, **Reject mask** where 04g is wrong. Export writes `section_review.csv`, and
`04a_reformat.py --apply-overrides` merges it — see `apply_review()` for why it is a separate
file rather than a rewritten override.

**Reinstating changes the analysis set**, so 05c has to run again for what it adds; the export
says so before it writes.

`04a_reformat.py --render-excluded` renders excluded sections so they can be *looked* at. The
app's final reformat passes it, so they are rendered in the same pass. It
never writes an index row — the index, not the presence of a file in `reformatted/`, is what puts
a section into the analysis. It matters for a marker whose exclusions were applied before
reformatting, which otherwise have no image.

---

## Quantification

What runs after an annotation pass is exported. Part 5 of `docs/guides/pipeline-guide.md` is
the full guide; this is the shape of it.

| Stage | Script | What it does |
|---|---|---|
| 5a | `05a_roi_geometry.py` | Puts each annotated ROI back on the slide — one affine matrix per section, one CZI pixel box per ROI |
| 5c | `05c_detect_rois.py` | Reads those boxes at native 0.65 µm/px, segments nuclei on DAPI with StarDist, measures the marker inside each mask |
| 6a | `06a_roi_dataset.py` | The positivity cut, the detector's false-positive rate, and Abercrombie. **Still blind** |
| 6b | `06b_join_sampling.py` | Joins the sampling workbook — **the unblinding step** |
| 6c / 6d | `06c_excel_dataset.py`, `06d_excel_by_slide.py` | The spreadsheets, per sample and per slide |
| 6e | `06e_refresh_loop.py` | Rebuilds 6a→6d hourly while 5c is still running, once per measured marker |
| 6i | `06i_detection_overlays.py` | Pictures of every nucleus found, positives filled in, for checking the counts and for publication figures; on request only |

**The R figure steps are switched off for now** (`R_FIGURES = False` in `app/stages.py`, at the
operator's request): 6e builds the datasets and spreadsheets only, and the app's screens no
longer promise figures. The scripts below are unchanged and still run by hand with `Rscript`.

Figures come from `analysis/`: `plot_roi_figures.R` (per-ROI, with statistics, plus the pptx) and
`plot_by_sample.R` / `plot_by_slide.R` (the two overview panels). With the figures switched back
on, 6e runs all three, so running it is how they stay in step with the workbooks.

**One point is one animal** in the per-ROI figures. They read 6c's `by_roi` sheet, where an
animal's nuclei are pooled over its discs and divided by the area those discs covered, so the
marks in a scatter, the `N` under it and the df in its caption are the same number. The animal is
the experimental unit, so that is also the model: a plain ANOVA on animals rather than a mixed
model on sections. `plot_by_slide.R` still draws the finer level, as a picture of within-animal
spread and labelled as one.

**Rm is in the spreadsheets and in no figure.** All 8 of its seeds are flagged uncertain in the
atlas (LOGS.md), so a panel of it would look like the others and mean less. `DROP_ROIS` in
`roi_plots.R` holds the list and `load_sheet` applies it, so all three scripts drop the same
regions and each says how many rows it dropped.

```bash
python scripts/05a_roi_geometry.py --verify     # check the map first: 0.04-0.15 px
python scripts/05a_roi_geometry.py
work/appenv/Scripts/python.exe scripts/05c_detect_rois.py     # hours; resumable
python scripts/06a_roi_dataset.py
python scripts/06c_excel_dataset.py
python scripts/06d_excel_by_slide.py     # plot_by_slide.R reads THIS one
Rscript analysis/plot_roi_figures.R                           # LS_MARKER=<channel> for another marker
```

**`results/roi_nuclei.csv` is the artefact that matters** — one row per nucleus, with the
marker's mean, median and 90th percentile over that nucleus's own pixels. Everything after it is
arithmetic on a table, so changing your mind about where positivity falls costs a re-run of 06a,
not a re-read of the CZI scenes.

**Density is per area of usable tissue.** 06a drops nuclei flagged artifact or off-tissue, so it
divides by the share of the ROI outline that is on the tissue and off the artifact mask, which 05c
records per ROI in `results/roi_box_status.csv` (`roi_usable_area_fraction` in
`roi_measurements.csv`; the whole outline is kept beside it). A study measured before 05c recorded
it gets the areas from `06j_backfill_roi_area.py`, with no re-detection. An ROI 05c could not
segment is left out of the dataset, not reported as zero.

**06a owns every per-ROI number.** 6c and 6d group and format its output; they do not re-derive
it. They used to, and the two implementations had drifted — 06a computes Abercrombie's `h` per
(marker, region) as `config` declares, the copy in 06c computed it per (animal, region), and
nothing compared them. `tests/test_roi_dataset.py` now does.

**Two measures, side by side.** `cells_per_mm2` is every DAPI nucleus; `positive_cells_per_mm2`
is the subset over that section's own cut, taken from its own background discs as
`median + 3 × 1.4826 × MAD`. A spread and not a percentile, deliberately: a percentile would fix
the false-positive rate by construction. But the rate in `detector_specificity.csv`
(`false_positive_rate`) is **in-sample** — the share of a section's background nuclei above a cut
fitted to those same nuclei — so it describes the tail of their own distribution and is not an
independent check. The out-of-sample one is `loo_false_positive_rate` beside it: each background
disc counted against the cut the section's *other* background discs give, by the same rule. It is
blank on a section without two background discs of at least 5 usable nuclei each, and 06a prints
its median per marker and on how many sections it could be formed. Before positivity is used
at all, check that the false-positive rate is low against pooled ROI positivity and, above all,
**not correlated with group**.

**One marker per figure.** The sheets carry both, keyed by `(sample, marker, ROI)`, but a
figure draws one — `LS_MARKER` selects it and defaults to `AF568`. Two markers in one panel
would share a mean bar, an SEM bar and a significance test, and `roi_stats.R` picks `lm` or a
mixed model on whether an animal has more than one row, so a second antibody would read as a
second row for that animal. Non-default markers write to suffixed folders and their own pptx.

`05c --qc` writes one overlay PNG per ROI to `qc/roi_detections/`: the DAPI crop with nucleus
boundaries, green counted and red found-but-outside-the-disc. Nuclear diameter says the
segmentation is finding objects of the right size; only the overlay says they are in the right
places.

---

## Desktop app

```bash
run_app.bat
```

`run_app.bat` prefers `work/appenv`, the Python 3.13 venv `build_app.bat` sets up. Running `python -m app` against an interpreter without PySide6 now says which interpreter
it is and how to fix it, rather than writing a bare traceback to `lsapp-crash.log`.
That crash log is per-user, so a read-only install folder still gets one:
`%LOCALAPPDATA%\The Great IHC Leap Forward\logs\lsapp-crash.log` on Windows,
`~/.local/state/The Great IHC Leap Forward/logs/` elsewhere (the temp folder if neither can be written).

One window, laid out in the order you work. A step bar down the left holds six
screens, each with its progress read from disk:

| Step | What it is for |
|---|---|
| **Project** | Where the study stands, and a **Next up** card naming the one thing to do now |
| **Set up** | Slides (with **What the slides say...**, **Match the sheet...**, **Check workbook**, **Slide manifest...** and **Shotgun groups...**), then the study's settings as cards: folders, file names, microscope and channels, atlas, nucleus detection. Done only when the slides are |
| **Prepare** | The automatic stages, from slide headers to the images the annotation pages show |
| **Annotate** | ROI annotation, with coverage per animal and level, and each marker's own pass |
| **Measure** | ROIs back onto the slides, nucleus detection, the per-ROI dataset. Still blind |
| **Results** | Unblinding (it asks first), then the spreadsheets |

A stage counts as done only when it is complete: detection and annotation are counted by
section, so a half-finished run says how far it got. A stage whose inputs, annotation page export or
settings changed after it ran is marked out of date.

**Run all remaining** on a screen runs its missing stages in order. It stops at
the first failure and never runs past an annotation page you have not exported yet: a stage
that needs one waits, with everything behind it, and the screen says what for. The
project is saved automatically before a run starts.

**Every screen, stage and setting has an (i) button** with a plain explanation:
what a stage does, what it needs first, what it leaves behind, when it last ran,
and the technical detail (script, pixel reader, command line) underneath. A
stage's useful command-line options are offered as switches under **Options**,
with their defaults; what you change is kept in the project file and used every
time that stage runs from the app (`app/workflow.py` lists them, and
`tests/test_workflow.py` checks each is a real flag of its script and that an
untouched option leaves the command exactly as before). Each setting in Set up
shows its hint, an (i) with the full reasoning from `ls_config.SPEC`, and a reset button
to put it back to its default.

The one-time instrument characterisation is under **Tools > Instrument**, every setting at once under **Tools > All settings...**, and
the previous single list of every stage under **View > All stages**. A bar along
the bottom shows what is running, a **progress bar** with the count done and,
once it can tell, the time left; a stage's row says how long its last run took.
**Show log** opens the full log.

**Help** holds the user guide, the wiki, the activity log, the log folder, the
CZI self-test (stage 00d), and the updater's Check for updates, Undo last update
and About.

The annotation pages themselves are unchanged — the app hosts them, it does not
reimplement them, and opening the same file in a browser still works exactly as
before.

**Add slides** takes a folder, or individual `.czi` files. A folder sets
`source_dir` and moves nothing. Picking individual files from one folder writes
an allowlist to `source_files` in config, which `00_manifest.discover_sources()`
honours — so "process these, not the whole folder" costs no copying. Files
genuinely scattered across folders are hardlinked where the filesystem allows it;
where it does not (exFAT supports neither hardlinks nor symlinks), that case offers
a copy and states the size first. The screen flags any filename
that does not match the manifest's grammar, because such a file is invisible to
every stage and is otherwise dropped in silence.

### ROIs are areas, and the atlas numbers them

An ROI is a region on one side of the brain, and the atlas marks it with several
vector dots — Dl carries 142 across its plates, five or six per lobe. Measuring
each dot as its own small circle measured circles, not Dl. So **every dot of one
ROI now carries that ROI's number**, the plate shows the ROI as a shaded area in
the atlas's own colour for it, and the operator draws that area.

**Guided mode walks the ROIs.** Click each corner of the region on the section;
`Enter`, a double-click, or clicking the first corner closes it. That is ROI 1,
shaded in the same colour the atlas draws it in. The cursor moves to ROI 2. `s`
skips one that is not on this section, `z` drops a corner, and clicking a shape on
the plate re-aims the cursor at it.

Median **4 ROIs to draw per plate**, against 11 seeds to click before.

**A finished region stays live.** Drag a corner to move it, click an edge to add
one, `Delete` removes the one under the cursor — any time you are not part-way
through drawing another. While a ring is open every click belongs to it, so a
handle under the cursor cannot steal one.

The numbering falls out of the reading order the seeds already had — down each
column, columns left to right. On plate_013 it runs Dl-left, Dm-left, Vd, Vv, Vl,
then crosses the midline and comes back to Dl-right. The lobe split before
grouping is what makes that possible: these regions are bilateral, and one shape
over both lobes would span the midline gap, which is the failure `04f` records for
section solidity. Without the split the widest shape covers 0.90 of a plate; with
it, 0.20.

**Landmarks are placed free.** Turn guided off (`g`) and click the section, then
the matching point on the plate. Nothing positions an ROI by the transform, so
landmarks are there for the plate assignment and the per-landmark residual.

**Background discs are the only circles left.** They mark tissue judged to carry
no real signal and are measured by the same detector, so they report its
false-positive rate. `d` places one; it takes no ROI number and does not move the
cursor.

### Annotation pages in a plain browser



```bash
serve_curators.bat                       # or: python scripts/serve_curators.py
```

Opening `roi_curator.html` by double-clicking it loads it as `file://`, and a
`file://` page cannot read its own images back - every local image taints the
canvas, so `toBlob()` throws and `fetch()` is refused. The annotation page is written not
to need either, so landmarking, ROI placement, rotation, the filters and all
three CSV exports work from disk. The exception is the **Shotgun deck**, which
has to read bitmaps back to build a .pptx; it disables itself with a reason
rather than failing at the click.

`serve_curators.py` is the app's own loopback server without the app, so a
browser gets the same terms - Shotgun included. It imports no PySide6, which also
makes it the way in if the app will not start.

**Annotation state.** Decisions made in the app are written to
`<out_root>/curation/<key>.json`, one file per annotation page, atomically. The app seeds
the page's `localStorage` from those files before the page's own script runs, and
mirrors every write back. Annotation done earlier in a web browser lives in that
browser's storage, which no other application can read: open
`<out_root>/reformatted/export_curation_state.html` in that browser, save the
JSON, then use **Tools → Migrate browser annotation → Import annotation state**.

### All stages is the workflow figure

`app/stages.py` lists every stage in the bands of Figure 1 in
`docs/guides/pipeline-methods.md` — Ingest and QC, Instrument characterisation, Atlas,
Normalisation and annotation, Quantification, Beyond blinding — with the two facts
the figure encodes: a pencil marks a stage where an operator decides (the red
outline), and the detail pane names the files each stage leaves behind and which
reader touched pixels to make them. `tests/test_stages.py` holds the list to the
figure: every numbered script is a stage or is named in `NOT_LISTED` with a
reason, and every box on the figure has a stage id, so the two cannot drift
apart again silently.

The stages that take absolute paths get them through `{out_root}` in their argv,
expanded by the runner from the same `config.json` the stage reads. The stages
find that file through `LS_CONFIG`, which the runner sets — frozen, the scripts
live inside `_internal/` while `config.json` sits beside the executable, and the
file-relative guess pointed at nothing.

### What the app does not run

The Fiji export — step 4 of `run_all.sh`. It is a one-time instrument
characterisation (it writes `qc/flatfield/tilefield_c*.npy`), and `01_overviews`
applies the field it finds and works without one. It stays in `run_all.sh`, and the app lists it greyed out
with the reason (Tools > Instrument) rather than hiding it; the Python halves of that chain (01e, 01f,
01c, 01h) run from the app like any other stage.

Nuclei detection (05c) runs from the app whenever the interpreter can import
StarDist: the Windows and Mac installers and `work/appenv` all can. The hourly
refresh loop (06e) stays a `.bat`, because it runs for hours; **Build results**
on the Results screen is the one-shot version of it.

### Python version

The app runs the stages **in-process**, so one interpreter has to satisfy all of
them. `pylibCZIrw` publishes no cp314 wheel, so the overview stage needs Python
**3.13 or earlier**. Running from source on 3.14 works for everything except that
stage.

### Setting up to run from source

```bash
build_app.bat
```

Creates `work/appenv`, the Python 3.13 venv `run_app.bat` uses, on first run, with
StarDist so Measure works too. **3.13, not 3.14**: `pylibCZIrw` publishes no cp314
wheel. It no longer builds an .exe: the app is distributed as the Windows installer
(see [Download](#download) and [packaging/windows/README.md](packaging/windows/README.md)).

### Checking an install

```bash
runtime\python.exe -m app --self-test
```

Run in the install folder. Opens the window, starts the local server and loads a
annotation page, then reports PASS/FAIL per check and exits. Results go to
`lsapp-selftest.log` beside the app as well as to stdout. A window appearing proves
nothing about whether QtWebEngine actually renders; this does. The installer build
runs it on every release.

---

## Tests

```bash
bash tests/run.sh
```

Node suites over the ROI annotation page's own JavaScript, evaluated against a small DOM
stub. They cover seed ordering, guided placement, the landmark radius, the region
hulls and what a drawn polygon claims, both markers in one page, the filters,
rotation, and what reaches the exports — 130-odd assertions, most of which exist
because they caught something.

The hulls are computed in Python and shipped to the page as data, which is what
makes the lobe split testable at all: canvas calls are swallowed by the stub, so
a shape drawn on the plate is invisible to a suite, but the vertex list it was
drawn from is not.

`run.sh` regenerates the annotation page with `--no-seed` first and extracts its script.
That matters: the page normally embeds whatever annotation is in
`out_root/curation`, and a suite reading that would start with hundreds of
sections it knows nothing about, with counts that changed every time someone
annotated. The page is regenerated *with* the seed afterwards, so running the tests
does not quietly downgrade the file you use. With no `config.json` (a fresh
clone, or CI) the pages are generated from a small synthetic study written by
`tests/_curator_study.py` instead, so the page suites run there too.

**They check logic, not rendering.** Canvas calls are swallowed by the stub, so
nothing here says anything about what is drawn — that is checked in a real
browser, by reading pixels back off the canvas.

---

## Design notes

Things that are non-obvious, and that took measurement to get right.

**Display ranges are frozen dataset-wide, computed from tissue pixels only.** Per-image
auto-contrast would make every section look equally bright and destroy the cross-animal
comparison that is the entire point. Sampling the whole frame is also wrong here: one channel's
background is brighter than the brain, which pinned the top of the range at the sensor ceiling.

**All tissue thresholding is Otsu in log space.** These channels are extremely skewed — DAPI runs
a median near 500 against a 99.9th percentile near 30,000. Plain Otsu chases that tail and
returns a threshold above nearly every pixel.

**Section pairing tolerances are fractions of section spacing, never absolute.** Scan boxes are
hand-drawn, so a box centre sits 1–2.5 mm from the section centre even on identical slides. What
distinguishes same-slide from different-slide is the residual *relative to how far apart sections
are*.

**Detection is designed to ignore background level.** Difference-of-Gaussians matched to nucleus
diameter is a band-pass that rejects everything varying more slowly than a cell — illumination
gradients, autofluorescence and non-specific binding at once. Candidates are then scored by local
contrast (peak ÷ surrounding annulus median), which is dimensionless, so a 15% illumination
gradient cancels.

**Tile geometry is read from the file, not estimated from the image.** 2040 px tiles on an
1836 px pitch (1193.40 µm), 10% overlap — confirmed independently by pylibCZIrw's subblock
enumeration and by parsing the CZI directory directly. The power-spectrum estimate was 1–3% off,
which accumulates to a fifth of a tile across a section.

**Long-running stages checkpoint per item, atomically.** Studies often live on external drives that
can drop writes; a crash must cost one file, not five hours.

---

## Limitations

**Without no-primary controls, absolute positivity rates are not defensible.** Non-specific
secondary binding cannot be separated from genuine low-level specific signal, so "X% of cells in
region R are marker-positive" is not a claim the pipeline can support on its own. Relative
comparisons between groups at matched anatomical levels are, because the non-specific component
is shared. Three internal references stand in: optical zero from off-tissue glass, a
tissue-negative floor from nuclei-poor fibre tracts within the same section, and object-level
annulus background.

**A study with negative reagent controls** (sections stained without the primary antibody, with an isotype
IgG, with a pre-adsorbed antibody, or unstained) can say more. Confirmed negative reagent controls are kept
out of every experimental output and reported on their own: `results/reagent_controls.csv` and a
"Negative reagent controls" sheet in the 06c workbook give, per marker and region, what the positivity rule
calls on them under their own cut, and how far they reach above the stained sections' cuts. With a
no-primary negative reagent control measured for a marker, read that marker's absolute positivity rate against
the control's rate rather than as zero background; the 06c header names the markers covered. The
paragraph above holds for a study that has none, and for any marker without one, and a background disc is still not a negative control. See
"Negative reagent controls" in the methods guide (`docs/guides/pipeline-methods.md`).

**JPEG-XR tile compression**, where the scan used it, is typically lossy and fixed at acquisition.

**Scans without shading correction at acquisition**, and with unblended tiles, repeat the
illumination profile at the tile pitch across every section; the instrument characterisation
stages measure and correct it. Uncorrected, a fixed
threshold detects materially more objects near tile centres.

**The salmon atlas covers the forebrain and the tuberal hypothalamus.** 33 of 64 plates carry no region
identification, so the caudal two-thirds of the brain needs labelling before regional
quantification extends there.

---

## Licence

The code is released under the [MIT License](LICENSE), copyright (c) 2026 Martina Bellio. **The atlas
plates in `atlas/` are not covered by it**: they are included with their authors' permission and stay
under their authors' terms (see [How to cite](#how-to-cite) and [`atlas/README.md`](atlas/README.md)).

## Repository contents

Code, plus the atlas plates in `atlas/` (salmon and Wullimann; cite both, see
[How to cite](#how-to-cite)) and the citation metadata in `CITATION.cff`. No imaging data, and
nothing derived from it, is committed.

Five documents, answering five different questions:

| Question | Document |
|---|---|
| How do I install, run or change this? | this README |
| I am new: how do I use the app, screen by screen? | `docs/guides/user-guide.md` |
| How do I run the steps from a command prompt, or in a script? | `docs/guides/command-line-guide.md` (also as a PDF beside it) |
| What happens to a brain section, step by step, in plain language? | `docs/guides/pipeline-guide.md` |
| What is the Methods section, with citations and the measured numbers? | `docs/guides/pipeline-methods.md` |

The guide covers every stage in `app/stages.py`, in the order they run; `tests/test_stages.py`
holds it to that list, so a stage nobody wrote up fails the tests. `bash docs/build_methods.sh`
renders both documents to DOCX and copies them beside the data.

See **`LOGS.md`** for the change history: what changed, why, what it cost, and which earlier
decisions it reversed.
