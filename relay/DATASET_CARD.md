---
# For reference on dataset card metadata, see the spec: https://github.com/huggingface/hub-docs/blob/main/datasetcard.md?plain=1
# Doc / guide: https://huggingface.co/docs/hub/datasets-cards
license: other
pretty_name: Fish brain sections - tissue outlines
task_categories:
- image-segmentation
tags:
- neuroscience
- histology
- fish
- immunohistochemistry
- brain-atlas
size_categories:
- n<1K
---

# Dataset Card for Fish brain sections - tissue outlines

<!-- Provide a quick summary of the dataset. -->

Fluorescence pictures of fish brain sections, each with a tissue outline that a person checked or corrected, the atlas plate the section was matched to, and the regions drawn on it. Saved by the software The Great IHC Leap Forward, to train a model that finds brain sections on a slide, turns them upright, matches them to an atlas plate and places the regions.

## Dataset Details

### Dataset Description

<!-- Provide a longer summary of what this dataset is. -->

Each example is one brain section from an immunohistochemistry slide (Zeiss CZI scans), as shown in the software's ROI curator: the curation picture (nuclear counterstain in blue, marker in colour, about 2.6 µm per pixel), the 16-bit counterstain it was traced on, and the outline of the tissue. The outline is drawn automatically and then accepted (*checked*) or edited and accepted (*corrected*) by a person. Each example also records the atlas plate, the section's rotation and the regions of interest drawn on it, all in slide micrometres, so the same example can later train the rotation, plate-matching and region-placement steps.

- **Curated by:** [LAB NAME, INSTITUTION]
- **Funded by [optional]:** [FUNDER, GRANT NUMBER]
- **Shared by [optional]:** contributing labs, through the software's "Share with the dataset" button
- **Language(s) (NLP):** not applicable (images)
- **License:** custom terms, see "Who may use it" below; nothing is granted beyond them

### Dataset Sources [optional]

<!-- Provide the basic links for the dataset. -->

- **Repository:** The Great IHC Leap Forward (the software that writes the examples)
- **Paper [optional]:** [none yet]
- **Demo [optional]:** [none]

## Uses

<!-- Address questions around how the dataset is intended to be used. -->

### Direct Use

<!-- This section describes suitable use cases for the dataset. -->

- Training and testing models that segment brain tissue on fluorescence section pictures.
- Later: models that estimate a section's rotation, match it to an atlas plate, and place regions of interest.

### Out-of-Scope Use

<!-- This section addresses misuse, malicious use, and uses that the dataset will not work well for. -->

- Any use not allowed under "Who may use it".
- Counting cells or measuring marker intensity: the pictures are display renderings (contrast-stretched), not the scans' raw measurements.
- Species, stains or section thicknesses far from those listed under Bias, Risks, and Limitations, without checking first.

## Dataset Structure

<!-- This section provides a description of the dataset fields, and additional information about the dataset structure such as criteria used to create the splits, relationships between data points, etc. -->

One folder per section and version: `examples/<study token>_<section uid>/v<N>/`. A section corrected again later arrives as a new version `v<N+1>`; versions are never overwritten.

| File | What |
|---|---|
| `example.json` | Schema 1. Slide file name and fingerprint (sha256 of the first 64 MiB plus size), scene number, scene rectangle in pixels and µm, pixel size, picture size and µm per pixel, the transform from picture pixels to slide µm, outline status (checked or corrected) and outline in slide µm, rotation (automatic angle and flip, manual rotation, view rotation), atlas plate set and plate id, regions and background discs in slide µm, software version, export time. |
| `image.png` or `image_<marker>.png` | The curation picture the outline was checked on, byte for byte as the curator showed it. |
| `counterstain.png` | The 16-bit nuclear counterstain the automatic outline was traced on (when the software kept one). |
| `mask.png` | The outline filled, same size as the picture (255 = tissue). |
| `outline.geojson` | The outline in slide µm, y axis down. |

Coordinates: slide µm = CZI pixel × pixel size; pixel *i* spans [*i*, *i*+1]. No splits are defined yet; split by animal, not by section, so sections of one fish are never on both sides.

## Dataset Creation

### Curation Rationale

<!-- Motivation for the creation of this dataset. -->

Finding sections, turning them, matching the atlas plate and placing regions is the slowest manual part of the analysis. A model trained on checked examples can propose all four, for a person to confirm.

### Source Data

<!-- This section describes the source data (e.g. news text and headlines, social media posts, translated sentences, ...). -->

#### Data Collection and Processing

<!-- This section describes the data collection and processing process such as data selection criteria, filtering and normalization methods, tools and libraries used, etc. -->

Brain sections cut, stained (nuclear counterstain plus one or more markers) and scanned as CZI files by the contributing labs. The software renders each section from the CZI at about 2.6 µm per pixel and traces the tissue with a log-space Otsu threshold and morphology scaled to that resolution. Only sections a person was curating are included, and only outlines a person accepted.

#### Who are the source data producers?

<!-- This section describes the people or systems who originally created the data. It should also include self-reported demographic or identity information for the source data creators if this information is available. -->

The contributing research labs (listed under More Information as they join).

### Annotations [optional]

<!-- If the dataset contains annotations which are not part of the initial data collection, use this section to describe them. -->

#### Annotation process

<!-- This section describes the annotation process such as annotation tools used in the process, the amount of data annotated, annotation guidelines provided to the annotators, interannotator statistics, annotation validation, etc. -->

In the ROI curator's Outline mode, a person accepts the automatic outline as it is (*checked*) or edits it first (*corrected*): dragging corners, redrawing a stretch, adding or removing pieces of a torn section. Holes inside a section are not kept. Atlas plates and regions are assigned in the same curator. Every contribution is reviewed by the dataset owner as a pull request before it is merged. No inter-annotator statistics yet.

#### Who are the annotators?

<!-- This section describes the people or systems who created the annotations. -->

Researchers in the contributing labs. Their names are not recorded in the examples.

#### Personal and Sensitive Information

<!-- State whether the dataset contains data that might be considered personal, sensitive, or private (e.g., data that reveals addresses, uniquely identifiable names or aliases, racial or ethnic origins, sexual orientations, religious beliefs, political opinions, financial or health data, etc.). If efforts were made to anonymize the data, describe the anonymization process. -->

None about people. Examples carry no folder paths and no person's name: only the slide file name, the animal id from it, and a random study token. The upload relay refuses any example.json that holds a folder path. No treatment groups are included.

## Bias, Risks, and Limitations

<!-- This section is meant to convey both technical and sociotechnical limitations. -->

- Mostly Atlantic salmon brain sections at first, with a few labs' staining and scanning; other species, stains, thicknesses or scanners may look different.
- The outline is the outer edge only (no holes, no ventricles).
- "checked" outlines were accepted as drawn by the automatic method, so they share its biases where a person did not look closely.
- Picture brightness is a display stretch, so it is not comparable between examples.

### Recommendations

<!-- This section is meant to convey recommendations with respect to the bias, risk, and technical limitations. -->

Split by animal and by lab when testing. Weight or check *corrected* examples separately from *checked* ones. Re-check outlines on a sample before trusting a model trained on them for a new species or stain.

## Citation [optional]

<!-- If there is a paper or blog post introducing the dataset, the APA and Bibtex information for that should go in this section. -->

No paper yet. When the atlas plates matter to your use, cite the atlas:

- Atlantic salmon brain atlas: Marco A. Vindas (cite as he asks).
- Zebrafish: Wullimann, M. F., Rupp, B., & Reichert, H. (1996). *Neuroanatomy of the Zebrafish Brain: A Topological Atlas*. Birkhäuser Verlag, Basel.

**BibTeX:**

[to add with the first paper]

**APA:**

[to add with the first paper]

## Glossary [optional]

<!-- If relevant, include terms and calculations in this section that can help readers understand the dataset or dataset card. -->

- **checked / corrected:** the outline was accepted as drawn / edited before acceptance.
- **section uid:** `<animal>_s<NN><replicate>_sc<NN>`, slide and scene of the section.
- **plate:** the atlas cross-section the section was matched to.
- **study token:** a random id for the study the example came from.

## More Information [optional]

### Who may use it

- **Access:** by invitation of the curator only. Contributing labs are invited; anyone else asks the contact below.
- **Purpose:** non-commercial research only.
- **Images and annotations:** may not be passed on, re-published or put in another dataset without the curator's written permission. Each contributing lab keeps the rights to its own images.
- **Trained models:** models trained on the data may be shared and published, crediting this dataset and the contributing labs, provided the images cannot be recovered from them.
- **Credit:** publications using the data or a model trained on it cite this dataset, list the contributing labs in the acknowledgements, and cite the atlas used (see Citation).
- These terms may be updated by the curator; the version in force is the one in this card.

### Contributing labs

[LAB NAMES as they join]

## Dataset Card Authors [optional]

[NAMES]

## Dataset Card Contact

[CONTACT]
