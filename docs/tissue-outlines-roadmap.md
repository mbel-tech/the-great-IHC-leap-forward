# Roadmap: from checked tissue outlines to a section-placing model

Started 2026-12-03. This is the long plan the tissue outlines are the first
step of. Each step lists what it needs from the dataset, so the dataset is
built to serve all of them from the start.

## The goal

A model that, given a slide, finds each brain section on it, turns it the
right way up, says which atlas plate it matches, and places the ROIs on it,
so that a person checks the result instead of doing every step by hand.

## Principles

- **Opt-in.** Nothing is saved as training data unless
  `training.save_examples` is switched on in the study's config. It is off by
  default.
- **Only checked work becomes a label.** An outline is a label once a person
  has accepted it (checked or corrected) in the curator. Unchecked automatic
  outlines never enter the dataset.
- **Never lose detail.** Labels are stored in slide micrometres and linked to
  the original CZI, so a model can later be trained at any resolution. The
  pictures stored with an example are copied byte for byte, never re-encoded.
- **Versioned, never overwritten.** A changed label is a new version beside
  the old one.
- **Traceable.** Every example records the study, section, slide, scene, CZI,
  render settings, software version and time.

## Steps

### 1. Tissue outlines (this round)

Automatic outline from the pipeline's own tissue rule at curation resolution
(about 2.6 um/px), checked and corrected in the ROI curator's Outline mode,
exported as GeoJSON (slide um) and ImageJ ROIs (CZI pixels). When switched
on, each checked outline is saved as a training example together with the
section's rotation, atlas plate and ROIs, per study, and sent to the shared
dataset with one button. Design:
`docs/superpowers/specs/2026-12-03-tissue-outlines-design.md`.

### 2. An outline model of our own

Once a few hundred checked outlines exist across studies, train a small
segmentation network (a light U-Net in TensorFlow, which the app already
ships for StarDist) on counterstain renders and their masks. It replaces the
classic rule as the automatic outline when it beats it on held-out sections
(measured as the share of outlines accepted without edits, and boundary
error in um). The curator workflow does not change: the model only proposes.

Needs from the dataset: the 16-bit counterstain render, the mask, um per
pixel, the study (to hold out whole studies, not random sections).

### 3. Finding sections on a slide

Detect every section on a whole-slide overview, including sections the
scene list splits or merges wrongly. Needs: outlines in slide um and the
scene rectangles, so every outline can be placed on the slide overview.

### 4. Orientation

Predict the rotation (and flip) that puts a section in the atlas frame.
Needs: 04a's angle and flip and any curator rotation, per example.

### 5. Atlas plate matching

Predict which plate (or position between plates) a section matches. Needs:
the atlas set and plate id per example, and the landmarks placed in the
curator, so near-misses can be scored.

### 6. ROI placement

Propose ROI polygons on a new section. Needs: the ROI polygons and
background discs in slide um, with region names and the plate they came
from.

## Where the data lives

- Per study: `<output>/training/examples/<study_token>_<uid>/v<N>/` and
  `<output>/training/index.csv`.
- Shared: a private Hugging Face dataset owned by the project lead. The
  app's "Share with the dataset" button sends new example versions to an
  upload relay (a Hugging Face Space, code in `relay/`), which opens a pull
  request on the dataset. The owner merges. Contributors need no account and
  can never delete or overwrite anything.

## Citations and permissions

Examples matched to the salmon atlas must cite Marco A. Vindas; examples
matched to the zebrafish atlas cite Wullimann, Rupp and Reichert (1996). A
shared dataset should carry a README saying so, and saying who may use it.
