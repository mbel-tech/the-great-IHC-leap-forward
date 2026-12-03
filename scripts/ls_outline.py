"""Tissue outlines as polygons: trace a mask into rings, and back.

A tissue outline is one or more OUTER rings - a torn section is several
pieces, each its own ring. Holes are not kept: a ventricle stays inside the
outline (see docs/superpowers/specs/2026-12-03-tissue-outlines-design.md).

Coordinates use the curator's pixel convention: pixel i spans [i, i+1], so a
mask's edge between pixels 9 and 10 is at x = 10. That is what the page stores
for every polygon it draws, and what `05a.curator_to_grid` expects to undo.

No configuration is read here, so this module imports anywhere; the tissue
rule itself is passed in by the caller (04r hands it 04a's `tissue_mask`).
"""

import numpy as np
from skimage import measure, draw

#: Douglas-Peucker tolerance in picture pixels: about 4 um at 2.6 um/px.
#: Fine enough that the outline sits on the tissue edge at full zoom, coarse
#: enough that a ring has tens to a few hundred corners to drag, not thousands.
SIMPLIFY_TOL = 1.5


def ring_area(ring):
    """Absolute shoelace area of [(x, y), ...]."""
    if len(ring) < 3:
        return 0.0
    a = np.asarray(ring, float)
    x, y = a[:, 0], a[:, 1]
    return abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2.0


def _signed_area(a):
    x, y = a[:, 0], a[:, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2.0


def ring_crosses(ring):
    """True when two non-adjacent edges of the closed ring touch or cross."""
    pts = [tuple(map(float, p)) for p in ring]
    n = len(pts)
    if n < 4:
        return False

    def orient(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)

    def on(a, b, c):
        return (min(a[0], b[0]) - 1e-12 <= c[0] <= max(a[0], b[0]) + 1e-12
                and min(a[1], b[1]) - 1e-12 <= c[1] <= max(a[1], b[1]) + 1e-12)

    def hit(p1, p2, p3, p4):
        o1, o2 = orient(p1, p2, p3), orient(p1, p2, p4)
        o3, o4 = orient(p3, p4, p1), orient(p3, p4, p2)
        if o1 != o2 and o3 != o4:
            return True
        return ((o1 == 0 and on(p1, p2, p3)) or (o2 == 0 and on(p1, p2, p4))
                or (o3 == 0 and on(p3, p4, p1)) or (o4 == 0 and on(p3, p4, p2)))

    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue                      # the closing edge meets the first
            if hit(a, b, pts[j], pts[(j + 1) % n]):
                return True
    return False


def mask_to_rings(mask, tol=SIMPLIFY_TOL):
    """Outer rings of every piece of `mask`, largest first, counter-clockwise
    in image coordinates (y down), each at least three corners and never
    crossing itself."""
    m = np.asarray(mask, bool)
    if not m.any():
        return []
    labels, n = _label(m)
    rings = []
    for k in range(1, n + 1):
        piece = labels == k
        # Fill the piece's holes so only its outer boundary is traced.
        from scipy import ndimage
        piece = ndimage.binary_fill_holes(piece)
        padded = np.pad(piece, 1).astype(float)
        contours = measure.find_contours(padded, 0.5)
        if not contours:
            continue
        c = max(contours, key=len)
        # find_contours gives (row, col) on pixel centres of the padded array:
        # undo the pad (-1) and move to the edge convention (+0.5).
        xy = np.column_stack([c[:, 1], c[:, 0]]) - 1 + 0.5
        simp = measure.approximate_polygon(xy, tolerance=tol)
        if len(simp) > 1 and np.allclose(simp[0], simp[-1]):
            simp = simp[:-1]
        if len(simp) < 3:
            continue
        # A simplification that folded the ring onto itself: fall back to a
        # finer tolerance rather than hand the curator a broken shape.
        t = tol
        while ring_crosses(simp) and t > 0.26:
            t /= 2
            simp = measure.approximate_polygon(xy, tolerance=t)
            if np.allclose(simp[0], simp[-1]):
                simp = simp[:-1]
        if _signed_area(simp) > 0:          # make orientation consistent
            simp = simp[::-1]
        rings.append([(round(float(x), 3), round(float(y), 3)) for x, y in simp])
    rings.sort(key=ring_area, reverse=True)
    return rings


def _label(m):
    from scipy import ndimage
    return ndimage.label(m)


def rings_to_mask(rings, shape):
    """The rings filled, as a bool array of `shape` (rows, cols). A pixel is
    inside when its centre (i + 0.5) is."""
    out = np.zeros(shape, bool)
    for ring in rings:
        a = np.asarray(ring, float)
        if len(a) < 3:
            continue
        rr, cc = draw.polygon(a[:, 1] - 0.5, a[:, 0] - 0.5, shape)
        out[rr, cc] = True
    return out


def outline_from_counterstain(v, tissue_mask, work_size, tol=SIMPLIFY_TOL):
    """Rings of the tissue in counterstain picture `v`, or None.

    `tissue_mask(v, light_background, scale)` is 04a's rule; `scale` is the
    picture's size over the WORK_SIZE grid the rule was tuned on, so its
    morphology means the same in micrometres here.
    """
    v = np.asarray(v, np.float32)
    scale = max(v.shape) / float(work_size)
    m = tissue_mask(v, False, scale=scale)
    if m is None:
        return None
    rings = mask_to_rings(m, tol)
    return rings or None


def software_version():
    """The installed release (VERSION.json beside app/ and scripts/), else
    "source" for a copy run from a git checkout."""
    import json
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(root, "VERSION.json"), encoding="utf-8") as fh:
            v = json.load(fh).get("version")
        return str(v) if v else "source"
    except (OSError, ValueError, AttributeError):
        return "source"
