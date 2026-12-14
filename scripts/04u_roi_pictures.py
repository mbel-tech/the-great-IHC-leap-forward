"""Stage 4u - ROI pictures for articles. FAVOURITE SECTIONS ONLY.

Pictures of the sections marked as favourites (`f`) in the ROI curator, with
each ROI drawn as an outline, before any cell detection: for an article, a
poster or a talk. Nothing is counted and nothing measured changes.

FAVOURITES ONLY. A section not marked `f` in the newest curator export is not
drawn, and a picture of a section that is no longer a favourite is removed on
the next run. The first line of every run says so.

READS the newest complete ROI curator export (the lookup 04q and 04s use: the
output folder, the exports folder, the backup folder on this computer), its
tissue outlines (the curator's own, else 04r's automatic one, as 04s), and the
scans themselves.

THE GEOMETRY is 05a's, through 04s: `section_frame` rebuilds the canonical
grid -> CZI pixel map exactly as 05a places the ROIs for measuring, so an
outline is drawn where the ROI will be measured. 05a, 05c and 06a need not
have run.

THE PIXELS are the scan's own (pixel_size_um per pixel): the scene's whole
rectangle, read a band of rows at a time and written as it is read, lossless
PNG with the pixel size in the file (pHYs). Nothing resampled, nothing
blanked: a tile never scanned reads 0, black.

WRITES under <out_root>/roi_pictures/:

  <marker>/[<group>/]<animal>/<marker>_<uid>_section[_<channel>].png
  <marker>/[<group>/]<animal>/<marker>_<uid>_roi<NN>_<region>[_<channel>].png
  index.csv      one row per picture, with the display range used per channel
  .ranges/       per-section brightness histograms, so a rerun reads no scan
                 twice for them

What is drawn is Set up > ROI pictures for articles (`roi_pictures.*`):
channels and colour or grey, whole section and/or ROI close-ups, the strip
ABOVE the picture (name, plate, colour key, scale bar), the scale bar (in the
strip, else in the bottom-right corner), region labels, the tissue outline,
outline width, region colours, treatment folders.

BRIGHTNESS is one display range per channel shared by every favourite (the
counterstain over all of them, a marker over all of that marker's), so two
panels can be compared: the 1st and 99.8th percentile of every scan pixel
inside the favourites' tissue outlines (or, without an outline, every non-zero
pixel), unless the study gives 'low,high'. The range used is in index.csv.

TREATMENT FOLDERS (roi_pictures.by_group): the sampling sheet's chosen column,
joined as 06b joins it. This reads the group key before 06b, as the Shotgun
deck does: a declared exception to blinding that reaches folder names only.
Folders are the Shotgun letters (Group A, Group B...) unless real names are
ticked. An animal with no group goes in ungrouped/.

Not in the run order: Results > ROI pictures for articles.

Run:  python 04u_roi_pictures.py [--marker M] [--animal A] [--force]
"""

import argparse
import csv
import importlib.util
import os
import re
import sys
from collections import namedtuple

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import czi_read as CR  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_overlay as LO  # noqa: E402
import ls_roi_pictures as RP  # noqa: E402
import ls_atlas as AT  # noqa: E402
import ls_sampling as SAMPLING  # noqa: E402
import ls_split as SP  # noqa: E402


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S4 = _load("_s4_for_04u", "04s_export_outlines.py")
GEO, Q = S4.GEO, S4.Q

OUT_ROOT = CONFIG["out_root"]
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")
OUT_DIR = os.path.join(OUT_ROOT, "roi_pictures")
INDEX_CSV = os.path.join(OUT_DIR, "index.csv")
RANGES_DIR = os.path.join(OUT_DIR, ".ranges")
PX_UM = float(CONFIG["pixel_size_um"])
BAND_ROWS = 1024
#: The module pylibCZIrw's open_czi comes from; a test puts a stand-in here.
PYCZI = None
MAX_LISTED = 25

INDEX_KEYS = ["file", "marker", "animal", "group", "group_column", "group_names",
              "scene_uid", "slide", "scene",
              "plate_id", "picture", "roi_index", "region", "channels", "mode",
              "range_counterstain", "range_marker", "um_per_px", "width_px",
              "height_px", "fingerprint"]

Rect = namedtuple("Rect", "x y w h")
DR = IO.drive_module()


def per_section(fn, *, label):
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def is_stop(exc):
    return DR is not None and isinstance(exc, DR.Stopped)


# ---------------------------------------------------------------- inputs

def favourites(plates, marker=None, animal=None):
    """[plates row] of every favourite, one per section, in export order."""
    out, seen = [], set()
    for r in plates:
        uid = r.get("scene_uid")
        if not uid or uid in seen or (r.get("favorite") or "").strip() != "1":
            continue
        if marker and r.get("marker") != marker:
            continue
        if animal and r.get("animal") != animal:
            continue
        seen.add(uid)
        out.append(r)
    return out


def roi_rings(regions, uid, M, crossed=None):
    """[(roi_index, region, label, (N, 2) CZI px)] of the section's ROIs, as
    05a places them. Numbered as 05a/05c number the section's boxes (every
    shaped row, background discs included, 1-based), so roi<NN> here is the
    roi<NN> of the renderings of cell detection; the label is the region as
    measured (05a.measured_region: _left/_right when the export split the
    sides). Background discs are counted but not drawn. A crossed outline is
    refused, as 05a refuses it, and named in `crossed`."""
    out, n = [], 0
    for r in regions:
        if r.get("scene_uid") != uid:
            continue
        poly = GEO.parse_poly(r.get("sec_poly", ""))
        if poly is not None and GEO.ring_crosses(poly):
            if crossed is not None:
                crossed.append((uid, r.get("region", "")))
            continue
        sr = float(r.get("sec_r") or 0)
        if poly is not None:
            U, V = poly[:, 0], poly[:, 1]
        elif sr > 0:
            t = np.linspace(0, 2 * np.pi, 128, endpoint=False)
            U = float(r["sec_x"]) + sr * np.cos(t)
            V = float(r["sec_y"]) + sr * np.sin(t)
        else:
            continue
        n += 1
        if (r.get("roi_kind") or "roi") != "roi":
            continue
        X, Y = S4.to_czi(M, U, V)
        out.append((n, r.get("region") or "", GEO.measured_region(r),
                    np.column_stack([X, Y])))
    return out


def tissue_rings(outline, M):
    if not outline:
        return []
    out = []
    for ring in outline.get("rings") or []:
        X, Y = S4.to_czi(M, *S4.flat_pts(ring))
        if len(X) >= 3:
            out.append(np.column_stack([X, Y]))
    return out


def plane_indices(marker):
    """{"counterstain": plane, "marker": plane} for a marker's scans (05c's rule)."""
    acq = CONFIG.get("acquisition") or {}
    chans = CH.parse(acq.get("channels"))
    by = {c.name: c for c in chans}
    nuc = CH.nuclear(chans)
    ch = CONFIG.get("channels") or {}
    mk = by.get(marker)
    return {"counterstain": int(nuc.index) if nuc is not None and nuc.index is not None
            else int(ch.get("dapi_index", 0)),
            "marker": int(mk.index) if mk is not None and mk.index is not None
            else int(ch.get("marker_index", 1))}


def channel_colours(marker):
    nuc = CH.nuclear_colour(CONFIG)
    try:
        mk = CH.marker_colours(CONFIG).get(marker)
    except CH.ChannelError:
        mk = None
    return {"counterstain": tuple(nuc), "marker": tuple(mk) if mk else (1.0, 1.0, 1.0)}


def groups_for(animals, s):
    """({animal: folder name}, groups dealt) when the pictures are sorted by
    treatment, else ({}, 0). Prints why when the sheet cannot be used (every
    animal is then ungrouped).

    Blinded letters are dealt over EVERY group the sheet's column holds, not
    only the favourites' groups, with the study's own deal (`shotgun.labels`
    when the deck uses this column, else the fixed seeded deal Shotgun uses),
    so a group keeps its letter whichever sections are favourites."""
    if not s["by_group"]:
        return {}, 0
    column = s["group_column"]
    opts = ((CONFIG.get("project") or {}).get("stage_options") or {}).get("join_sampling")
    book = SAMPLING.workbook_path(CONFIG, opts)
    saved = dict(CONFIG.get("sampling") or {})
    saved["group_columns"] = [column]
    rep = SAMPLING.check(book, {a: 1 for a in animals}, saved)
    if rep.get("error"):
        print(f"treatment folders: the sampling sheet cannot be used, so every picture "
              f"goes in {RP.UNGROUPED}/. Check it in Set up > Slides > Match the sheet.")
        return {a: RP.UNGROUPED for a in animals}, 0
    by_animal = rep.get("by_animal") or {}
    if s["real_group_names"]:
        named = by_animal
        n = len(set(by_animal.values()))
    else:
        groups = set(by_animal.values())
        try:
            headers, rows = SAMPLING.table(book, saved.get("sheet") or None)
            ci = SAMPLING.column(headers, column)
            low = bool(saved.get("lowercase"))
            for r in rows if ci is not None else []:
                v = re.sub(r"\s+", " ", str(r.get(ci, "") or "")).strip()
                if v:
                    groups.add(v.lower() if low else v)
        except (SystemExit, Exception):                  # noqa: BLE001 - the join worked
            pass
        groups = sorted(groups)
        sg = CONFIG.get("shotgun") or {}
        kept = sg.get("labels") if sg.get("column") == column else None
        lab = SAMPLING.complete_labels(groups, kept,
                                       seed=SAMPLING.deal_seed(CONFIG, groups) or "-")
        named = {a: lab[g] for a, g in by_animal.items()}
        n = len(groups)
    return {a: RP.group_folder(named.get(a, "")) for a in animals}, n


# ---------------------------------------------------------------- brightness

def czi_path(name):
    return os.path.join(CONFIG["source_dir"], name)


def czi_stamp(name):
    try:
        st = os.stat(czi_path(name))
        return [name, st.st_size, int(st.st_mtime)]
    except OSError:
        return [name, None, None]


def fill_mask(rings, x0, y0, h, w):
    """bool (h, w): inside any tissue ring (even-odd), for a picture area whose
    top-left pixel is CZI (x0, y0). None when there are no rings."""
    if not rings:
        return None
    from PIL import Image, ImageDraw
    img = Image.new("1", (w, h), 0)
    d = ImageDraw.Draw(img)
    for ring in rings:
        pts = [(float(x - x0), float(y - y0)) for x, y in ring]
        if len(pts) >= 3:
            # XOR so a ring inside another is a hole, as the curator draws it.
            m = Image.new("1", (w, h), 0)
            ImageDraw.Draw(m).polygon(pts, fill=1)
            img = Image.fromarray(np.asarray(img) ^ np.asarray(m))
    return np.asarray(img, bool)


def section_histograms(job, chans):
    """{channel: histogram} of one section's scene, inside its tissue; cached
    in .ranges/ by what it is computed from."""
    key = RP.fingerprint("hist", job["stamp"], job["rect"], job["si"],
                         {c: job["planes"][c] for c in chans},
                         [r.round(2).tolist() for r in job["tissue"]])
    path = os.path.join(RANGES_DIR, f"{job['marker']}_{job['uid']}.npz")
    try:
        with np.load(path) as z:
            if str(z["key"]) == key and all(c in z.files for c in chans):
                return {c: z[c] for c in chans}
    except Exception:                        # noqa: BLE001 - a damaged cache file is redone
        pass
    rx, ry, rw, rh = job["rect"]

    def read():
        # Made here, not outside: a read redone after the drive dropped must
        # start again from zero, or the bands read twice count twice.
        hists = {c: np.zeros(65536, np.int64) for c in chans}
        with CR.open_czi(czi_path(job["czi"]), rw, pyczi=PYCZI) as doc:
            for r0 in range(0, rh, BAND_ROWS):
                n = min(BAND_ROWS, rh - r0)
                mask = fill_mask(job["tissue"], rx, ry + r0, n, rw)
                for c in chans:
                    plane = CR.read_plane(doc, Rect(rx, ry + r0, rw, n), job["planes"][c],
                                          scene=job["si"])
                    hists[c] += RP.histogram(plane, mask)
        return hists
    hists = per_section(read, label=f"{job['uid']} (brightness)")
    os.makedirs(RANGES_DIR, exist_ok=True)
    with IO.atomic_save(path) as tmp:
        with open(tmp, "wb") as fh:
            np.savez_compressed(fh, key=np.array(key), **hists)
    return hists


def shared_ranges(jobs, s, chans):
    """{(channel, marker or None): (lo, hi)}: the counterstain over every
    favourite, each marker over its own favourites; the study's fixed range
    where it gives one."""
    out = {}
    fixed = {c: RP.parse_range(s["range"].get(c)) for c in chans}
    pools = {}
    for job in jobs:
        need = [c for c in chans if fixed[c] is None]
        if not need:
            break
        try:
            hists = section_histograms(job, need)
        except Exception as exc:              # noqa: BLE001 - one section's read
            if is_stop(exc):
                raise
            job["error"] = f"could not be read for its brightness ({exc})"
            continue
        for c, h in hists.items():
            k = (c, None if c == "counterstain" else job["marker"])
            pools[k] = pools.get(k, 0) + h
    for job in jobs:
        for c in chans:
            k = (c, None if c == "counterstain" else job["marker"])
            if fixed[c] is not None:
                out[k] = fixed[c]
            elif k not in out:
                got = RP.range_from(pools[k]) if k in pools else None
                out[k] = got or (0.0, 1.0)
    return out


# ---------------------------------------------------------------- drawing

class Drawn:
    """What a picture draws over its pixels, in CZI coordinates."""

    def __init__(self, job, s, colours, focus=None, area=None):
        self.job, self.s = job, s
        self.half = max(0.5, s["line_um"] / PX_UM / 2.0)
        self.colours = colours
        self.tissue = job["tissue"] if s["tissue"] != RP.HIDDEN_WORD else []
        self.tissue_rgb = RP._rgb(s["tissue"], "tissue") if self.tissue else None
        self.rois = job["rois"]
        self.focus = focus
        self.tags = []
        if s["labels"]:
            size = max(14, int(round(RP.LABEL_UM / PX_UM)))
            gap = max(2, int(round(10 / PX_UM)))
            for idx, region, label, ring in self.rois:
                if focus is not None and idx != focus:
                    continue
                t, a = RP.label_tag(label, colours.get(region, (255, 255, 255)), size)
                x0, y0, _, y1 = RP.ring_bbox(ring)
                ty, tx = int(round(y0)) - gap - t.shape[0], int(round(x0))
                if area is not None and ty < area[1]:
                    ty = int(round(y1)) + gap          # no room above: below it
                if area is not None:
                    # Kept inside the picture: a close-up's margin can be
                    # narrower than the label is tall.
                    ax, ay, aw, ah = area
                    ty = min(max(ty, ay), ay + ah - t.shape[0])
                    tx = min(max(tx, ax), ax + aw - t.shape[1])
                self.tags.append((ty, tx, t, a))

    def key(self, x0, y0, w, h):
        """[(label, colour)] of the ROIs meeting the area, once per label."""
        seen, out = set(), []
        for _i, region, label, ring in self.rois:
            bx0, by0, bx1, by1 = RP.ring_bbox(ring)
            if bx1 < x0 or by1 < y0 or bx0 > x0 + w or by0 > y0 + h or label in seen:
                continue
            seen.add(label)
            out.append((label, self.colours.get(region, (255, 255, 255))))
        return out

    def paint(self, rgb, x0, y0):
        """Draw onto `rgb` (an area of the picture whose top-left pixel is CZI
        (x0, y0)): tissue outline, then ROI outlines, then labels."""
        h, w = rgb.shape[:2]
        if self.tissue:
            rgb[RP.thick_line_mask(self.tissue, x0, y0, h, w, self.half)] = self.tissue_rgb
        for _i, region, _label, ring in self.rois:
            m = RP.thick_line_mask([ring], x0, y0, h, w, self.half)
            rgb[m] = self.colours.get(region, (255, 255, 255))
        for ty, tx, t, a in self.tags:
            _paste(rgb, t, ty - y0, tx - x0, alpha=a)


def _paste(dst, patch, top, left, mask=False, alpha=None):
    """Copy `patch` into `dst` at (top, left), clipped to `dst`. With `mask`
    the patch is a 0/255 mask painted white; with `alpha` only its True
    pixels are copied."""
    h, w = dst.shape[:2]
    ph, pw = patch.shape[:2]
    r0, c0 = max(top, 0), max(left, 0)
    r1, c1 = min(top + ph, h), min(left + pw, w)
    if r0 >= r1 or c0 >= c1:
        return
    src = patch[r0 - top:r1 - top, c0 - left:c1 - left]
    if mask:
        dst[r0:r1, c0:c1][src > 0] = 255
    elif alpha is not None:
        sel = alpha[r0 - top:r1 - top, c0 - left:c1 - left]
        dst[r0:r1, c0:c1][sel] = src[sel]
    else:
        dst[r0:r1, c0:c1] = src


def blank_other_half(band, uid, rect, x0, y0):
    """Set to 0, in place, the pixels of `band` (an RGB area whose top-left is
    CZI (x0, y0)) lying in the other half of a scene cut in two (ls_split).
    A section that was never cut is left exactly as it is."""
    keep = SP.czi_band_mask(SP.load(OUT_ROOT), uid, rect, x0, y0,
                            band.shape[1], band.shape[0])
    if keep is not None:
        band[~keep] = 0


def write_picture(path, job, area, chans, ranges, colours_by_channel, drawn, s,
                  lines):
    """Read `area` (x, y, w, h CZI px) band by band, draw, write `path`.
    Returns (width, height) of the PNG."""
    ax, ay, aw, ah = area
    top = None
    if s["strip"]:
        top = RP.strip(aw, lines, drawn.key(ax, ay, aw, ah), PX_UM, s["scale_bar"],
                       tissue_colour=drawn.tissue_rgb)
    corner = None
    if s["scale_bar"] and not s["strip"]:
        # Labelled when it fits, else the bar alone; the margin shrinks before
        # the bar is ever cut, and a picture too small for any bar gets none.
        for labelled in ((True, False) if s["labels"] else (False,)):
            got = RP.bar_patch(PX_UM, aw, labelled=labelled)
            if got is None:
                break
            mask, _um = got
            margin = max(2, int(round(RP.BAR_MARGIN_UM / PX_UM)))
            margin = min(margin, (aw - mask.shape[1]) // 2, (ah - mask.shape[0]) // 2)
            if margin >= 0:
                corner = (ah - margin - mask.shape[0], aw - margin - mask.shape[1], mask)
                break
    height = ah + (top.shape[0] if top is not None else 0)
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def draw():
        with CR.open_czi(czi_path(job["czi"]), aw, pyczi=PYCZI) as doc, \
                LO.PngRows(path, aw, height, um_px=PX_UM) as png:
            if top is not None:
                png.write(top)
            for r0 in range(0, ah, BAND_ROWS):
                n = min(BAND_ROWS, ah - r0)
                greys = {}
                for c in chans:
                    plane = CR.read_plane(doc, Rect(ax, ay + r0, aw, n), job["planes"][c],
                                          scene=job["si"])
                    if plane.shape != (n, aw):
                        raise CR.ReadError(f"rows {r0}..{r0 + n} read {plane.shape}, "
                                           f"not {(n, aw)}")
                    lo, hi = ranges[(c, None if c == "counterstain" else job["marker"])]
                    greys[c] = RP.grey(plane, lo, hi)
                    del plane
                if len(chans) == 1 and s["mode"] == "grey":
                    band = np.repeat(greys[chans[0]][:, :, None], 3, axis=2)
                else:
                    band = RP.combine(greys, colours_by_channel)
                del greys
                blank_other_half(band, job["uid"], job["rect"], ax, ay + r0)
                drawn.paint(band, ax, ay + r0)
                if corner is not None:
                    _paste(band, corner[2], corner[0] - r0, corner[1], mask=True)
                png.write(band)
    per_section(draw, label=f"{job['uid']} (picture)")
    return aw, height


def closeup_area(ring, rect, margin_px):
    x0, y0, x1, y1 = RP.ring_bbox(ring)
    rx, ry, rw, rh = rect
    a = max(rx, int(np.floor(x0 - margin_px)))
    b = max(ry, int(np.floor(y0 - margin_px)))
    c = min(rx + rw, int(np.ceil(x1 + margin_px)))
    d = min(ry + rh, int(np.ceil(y1 + margin_px)))
    return (a, b, c - a, d - b) if c > a and d > b else None


def range_text(r):
    return "" if r is None else "%g,%g" % r


# ---------------------------------------------------------------- run

def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def old_index():
    try:
        return {r["file"]: r for r in read_csv(INDEX_CSV)}
    except (OSError, KeyError):
        return {}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reformat-dir", default=REFORMAT_DIR, help=argparse.SUPPRESS)
    ap.add_argument("--plates", help="roi_plates CSV (default: the newest export)")
    ap.add_argument("--landmarks", help="roi_landmarks CSV")
    ap.add_argument("--regions", help="roi_regions CSV")
    ap.add_argument("--marker", choices=CH.marker_names(CONFIG),
                    help="only this marker's favourites")
    ap.add_argument("--animal", help="only this animal's favourites")
    ap.add_argument("--force", action="store_true", help="redraw every picture")
    args = ap.parse_args(argv)

    try:
        s = RP.settings(CONFIG)
    except ValueError as exc:
        print(f"Set up > ROI pictures for articles: {exc}")
        return 2
    chans = RP.channels_on(s)
    print("ROI pictures for articles: FAVOURITE sections only (marked f in the ROI "
          "curator); every other section is skipped.")
    files = Q.resolve_inputs(args)
    plates = read_csv(files["plates"])
    regions = read_csv(files["regions"])
    every = favourites(plates)
    favs = favourites(plates, args.marker, args.animal)
    fav_uids = {r["scene_uid"] for r in every}
    narrowed = bool(args.marker or args.animal)
    print(f"{len(every)} favourite section(s) in {os.path.basename(files['plates'])}"
          + (f", {len(favs)} of them in this run (--marker/--animal)." if narrowed else "."))
    before = old_index()
    if not every:
        # Nothing is a favourite any more: what is here is of non-favourites.
        gone = remove_pictures(before, lambda row: True)
        if gone:
            IO.atomic_write_csv(INDEX_CSV, [], INDEX_KEYS)
            print(f"{gone} picture(s) of sections no longer favourites removed.")
        print("No favourite sections in the curator export. Mark sections with f in "
              "the ROI curator, export (Done: export), then run this again.")
        return 1
    if not favs:
        print("No favourite sections for that --marker / --animal.")
        return 1

    found = S4.outlines_for(files, plates)
    focus, man, index = GEO.frame_tables()
    rect_cache, skipped, jobs, crossed = {}, [], [], []
    in_run = {r["scene_uid"] for r in favs}
    # Every favourite is placed, not only this run's: the brightness range,
    # the region colours and the group letters are the study's, whichever
    # sections a run draws.
    for r in every:
        uid = r["scene_uid"]
        fr, why = GEO.section_frame(uid, focus, man, index, rect_cache)
        if fr is None:
            skipped.append((uid, why))
            continue
        marker = r.get("marker") or ""
        jobs.append({"uid": uid, "marker": marker, "animal": r.get("animal") or "",
                     "plate": r.get("plate_id") or "", "czi": fr["czi"], "si": int(fr["si"]),
                     "rect": tuple(int(v) for v in fr["rect"]), "M": fr["M"],
                     "rois": roi_rings(regions, uid, fr["M"], crossed if uid in in_run else None),
                     "tissue": tissue_rings(found.get(uid), fr["M"]),
                     "planes": plane_indices(marker), "stamp": czi_stamp(fr["czi"]),
                     "excluded": (r.get("excluded") or "").strip() == "1",
                     "in_run": uid in in_run})

    colours = RP.region_colours(RP.favourite_regions(plates, regions), s)
    folder_of, n_groups = groups_for(sorted({j["animal"] for j in jobs}), s)
    ranges = shared_ranges(jobs, s, chans)
    for c in chans:
        for k, v in sorted(ranges.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
            if k[0] == c:
                print("brightness %s%s: %s" % (c, f" ({k[1]})" if k[1] else "", range_text(v)))

    rows, n_new, n_same, not_drawn = [], 0, 0, []
    pictures = []           # (job, kind, roi idx, region, channels, area, focus)
    for job in jobs:
        if not job["in_run"]:
            continue
        if job.get("error"):
            not_drawn.append((job["uid"], job["error"]))
            continue
        sets = [chans] if s["mode"] == "colour" else [[c] for c in chans]
        for cs in sets:
            if s["whole_section"]:
                pictures.append((job, "section", None, "", cs, job["rect"], None))
            if s["roi_closeups"]:
                margin = s["closeup_margin_um"] / PX_UM
                for idx, region, label, ring in job["rois"]:
                    area = closeup_area(ring, job["rect"], margin)
                    if area is not None:
                        pictures.append((job, "roi", idx, label, cs, area, idx))

    style = {k: s[k] for k in ("mode", "strip", "scale_bar", "labels", "tissue", "line_um")}
    blinded = s["by_group"] and not s["real_group_names"]
    for job, kind, idx, label, cs, area, focus_idx in pictures:
        uid, marker = job["uid"], job["marker"]
        channel = cs[0] if s["mode"] == "grey" and len(chans) > 1 else ""
        if channel == "marker":
            channel = marker
        name = RP.picture_name(RP.safe(marker), RP.safe(uid), kind, idx, label, channel,
                               plate=job["plate"])
        group = folder_of.get(job["animal"], "") if s["by_group"] else ""
        parts = [RP.safe(marker) or "_"] + ([group] if group else []) + \
            [RP.safe(job["animal"]) or "_", name]
        rel = "/".join(parts)
        path = os.path.join(OUT_DIR, *parts)
        rng = {c: ranges[(c, None if c == "counterstain" else marker)] for c in cs}
        used = sorted({reg for _i, reg, _l, _r in job["rois"]})
        lines = [f"{uid} | animal {job['animal']} | {job['czi']} scene {job['si']}",
                 f"{AT.plate_label(job['plate']) or RP.plate_tag(job['plate'])} | {marker} | "
                 + " + ".join(marker if c == "marker" else "counterstain" for c in cs)
                 + (f" | {group}" if group else ""),
                 "favourite section" + (f" | ROI {idx} {label}" if kind == "roi" else "")]
        ccol = channel_colours(marker)
        fp = RP.fingerprint(style, rng, {r: RP.hex_of(colours[r]) for r in used},
                            {c: ccol[c] for c in cs},
                            job["stamp"], job["rect"], job["si"], np.round(job["M"], 6).tolist(),
                            [(i, reg, lab, r.round(2).tolist()) for i, reg, lab, r in job["rois"]],
                            [r.round(2).tolist() for r in job["tissue"]],
                            job["planes"], area, cs, lines, PX_UM)
        prev = before.get(rel)
        row = {"file": rel, "marker": marker, "animal": job["animal"], "group": group,
               "group_column": s["group_column"] if group else "",
               "group_names": ("blinded" if blinded else "real") if group else "",
               "scene_uid": uid, "slide": job["czi"], "scene": job["si"],
               "plate_id": job["plate"], "picture": kind,
               "roi_index": idx if idx is not None else "", "region": label,
               "channels": "+".join(cs), "mode": s["mode"],
               "range_counterstain": range_text(rng.get("counterstain")),
               "range_marker": range_text(rng.get("marker")),
               "um_per_px": PX_UM, "fingerprint": fp}
        if (not args.force and prev and prev.get("fingerprint") == fp
                and os.path.exists(path)):
            row["width_px"], row["height_px"] = prev.get("width_px", ""), prev.get("height_px", "")
            rows.append(row)
            n_same += 1
            continue
        drawn = Drawn(job, s, colours, focus=focus_idx, area=area)
        try:
            w, h = write_picture(path, job, area, cs, ranges, ccol, drawn, s, lines)
        except Exception as exc:              # noqa: BLE001 - one picture
            if is_stop(exc):
                raise
            not_drawn.append((uid, f"{name}: {exc}"))
            continue
        row["width_px"], row["height_px"] = w, h
        rows.append(row)
        n_new += 1
        print(f"  drew {rel} ({w} x {h} px)")

    # Removed: pictures of sections that are no longer favourites, and the old
    # pictures of a section this run drew afresh (a setting changed what it
    # writes). Kept: everything of a section outside this run's --marker /
    # --animal, or one that could not be placed or drawn this time.
    keep = {r["file"] for r in rows}
    held = {u for u, _ in skipped} | {u for u, _ in not_drawn}
    redrawn = {j["uid"] for j in jobs if j["in_run"]} - held

    def stale(row):
        uid = row.get("scene_uid")
        return uid not in fav_uids or uid in redrawn
    gone = remove_pictures({k: v for k, v in before.items() if k not in keep}, stale)
    os.makedirs(OUT_DIR, exist_ok=True)
    kept_rows = rows + [before[rel] for rel in before if rel not in keep
                        and os.path.isfile(os.path.join(OUT_DIR, *rel.split("/")))]
    IO.atomic_write_csv(INDEX_CSV, kept_rows, INDEX_KEYS)
    print(f"ROI pictures: {n_new} drawn, {n_same} already up to date, {gone} removed "
          f"-> {OUT_DIR}")
    for uid, why in skipped[:MAX_LISTED]:
        if uid in in_run:
            print(f"  not placed: {uid}: {why}")
    for uid, why in not_drawn[:MAX_LISTED]:
        print(f"  not drawn: {uid}: {why}")
    for uid, region in crossed[:MAX_LISTED]:
        print(f"  ROI not drawn: {uid}: {region}: its outline crosses itself (05a refuses "
              f"it too; redraw it in the ROI curator)")
    for j in jobs:
        if not j["in_run"]:
            continue
        if j["excluded"]:
            print(f"  note: {j['uid']} is a favourite but excluded from the analysis")
        elif not j["rois"]:
            print(f"  note: {j['uid']} has no ROIs: drawn without outlines")
        elif not any(r.get("scene_uid") == j["uid"] and r.get("roi_kind") == "background"
                     for r in regions):
            print(f"  note: {j['uid']} has no background disc, so it will not be measured")
    if s["by_group"]:
        loose = sorted({j["animal"] for j in jobs
                        if j["in_run"] and folder_of.get(j["animal"]) == RP.UNGROUPED})
        if loose:
            print(f"  no treatment group in the sheet, in {RP.UNGROUPED}/: {', '.join(loose)}")
    return 0


def remove_pictures(rows, which):
    """Delete the picture of every index row (rel path -> row) `which` says,
    only ever inside roi_pictures/. Returns how many were deleted."""
    root = os.path.realpath(OUT_DIR)
    gone = 0
    for rel, row in rows.items():
        if not which(row):
            continue
        p = os.path.realpath(os.path.join(OUT_DIR, *rel.split("/")))
        if not p.startswith(root + os.sep) or not p.lower().endswith(".png"):
            continue
        if os.path.isfile(p):
            os.remove(p)
            gone += 1
    return gone


if __name__ == "__main__":
    sys.exit(main())
