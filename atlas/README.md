# Atlas plates shipped with the app

The app needs atlas plates to curate regions and register sections. They ship here so a
new study has them without anyone extracting them first: the first time a study asks
for a plate set it does not have, the set is copied from this folder into
`<out_root>/atlas/<set>/`, byte for byte (`scripts/ls_atlas.py`, `seed_from_bundle`).
A study that already has its own copy of a set keeps it; nothing here overwrites it.

| Folder / file | What it is |
|---|---|
| `Salmon Atlas full.pdf` | The salmon atlas. Used only to extract the plates again (`04a`). An empty `atlas_pdf` setting points here. |
| `plates/` | Salmon atlas pictures as extracted by `04a`, one per PDF page (47, with region seeds). From page 15 on each picture holds two sections stacked, so this set is an input to the atlas chain, not something to curate against. |
| `plates_final/` | Salmon plates cut one section per plate and curated (64 plates). The set a salmon study uses unless it says otherwise. |
| `plates_wullimann/` | Wullimann 1996 zebrafish cross sections (42), arranged by `04w`, with their named region outlines (`polygons.csv`, 399 outlines, all reviewed). `04x` found the outlines and read their names; they were then checked by hand on the `04x --review` page, unnamed areas removed and same-name pieces that almost touch joined. |
| `plates_teleocichla/` | Teleocichla cross sections (27) from Leão-Reis et al. 2025, cut by `04v2` from the article's PDF: each plate is the article's photograph (left) and its labelled drawing (right), with the drawing's named region outlines (`polygons.csv`) and the symmetry line set by hand where the section is tilted (`midline_top_frac`, `midline_bottom_frac`). |
| `teleocichla2025/` | The decisions `04v2` reads to build that set: the source panel and symmetry line of each plate (`plates_source.csv`), which traced area carries which label (`region_names.csv`) and the article's abbreviations. |
| `wullimann1996/` | The 42 cross sections as cut from the book's PDF by `04v` (embedded images at their own resolution), their legends (`legends.csv`, OCR) and the Fig. 5 diagram of the section levels. The input to `04w`. |

## Citing the atlases

The salmon and Wullimann atlases are included with their authors' permission; the
Teleocichla plates are used under the article's CC BY 4.0 licence. None of them is
covered by the repository's MIT License (see `LICENSE`); they stay under their authors'
terms. If you use any of them in research, cite it.

### Salmon atlas

The salmon brain atlas was written by **Marco A. Vindas**. It is unpublished. Any
research that uses it, including results produced with this app on the salmon atlas,
must cite Marco A. Vindas as its author. Until it is published, cite it as:

> Vindas, M. A. Atlantic salmon brain atlas. Unpublished.

### Wullimann zebrafish atlas

> Wullimann, M. F., Rupp, B., & Reichert, H. (1996). *Neuroanatomy of the Zebrafish
> Brain: A Topological Atlas*. Basel: Birkhäuser Verlag. ISBN 3-7643-5120-9.
> https://doi.org/10.1007/978-3-0348-8979-7

### Teleocichla atlas

The plates are Figs 3, 4 and 6 of the article below, published under the Creative
Commons Attribution 4.0 licence (https://creativecommons.org/licenses/by/4.0/). The
plates here are adapted: each section was cut out of its figure, its panel letter
removed, and the article's drawings traced into region outlines. Cite:

> Leão-Reis, R., Magalhães, K. X., Pereira, T. N. A., Muriel-Cunha, J., & Akama, A. (2025).
> Neuroanatomical diversity in *Teleocichla* with new volumetric and histological insights
> into the encephalon of *Teleocichla monogramma* Kullander 1988. *The Anatomical Record*.
> https://doi.org/10.1002/ar.70095

The article gives no spacing between its sections, and the magnification differs
between figures, so the plates carry no depth (`section_level`) and are spaced evenly
when plates are suggested between anchors.

## Do not edit in place

Curation records each plate's fingerprint (a digest of the image bytes). Re-saving,
compressing or re-cropping a plate here changes that fingerprint, and every section
curated against the old picture will then read as changed. Replace a plate only
together with a new plate set name.
