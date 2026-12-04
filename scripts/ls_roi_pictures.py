"""ROI pictures for articles (stage 04u): settings, colours and drawing.

The pieces of 04u that need no CZI and no study, so they can be tested on
their own: what the study's `roi_pictures.*` settings say, which colour each
region is, how the planes are combined, how an outline is rasterised a band of
rows at a time, the labels, the strip and the corner scale bar, the file names
and the treatment folders.

Native pixels only: nothing here resamples. Every function works on the array
it is given at that array's own resolution, and an outline is rasterised from
its geometry for exactly the rows asked for, so a picture drawn in bands is the
same picture drawn whole.

Read nothing at import (no config, no PIL): the app imports this for the Set up
card's region colours.
"""

import hashlib
import json
import re

import numpy as np

#: What a study can switch, with the value it has when its config says nothing.
#: Scale bar ON by default (the owner asked for that, 2026-12-04).
DEFAULTS = {
    "channels": {"counterstain": True, "marker": True},
    "mode": "colour",
    "whole_section": True,
    "roi_closeups": False,
    "strip": True,
    "scale_bar": True,
    "labels": True,
    "tissue": "#00ff00",
    "line_um": 3.0,
    "closeup_margin_um": 50.0,
    "range": {"counterstain": "", "marker": ""},
    "region_colours": {},
    "by_group": False,
    "group_column": "",
    "real_group_names": False,
}
MODES = ("colour", "grey")
HIDDEN_WORD = "off"
CHANNELS = ("counterstain", "marker")

#: Region colours when a study picks none: Okabe-Ito's colour-blind-safe set
#: without its black, then Paul Tol's bright set, so 13 regions get distinct
#: colours before any repeats. Dealt in sorted order of region name, so a
#: region has the same colour in every section and every run of a study.
PALETTE = ("#e69f00", "#56b4e9", "#009e73", "#f0e442", "#0072b2", "#d55e00",
           "#cc79a7", "#ffffff", "#ee6677", "#228833", "#ccbb44", "#66ccee",
           "#aa3377")

#: Text height of a region's label on the picture, in micrometres: big enough
#: to read on a whole section shrunk to a figure column.
LABEL_UM = 50.0
#: The corner scale bar's thickness and its margin from the edges, um.
BAR_THICK_UM = 15.0
BAR_MARGIN_UM = 100.0
#: Bumped when what a picture draws changes, so every picture is redrawn.
DRAW_VERSION = 2


# ---------------------------------------------------------------- settings

def _rgb(text, where):
    t = str(text).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", t):
        return tuple(int(t[i:i + 2], 16) for i in (1, 3, 5))
    raise ValueError(f"roi_pictures.{where}: {text!r} is not a colour; use #rrggbb")


def parse_range(text, where="range"):
    """None for "" / "auto", else (lo, hi) from "lo,hi" with hi > lo."""
    t = str(text or "").strip().lower()
    if t in ("", "auto"):
        return None
    parts = [p for p in re.split(r"[,;\s]+", t) if p]
    try:
        lo, hi = (float(p) for p in parts)
    except ValueError:
        raise ValueError(f"roi_pictures.{where}: {text!r} is not 'auto' or "
                         f"'low,high' (two numbers)") from None
    if not hi > lo:
        raise ValueError(f"roi_pictures.{where}: the high value must be above the low one")
    return lo, hi


def settings(cfg):
    """The study's roi_pictures block with every default filled in, checked.
    ValueError names the first setting that cannot be used."""
    got = (cfg or {}).get("roi_pictures") or {}
    out = json.loads(json.dumps(DEFAULTS))
    for k, v in got.items():
        if k.startswith("_") or k not in out:
            continue
        if isinstance(out[k], dict) and isinstance(v, dict):
            out[k].update({a: b for a, b in v.items() if not str(a).startswith("_")})
        elif v is not None:
            out[k] = v
    if out["mode"] not in MODES:
        raise ValueError(f"roi_pictures.mode: {out['mode']!r} is not one of {', '.join(MODES)}")
    for k in ("line_um", "closeup_margin_um"):
        try:
            out[k] = float(out[k])
        except (TypeError, ValueError):
            raise ValueError(f"roi_pictures.{k}: {out[k]!r} is not a number") from None
        if out[k] < (0.1 if k == "line_um" else 0):
            raise ValueError(f"roi_pictures.{k}: {out[k]} is too small")
    tissue = str(out["tissue"] or "").strip().lower()
    out["tissue"] = tissue or DEFAULTS["tissue"]
    if out["tissue"] != HIDDEN_WORD:
        _rgb(out["tissue"], "tissue")
    for ch in CHANNELS:
        out["channels"][ch] = bool(out["channels"].get(ch))
        parse_range(out["range"].get(ch), f"range.{ch}")
    if not any(out["channels"].values()):
        raise ValueError("roi_pictures.channels: tick at least one channel")
    for k in ("whole_section", "roi_closeups", "strip", "scale_bar", "labels",
              "by_group", "real_group_names"):
        out[k] = bool(out[k])
    if not (out["whole_section"] or out["roi_closeups"]):
        raise ValueError("roi_pictures: tick whole section, ROI close-ups or both")
    if not isinstance(out["region_colours"], dict):
        raise ValueError("roi_pictures.region_colours must be region -> #rrggbb")
    for r, c in out["region_colours"].items():
        _rgb(c, f"region_colours.{r}")
    out["group_column"] = str(out["group_column"] or "")
    if out["by_group"] and not out["group_column"]:
        raise ValueError("roi_pictures.group_column: choose the treatment column "
                         "the folders are split by")
    return out


def channels_on(s):
    """The ticked channels, in drawing order."""
    return [c for c in CHANNELS if s["channels"].get(c)]


def region_colours(regions, cfg_or_settings=None):
    """{region: (r, g, b)} for `regions`: the study's own choice where it made
    one, else the palette dealt in sorted order of every region named."""
    s = cfg_or_settings or {}
    chosen = s.get("region_colours")
    if chosen is None:
        chosen = ((s.get("roi_pictures") or {}).get("region_colours")) or {}
    names = sorted({r for r in regions if r})
    out = {}
    for i, r in enumerate(names):
        c = chosen.get(r)
        out[r] = _rgb(c, f"region_colours.{r}") if c else _rgb(PALETTE[i % len(PALETTE)], "palette")
    return out


def hex_of(rgb):
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb)


# ---------------------------------------------------------------- pixels

def grey(plane, lo, hi):
    """`plane` mapped lo->0, hi->255, clipped, uint8 (ls_overlay.grey's rule)."""
    g = np.array(plane, np.float32)
    g -= np.float32(lo)
    g /= np.float32(max(hi - lo, 1e-6))
    np.clip(g, 0, 1, out=g)
    g *= np.float32(255)
    return g.astype(np.uint8)


def combine(greys, colours):
    """RGB uint8 from {name: uint8 plane} each in colours[name] (r, g, b floats
    0..1), combined per plane with MAX as 04o's composite is, so a bright
    marker over the counterstain never clips into white."""
    first = next(iter(greys.values()))
    out = np.zeros(first.shape + (3,), np.uint8)
    for name, g in greys.items():
        col = colours[name]
        for k in range(3):
            if col[k] > 0:
                np.maximum(out[:, :, k], (g.astype(np.float32) * float(col[k]) + 0.5)
                           .astype(np.uint8), out=out[:, :, k])
    return out


def histogram(values, mask=None, bins=65536):
    """Counts of each integer value (0..bins-1) of `values` where `mask`, zeros
    left out: a tile never scanned reads 0 and is not tissue."""
    v = np.asarray(values)
    if mask is not None:
        v = v[np.asarray(mask, bool)]
    v = np.clip(np.rint(v.ravel()), 0, bins - 1).astype(np.int64)
    h = np.bincount(v, minlength=bins)[:bins]
    h[0] = 0
    return h


def range_from(hist, lo_pct=1.0, hi_pct=99.8):
    """(lo, hi) at the percentiles of a pooled histogram; None when empty."""
    h = np.asarray(hist, np.int64)
    n = int(h.sum())
    if n == 0:
        return None
    c = np.cumsum(h)
    lo = int(np.searchsorted(c, n * lo_pct / 100.0, side="left"))
    hi = int(np.searchsorted(c, n * hi_pct / 100.0, side="left"))
    return float(lo), float(max(hi, lo + 1))


# ---------------------------------------------------------------- outlines

def thick_line_mask(rings, x0, y0, h, w, half):
    """bool (h, w): pixels within `half` px of any edge of the closed `rings`
    (each an (N, 2) array of CZI x, y), for the picture area whose top-left
    pixel is CZI (x0, y0). Pixel (i, j) is the point (x0 + j, y0 + i): the
    pixel index is the coordinate, as 05c tests membership and 06i draws
    (ls_overlay.shape_mask_outline). Exact and independent of how the picture is
    cut into bands.

    Long edges are cut into pieces of at most PIECE_PX, so the work for each
    is a small box rather than the bounding box of a whole diagonal."""
    out = np.zeros((h, w), bool)
    for ring in rings:
        p = np.asarray(ring, float)
        if len(p) < 2:
            continue
        p = _split_long(p, PIECE_PX)
        q = np.roll(p, -1, axis=0)
        for (ax, ay), (bx, by) in zip(p, q):
            c0 = int(np.floor(min(ax, bx) - half - x0)) - 1
            c1 = int(np.ceil(max(ax, bx) + half - x0)) + 1
            r0 = int(np.floor(min(ay, by) - half - y0)) - 1
            r1 = int(np.ceil(max(ay, by) + half - y0)) + 1
            c0, c1, r0, r1 = max(c0, 0), min(c1, w), max(r0, 0), min(r1, h)
            if c0 >= c1 or r0 >= r1:
                continue
            xs = x0 + np.arange(c0, c1, dtype=float)
            ys = y0 + np.arange(r0, r1, dtype=float)
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            px = xs[None, :] - ax
            py = ys[:, None] - ay
            if L2 > 0:
                t = np.clip((px * dx + py * dy) / L2, 0, 1)
            else:
                t = np.zeros_like(px * py)
            ex, ey = px - t * dx, py - t * dy
            out[r0:r1, c0:c1] |= (ex * ex + ey * ey) <= half * half
    return out


#: Longest edge piece thick_line_mask works on at once, px.
PIECE_PX = 256


def _split_long(p, step):
    """The closed ring `p` with points added along any edge longer than
    `step`, so no edge is longer. The shape is unchanged."""
    out = []
    n = len(p)
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        out.append(a)
        k = int(np.ceil(np.hypot(*(b - a)) / step))
        for j in range(1, k):
            out.append(a + (b - a) * (j / k))
    return np.asarray(out, float)


def ring_bbox(ring):
    p = np.asarray(ring, float)
    return float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())


# ---------------------------------------------------------------- text

def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=int(size))
    except TypeError:                       # Pillow before 10.1
        return ImageFont.load_default()


def label_tag(text, colour, size):
    """A region label: `text` in `colour` with a thin black edge, as
    (rgb uint8 (h, w, 3), alpha bool (h, w)). Only the letters cover the
    picture: no box is drawn behind them."""
    from PIL import Image, ImageDraw
    font = _font(size)
    stroke = max(1, int(size) // 12)
    pad = stroke + 1
    w = int(font.getlength(text)) + 2 * pad
    h = int(size * 1.25) + 2 * pad
    img = Image.new("RGB", (max(w, 1), max(h, 1)), (0, 0, 0))
    alpha = Image.new("L", img.size, 0)
    ImageDraw.Draw(img).text((pad, pad), text, font=font, fill=tuple(colour),
                             stroke_width=stroke, stroke_fill=(0, 0, 0))
    ImageDraw.Draw(alpha).text((pad, pad), text, font=font, fill=255,
                               stroke_width=stroke, stroke_fill=255)
    return np.asarray(img, np.uint8).copy(), np.asarray(alpha) > 0


def micro_unit(font):
    import ls_overlay as LO
    return LO.micro_unit(font)


def bar_patch(um_px, width, labelled):
    """(alpha mask uint8 (h, w), um) of the corner scale bar for a picture
    `width` px wide: white bar, its length written beside it when `labelled`.
    None when no bar fits. Length from ls_scalebar (at most a fifth of the
    width), so it agrees with the scene pictures'."""
    import ls_scalebar as SB
    from PIL import Image, ImageDraw
    got = SB.length_for(um_px, width)
    if got is None:
        return None
    um, px = got
    thick = max(3, int(round(BAR_THICK_UM / um_px)))
    size = max(14, int(round(LABEL_UM / um_px)))
    font = _font(size)
    text = SB.label(um) if labelled else ""
    if text and micro_unit(font) == "um":
        text = text.replace("µm", "um")
    tw = int(font.getlength(text)) if text else 0
    gap = size // 2 if text else 0
    h = max(thick, int(size * 1.25) if text else thick)
    img = Image.new("L", (px + gap + tw, h), 0)
    d = ImageDraw.Draw(img)
    y = (h - thick) // 2
    d.rectangle([0, y, px - 1, y + thick - 1], fill=255)
    if text:
        d.text((px + gap, 0), text, font=font, fill=255)
    return np.asarray(img, np.uint8).copy(), um


def strip(width, lines, key, um_px, scale_bar, tissue_colour=None):
    """Black strip with white text stacked ABOVE a picture: `lines`, then the
    colour key (`key`: [(region, (r, g, b))], each a line swatch), the tissue
    outline's swatch when `tissue_colour`, then a scale bar when `scale_bar`.
    uint8 RGB (h, width, 3)."""
    import ls_overlay as LO
    from PIL import Image, ImageDraw
    size = max(14, width // 90)
    font = _font(size)
    pad = size // 2
    row_h = int(size * 1.4)
    room = max(width - 2 * pad, 1)
    text_rows = [ln for raw in lines for ln in LO._wrap(font, str(raw), room)]
    entries = list(key) + ([("tissue outline", tuple(tissue_colour))] if tissue_colour else [])
    items, x, rows = [], 0, 1 if entries else 0
    for name, col in entries:
        w = size + pad // 2 + font.getlength(name) + size
        if x and x + w > room:
            x, rows = 0, rows + 1
        items.append((x, rows - 1, name, col))
        x += int(w)
    unit = LO.micro_unit(font)
    bar = LO.fit_bar(500, um_px, room, font.getlength, gap=size, unit=unit) if scale_bar else None
    height = pad * 2 + row_h * (len(text_rows) + rows + (1 if bar else 0))
    img = Image.new("RGB", (width, height), (0, 0, 0))
    d = ImageDraw.Draw(img)
    y = pad
    for ln in text_rows:
        d.text((pad, y), ln, font=font, fill=(255, 255, 255))
        y += row_h
    for x, r, name, col in items:
        top = y + r * row_h + (row_h - size) // 2
        mid = top + size // 2
        d.rectangle([pad + x, mid - 2, pad + x + size - 1, mid + 1], fill=tuple(col))
        d.text((pad + x + size + pad // 2, y + r * row_h), name, font=font,
               fill=(255, 255, 255))
    y += rows * row_h
    if bar:
        um, px = bar
        by = y + (row_h - 4) // 2
        d.rectangle([pad, by, pad + px - 1, by + 3], fill=(255, 255, 255))
        d.text((pad + px + size, y), LO.bar_label(um, unit), font=font, fill=(255, 255, 255))
    return np.asarray(img, np.uint8).copy()


# ---------------------------------------------------------------- names

def safe(text):
    """A name safe on every file system: anything but letters, digits, dots and
    hyphens becomes "_"."""
    return re.sub(r"[^A-Za-z0-9.\-]+", "_", str(text or "")).strip("_")


def plate_tag(plate_id):
    """The plate the section was matched to in curation, as it goes in a file
    name ("plate_020"), or "noplate" for a section with none."""
    t = safe(plate_id)
    if not t:
        return "noplate"
    return t if t.lower().startswith("plate") else "plate_" + t


def picture_name(marker, uid, kind, roi_index=None, region="", channel="", plate=""):
    """`<marker>_<uid>_<plate>_section[_<channel>].png` or
    `<marker>_<uid>_<plate>_roi<NN>[_<region>][_<channel>].png`, where <plate>
    is the plate assigned in curation (plate_tag) - the owner asked for it in
    the name (2026-12-04)."""
    tail = ("_" + safe(channel)) if channel else ""
    head = f"{marker}_{uid}_{plate_tag(plate)}"
    if kind == "section":
        return f"{head}_section{tail}.png"
    if kind != "roi":
        raise ValueError(f"unknown picture kind {kind!r}")
    r = safe(region)
    return f"{head}_roi{int(roi_index):02d}" + (f"_{r}" if r else "") + tail + ".png"


UNGROUPED = "ungrouped"


def group_folder(name):
    return safe(name) or UNGROUPED


def fingerprint(*parts):
    """sha256 of the parts as JSON (sorted keys): what a picture is drawn from."""
    h = hashlib.sha256()
    h.update(json.dumps([DRAW_VERSION] + list(parts), sort_keys=True,
                        default=str).encode("utf-8"))
    return h.hexdigest()[:24]


# ---------------------------------------------------------------- the app's list

#: roi_plates / roi_landmarks / roi_regions with an optional _<stamp>, as 04q
#: names an export (04q.EXPORT_RE).
_EXPORT_RE = re.compile(r"^roi_(plates|landmarks|regions)"
                        r"(?:_(\d{2}\.\d{2}\.\d{4}_\d{2}\.\d{2}))?\.csv$")


def export_regions(places):
    """Sorted region names of the ROIs on favourite sections in the newest
    complete curator export among `places` (folders, each searched with its
    sub-folders as 04q does), for the Set up card's colour buttons. [] when
    there is none. Reads two CSVs; never raises."""
    import csv
    import os
    best, best_t = None, None
    for root in places:
        if not root or not os.path.isdir(root):
            continue
        try:
            folders = [root] + sorted(os.path.join(root, d) for d in os.listdir(root)
                                      if os.path.isdir(os.path.join(root, d)))
        except OSError:
            continue
        for folder in folders:
            sets = {}
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for n in names:
                m = _EXPORT_RE.match(n)
                if m:
                    sets.setdefault(m.group(2) or "", {})[m.group(1)] = os.path.join(folder, n)
            for files in sets.values():
                if len(files) < 3:
                    continue
                t = max(os.path.getmtime(p) for p in files.values())
                if best_t is None or t > best_t:
                    best, best_t = files, t
    if not best:
        return []
    try:
        with open(best["plates"], newline="", encoding="utf-8-sig") as fh:
            plates = list(csv.DictReader(fh))
        with open(best["regions"], newline="", encoding="utf-8-sig") as fh:
            regions = list(csv.DictReader(fh))
    except (OSError, csv.Error, UnicodeDecodeError):
        return []
    return favourite_regions(plates, regions)


def favourite_regions(plates, regions):
    """Sorted region names of the ROIs (not background discs) on the export's
    favourite sections. The one list region colours are dealt from, by 04u and
    by the Set up card alike, so a region's colour does not depend on which
    sections a run draws."""
    favs = {r.get("scene_uid") for r in plates if (r.get("favorite") or "").strip() == "1"}
    return sorted({r.get("region") or "" for r in regions
                   if r.get("scene_uid") in favs
                   and (r.get("roi_kind") or "roi") == "roi"} - {""})
