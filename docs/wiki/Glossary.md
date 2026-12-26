# Glossary

| Term | Meaning |
| --- | --- |
| Abercrombie correction | Scales a count down to allow for nuclei cut across two neighbouring sections, using section thickness and measured nucleus size |
| Analysis set | The sections that can be measured, after exclusions and saturation set-asides |
| Artifact mask | Marks bubbles, clumps and fibres inside a section so they are not measured |
| Atlas plate | One labelled page of the brain atlas. Matching a section to a plate says how far along the brain it is. |
| Autofluorescence flag | Provisional, on request (06l then 06k): marks positive nuclei that look like the negative reagent controls' false positives, so the af_flag sheet can show the rate without them. No count changes. |
| Background disc | A circle you place on tissue with no real signal. It sets that section's positivity cut and measures the false-positive rate. |
| Blinding | No stage reads an animal's treatment group until Results, so no decision can be biased by it |
| Censored (clipped) pixel | A pixel where the camera hit its maximum, so its true brightness is unknown. Nuclei under one count as positive. |
| Channel | One colour recorded by the scanner, such as DAPI or a marker |
| Corrected rate | The positive rate of a stained section with its no-primary negative reagent controls' false-positive rate taken out, on the **corrected_rate** sheet. Provisional, and a lower bound. |
| Counterstain (DAPI) | Stains every nucleus. Nuclei are usually found on it; it is not itself measured. |
| Annotation page | An interactive page where you make decisions. It saves as you go and hands decisions on with Export. |
| Annotation | The hand work on each section: tidy it, assign an atlas plate, draw the ROIs. Called *curation* before this version; files in the study folder (the `curation` folder, `roi_curator.html`) still use the old name. |
| Atlas editor | The window behind **Correct atlas…** that fixes names and outlines on the study's copy of the atlas plates. Called the *Atlas curator* in earlier versions. |
| CZI | Zeiss's slide file: one slide, several sections, every channel and tile |
| Rendering of cell detection | A picture with every nucleus the detector found drawn over the marker, coloured by whether it counted as positive; one per region (drawn by 05c) and one per whole scene (06i) |
| Exclusion | A decision that a section should not be used. It is a flag, not a deletion. |
| False-positive rate | The share of background-disc nuclei above the positivity cut. On a negative reagent control, the share of its nuclei the rule calls positive. |
| Favourite | A section you want in the quantified subset or the Shotgun deck |
| Landmark | A matching pair of points on the section and the plate, showing how well they fit |
| Marker | The stain being measured, such as pERK or PCNA |
| Multiplex, paired | Multiplex: one scan holds every marker. Paired: one scan per marker, of different sections. |
| Multiplier k | How far above a section's background a nucleus must be to count as positive: the cut is the background median plus k times its spread. 3 by default, per marker; changed in the app only with **Use the suggested multiplier…**, and to be settled before unblinding. |
| Overview | A small picture of one section made once, so nothing reopens the large slide file to look at it |
| Plate set | A folder of atlas plates with the region outlines on them |
| Positivity cut | The marker brightness above which a nucleus counts as positive, set per section from its background discs |
| Project | One study in one file: settings, annotation page decisions and a record of each run |
| Negative reagent control | A slide or section stained without the primary antibody (secondary only), without the secondary antibody (primary only), with an isotype IgG, with a pre-adsorbed antibody, or unstained. Confirmed in Set up > Slides > **Negative reagent controls…**, kept out of the group comparisons and reported on its own. A background disc is not one. See [Negative reagent controls](Reagent-Controls). |
| Reformat | The standard picture of a section: cleaned, upright, centred and resized to 256 × 256 pixels |
| ROI (region) | A brain region you outlined on a section, measured as one area |
| Scene, section | Scene: one area the scanner imaged, in practice one brain section. Section: one thin slice of tissue (14 µm, for example). |
| scene\_uid | The ID every table uses for a section, built from animal, slide and scene, for example `AN207_s10a_sc03` |
| Signal screen | Stage 01m, *Screen for negative reagent controls*: proposes sections that look like negative reagent controls for you to confirm or reject |
| Slide manifest | Set up > Slides > **Slide manifest…**: each animal's slides and files, checked against the sampling workbook |
| Stage | One step of the pipeline, with a number such as `04g` and a script in `scripts/` |
| StarDist | The published model that finds nuclei, used without tuning |
| Tutorial | A guided walk through a whole study on the lab's demo study, started from Project or Help |
| Tile | One camera frame; the scanner stitches many into a section |
| Unblinding | Joining animals to their treatment groups, the first stage on the Results screen |
| Worklist | The order ROI annotation shows sections in, balanced across animals |
