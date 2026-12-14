"""Scenes cut in two: one CZI scan region that holds two tissue sections.

The ROI curator's Scissors draw a line across a section picture from one edge
to the other; stage 04y turns the scene into two sections, `<uid>-1` and
`<uid>-2`. Each half is an ORDINARY scene row - the same CZI file and scene
index as its parent - whose overview pictures have the other side blanked, so
every stage that works one uid at a time (04a, 04o, 04r, 05a, 05c, 06a ...)
runs on a half unchanged and maps its ROIs back to the parent scene's own CZI
pixels.

This module is the one place that knows about cuts:

  * the geometry - the line, extended to the edges of the overview, splits the
    overview rectangle into two polygons; `half_mask` rasterises them;
  * the record - `manifest/scene_splits.json`, the line in the PARENT'S
    OVERVIEW PIXELS, which do not move when 04a's tilt or a manual rotation
    changes;
  * the rows - `expand_scene_rows` / `collapse_rows`.

**Which half is 1.** The half whose centroid is higher on the slide (smaller
y); when the line runs more top-to-bottom than left-to-right, the left one.
That is what the owner was told, so it does not depend on which end the line
was drawn from.

**A study with no cuts is untouched.** No record, or an empty one, gives every
caller its rows back as the same objects with no new keys. Studies already
started must stay byte-identical.

No config is read here: callers pass `out_root`.
"""

import json
import os
import re

import numpy as np

import ls_curation as CU

#: The record, relative to out_root. Derived: the curator key is the source.
SPLITS_JSON = os.path.join("manifest", "scene_splits.json")
#: The ROI curator's key for drawn, applied and refused cuts (filed per study).
CURATOR_KEY = "ls_roi_curator_v1_cuts"
#: Where the curator puts a parent's curation when its scene is cut.
BACKUP_KEY = "ls_roi_curator_v1_cut_backups"
#: Extra columns a half's manifest row carries. Absent in a study with no cuts.
SPLIT_COLUMNS = ("split_of", "split_part")

_PART = re.compile(r"^(?P<parent>.+_sc\d+)-(?P<part>\d+)$")


class SplitError(ValueError):
    """A cut that cannot be made. The message says why, in the operator's terms."""


# ------------------------------------------------------------------ names

def parent_of(uid):
    """The scene a half was cut from, or None for a whole scene."""
    m = _PART.match(str(uid or ""))
    return m.group("parent") if m else None


def part_of(uid):
    """1 or 2 for a half, None for a whole scene."""
    m = _PART.match(str(uid or ""))
    return int(m.group("part")) if m else None


def half_uid(parent, part):
    return f"{parent}-{int(part)}"


# ------------------------------------------------------------------ record

def _empty():
    return {"version": 1, "cuts": {}}


def load(out_root):
    """The cut record, or an empty one when the study has never been cut."""
    path = os.path.join(out_root or "", SPLITS_JSON)
    if not os.path.exists(path):
        return _empty()
    with open(path, encoding="utf-8") as fh:
        rec = json.load(fh)
    rec.setdefault("version", 1)
    rec.setdefault("cuts", {})
    return rec


def save(out_root, rec):
    path = os.path.join(out_root, SPLITS_JSON)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def cuts(rec):
    return (rec or {}).get("cuts") or {}


def halves_of(rec, uid):
    c = cuts(rec).get(uid)
    return list(c["halves"]) if c else []


def line_of(rec, uid):
    """(line in overview px, (w, h)) for a cut parent or either of its halves."""
    c = cuts(rec).get(parent_of(uid) or uid)
    if not c:
        return None
    return [tuple(p) for p in c["line_overview_px"]], tuple(c["overview_size"])


def read_asks(out_root):
    """What the ROI curator asked for: {parent uid: {"ask": "cut", "clicks"} | {"ask": "join"}}.

    The page files the key per study like every curator key ({"_studies":
    {study: ...}}), so this study's entry is taken: another study's asks
    sharing the curation folder are not this one's to carry out.
    """
    path = os.path.join(out_root, "curation", CURATOR_KEY + ".json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        text = fh.read().strip()
    data = json.loads(text) if text else {}
    if isinstance(data, str):            # a localStorage value saved as a JSON string
        data = json.loads(data or "{}")
    if isinstance(data, dict):
        data = CU.own(data, CU.study_id(out_root), CU.study_token(out_root))
    return data if isinstance(data, dict) else {}


def frame_id(index_row):
    """The reformat a curator picture was drawn from, as one string.

    The page stamps a cut with it and 04y refuses a cut whose stamp is no longer
    the index's: the clicks would then belong to a different picture.
    """
    r = index_row or {}
    return "|".join(str(r.get(k) or "0").strip()
                    for k in ("angle", "manual_rotation", "manual_flip"))


def _clicks(a):
    return [[float(v) for v in c] for c in ((a or {}).get("clicks") or [])]


def pending(out_root):
    """Whether the curator holds a cut or a join not carried all the way through.

    An ask 04y has not made yet; or a cut 04y made whose page was never
    rebuilt - the curator still lists the parent (a refusal elsewhere, a
    failed or stopped run after 04y). Pressing Apply cuts again finishes it.
    """
    made = cuts(load(out_root))
    shown = os.path.join(out_root, "curation", "curator_sections.json")
    if made and os.path.exists(shown):
        try:
            with open(shown, encoding="utf-8") as fh:
                on_page = {s.get("uid") for s in json.load(fh).get("sections") or []}
        except (OSError, ValueError, AttributeError):
            on_page = set()
        if any(p in on_page for p in made):
            return True
    for parent, a in read_asks(out_root).items():
        ask = (a or {}).get("ask")
        if ask == "cut" and (parent not in made or made[parent].get("clicks") != _clicks(a)):
            return True
        if ask == "join" and parent in made:
            return True
    return False


# ------------------------------------------------------------------ geometry

def _seg_cross(a, b, c, d):
    """Whether segments ab and cd cross properly (touching ends do not count)."""
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2 = orient(c, d, a), orient(c, d, b)
    d3, d4 = orient(a, b, c), orient(a, b, d)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _ray_to_border(p, d, w, h):
    """Where the ray from p along d leaves the rectangle [0,w] x [0,h]."""
    ts = []
    if d[0] > 0:
        ts.append((w - p[0]) / d[0])
    elif d[0] < 0:
        ts.append(-p[0] / d[0])
    if d[1] > 0:
        ts.append((h - p[1]) / d[1])
    elif d[1] < 0:
        ts.append(-p[1] / d[1])
    t = max(0.0, min(ts)) if ts else 0.0
    x = min(max(p[0] + t * d[0], 0.0), float(w))
    y = min(max(p[1] + t * d[1], 0.0), float(h))
    return (x, y)


def _on_border(p, w, h, eps=1e-9):
    return (abs(p[0]) < eps or abs(p[0] - w) < eps
            or abs(p[1]) < eps or abs(p[1] - h) < eps)


def _clip(p, q, w, h):
    """(t0, t1) of segment p->q inside [0,w] x [0,h] (Liang-Barsky), or None."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, p[0]), (dx, w - p[0]), (-dy, p[1]), (dy, h - p[1])):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return t0, t1


def _at(p, q, t):
    return (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))


def extend_to_edges(points, w, h):
    """The polyline with its ends carried to the border of the w x h rectangle.

    Where the drawn line leaves the rectangle it is cut where the SEGMENT
    crosses the border, not where its outside point would be held to: the
    curator's frame is a rotated, padded crop of the overview, so a click on
    the picture's edge often lies outside it. A vertex outside between two
    inside ones is held to the border. The first and last segments are then
    extended as rays, so a line that stops short of the edge still cuts the
    whole picture. Refuses fewer than two distinct points and a line that
    crosses itself.
    """
    w, h = float(w), float(h)
    raw = []
    for x, y in points or []:
        p = (float(x), float(y))
        if not raw or p != raw[-1]:
            raw.append(p)
    if len(raw) < 2:
        raise SplitError("a cut needs at least two points, from one edge of the "
                         "picture to the other")
    inside = [0.0 <= p[0] <= w and 0.0 <= p[1] <= h for p in raw]
    if any(inside):
        i = inside.index(True)
        j = len(raw) - 1 - inside[::-1].index(True)
        pts = []
        if i > 0:
            c = _clip(raw[i - 1], raw[i], w, h)
            pts.append(_at(raw[i - 1], raw[i], c[0]) if c else raw[i])
        pts += [(min(max(p[0], 0.0), w), min(max(p[1], 0.0), h)) for p in raw[i:j + 1]]
        if j < len(raw) - 1:
            c = _clip(raw[j], raw[j + 1], w, h)
            pts.append(_at(raw[j], raw[j + 1], c[1]) if c else raw[j])
    else:
        pts = []
        for p, q in zip(raw, raw[1:]):
            c = _clip(p, q, w, h)
            if c and c[1] > c[0]:
                pts = [_at(p, q, c[0]), _at(p, q, c[1])]
                break
        if not pts:
            raise SplitError("the cut line does not cross the picture")
    dedup = []
    for p in pts:
        if not dedup or p != dedup[-1]:
            dedup.append(p)
    pts = dedup
    if len(pts) < 2:
        raise SplitError("a cut needs at least two points, from one edge of the "
                         "picture to the other")
    a, b = pts[0], pts[1]
    if not _on_border(a, w, h):
        pts[0] = _ray_to_border(a, (a[0] - b[0], a[1] - b[1]), w, h)
    y, z = pts[-2], pts[-1]
    if not _on_border(z, w, h):
        pts[-1] = _ray_to_border(z, (z[0] - y[0], z[1] - y[1]), w, h)
    n = len(pts) - 1
    for i in range(n):
        for j in range(i + 2, n):
            if _seg_cross(pts[i], pts[i + 1], pts[j], pts[j + 1]):
                raise SplitError("the cut line crosses itself - draw it again "
                                 "from one edge to the other")
    if pts[0] == pts[-1]:
        raise SplitError("the cut line starts and ends at the same place")
    return pts


def _perimeter_pos(p, w, h):
    """Clockwise position on the border, from (0,0) along the top edge."""
    x, y = p
    eps = 1e-9
    if abs(y) < eps:
        return x
    if abs(x - w) < eps:
        return w + y
    if abs(y - h) < eps:
        return w + h + (w - x)
    return 2 * w + h + (h - y)


def _walk(s_from, s_to, w, h):
    """Border corners met walking clockwise from position s_from to s_to."""
    total = 2.0 * (w + h)
    corners = [(w, (w, 0.0)), (w + h, (w, h)), (2 * w + h, (0.0, h)),
               (total, (0.0, 0.0))]
    span = (s_to - s_from) % total
    out = []
    for s, c in corners + [(s + total, c) for s, c in corners]:
        d = s - s_from
        if 0 < d < span:
            out.append((d, c))
    return [c for _d, c in sorted(out)]


def _centroid(poly):
    a = np.array(poly, float)
    x, y = a[:, 0], a[:, 1]
    cross = x * np.roll(y, -1) - np.roll(x, -1) * y
    area = cross.sum() / 2.0
    if abs(area) < 1e-12:
        return a.mean(axis=0)
    cx = ((x + np.roll(x, -1)) * cross).sum() / (6 * area)
    cy = ((y + np.roll(y, -1)) * cross).sum() / (6 * area)
    return np.array([cx, cy])


def half_polygons(line, w, h):
    """(half 1, half 2): the two polygons, in the line's pixels, numbered by rule."""
    pts = extend_to_edges(line, w, h)
    sa = _perimeter_pos(pts[0], w, h)
    sb = _perimeter_pos(pts[-1], w, h)
    # Along the line A -> B, then back along the border B -> A one way or the other.
    one = pts + _walk(sb, sa, w, h)
    two = pts + list(reversed(_walk(sa, sb, w, h)))
    c1, c2 = _centroid(one), _centroid(two)
    dx, dy = abs(pts[-1][0] - pts[0][0]), abs(pts[-1][1] - pts[0][1])
    axis = 0 if dx < dy else 1
    return (one, two) if c1[axis] <= c2[axis] else (two, one)


def _inside(poly, x, y):
    """Even-odd point-in-polygon for arrays of points, numpy only."""
    inside = np.zeros(x.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if y1 == y2:
            continue
        crosses = (y1 > y) != (y2 > y)
        xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
        inside ^= crosses & (x < xc)
    return inside


def in_half(line, size, part, x, y):
    """Whether overview points (x, y) (arrays) lie in half `part`."""
    W, H = size
    poly1, _poly2 = half_polygons(line, W, H)
    inside = _inside(poly1, np.asarray(x, float), np.asarray(y, float))
    return inside if int(part) == 1 else ~inside


def half_mask(line, size, part, shape=None, to_overview=None, rows=None):
    """Boolean mask of half `part` (1 or 2) on a raster of `shape` (h, w).

    `size` = (w, h) of the overview the line is in. Without `to_overview` the
    raster is assumed to cover the overview rectangle (any resolution); with
    it, `to_overview(x, y)` maps raster pixel centres (arrays) to overview
    pixels. Both halves come from ONE test against half 1, so at any raster no
    pixel is in both and none is in neither. `rows` = (r0, r1) restricts the
    work to a band of raster rows (for rasters too large to hold at once).
    """
    W, H = size
    if shape is None:
        shape = (int(H), int(W))
    poly1, _poly2 = half_polygons(line, W, H)
    r0, r1 = rows if rows is not None else (0, shape[0])
    yy, xx = np.mgrid[r0:r1, 0:shape[1]].astype(np.float64)
    xx += 0.5
    yy += 0.5
    if to_overview is None:
        ox, oy = xx * (W / shape[1]), yy * (H / shape[0])
    else:
        ox, oy = to_overview(xx, yy)
    inside = _inside(poly1, np.asarray(ox, float), np.asarray(oy, float))
    return inside if int(part) == 1 else ~inside


def half_offset(rec, uid):
    """Where half `uid` sits relative to its scene's centre, as a fraction of
    the scene's width and height ((-0.5..0.5, -0.5..0.5)), or None.

    What 02 pairs halves by: the same physical section lies at the same place
    in both passes' scene, whichever way the line was drawn in each.
    """
    lo = line_of(rec, uid)
    part = part_of(uid)
    if lo is None or part is None:
        return None
    pts, (w, h) = lo
    poly = half_polygons(pts, w, h)[part - 1]
    cx, cy = _centroid(poly)
    return (cx / w - 0.5, cy / h - 0.5)


def czi_band_mask(rec, uid, rect, x0, y0, w, h):
    """bool (h, w): which CZI pixels of the area (x0, y0, w, h) belong to half
    `uid`, for a scene whose rectangle is `rect` (x, y, w, h); None when `uid`
    is not a half (nothing to blank). The overview is the scene rectangle at a
    smaller scale, so a CZI pixel centre maps to it by scale and origin alone.
    """
    if part_of(uid) is None:
        return None
    lo = line_of(rec, uid)
    if lo is None:
        return None
    pts, (W, H) = lo
    rx, ry, rw, rh = rect
    return half_mask(pts, (W, H), part_of(uid), shape=(h, w),
                     to_overview=lambda xx, yy: ((x0 - rx + xx) * W / rw,
                                                 (y0 - ry + yy) * H / rh))


# ------------------------------------------------------------------ rows

def orphan_halves(uids, rec):
    """The halves among `uids` whose cut this record no longer holds (joined back).

    An export or a stored record written while a scene was cut names its
    halves; after a join they are sections no stage knows. Importers refuse
    them by name rather than bringing back curation for a section that is gone.
    """
    made = cuts(rec)
    return sorted(u for u in uids
                  if parent_of(u) is not None
                  and u not in ((made.get(parent_of(u)) or {}).get("halves") or ()))


def cut_parents(uids, rec):
    """The scenes among `uids` that are cut in two now: the uncut original.

    It has left the analysis (its halves replaced it), so importers refuse its
    rows by name rather than bring curation back onto a section that is gone.
    """
    made = cuts(rec)
    return sorted(u for u in uids if u in made)


def expand_scene_rows(rows, rec):
    """Each cut parent's row replaced by its two halves, in place of it.

    With no cuts the very same list of the very same rows comes back.
    """
    c = cuts(rec)
    if not c or not any(r.get("scene_uid") in c for r in rows):
        return rows
    out = []
    for r in rows:
        cut = c.get(r.get("scene_uid"))
        if not cut:
            out.append(r)
            continue
        for part, uid in enumerate(cut["halves"], start=1):
            h = dict(r)
            h["scene_uid"] = uid
            h["split_of"] = r["scene_uid"]
            h["split_part"] = part
            out.append(h)
    return out


def collapse_rows(rows):
    """(parent rows, {parent uid: [half rows]}): the inverse of expand.

    A parent row is rebuilt from its first half (uid put back, split columns
    dropped), in the first half's position. Rows of whole scenes are passed
    through as they are.
    """
    parents, halves = [], {}
    for r in rows:
        parent = r.get("split_of") or parent_of(r.get("scene_uid"))
        if not parent:
            parents.append(r)
            continue
        if parent not in halves:
            p = {k: v for k, v in r.items() if k not in SPLIT_COLUMNS}
            p["scene_uid"] = parent
            parents.append(p)
            halves[parent] = []
        halves[parent].append(r)
    return parents, halves
