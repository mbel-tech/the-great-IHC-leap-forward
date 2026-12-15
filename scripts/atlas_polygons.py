"""Region polygons for an atlas whose plates carry contours instead of seed dots.

The salmon atlas marks each region with vector dots and 04l builds the shaded,
numbered areas from them (`region_hulls`). The Wullimann 1996 plates draw the
regions as closed outlines, so the outline IS the area: 04x extracts one polygon
per enclosed region into `polygons.csv`, and 04l shows those instead of hulls.

This module is the contract between the two, so the extractor, the review page
and the curator cannot disagree about a file format or a numbering rule.

polygons.csv, one row per polygon, vertices as fractions of the plate image:

    plate_id, roi_number, region, status, label_conf, vertices

`vertices` is "x y;x y;..." and `status` is auto (named by the program),
reviewed (a person confirmed or set it) or unassigned (no name yet; the
curator skips these, because an ROI with no region is not a measurement).

Imported by path, like every other cross-script import here:

    _spec = importlib.util.spec_from_file_location(
        "_atlas_polygons", os.path.join(os.path.dirname(os.path.abspath(__file__)), "atlas_polygons.py"))
    AP = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(AP)
"""

import colorsys
import csv
import hashlib
import os

# `poly_id` is the outline's stable identity (see `ensure_poly_ids`); last, so a
# reader that predates it sees the columns it always saw, and optional, so a
# study's older copy of a set without it reads exactly as before.
KEYS = ["plate_id", "roi_number", "region", "status", "label_conf", "vertices", "poly_id"]
STATUSES = ("auto", "reviewed", "unassigned")

# The same two widths 04l uses to run a plate's seeds down vertical strips
# (COL_BAND, COL_SPAN), so a polygon plate is numbered in the same reading order
# as a salmon plate: down each column, columns left to right.
COL_BAND, COL_SPAN = 0.08, 0.12

# REGION NAMES THE SHIPPED WULLIMANN OUTLINES CARRIED WRONG. The book's labels
# went through OCR, which read the book's D as O and a lower-case l as a capital
# I. 04v fixed the O/D swap in the plates.csv legends only; polygons.csv, which
# is what the curator draws, kept "Om" for Dm and so on, so a study picking Dm
# saw plate 71's Dm stay grey. The bundled file is corrected, but every started
# study holds its OWN copy of the set (ls_atlas.seed_from_bundle never replaces
# one), and curation already drawn on "Om" says "Om". So the correction is also
# applied wherever a region name is read: here for polygons.csv, in 04l's page
# for stored and selected regions, in 04q for imports and in 05a for what is
# measured. One map, keyed by the plate set's folder name, so a custom atlas
# (which may not use a built-in folder, see atlas_registry.RESERVED_DIRS) is
# never renamed. Matching stays case-sensitive: Dp/DP and Vl/VL are different
# regions. Keep entries here for good: old copies and old exports never go away.
REGION_ALIASES = {
    "plates_wullimann": {
        "Om": "Dm",   # medial zone of the dorsal telencephalic area
        "Od": "Dd",   # dorsal zone of D
        "Op": "Dp",   # posterior zone of D
        "DI": "Dl",   # lateral zone of D (capital i for lower-case l)
        "VI": "Vl",   # lateral nucleus of the ventral telencephalic area
    },
}


def region_aliases(set_name):
    """{misread name: correct name} for plate set `set_name` ({} for none)."""
    return dict(REGION_ALIASES.get(os.path.basename(os.path.normpath(str(set_name or ""))), {}))


def canonical_region(set_name, name):
    """`name` as the atlas means it: a known misread of set `set_name` is
    corrected, anything else comes back unchanged."""
    return REGION_ALIASES.get(os.path.basename(os.path.normpath(str(set_name or ""))),
                              {}).get(name, name)


def encode_vertices(v):
    return ";".join("%.5f %.5f" % (x, y) for x, y in v)


def decode_vertices(text):
    out = []
    for pair in (text or "").split(";"):
        pair = pair.strip()
        if pair:
            x, y = pair.split()
            out.append([float(x), float(y)])
    return out


def read_polygons(path):
    """{plate_id: [polygon dicts]}, or {} when the file does not exist.

    Region names come back corrected (`canonical_region`) for the set the file
    sits in, so a study's own older copy of a built-in set reads the same as
    the shipped one."""
    if not os.path.exists(path):
        return {}
    aliases = region_aliases(os.path.dirname(os.path.abspath(path)))
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out.setdefault(r["plate_id"], []).append({
                "roi_number": int(r["roi_number"] or 0),
                "region": aliases.get(r["region"], r["region"]),
                "status": r.get("status") or "auto",
                "label_conf": float(r["label_conf"]) if r.get("label_conf") else 0.0,
                "v": decode_vertices(r["vertices"]),
                "poly_id": _int_or_none(r.get("poly_id")),
            })
    return out


def _int_or_none(text):
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return None


def ensure_poly_ids(by_plate):
    """Give every outline that has none a `poly_id`; returns how many it gave.

    `roi_number` is reading order and moves whenever an outline is added,
    deleted or reshaped; `poly_id` never does, so the curator can tell which
    outline a drawn ROI belongs to after a plate changes (see the page's
    `hullFor`). Ids are per plate, never reused: a missing one gets the plate's
    highest id + 1, in list order. An existing id is never changed.
    """
    given = 0
    for polys in by_plate.values():
        top = max([q.get("poly_id") or 0 for q in polys] or [0])
        for q in polys:
            if q.get("poly_id") is None:
                top += 1
                q["poly_id"] = top
                given += 1
    return given


def write_polygons(path, by_plate):
    """Write {plate_id: [polygon dicts]} atomically-enough for a hand-run tool.

    Every outline leaves with a `poly_id`: missing ones are given here
    (`ensure_poly_ids`, which mutates `by_plate`), so no writer can forget."""
    ensure_poly_ids(by_plate)
    rows = []
    for pid in sorted(by_plate):
        for p in by_plate[pid]:
            rows.append({"plate_id": pid, "roi_number": p["roi_number"],
                         "region": p["region"], "status": p["status"],
                         "label_conf": "%.3f" % p.get("label_conf", 0.0),
                         "vertices": encode_vertices(p["v"]),
                         "poly_id": "" if p.get("poly_id") is None else p["poly_id"]})
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=KEYS)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def _inside(x, y, v):
    inside = False
    j = len(v) - 1
    for i in range(len(v)):
        xi, yi = v[i]
        xj, yj = v[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _edge_dist(x, y, v):
    best = 1e9
    for i in range(len(v)):
        ax, ay = v[i]
        bx, by = v[(i + 1) % len(v)]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L))
        best = min(best, ((x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2) ** 0.5)
    return best


def interior_point(v, grid=24):
    """A point well inside the polygon, as (x, y).

    The centroid of a crescent lies outside it, and a seed outside its region
    would be shown and numbered in the wrong place. So this takes the grid point
    inside the polygon that is furthest from every edge (a coarse pole of
    inaccessibility); a polygon too small for the grid falls back to the
    vertex mean.
    """
    xs = [p[0] for p in v]
    ys = [p[1] for p in v]
    best, bp = -1.0, None
    for i in range(grid):
        for j in range(grid):
            x = min(xs) + (max(xs) - min(xs)) * (i + 0.5) / grid
            y = min(ys) + (max(ys) - min(ys)) * (j + 0.5) / grid
            if _inside(x, y, v):
                d = _edge_dist(x, y, v)
                if d > best:
                    best, bp = d, (x, y)
    if bp is None:
        bp = (sum(xs) / len(xs), sum(ys) / len(ys))
    return bp


def reading_order(points):
    """Indices of `points` ((x, y) each) in the pipeline's reading order.

    Same rule as 04l's `number_seeds`: columns found by x gap, each read top to
    bottom, columns left to right. Returned as indices so the caller keeps its
    own records.
    """
    idx = sorted(range(len(points)), key=lambda i: (points[i][0], points[i][1]))
    if not idx:
        return []
    cols, cur = [], [idx[0]]
    for i in idx[1:]:
        if (points[i][0] - points[cur[-1]][0] > COL_BAND
                or points[i][0] - points[cur[0]][0] > COL_SPAN):
            cols.append(cur)
            cur = [i]
        else:
            cur.append(i)
    cols.append(cur)
    return [i for col in cols for i in sorted(col, key=lambda k: points[k][1])]


def renumber(polys):
    """Set `roi_number` 1..n in reading order on every polygon, in place."""
    pts = [interior_point(p["v"]) for p in polys]
    for n, i in enumerate(reading_order(pts), 1):
        polys[i]["roi_number"] = n
    return polys


def region_colour(region):
    """A stable colour for a region name, so a region keeps its colour on every
    plate and across runs. Derived from the name, not its position in a list."""
    h = int(hashlib.md5(region.encode("utf-8")).hexdigest()[:8], 16)
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, 0.62, 0.78)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def _frac_or_none(text):
    try:
        v = float(str(text).strip())
    except (TypeError, ValueError):
        return None
    return v


def midline(plate):
    """A plate's symmetry line, from its plates.csv row.

    A float - the x of a vertical line, as a fraction of the width - is what
    every plate had before tilted lines existed, and is still what a plate gets
    unless BOTH `midline_top_frac` and `midline_bottom_frac` are filled and
    differ: then it is the tuple (top, bottom), the line's x where it crosses
    the plate's top and bottom edge. Equal ends are a vertical line and come
    back as a float, so they take the old path exactly. None when the plate
    gives no line at all.
    """
    top = _frac_or_none(plate.get("midline_top_frac"))
    bottom = _frac_or_none(plate.get("midline_bottom_frac"))
    if top is not None and bottom is not None:
        return top if top == bottom else (top, bottom)
    return _frac_or_none(plate.get("midline_frac"))


def _reflect(v, line, size):
    """Vertices `v` (fractions) reflected about the tilted `line` (top, bottom).

    Done in pixels: a reflection across a slanted line is only perpendicular in
    the plate's own pixel frame, so fractions of a non-square plate would skew it.
    """
    if not size:
        raise ValueError("a tilted midline needs the plate size (px_w, px_h) to mirror")
    w, h = float(size[0]), float(size[1])
    ax, ay = line[0] * w, 0.0
    dx, dy = (line[1] - line[0]) * w, h
    n = (dx * dx + dy * dy) ** 0.5
    dx, dy = dx / n, dy / n
    out = []
    for x, y in v:
        px, py = x * w - ax, y * h - ay
        t = px * dx + py * dy
        rx, ry = 2 * t * dx - px + ax, 2 * t * dy - py + ay
        out.append([rx / w, ry / h])
    return out


def mirror(polys, midline, size=None):
    """The polygons reflected about the plate's symmetry line.

    Wullimann draws one hemisphere beside the micrograph of the other, so the
    reflection of each outline about the plate's midline lands on the other
    hemisphere. Vertex order is reversed so the winding stays consistent.

    `midline` is a float for a vertical line x = midline (the formula every
    existing plate has always used, unchanged), or (top, bottom) for a tilted
    one, which also needs `size` = (px_w, px_h); see `midline()`.
    """
    out = []
    for p in polys:
        q = dict(p)
        if isinstance(midline, tuple):
            q["v"] = _reflect(list(reversed(p["v"])), midline, size)
        else:
            q["v"] = [[2 * midline - x, y] for x, y in reversed(p["v"])]
        q["mirrored"] = True
        out.append(q)
    return out


def plate_view(polys, midline=None, statuses=("reviewed",), size=None):
    """(seeds, hulls) for one plate, in the shape 04l's page data expects.

    One synthetic seed per polygon, at an interior point, so everything that
    resolves an ROI through a seed number keeps working. Only polygons whose
    status is in `statuses` are used - by default just the ones a person has
    reviewed, because the name on an auto-named polygon is a guess (a label with
    a leader line can sit inside the wrong cell) and the curator uses the name as
    a measurement key. Unassigned polygons are never used. With `midline`, each
    polygon is also reflected onto the other hemisphere (`size` is needed
    for a tilted line; see `mirror`).
    """
    use = [p for p in polys if p["status"] in statuses and p["status"] != "unassigned" and p["region"]]
    if midline is not None:
        use = use + mirror(use, midline, size)
    use = [dict(p) for p in use]
    pts = [interior_point(p["v"]) for p in use]
    order = reading_order(pts)
    seeds, hulls = [], []
    counts = {}
    for p in use:
        counts[p["region"]] = counts.get(p["region"], 0) + 1
    seen = {}
    for n, i in enumerate(order, 1):
        p = use[i]
        hexc = region_colour(p["region"])
        seen[p["region"]] = seen.get(p["region"], 0) + 1
        # The outline's stable id for the page ("" when the set has none);
        # its mirror is a different outline on screen, so it gets its own.
        pid = "" if p.get("poly_id") is None else str(p["poly_id"]) + ("m" if p.get("mirrored") else "")
        seeds.append({"region": p["region"], "amb": "", "unk": 0, "pid": pid,
                      "xf": pts[i][0], "yf": pts[i][1], "hex": hexc, "n": n, "roi": n})
        hulls.append({"region": p["region"], "amb": "", "unk": 0, "hex": hexc, "pid": pid,
                      "part": seen[p["region"]], "n_parts": counts[p["region"]],
                      "seeds": [n], "v": [[round(x, 6), round(y, 6)] for x, y in p["v"]],
                      "roi": n})
    return seeds, hulls


def registration_seeds(polys, midline, statuses=("reviewed",), size=None):
    """[{region, xf, yf}] for registering a Wullimann plate: one point per
    reviewed polygon, MIRRORED onto the micrograph half.

    The drawing shows one hemisphere and the micrograph the other, so the
    outlines sit on the half of the plate that registration does not read. The
    reflection puts each region's point where that region is in the micrograph,
    which is the half the section is registered against. The point is the
    polygon's interior point, not its centroid, so it stays inside a crescent.
    """
    use = [p for p in polys if p["status"] in statuses and p["region"]]
    out = []
    for p in mirror(use, midline, size):
        x, y = interior_point(p["v"])
        out.append({"region": p["region"], "xf": x, "yf": y})
    return out


# ---- hand edits: the change list, and what it means for drawn ROIs ----------
#
# A plate set whose outlines (or dots) a person edited - in the Atlas curator,
# or by `04x --import-review` - keeps `changes.csv` beside its other CSVs. It is
# the record the rest of the pipeline reads the edits back from:
#
#   - `plate_renames`: a region renamed on a plate. ROIs already drawn under the
#     old name count under the new one wherever they are read (the curator's
#     matching, 05a, 05d, 04q), without the saved curation being rewritten.
#   - `changed_regions`: an outline deleted or reshaped (or a dot moved or
#     deleted). ROIs drawn on it keep counting, and the curator marks them for
#     a look.

CHANGES = "changes.csv"
CHANGE_KEYS = ["time", "plate_id", "poly_id", "kind", "old_name", "new_name", "detail"]
# A reshape that moves an outline's area by less than this is a tidy-up, not a
# change anyone needs to re-check a drawn ROI for.
RESHAPE_MARK = 0.10


def read_changes(plate_dir):
    """The set's change list, oldest first ([] when it has none)."""
    path = os.path.join(plate_dir, CHANGES)
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def log_changes(plate_dir, rows):
    """Append rows (keys from CHANGE_KEYS; missing ones blank) to the change list."""
    if not rows:
        return
    path = os.path.join(plate_dir, CHANGES)
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CHANGE_KEYS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerows([{k: r.get(k, "") for k in CHANGE_KEYS} for r in rows])


def _names_now(plate_dir):
    """{plate_id: set of region names the plate has today} (outlines or dots)."""
    out = {}
    for pid, qs in read_polygons(os.path.join(plate_dir, "polygons.csv")).items():
        out.setdefault(pid, set()).update(q["region"] for q in qs if q["region"])
    seeds = os.path.join(plate_dir, "seeds.csv")
    if os.path.exists(seeds):
        with open(seeds, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("region"):
                    out.setdefault(r["plate_id"], set()).add(r["region"])
    return out


def plate_renames(plate_dir):
    """{plate_id: {old name: new name}} for the renames a drawn ROI can follow.

    Renames are chained in order (A->B then B->C reads A->C), per outline
    where the change list names its poly_id. A name renamed two different
    ways is left out. A rename whose
    old name is still on the plate today is left out: some outline still has
    that name (plate 71 once had two outlines both read "VI" and only one was
    Dl), so an ROI drawn under it cannot be told apart and keeps its name.
    """
    # Followed per outline (poly_id) where the row names one, so two outlines
    # swapping or sharing names cannot cross-chain; rows without an id (dots,
    # Update atlas) chain by name.
    chains = {}                                         # plate -> [[first, now], ...]
    for r in read_changes(plate_dir):
        if r.get("kind") != "rename" or not r.get("old_name") or not r.get("new_name"):
            continue
        rows = chains.setdefault(r["plate_id"], {})
        old, new, ident = r["old_name"], r["new_name"], str(r.get("poly_id") or "")
        if ident:
            if ident in rows:
                rows[ident][1] = new
            else:
                rows[ident] = [old, new]
            continue
        moved = False
        for e in rows.values():
            if e[1] == old:
                e[1] = new
                moved = True
        if not moved:
            rows["name:" + old] = [old, new]
    now = _names_now(plate_dir)
    out = {}
    for pid, rows in chains.items():
        finals = {}
        for first, last in rows.values():
            finals.setdefault(first, set()).add(last)
        # A name that ended up under two names cannot be followed; nor one still on the plate.
        keep = {o: next(iter(n)) for o, n in finals.items()
                if len(n) == 1 and o not in n and o not in now.get(pid, set())}
        if keep:
            out[pid] = keep
    return out


def changed_regions(plate_dir):
    """{plate_id: {region: time of its latest change}} for outlines deleted or
    reshaped by more than RESHAPE_MARK of their area (and dots moved or deleted).
    `region` is the name it had then; the time lets a curator page tell an ROI
    confirmed before the change from one confirmed after."""
    out = {}
    for r in read_changes(plate_dir):
        k = r.get("kind")
        if k == "reshape":
            try:
                if abs(float(r.get("detail") or 0)) < RESHAPE_MARK:
                    continue
            except ValueError:
                pass
        elif k not in ("delete", "dot-move", "dot-delete"):
            continue
        if r.get("old_name"):
            out.setdefault(r["plate_id"], {})[r["old_name"]] = r.get("time", "")
    return out


class RenameBook:
    """The region name a drawn ROI counts under, for the measuring stages.

    `name(plate_set, plate_id, region)`: the known misread corrected
    (`canonical_region`), then this study's own per-plate renames of that set
    (`plate_renames` of <out_root>/atlas/<set>). Each set is read once.
    """

    def __init__(self, out_root):
        self.out_root = out_root or ""
        self._sets = {}

    def _renames(self, plate_set):
        key = os.path.basename(os.path.normpath(str(plate_set or "")))
        if key not in self._sets:
            d = os.path.join(self.out_root, "atlas", key) if key and self.out_root else ""
            self._sets[key] = plate_renames(d) if d and os.path.isdir(d) else {}
        return self._sets[key]

    def name(self, plate_set, plate_id, region):
        region = canonical_region(plate_set, region or "")
        return self._renames(plate_set).get(plate_id or "", {}).get(region, region)
