# Citing

## The software

Cite the archived release you used. Each GitHub release is deposited on Zenodo, which gives every version its own DOI and one concept DOI for all versions:

> Bellio, M. (2026). *The Great IHC Leap Forward* (Version 2.9) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.24305481

This concept DOI always resolves to the latest version; each version also has its own DOI on the Zenodo record (v2.9, released 2026-12-04: https://doi.org/10.5281/zenodo.24818520; v2.3: https://doi.org/10.5281/zenodo.24305482). Put the version you actually ran in the citation, with that version's DOI when you need to pin the exact release. The repository's `CITATION.cff` holds the same metadata; GitHub's **Cite this repository** button turns it into APA or BibTeX.

## The atlases

Both built-in atlases are included with their authors' permission. **If you use either one in research, cite it.**

### Salmon atlas

The salmon brain atlas was written by **Marco A. Vindas** and is unpublished. Any research that uses it, including results produced with this app on the salmon atlas, must cite Marco A. Vindas as its author. Until it is published, cite it as:

> Vindas, M. A. Atlantic salmon brain atlas. Unpublished.

### Wullimann zebrafish atlas

> Wullimann, M. F., Rupp, B., & Reichert, H. (1996). *Neuroanatomy of the Zebrafish Brain: A Topological Atlas*. Basel: Birkhäuser Verlag. ISBN 3-7643-5120-9. https://doi.org/10.1007/978-3-0348-8979-7

### Your own atlas

If it comes from a publication, cite that publication.

## The tools inside the app

Nuclei are found with **StarDist**, used as published. Cite it if you report counts:

> Schmidt, U., Weigert, M., Broaddus, C., & Myers, G. (2018). Cell detection with star-convex polygons. *MICCAI 2018*. https://doi.org/10.1007/978-3-030-00934-2_30

> Weigert, M., Schmidt, U., Haase, R., Sugawara, K., & Myers, G. (2020). Star-convex polyhedra for 3D object detection and segmentation in microscopy. *WACV 2020*. https://doi.org/10.1109/WACV45572.2020.9093435

The pretrained `2D_versatile_fluo` model the app uses was trained on images from the 2018 Data Science Bowl:

> Caicedo, J. C., et al. (2019). Nucleus segmentation across imaging experiments: the 2018 Data Science Bowl. *Nature Methods* 16:1247-1253. https://doi.org/10.1038/s41592-019-0612-7

The repository's `REFERENCES.md` lists every method the pipeline relies on, and `docs/software_versions.md` lists library versions for a methods section.
