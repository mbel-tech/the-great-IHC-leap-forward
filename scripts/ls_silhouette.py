"""Plate brain silhouettes, for the ROI curator's atlas proposals.

A silhouette is a plate's whole-brain outline: one outer ring in plate
fractions (x / width, y / height), holes filled. The curator fits it to a
section's tissue outline (04r) and carries the plate's region outlines through
that fit, to propose ROIs the person accepts or fixes. Nothing here is stored
in curation or measured.

Two kinds of plate:
  * a PICTURE plate (the salmon atlas): the non-background pixels of the plate
    image, largest piece only, so a stray label dot is not brain;
  * a POLYGON plate (Wullimann, Teleocichla, imported): the union of its
    outlines, mirrored about the midline when the plate draws one hemisphere
    beside a micrograph, so the silhouette is always the whole brain.

`silhouettes()` caches the rings in `<plate set>/silhouettes.json`, keyed by the
plate fingerprint (ls_atlas.fingerprints), and recomputes a plate whose
picture changed.
"""

import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import ls_outline

#: Most corners a silhouette keeps; the page rasterises it at 256 px.
MAX_POINTS = 200
#: A pixel brighter than this on every channel is background.
WHITE = 235
#: Polygon plates are rasterised at this many pixels on the long side.
RASTER = 1000
CACHE = "silhouettes.json"


def _largest_filled(mask):
    from scipy import ndimage
    lab, n = ndimage.label(mask)
    if not n:
        return mask
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    return ndimage.binary_fill_holes(lab == (int(np.argmax(sizes)) + 1))


def _ring(mask, w, h):
    rings = ls_outline.mask_to_rings(mask, tol=1.5)
    if not rings:
        return []
    ring, tol = rings[0], 1.5
    while len(ring) > MAX_POINTS:
        tol *= 1.6
        ring = ls_outline.mask_to_rings(mask, tol=tol)[0]
    return [[round(x / w, 5), round(y / h, 5)] for x, y in ring]


def picture_silhouette(path):
    """One ring, in plate fractions, around the plate picture's brain."""
    im = Image.open(path).convert("RGB").filter(ImageFilter.MedianFilter(3))
    a = np.asarray(im)
    fg = ~(a > WHITE).all(axis=2)
    h, w = fg.shape
    return _ring(_largest_filled(fg), w, h)


def polygon_silhouette(rings, size, midline=None):
    """One ring, in plate fractions, around the union of `rings` (fractions).

    `size` is the plate's (width, height) in pixels, for the aspect ratio.
    `midline` (a fraction of the width) mirrors every ring onto the other side
    first, for a plate that draws one hemisphere."""
    pw, ph = size
    k = RASTER / max(pw, ph)
    w, h = max(1, round(pw * k)), max(1, round(ph * k))
    im = Image.new("1", (w, h), 0)
    d = ImageDraw.Draw(im)
    for r in rings:
        if len(r) < 3:
            continue
        d.polygon([(x * w, y * h) for x, y in r], fill=1)
        if midline is not None:
            d.polygon([((2 * midline - x) * w, y * h) for x, y in r], fill=1)
    m = np.asarray(im, bool)
    if not m.any():
        return []
    from scipy import ndimage
    # Outlines that only touch along an edge, or sit a hair apart, are one brain.
    m = ndimage.binary_closing(m, iterations=3)
    return _ring(_largest_filled(m), w, h)


def silhouettes(set_dir, plates, polygons=None, midlines=None):
    """{plate id: ring} for `plates` (dicts with id, image_file, fp, and for a
    polygon plate w/h). `polygons` maps a plate id to its outline rings in
    fractions; such plates use `polygon_silhouette`, with `midlines[pid]` when
    given. Cached in `<set_dir>/silhouettes.json`; an unreadable plate gives []."""
    path = os.path.join(set_dir, CACHE)
    try:
        with open(path, encoding="utf-8") as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}
    polygons, midlines = polygons or {}, midlines or {}
    out, dirty = {}, False
    for p in plates:
        pid, fp = p["id"], p.get("fp")
        hit = cache.get(pid)
        if hit and fp and hit.get("fp") == fp:
            out[pid] = hit["ring"]
            continue
        try:
            if polygons.get(pid):
                ring = polygon_silhouette(polygons[pid], (p.get("w") or 1000, p.get("h") or 1000),
                                          midlines.get(pid))
            else:
                ring = picture_silhouette(os.path.join(set_dir, p["image_file"]))
        except (OSError, ValueError, IndexError):
            ring = []
        out[pid] = ring
        if fp and ring:
            cache[pid] = {"fp": fp, "ring": ring}
            dirty = True
    if dirty:
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(cache, fh)
            os.replace(tmp, path)
        except OSError:
            pass            # a read-only atlas copy: compute again next build
    return out
