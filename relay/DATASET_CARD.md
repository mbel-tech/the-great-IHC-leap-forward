---
license: other
pretty_name: IHC fish brain sections - tissue outlines
task_categories:
- image-segmentation
tags:
- neuroscience
- histology
- fish
- immunohistochemistry
---

# Fish brain sections: tissue outlines (and, later, plates and regions)

Training examples saved by The Great IHC Leap Forward: one folder per brain
section and version, `examples/<study token>_<section uid>/v<N>/`.

| File | What |
|---|---|
| `example.json` | Schema 1: slide file name and fingerprint, scene, scene rectangle, pixel size, outline status (checked or corrected) and outline in slide micrometres, rotation (automatic, manual, view), atlas plate set and plate, the regions and background discs in slide micrometres, the picture-pixel to slide-micrometre transform, software version, export time. |
| `image.png` / `image_<marker>.png` | The curation picture the outline was checked on, exactly as the curator showed it. |
| `counterstain.png` | The 16-bit nuclear counterstain the automatic outline was traced on, when available. |
| `mask.png` | The outline filled, same size as the picture. |
| `outline.geojson` | The outline in slide micrometres (y down). |

A section corrected again later arrives as a new version; versions are
never overwritten.

## Who may use it

<!-- The owner fills this in: which labs, for what, and under which terms. -->

## Citation

When the atlas plates matter to your use, cite the atlas they come from:

- Atlantic salmon brain atlas: Marco A. Vindas (cite as he asks).
- Zebrafish: Wullimann, M. F., Rupp, B. & Reichert, H. (1996).
  *Neuroanatomy of the Zebrafish Brain: A Topological Atlas*. Birkhäuser,
  Basel. https://doi.org/10.1007/978-3-0348-8979-7

and the software that produced the examples, The Great IHC Leap Forward.
