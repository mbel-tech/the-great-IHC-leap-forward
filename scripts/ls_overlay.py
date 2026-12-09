"""Detection-overlay drawing: what colour a nucleus is, and how it is painted.

Shared by the stages that draw overlay pictures (05c as it measures, 06i on
request) and by 06a, so the rule that decides "positive" - and the per-section
cut it is judged against (section_cut) - lives in one place, as do a crop's
pixels (crop_image) and words (crop_lines). Pure numpy; PIL is imported lazily by
anything that writes a file, so importing this module (06a does) adds no hard
dependency and never reads the study config.

Native pixels only: nothing here resamples. Every function works on the array
it is given at that array's own resolution.
"""

import hashlib
import json
import os
import re
import statistics
import struct
import zlib

import numpy as np

#: Draw order of the legend; also the full set of values kind_of can return.
KINDS = ("positive", "censored", "negative", "outside", "artifact", "off_tissue")

#: Outline colour per kind (RGB). Positive and censored fills are magenta;
#: censored differs from positive only by its white outline.
COLOURS = {
    "positive": (255, 0, 255),
    "censored": (255, 255, 255),
    "negative": (0, 255, 255),
    "outside": (255, 255, 0),
    "artifact": (255, 128, 0),
    "off_tissue": (64, 128, 255),
}
#: Fill colour for the kinds that are filled, and the weight of that fill.
FILL_COLOURS = {"positive": (255, 0, 255), "censored": (255, 0, 255)}
FILL_ALPHA = 0.4
#: Outline of the ROI shape / disc itself.
SHAPE_COLOUR = (255, 255, 255)
#: The tissue edge: 2 px of green, drawn under the nuclei and the ROI line.
TISSUE_COLOUR = (0, 255, 0)
#: Bumped when what a picture draws changes, so every picture drawn before is
#: out of date at once (both fingerprints hash it). 2: the tissue edge.
DRAW_VERSION = 2

#: What a study can recolour or hide (cell_detection_renderings.style.<name> in
#: config), with the colour each has when it says nothing. The six nucleus
#: kinds, then the ROI line and the tissue edge. A positive nucleus is filled
#: and outlined in the positive colour; a censored one is filled in the
#: positive colour and outlined in the censored colour.
STYLE_NAMES = KINDS + ("roi", "tissue")
DEFAULT_STYLE = {"positive": "#ff00ff", "censored": "#ffffff", "negative": "#00ffff",
                 "outside": "#ffff00", "artifact": "#ff8000", "off_tissue": "#4080ff",
                 "roi": "#ffffff", "tissue": "#00ff00"}
#: The value that hides an element instead of colouring it.
HIDDEN_WORD = "off"
#: What apply_style hid. Hiding changes the picture only: every count, and the
#: strip's numbers, are the same whatever is shown.
HIDDEN = set()


def is_positive(median, censored, cut):
    """The positivity rule, the one 06a counts by: censored, or above the cut."""
    return bool(censored or median > cut)


def kind_of(row, cut):
    """Which KINDS a roi_nuclei.csv row is drawn as.

    `row` is a dict of strings; None means the nucleus lies outside the ROI.
    Artifact is checked before off_tissue, as 06a does, so a nucleus with both
    flags is drawn as artifact. With no cut (`cut is None`) no counted nucleus
    is called, censored ones included (06a gives such a section no n_positive),
    so every counted nucleus is drawn negative: not called.

    A counted, uncensored row whose marker_median is empty or not a number
    cannot be judged either; 06a would crash on float(""), so this raises a
    ValueError naming the scene and nucleus rather than guess. (Flagged rows
    and the no-cut case never read the median, so they are unaffected.)
    """
    if row is None:
        return "outside"
    if row.get("artifact") == "1":
        return "artifact"
    if row.get("off_tissue") == "1":
        return "off_tissue"
    if cut is None:
        return "negative"
    if row.get("censored") == "1":
        return "censored"
    try:
        median = float(row["marker_median"])
    except (KeyError, ValueError):
        where = ", ".join(f"{k}={row[k]}" for k in ("scene_uid", "roi_index", "label", "nucleus_id")
                          if k in row) or "no id in row"
        raise ValueError(f"marker_median is {row.get('marker_median')!r}, not a number "
                         f"({where})") from None
    if is_positive(median, False, cut):
        return "positive"
    return "negative"


# ---- the per-section cut ----------------------------------------------------
#
# 06a counts by it and 05c draws by it, so it is written once, here. The
# arithmetic is 06a's to the operation (spread first, then times k): a cut
# that differed in its last bit would call a nucleus sitting on it differently.

#: Fewest background nuclei a section needs for a cut; with fewer it has none.
CUT_MIN_NUCLEI = 5
#: The cut is this many spreads above the background median, unless the study
#: says otherwise in positivity.cut_k (see cut_k)...
CUT_K = 3.0
#: ...and a spread is the MAD scaled to a normal SD.
MAD_SCALE = 1.4826


def mad(xs):
    m = statistics.median(xs)
    return statistics.median([abs(x - m) for x in xs])


def background_stats(values):
    """(median, spread, n) of a section's background medians, or None when
    there are fewer than CUT_MIN_NUCLEI. spread = MAD * 1.4826."""
    if len(values) < CUT_MIN_NUCLEI:
        return None
    return statistics.median(values), mad(values) * MAD_SCALE, len(values)


def cut_k(config, marker):
    """The multiplier `marker`'s cut is formed at: positivity.cut_k[marker],
    else positivity.cut_k["*"], else CUT_K.

    ls_config validates the map (every value 1-10, keys a marker or "*"); a
    config with no `positivity` block - every study before the key - gets
    CUT_K, so its cuts are the ones it always had.
    """
    table = ((config or {}).get("positivity") or {}).get("cut_k") or {}
    if not isinstance(table, dict):
        return CUT_K
    for key in (marker, "*"):
        if key is not None and key in table:
            return float(table[key])
    return CUT_K


def section_cut(values, k=CUT_K):
    """median + k * 1.4826 * MAD of `values` (background_stats), or None.

    `k` is the marker's multiplier (cut_k); left out it is CUT_K, and the
    arithmetic is unchanged to the bit: spread first, then times k."""
    got = background_stats(values)
    if got is None:
        return None
    m, s, _ = got
    return m + k * s


def leave_one_disc_out(discs, k=CUT_K):
    """(false positives, nuclei) counted out of sample over one section's
    background discs for one marker, or None.

    `discs`: one entry per disc, each a list of (median, censored) pairs - a
    bare number is (number, False) - or None/empty for a disc with no kept
    nuclei. Each disc with CUT_MIN_NUCLEI usable (uncensored) values is left
    out in turn, the cut is formed at `k` from the usable values of every
    OTHER disc (section_cut), and the left-out disc's nuclei are counted
    against it by is_positive - a censored one is positive and still a
    nucleus. Needs two such discs. 06a's leave_one_disc_out and the reagent
    k check (ls_reagent_report.cut_check_rows) both count by this one rule.
    """
    pairs = [[(x, False) if not isinstance(x, (tuple, list)) else (x[0], bool(x[1]))
              for x in d] if d else [] for d in discs]
    usable = [[v for v, c in d if not c] for d in pairs]
    qual = [i for i, u in enumerate(usable) if len(u) >= CUT_MIN_NUCLEI]
    if len(qual) < 2:
        return None
    fp = n = 0
    for i in qual:
        cut = section_cut([v for j, u in enumerate(usable) if j != i
                           for v in u], k)
        fp += sum(1 for v, c in pairs[i] if is_positive(v, c, cut))
        n += len(pairs[i])
    return fp, n


def section_values(rows):
    """The values a section's cut is taken from, in row order: marker_median
    of each background-disc row that is not censored, not on an artifact and
    not off the tissue - 06a's reading of each flag ("1" is set; an absent
    off_tissue column is not)."""
    out = []
    for r in rows:
        if r.get("artifact") == "1" or r.get("off_tissue") == "1":
            continue
        if r.get("roi_kind") == "background" and r.get("censored") != "1":
            out.append(float(r["marker_median"]))
    return out


def reads_nucleus_shaped(value):
    """How a `nucleus_shaped` cell reads, INCLUDING when there is no cell.

    THE FIRST-STUDY COMPATIBILITY RULE, and it is the reason this is a function rather
    than `== "1"` inline. A roi_nuclei.csv written before 2026-09-08 has no
    such column, and every object in it came from the nuclear channel
    segmented by StarDist, because that was the only route 05c had. Its
    silence is therefore not "unknown" - it is True, and any other reading
    would withhold the Abercrombie correction from 961,233 rows that are
    nuclei. 05c backfills the column with exactly this reading when it resumes
    onto such a file.
    """
    if value is None or value == "":
        return True
    return str(value).strip().lower() not in ("0", "false", "no")


def own_channel(row):
    """Whether a roi_nuclei.csv row is a nucleus found on its marker's own
    channel - 06a's test for withholding the fraction positive."""
    return (bool(row.get("segmented_on")) and row["segmented_on"] == row.get("marker")
            and reads_nucleus_shaped(row.get("nucleus_shaped")))


def frac_positive(n_pos, n_nuc, cut, withheld):
    """06a's frac_positive: n_pos / n_nuc to 4 places, or "" with no cut, no
    nuclei, or a withheld denominator (`withheld` truthy)."""
    if cut is not None and n_nuc and not withheld:
        return round(n_pos / n_nuc, 4)
    return ""


def pct_of(frac):
    """A fraction as the % a picture prints (one decimal), "" for ""."""
    return round(float(frac) * 100, 1) if frac != "" else ""


def classify(ids, rows, cut):
    """(kinds, counts) of one box's labelled objects.

    `ids` are its label ids, `rows` {label id: roi_nuclei.csv row as strings}
    of the ones counted in the ROI (absent: outside the shape), `cut` the exact
    cut or None. counts has n_counted, n_positive ("" with no cut),
    n_outside, n_artifact, n_off_tissue and n_censored - censored is counted
    off the rows, not the kinds: with no cut a censored nucleus is drawn not
    called (negative), yet 06a still reports it in n_censored. kind_of's
    ValueError (a median that is not a number) propagates.
    """
    kinds = {}
    for lid in ids:
        kinds[lid] = kind_of(rows.get(lid), cut)
    n = {k: sum(1 for v in kinds.values() if v == k) for k in KINDS}
    n_cen = sum(1 for lid, k in kinds.items()
                if k in ("positive", "censored", "negative")
                and rows[lid].get("censored") == "1")
    return kinds, {"n_counted": n["positive"] + n["censored"] + n["negative"],
                   "n_positive": (n["positive"] + n["censored"]
                                  if cut is not None else ""),
                   "n_outside": n["outside"], "n_artifact": n["artifact"],
                   "n_off_tissue": n["off_tissue"], "n_censored": n_cen}


# ---- the overlay index, and the words on a crop -------------------------------

#: Columns of cell_detection_renderings/index.csv (06i's): one row per picture.
INDEX_KEYS = ["path", "marker", "animal", "slide", "scene_uid", "picture",
              "roi_index", "region", "n_counted", "n_positive", "pct_positive",
              "cut", "n_outside", "n_artifact", "n_off_tissue", "n_censored",
              "um_per_px", "outlines", "drawn_at", "fingerprint"]


def crop_lines(rec):
    """The strip's two text lines for a crop, from its index row."""
    kind = "background" if rec["picture"] == "background" else "roi"
    region = "" if rec["region"] == "__background__" else rec["region"]
    one = (f"{rec['marker']} | fish {rec['animal']} | slide {rec['slide']} | "
           f"scene {rec['scene_uid']} | ROI {int(rec['roi_index']):02d} {kind}"
           + (f" {region}" if region else ""))
    return [one, counts_line(rec)]


def counts_line(rec):
    """Counts, cut and exclusions of an index row: line 2 of a strip."""
    if rec["cut"] == "":
        counted = f"{rec['n_counted']} counted, no cut: too few background nuclei"
    else:
        pct = f"{rec['pct_positive']}%" if rec["pct_positive"] != "" else "n/a"
        counted = (f"{rec['n_counted']} counted, {rec['n_positive']} positive "
                   f"({pct}), cut {rec['cut']}")
    return (f"{counted} | not counted: {rec['n_outside']} outside ROI, "
            f"{rec['n_artifact']} artifact, {rec['n_off_tissue']} off tissue | "
            f"{rec['n_censored']} censored")


#: Box columns 05a appends for the ROI area check (05d). Nothing is drawn from
#: them, so they stay out of the picture fingerprints: a study measured before
#: the check keeps its crops and pictures after 05a writes them.
AREA_QC_BOX_FIELDS = ("plate_id", "side", "part", "roi_n", "plate_interpolated")


def box_signature(boxes):
    """Box rows as the picture fingerprints hash them: each row's sorted
    items, without AREA_QC_BOX_FIELDS. For a row without those columns this
    is exactly what was hashed before they existed."""
    return [sorted((k, v) for k, v in b.items() if k not in AREA_QC_BOX_FIELDS)
            for b in boxes]


def data_fingerprint(rows, exact_cut, boxes, geometry, npz_path, animal, slide,
                     tissue_path=None):
    """sha1 of what a section's crops are drawn from, as 05c knows it.

    Its roi_nuclei.csv rows (lists of the cells as the file holds them, in
    file order), its exact cut (None for none), its box rows, its geometry
    row, the bytes of its outline file, its fish and slide, DRAW_VERSION and
    the colours drawn in (style_signature) and the bytes of the tissue mask
    its edge is drawn from. 05c stamps the
    crops it draws with it; 06i computes it again from the files and keeps a
    05c crop only when the two agree. No word of 06a's tables is in it - 05c
    has none - so 06i checks those itself.
    """
    h = hashlib.sha1()
    for r in rows:
        h.update(("\x1f".join(r) + "\n").encode("utf-8"))
    h.update(b"\x1ecut\x1e" + repr(exact_cut).encode("utf-8"))
    h.update(b"\x1eboxes\x1e" + json.dumps(box_signature(boxes))
             .encode("utf-8"))
    h.update(b"\x1egeometry\x1e" + json.dumps(sorted((geometry or {}).items()))
             .encode("utf-8"))
    h.update(b"\x1eid\x1e" + json.dumps([animal, slide]).encode("utf-8"))
    h.update(b"\x1enpz\x1e")
    hash_file(h, npz_path)
    h.update(b"\x1edraw\x1e" + str(DRAW_VERSION).encode("utf-8"))
    h.update(b"\x1estyle\x1e" + style_signature().encode("utf-8"))
    h.update(b"\x1etissue\x1e")
    hash_file(h, tissue_path)
    return h.hexdigest()


def hash_file(h, path):
    """Feed the bytes of `path` to hashlib object `h`; nothing when there is
    no such file (or no path)."""
    if path and os.path.exists(path):
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)


def stretch(sample):
    """(p1, p99.8) of `sample`: the display range, as 05c's overlay uses."""
    lo, hi = np.percentile(sample, (1, 99.8))
    return float(lo), float(hi)


def grey(plane, lo, hi):
    """`plane` mapped lo->0, hi->255, clipped, as a uint8 HxW array.

    float32, worked in place: one temporary the size of `plane`, not three
    float64 ones - a whole-scene band is 1024 x 20,000 px. The crops and the
    scene picture both come through here, so they stay pixel-identical."""
    g = np.array(plane, np.float32)
    g -= np.float32(lo)
    g /= np.float32(max(hi - lo, 1e-6))
    np.clip(g, 0, 1, out=g)
    g *= np.float32(255)
    return g.astype(np.uint8)


def edges(labels):
    """1-px outline: labelled pixels with a 4-neighbour of a different label.

    Array shifts rather than skimage.find_boundaries, so the frozen build
    carries no extra import (same as 05c's write_overlay).
    """
    return _edge(labels) & (labels > 0)


def _edge(lab):
    edge = np.zeros(lab.shape, bool)
    edge[:-1, :] |= lab[:-1, :] != lab[1:, :]
    edge[1:, :] |= lab[1:, :] != lab[:-1, :]
    edge[:, :-1] |= lab[:, :-1] != lab[:, 1:]
    edge[:, 1:] |= lab[:, 1:] != lab[:, :-1]
    return edge


def paint(rgb, labels, kinds):
    """Draw nuclei onto `rgb` (HxWx3 uint8) in place: all fills, then outlines.

    `kinds` maps label id -> a KINDS value; labels not in it are left alone.
    Fills first so a neighbour's fill never covers another nucleus's outline.

    One lookup table (label id -> kind code, 0 = not drawn) is indexed with
    `labels` once, then each kind is painted in a single pass: at most
    len(KINDS) full-image operations however many nuclei there are. A mask per
    label would cost labels x H x W, minutes on a real crop.
    """
    paint_codes(rgb, kind_codes(labels, kinds), edges(labels))


def kind_codes(labels, kinds):
    """uint8 array shaped like `labels`: KINDS.index(kind) + 1 of each
    pixel's label, 0 where there is no label or it is not in `kinds`."""
    top = int(labels.max()) if labels.size else 0
    lut = np.zeros(top + 1, np.uint8)
    for lid, kind in kinds.items():
        if 0 < lid <= top:
            lut[lid] = KINDS.index(kind) + 1
    code = lut[np.clip(labels, 0, top)]
    code[labels <= 0] = 0
    return code


def paint_codes(rgb, code, edge):
    """paint's drawing step, given each pixel's kind code (kind_codes) and
    whether it is a nucleus outline (edges): every fill, then every outline,
    each pixel blended at most once. A caller compositing several label
    images (06i's whole-scene picture) builds one code map and paints once."""
    for i, kind in enumerate(KINDS, start=1):
        if kind in HIDDEN:
            continue
        fill = FILL_COLOURS.get(kind)
        m = code == i
        if fill is not None and m.any():
            mix = (1 - FILL_ALPHA) * rgb[m].astype(float) + FILL_ALPHA * np.array(fill, float)
            rgb[m] = np.rint(mix).astype(np.uint8)
    for i, kind in enumerate(KINDS, start=1):
        if kind not in HIDDEN:
            rgb[edge & (code == i)] = COLOURS[kind]


#: Rows of a shape mask evaluated at once (shape_mask_outline).
MASK_BLOCK_ROWS = 128


def shape_mask_outline(h, w, inside):
    """1-px outline of the ROI shape, as a bool (h, w) array.

    `inside(xs, ys)` gets float pixel indices (xs = column, ys = row; the
    index IS the pixel's coordinate, no +0.5) and returns a bool array. It is
    called on blocks of MASK_BLOCK_ROWS rows, with xs shaped (1, w) and ys
    (k, 1), so it must broadcast; each pixel's value is computed by the same
    operations as over full (h, w) grids, so the mask is bit-identical to
    that - without four full-size coordinate arrays, which cost most of the
    time on a 2000 x 2000 crop. The outline is the mask's own boundary
    pixels, by the same 4-neighbour rule as `edges`, so it lies inside the
    shape.
    """
    mask = np.zeros((h, w), bool)
    xs = np.arange(w, dtype=float)[None, :]
    for r0 in range(0, h, MASK_BLOCK_ROWS):
        r1 = min(r0 + MASK_BLOCK_ROWS, h)
        ys = np.arange(r0, r1, dtype=float)[:, None]
        mask[r0:r1] = np.broadcast_to(np.asarray(inside(xs, ys), bool), (r1 - r0, w))
    return _edge(mask) & mask



def tissue_edge(inside, x0, y0, h, w):
    """The tissue edge over an h x w picture whose top-left pixel is CZI
    (x0, y0), as a bool (h, w) array, or None when `inside` is None.

    `inside(xs, ys)` answers, for CZI pixel coordinates (broadcasting arrays),
    whether the point is on the tissue: it is the one thing that says where
    the tissue is (05c.tissue_inside). The mask is made one pixel wider on
    every side and its boundary taken on both sides (2 px), then cut back, so
    a picture's own border is never drawn as an edge and a crop and the scene
    picture draw the same pixels wherever they overlap."""
    if inside is None:
        return None
    mask = np.zeros((h + 2, w + 2), bool)
    xs = np.arange(x0 - 1, x0 + w + 1, dtype=float)[None, :]
    for r0 in range(0, h + 2, MASK_BLOCK_ROWS):
        r1 = min(r0 + MASK_BLOCK_ROWS, h + 2)
        ys = np.arange(y0 - 1 + r0, y0 - 1 + r1, dtype=float)[:, None]
        mask[r0:r1] = np.broadcast_to(np.asarray(inside(xs, ys), bool), (r1 - r0, w + 2))
    return _edge(mask)[1:-1, 1:-1]


def mask_inside(mask, rx, ry, k):
    """`inside` for tissue_edge from a mask in the overview frame: CZI (x, y)
    is looked up at the mask cell round((x - rx) / k), round((y - ry) / k),
    the lookup 05c.overview_hit flags `off_tissue` by, so the edge drawn is
    the edge nuclei were judged against. Off the mask is off the tissue."""
    m = np.asarray(mask, bool)

    def inside(xs, ys):
        ix = np.rint((np.asarray(xs, float) - rx) / k).astype(np.int64)
        iy = np.rint((np.asarray(ys, float) - ry) / k).astype(np.int64)
        ix, iy = np.broadcast_arrays(ix, iy)
        ok = (ix >= 0) & (ix < m.shape[1]) & (iy >= 0) & (iy < m.shape[0])
        out = np.zeros(ix.shape, bool)
        out[ok] = m[iy[ok], ix[ok]]
        return out
    return inside

LEGEND_LABELS = {
    "positive": "positive",
    "censored": "censored (clipped)",
    "negative": "negative",
    "outside": "outside ROI",
    "artifact": "artifact",
    "off_tissue": "off tissue",
}
#: Lines in the legend after the nucleus kinds: (label, colour).
LINE_LEGEND = (("ROI", SHAPE_COLOUR), ("tissue edge", TISSUE_COLOUR))
_LINE_NAME = {"ROI": "roi", "tissue edge": "tissue"}


def _rgb(text, name):
    t = str(text).strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", t):
        return tuple(int(t[i:i + 2], 16) for i in (1, 3, 5))
    raise ValueError(f"cell_detection_renderings.style.{name}: {text!r} is not a colour; "
                     f"use #rrggbb, or {HIDDEN_WORD!r} to hide it")


def style_of(cfg):
    """{name: "#rrggbb" or HIDDEN_WORD} for every STYLE_NAMES, from the
    study's cell_detection_renderings.style (missing or empty: the default).
    ValueError for a value that is neither."""
    got = (((cfg or {}).get("cell_detection_renderings") or {}).get("style") or {})
    out = {}
    for name in STYLE_NAMES:
        v = got.get(name)
        v = DEFAULT_STYLE[name] if v in (None, "") else str(v).strip().lower()
        if v != HIDDEN_WORD:
            _rgb(v, name)
        out[name] = v
    return out


def apply_style(cfg):
    """Set this module's colours and HIDDEN from the study's style (style_of),
    for every picture drawn after. 05c and 06i call it once at start, so their
    crops agree. Returns the style, which both fingerprints hash."""
    global SHAPE_COLOUR, TISSUE_COLOUR, LINE_LEGEND
    style = style_of(cfg)
    HIDDEN.clear()
    HIDDEN.update(n for n, v in style.items() if v == HIDDEN_WORD)

    def col(name):
        return _rgb(style[name] if style[name] != HIDDEN_WORD else DEFAULT_STYLE[name], name)
    for kind in KINDS:
        COLOURS[kind] = col(kind)
    FILL_COLOURS["positive"] = FILL_COLOURS["censored"] = col("positive")
    SHAPE_COLOUR, TISSUE_COLOUR = col("roi"), col("tissue")
    LINE_LEGEND = (("ROI", SHAPE_COLOUR), ("tissue edge", TISSUE_COLOUR))
    return style


def style_signature(style=None):
    """The current style as text, for the fingerprints: a picture drawn in
    other colours is out of date."""
    if style is None:
        style = {k: ("#%02x%02x%02x" % COLOURS[k]) if k not in HIDDEN else HIDDEN_WORD
                 for k in KINDS}
        style["roi"] = HIDDEN_WORD if "roi" in HIDDEN else "#%02x%02x%02x" % SHAPE_COLOUR
        style["tissue"] = (HIDDEN_WORD if "tissue" in HIDDEN
                           else "#%02x%02x%02x" % TISSUE_COLOUR)
    return json.dumps(style, sort_keys=True)


def overlay_dir(out_root, marker, animal):
    """Folder holding one animal's overlay pictures for one marker."""
    return os.path.join(out_root, "cell_detection_renderings", marker, animal)


def overlay_name(marker, uid, picture, roi_index=None, region=""):
    """File name of one overlay picture.

    `picture` is "scene", "roi" or "background"; roi_index numbers the ROI (or
    the background patch). Anything in the region that is not a letter, digit,
    dot or hyphen becomes "_" so the name is safe on every file system.
    """
    if picture == "scene":
        return f"{marker}_{uid}_scene.png"
    if picture == "background":
        return f"{marker}_{uid}_bg{int(roi_index):02d}.png"
    if picture != "roi":
        raise ValueError(f"unknown picture kind {picture!r}")
    safe = re.sub(r"[^A-Za-z0-9.\-]+", "_", region or "").strip("_")
    return f"{marker}_{uid}_roi{int(roi_index):02d}" + (f"_{safe}" if safe else "") + ".png"


def _wrap(font, text, width):
    """Split `text` into lines no wider than `width`, breaking at " | " first,
    then at spaces, then (a single over-long word) between characters."""
    def fits(t):
        return font.getlength(t) <= width

    def pack(pieces, sep):
        out, cur = [], ""
        for piece in pieces:
            trial = piece if not cur else cur + sep + piece
            if cur and not fits(trial):
                out.append(cur)
                cur = piece
            else:
                cur = trial
        if cur:
            out.append(cur)
        return out

    lines = []
    for chunk in pack(text.split(" | "), " | "):
        if fits(chunk):
            lines.append(chunk)
            continue
        for sub in pack(chunk.split(" "), " "):
            while not fits(sub) and len(sub) > 1:
                n = len(sub) - 1
                while n > 1 and not fits(sub[:n]):
                    n -= 1
                lines.append(sub[:n])
                sub = sub[n:]
            lines.append(sub)
    return lines or [""]


#: Bar lengths (um) tried, longest first, when the one asked for does not fit.
BAR_STEPS = (500, 200, 100, 50, 20, 10)


def bar_label(um, unit="\u00b5m"):
    return f"{um} {unit}"


def micro_unit(font):
    """"\u00b5m" when `font` has a glyph for the micro sign, else "um".
    Pillow's bundled default font has none: it drew "50 \u25a1m", an empty
    box, under every scale bar."""
    import numpy as np_
    try:
        mu, missing = font.getmask("\u00b5"), font.getmask("\uffff")
        same = (mu.size == missing.size
                and np_.array_equal(np_.asarray(mu), np_.asarray(missing)))
    except Exception:                       # noqa: BLE001 - a font that cannot say
        same = True
    return "um" if same else "\u00b5m"


def fit_bar(bar_um, um_px, room, label_width, gap=0, unit="\u00b5m"):
    """(um, px) of the scale bar to draw in `room` px, or None for no bar.

    bar_um when it and its label (`label_width(text)` px, `gap` px after the
    bar) fit; else the longest of BAR_STEPS under bar_um that does; else
    None. A bar is never shortened to fit: its length is always the length
    its label says."""
    for um in [bar_um] + [s for s in BAR_STEPS if s < bar_um]:
        px = max(1, round(um / um_px))
        if px + gap + label_width(bar_label(um, unit)) <= room:
            return um, px
    return None


def strip(width, lines, legend, um_px, bar_um, tissue=False):
    """Black strip with white text: `lines`, then optionally the colour legend,
    with the ROI line and, when `tissue`, the tissue edge,
    then a scale bar of bar_um micrometres - or, when that does not fit the
    width, the longest of BAR_STEPS that does, labelled with its own length;
    no bar when none fits (fit_bar). Returns uint8 RGB (h, width, 3).

    Lines wider than `width` are wrapped, never cut: later stages put long
    summaries here. PIL is imported here, not at module level, so importing
    ls_overlay (06a does) needs no Pillow.
    """
    from PIL import Image, ImageDraw, ImageFont
    size = max(14, width // 90)
    font = ImageFont.load_default(size=size)
    pad = size // 2
    row_h = int(size * 1.4)
    room = max(width - 2 * pad, 1)

    text_rows = [ln for raw in lines for ln in _wrap(font, str(raw), room)]
    sw = size  # swatch edge
    items = []  # (x, y-row, kind) legend entries, flowed onto rows
    legend_rows = 0
    if legend:
        x, legend_rows = 0, 1
        entries = [k for k in KINDS if k not in HIDDEN] + [
            label for label, _ in LINE_LEGEND
            if _LINE_NAME[label] not in HIDDEN and (tissue or label != "tissue edge")]
        for kind in entries:
            w = sw + pad // 2 + font.getlength(LEGEND_LABELS.get(kind, kind)) + size
            if x and x + w > room:
                x, legend_rows = 0, legend_rows + 1
            items.append((x, legend_rows - 1, kind))
            x += int(w)
    unit = micro_unit(font)
    bar = fit_bar(bar_um, um_px, room, font.getlength, gap=size, unit=unit)

    height = pad * 2 + row_h * (len(text_rows) + legend_rows + (1 if bar else 0))
    img = Image.new("RGB", (width, height), (0, 0, 0))
    d = ImageDraw.Draw(img)
    y = pad
    for ln in text_rows:
        d.text((pad, y), ln, font=font, fill=(255, 255, 255))
        y += row_h
    for x, r, kind in items:
        top = y + r * row_h + (row_h - sw) // 2
        x0 = pad + x
        if kind in COLOURS:
            d.rectangle([x0, top, x0 + sw - 1, top + sw - 1],
                        fill=FILL_COLOURS.get(kind), outline=COLOURS[kind])
        else:                               # a line: the ROI, the tissue edge
            colour = dict(LINE_LEGEND)[kind]
            mid = top + sw // 2
            d.rectangle([x0, mid - 1, x0 + sw - 1, mid], fill=colour)
        d.text((x0 + sw + pad // 2, y + r * row_h), LEGEND_LABELS.get(kind, kind),
               font=font, fill=(255, 255, 255))
    y += legend_rows * row_h
    if bar:
        um, bar_px = bar
        bar_t = 4
        by = y + (row_h - bar_t) // 2
        d.rectangle([pad, by, pad + bar_px - 1, by + bar_t - 1], fill=(255, 255, 255))
        d.text((pad + bar_px + size, y), bar_label(um, unit), font=font,
               fill=(255, 255, 255))
    return np.asarray(img, np.uint8).copy()


def crop_image(plane, labels, kinds, outline, lo, hi, lines, um_px, bar_um,
               tissue=None):
    """One crop as uint8 RGB: the marker in grey (lo..hi), the nuclei painted
    by kind, the shape `outline` in white, and the strip of `lines`, the
    legend and a bar_um bar stacked above - never over - the image. The image
    area is `plane`'s own shape: nothing resampled. 05c and 06i both draw
    every crop through here. `tissue` is the tissue edge (tissue_edge) or
    None: drawn first, so the nuclei and the ROI line lie on top of it."""
    rgb = np.repeat(grey(plane, lo, hi)[:, :, None], 3, axis=2)
    if "tissue" in HIDDEN:
        tissue = None
    if tissue is not None:
        rgb[tissue] = TISSUE_COLOUR
    paint(rgb, labels, kinds)
    if "roi" not in HIDDEN:
        rgb[outline] = SHAPE_COLOUR
    return np.vstack([strip(rgb.shape[1], lines, True, um_px, bar_um,
                            tissue=tissue is not None), rgb])


def save_png(path, image):
    """Write uint8 RGB `image` to `path` as PNG, atomically, making its folder.
    PIL and ls_io are imported here, as strip imports PIL: 06a imports this
    module and needs neither."""
    from PIL import Image
    import ls_io
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with ls_io.atomic_save(path) as tmp:
        Image.fromarray(image).save(tmp, format="PNG")


class PngRows:
    """Write an 8-bit RGB PNG a block of rows at a time.

    Overlays can be far larger than is comfortable to hold (a whole scene at
    native pixels), so rows are compressed as they arrive and IDAT chunks are
    flushed once ~1 MiB has built up. Output goes to `path + ".part"` and is
    renamed only on a complete close, so a crash never leaves a truncated PNG
    under the real name. Usable as a context manager: an exception inside the
    `with` removes the .part and propagates.
    """

    CHUNK = 1 << 20

    def __init__(self, path, width, height, um_px=None):
        self.path, self.width, self.height = path, int(width), int(height)
        self.rows = 0
        self._z = zlib.compressobj(6)
        self._buf = bytearray()
        self._part = path + ".part"
        self._f = open(self._part, "wb")
        self._f.write(b"\x89PNG\r\n\x1a\n")
        self._chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
        if um_px:
            # pHYs: the physical pixel size, in pixels per metre, so Fiji and
            # drawing programs read the picture's true scale. Optional: the
            # renderings of cell detection have always been written without.
            ppm = int(round(1e6 / float(um_px)))
            self._chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))

    def _chunk(self, tag, data):
        self._f.write(struct.pack(">I", len(data)) + tag + data
                      + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    def _flush(self, final=False):
        while len(self._buf) >= self.CHUNK or (final and self._buf):
            self._chunk(b"IDAT", bytes(self._buf[:self.CHUNK]))
            del self._buf[:self.CHUNK]

    def write(self, rows):
        a = np.asarray(rows)
        if a.dtype != np.uint8 or a.ndim != 3 or a.shape[1:] != (self.width, 3):
            raise ValueError(f"rows must be uint8 (k, {self.width}, 3), "
                             f"got {a.dtype} {a.shape}")
        if self.rows + a.shape[0] > self.height:
            raise ValueError(f"{self.rows + a.shape[0]} rows written, height is {self.height}")
        raw = np.zeros((a.shape[0], 1 + self.width * 3), np.uint8)  # filter byte 0
        raw[:, 1:] = a.reshape(a.shape[0], -1)
        self._buf += self._z.compress(raw.tobytes())
        self.rows += a.shape[0]
        self._flush()

    def abort(self):
        """Close and delete the .part without producing a PNG."""
        if not self._f.closed:
            self._f.close()
        if os.path.exists(self._part):
            os.remove(self._part)

    def close(self):
        """Finish the PNG and rename it into place. Any failure on the way
        (a full disk) closes the file, deletes the .part and re-raises; a
        second close, after success or failure, does nothing."""
        if self._f.closed:
            return
        if self.rows != self.height:
            got = self.rows
            self.abort()
            raise ValueError(f"{got} rows written, height is {self.height}")
        try:
            self._buf += self._z.flush()
            self._flush(final=True)
            self._chunk(b"IEND", b"")
            self._f.close()
            os.replace(self._part, self.path)
        except BaseException:
            self.abort()
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.abort()
            return False
        self.close()
        return False
