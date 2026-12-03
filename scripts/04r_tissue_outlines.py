"""Stage 4r - an automatic tissue outline for every section the ROI curator carries.

The outline is the tissue's edge as one or more polygons (a torn section is
several pieces), traced at the curation picture's own resolution - about
2.6 um per pixel, against the ~20 um of `tissue/<uid>_tissue.png` - with the
pipeline's own tissue rule (`04a_reformat.tissue_mask`, log-space Otsu), its
morphology scaled so it means the same thing in micrometres. A person then
checks and corrects it in the curator's Outline mode; this stage only proposes.

WHICH SECTIONS: exactly the ones in `curation/curator_sections.json`, which 04l
writes each time it builds the page. The worklist / analysis-set / animal rules
are not re-derived here, so the two cannot disagree.

ONE OUTLINE PER SCENE UID. Under `paired` each marker is its own physical
section with its own uid; under `multiplex` the same uid appears once per marker
and is one piece of tissue, so it gets one outline (the first listed marker's
picture is used).

WHAT IT IS TRACED ON, in order:
  1. `<composites>_nuc/<uid>.png`: the 16-bit counterstain 04o samples from the
     CZI beside each composite (not display-stretched).
  2. The composite's blue plane, only when the counterstain is drawn pure blue
     and no marker colour has any blue in it - otherwise marker signal would be
     traced as tissue.
  3. Otherwise the section is skipped and said so. Never the 256 px greyscale:
     that would throw away the resolution this stage exists for.

Output: `outlines/auto/<uid>.json` (rings in the curator's picture pixels, the
picture size, um per pixel, method, source, software version). A file is kept
until its source picture changes or `--force`.

Run:  python 04r_tissue_outlines.py
      python 04r_tissue_outlines.py --force
"""

import argparse
import csv
import importlib.util
import json
import os
import sys

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import ls_channels as CH  # noqa: E402
import ls_jsonio as JIO  # noqa: E402
import ls_outline as LO  # noqa: E402
import ls_steps as ST  # noqa: E402

_spec = importlib.util.spec_from_file_location("_rf4r", os.path.join(_HERE, "04a_reformat.py"))
RF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RF)

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = RF.REFORMAT_DIR
SECTIONS_JSON = os.path.join(OUT_ROOT, "curation", "curator_sections.json")
OUTLINE_DIR = os.path.join(OUT_ROOT, "outlines", "auto")
MAX_LISTED = 25
NO_COUNTERSTAIN = ("no counterstain picture: run the colour pictures (04o) again "
                   "with --force for this section")


def blue_is_counterstain(cfg=CONFIG):
    """True when a composite's blue plane holds the counterstain and nothing else."""
    nuc = tuple(float(c) for c in CH.nuclear_colour(cfg))
    if nuc != (0.0, 0.0, 1.0):
        return False
    return all(float(c[2]) == 0.0 for c in CH.marker_colours(cfg).values())


def render_um_px(rgb_dir_abs, uid):
    """um per pixel of this section's composite, from 04o's render log ('' if none)."""
    log = rgb_dir_abs + "_render.csv"
    try:
        with open(log, newline="", encoding="utf-8") as fh:
            rows = [r for r in csv.DictReader(fh) if r.get("scene_uid") == uid]
    except OSError:
        return ""
    return rows[-1].get("um_per_px", "") if rows else ""


def source_for(entry, blue_ok):
    """(kind, path) to trace `entry` on, or (None, reason)."""
    if not entry.get("rgb"):
        return None, NO_COUNTERSTAIN
    pic = os.path.join(REFORMAT_DIR, entry["img"])
    rgb_dir_abs = os.path.dirname(pic)
    nuc = os.path.join(rgb_dir_abs + "_nuc", entry["uid"] + ".png")
    if os.path.exists(nuc):
        return "counterstain16", nuc
    if blue_ok and os.path.exists(pic):
        return "composite_blue", pic
    return None, NO_COUNTERSTAIN


def stamp(path):
    st = os.stat(path)
    return {"size": st.st_size, "mtime": int(st.st_mtime)}


def is_current(out, kind, path):
    try:
        with open(out, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        return False
    return (old.get("source") == kind
            and old.get("source_file") == os.path.relpath(path, OUT_ROOT).replace(os.sep, "/")
            and old.get("source_stamp") == stamp(path))


def outline_one(entry, kind, path):
    """The record for one section, or None when no tissue forms."""
    with Image.open(path) as im:
        if kind == "composite_blue":
            v = np.asarray(im.convert("RGB"))[..., 2].astype(np.float32)
        else:
            v = np.asarray(im).astype(np.float32)
    rings = LO.outline_from_counterstain(v, RF.tissue_mask, RF.WORK_SIZE)
    if not rings:
        return None
    um = render_um_px(os.path.dirname(os.path.join(REFORMAT_DIR, entry["img"])), entry["uid"])
    return {"version": 1, "uid": entry["uid"],
            "rings": [[list(p) for p in r] for r in rings],
            "size": [int(v.shape[1]), int(v.shape[0])],
            "um_per_px": float(um) if um else None,
            "source": kind,
            "source_file": os.path.relpath(path, OUT_ROOT).replace(os.sep, "/"),
            "source_stamp": stamp(path),
            "method": "log-otsu",
            "params": {"scale": round(max(v.shape) / float(RF.WORK_SIZE), 4),
                       "tol": LO.SIMPLIFY_TOL},
            "software": LO.software_version()}


def load_sections():
    try:
        with open(SECTIONS_JSON, encoding="utf-8") as fh:
            got = json.load(fh)
    except OSError:
        raise SystemExit("No curator page has been built yet (curation/curator_sections.json "
                         "is missing). Build the ROI curator first (04l).")
    seen, out = set(), []
    for e in got.get("sections", []):
        if e["uid"] in seen:
            continue                         # multiplex: one outline per uid
        seen.add(e["uid"])
        out.append(e)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--force", action="store_true", help="rebuild outlines that already exist")
    args = ap.parse_args(argv)
    if not ST.enabled(CONFIG, "tissue_outlines", OUT_ROOT):
        print("Tissue outlines are switched off for this study (steps.tissue_outlines).")
        return 0

    sections = load_sections()
    blue_ok = blue_is_counterstain()
    os.makedirs(OUTLINE_DIR, exist_ok=True)
    made = kept = 0
    skipped = []
    for i, e in enumerate(sections, 1):
        kind, path = source_for(e, blue_ok)
        if kind is None:
            skipped.append((e["uid"], path))
            continue
        out = os.path.join(OUTLINE_DIR, e["uid"] + ".json")
        if not args.force and is_current(out, kind, path):
            kept += 1
            continue
        rec = outline_one(e, kind, path)
        if rec is None:
            skipped.append((e["uid"], "no tissue found in the counterstain"))
            continue
        JIO.write_json_atomic(out, rec)
        made += 1
        if i % 50 == 0:
            print(f"  {i}/{len(sections)}", flush=True)
    print(f"outlines: {made} written, {kept} already there, {len(skipped)} skipped "
          f"({len(sections)} sections in the curator)")
    for uid, why in skipped[:MAX_LISTED]:
        print(f"  {uid}: {why}")
    if len(skipped) > MAX_LISTED:
        print(f"  ... and {len(skipped) - MAX_LISTED} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
