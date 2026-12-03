"""Stage 4o - colour composites of the curation sections, in the reformatted frame.

The ROI curator was showing `sections_AF568/*.png`: 256x256, greyscale, and
**DAPI**, because that is what `04a_reformat` runs on - the marker channel is a
sparse signal and a poor silhouette, so geometry is decided on the counterstain.
Those images are already cut and tilted; what they are not is the two-colour
picture the section is actually read as, and the marker channel - the thing being
quantified - is not in them at all.

This writes the same sections as RGB composites in the *same* frame: the
counterstain in its colour - blue unless `display.nuclear_colour` says
otherwise, and it is the geometry channel, exactly what the curator showed
before - plus ONE marker in its own, from `display.colours`.

One marker, because this stage builds one marker per run (`--marker`) into that
marker's own `sections*_rgb/`. Under the paired layout a composite is therefore
a marker and the counterstain, never two markers: the two markers are separate
physical sections and have separate directories. The set across two runs is
red-and-green; no single picture is. An earlier version of this docstring
listed both markers here, which is how a reader comes to believe otherwise.

The frame has to be identical or every landmark placed on it is placed on the
wrong picture, so the marker is not reformatted separately. It rides through
`reformat(companion=...)` as a passenger on the geometry channel's own rotation,
flip, crop, pad and resize - the same trick the artifact and censor masks already
use - and the blue channel of the output is the byte-for-byte image the curator
was showing. `--verify` checks exactly that rather than assuming it.

Only the sections in `roi_worklist.csv` are built by default, so that covers the
curation job rather than all 718 reformatted sections. `--all` builds the
marker's whole reformat index instead, and `--include-excluded` builds every
scanned section in `focus.csv` - including the 1,066 the pipeline threw out.

Those excluded sections are exactly why this reaches past the index. They have a
greyscale image (`04a --render-excluded` writes one so they can be LOOKED at in
Review mode) but no composite, so the review grid showed them in grey next to
colour neighbours - which reads as a rendering fault rather than as "this one
was excluded". Being in `sections_*_rgb/` still puts nothing into the analysis -
the index is what does that, and this does not touch it.

AN EXCLUDED SECTION IS BUILT UNMASKED, because that is what its greyscale is.
04a masks only under `--mask-artifacts`, and the excluded ones were rendered
before `04g --include-excluded` gave them artifact masks at all - so their
stored image has no masking in it, while every section in the index does.
Applying the mask here anyway made 848 of the 1,066 fail `--verify` against the
picture the grid actually shows: same frame, different pixels.

It is also the better picture to review. An excluded section is on screen so
somebody can decide whether to reinstate it, and a base image with the artifact
already painted black cannot answer that - the mask is a layer you switch on in
Review mode, and it has nothing to show if it has been baked in.

Thumbnails
----------

`--thumbs` writes a `RF.GRID`-sized copy of each composite into
`<sections>_rgb_thumb/`. The review grid draws a few hundred cells at 78px, and
a 768px composite is 448 KB against 21 KB for the greyscale it replaced - one
animal's grid went from 4.7 MB to 56.6 MB for pictures nobody sees at that size.
That is the same mistake the grid already made once with the 1632x1862
overviews, which left most cells blank behind `loading="lazy"` and looked broken
rather than slow.

A thumbnail is a DOWNSCALE OF THE COMPOSITE, never a re-render. Re-rendering
would put a second code path between the picture and the frame it was built in,
and the only thing that makes these safe to show next to landmark work is that
they are the same image, smaller.

Rendering from the CZI
----------------------

The route above starts from the 01 overview, and every step of it loses
something: the overview is 5.20 um/px against the scan's 0.65 (64x fewer
pixels), it is 8-bit through a frozen display range that clips the top 0.5% of
tissue, 04a squashes it SQUARE (anisotropically) and then resamples it three
times - into the working grid, through the rotation, onto the output grid - and
the result is shown at about 8 um per pixel.

`curation_render.source: czi` (the default) skips all of it. The frame is still
decided exactly as before - 04a's mask, angle and crop at WORK_SIZE, which is
what every stored landmark means - but the PIXELS are fetched from the CZI's
own 16-bit planes through the same grid -> slide map 05a uses to put ROIs back
on the slide, in one resampling, at `curation_render.um_per_px`. Binned by
block mean first where that is coarser than native, so a downsample cannot
alias. Tile field applied as 01 applies it, stretched by 04a's own rule
(median - 1 MAD up to median + 4 MAD) on the 16-bit values, with the top
raised where needed so no more than 0.1% of the tissue saturates (see
`stretch`).

Same frame, so the curator needs nothing new: it lifts landmarks placed on a
768 composite into the larger picture by the width ratio (`syncFrame`), and
every export is already divided back to the canonical 256 grid. And because
the picture is built FROM 05a's map, a point on it is where 05a will measure
(the 768 composite agreed with it to about 0.1 grid pixel).

What it does not undo: the scan's own JPEG-XR tile compression (fixed at
acquisition, see docs/guides/pipeline-guide.md), and the brightest 0.1% of tissue,
which the display range still saturates. Measurement never
saw any of this - 05c reads native pixels from the CZI.

Run:  python 04o_section_rgb.py
      python 04o_section_rgb.py --tier core
      python 04o_section_rgb.py --verify
      python 04o_section_rgb.py --thumbs --all --marker AF488
"""

import sys
import argparse
import contextlib
import csv
import importlib.util
import io
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image
from scipy import ndimage

_HERE = os.path.dirname(os.path.abspath(__file__))
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_channels as CH  # noqa: E402
import czi_read as CR  # noqa: E402
import ls_progress as PG  # noqa: E402
import ls_parallel as LPAR  # noqa: E402

# The markers this study measures, in declared order. ls_channels is the
# single source of that list; naming a fluorophore here would pin the stage
# to one study.
MARKERS = list(CH.marker_names(CONFIG))

_spec = importlib.util.spec_from_file_location("_rf", os.path.join(_HERE, "04a_reformat.py"))
RF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RF)

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(_HERE, "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)

# The one shared ls_drive (None when it cannot be loaded, and then this stage
# behaves as it did before it existed): a section render that fails because
# the USB drive went away waits for it and is redone, the CZI opened afresh.
DR = IO.drive_module()


def per_slide(fn, *, label):
    """Run one self-contained render, redoing it after a dropped drive - also
    when the drive went during it without the render failing (ls_drive's
    per_slide_settled)."""
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def wait_if_gone(label):
    """Wait while a watched folder is unreachable; 0.0 at once otherwise."""
    return DR.wait_if_gone(label) if DR is not None else 0.0

# 05a owns the map from the canonical grid back to the slide. It is borrowed,
# not restated: a second copy of six chained transforms is six chances for the
# picture and the measurement to disagree.
_geo = importlib.util.spec_from_file_location(
    "_geo", os.path.join(_HERE, "05a_roi_geometry.py"))
GEO = importlib.util.module_from_spec(_geo)
_geo.loader.exec_module(GEO)

OUT_ROOT = RF.OUT_ROOT
MANIFEST_CSV = os.path.join(OUT_ROOT, "manifest", "manifest_scenes.csv")
FIELD_DIR = os.path.join(OUT_ROOT, "qc", "flatfield")

_RENDER = CONFIG.get("curation_render") or {}
RENDER_SOURCE = _RENDER.get("source", "czi")
RENDER_UM_PX = float(_RENDER.get("um_per_px", 2.6))

# The tile field's fold, as 01_overviews applies it: tiles start on exact
# multiples of the pitch from the scene origin.
PITCH_PX = 1836
FIELD_DIVISOR = 12
REFORMAT_DIR = RF.REFORMAT_DIR
WORKLIST_CSV = os.path.join(REFORMAT_DIR, "roi_worklist.csv")
FOCUS_CSV = os.path.join(OUT_ROOT, "qc", "focus.csv")

# Marker -> the colour it is drawn in, and the counterstain's own colour.
# Positional by default - first marker shown red, second green, which is what
# this stage has always written - and named by `display.colours` when a study
# wants otherwise. ls_channels owns the rule, and the curator's Review pane
# reads the SAME function: naming a fluorophore or a plane index here is how
# the pane and the composites came to disagree about what colour a section is.
MARKER_COLOURS = CH.marker_colours(CONFIG)
NUCLEAR_COLOUR = CH.nuclear_colour(CONFIG)


def composite(marker_img, dapi_img, colour, nuclear=(0., 0., 1.)):
    """One marker in its own colour, over the counterstain in its own.

    Per plane the two contributions are combined with MAX, not sum. For a
    marker with no blue in it - which is every marker this pipeline has ever
    had - max(0, dapi) is dapi exactly, so the blue plane is still the
    byte-for-byte greyscale the geometry was decided on and --verify still
    means what it meant.

    Where they DO share a plane - a magenta marker is red plus blue, and blue
    is the counterstain - max keeps both readable and never clips. Sum was the
    alternative: it makes overlap brighter, the conventional way to read
    co-localisation, but it saturates to 255 and then a very bright marker and
    a marker-over-counterstain look identical. This picture exists so somebody
    can judge whether a section is measurable, so not clipping wins.

    Both images are uint8 and both coefficients are exact in binary for every
    colour in the table, so a plane whose coefficient is 1.0 comes back as the
    input array byte for byte. tests/test_composite.py pins that with
    np.array_equal against the plane assignment this replaced, because the
    constants probe cannot see pixels and 130 curated sections carry landmark
    coordinates placed on the composites already on disk.
    """
    marker_img, dapi_img = np.asarray(marker_img), np.asarray(dapi_img)
    rgb = np.zeros(marker_img.shape + (3,), np.uint8)
    # In strips of rows: the float64 copies of a whole 1.3 um/px picture are
    # most of a GB, and the arithmetic is per pixel, so strips change nothing.
    for r0 in range(0, marker_img.shape[0], STRIP_ROWS):
        mark = marker_img[r0:r0 + STRIP_ROWS].astype(np.float64)
        dapi = dapi_img[r0:r0 + STRIP_ROWS].astype(np.float64)
        for p in range(3):
            plane = np.maximum(colour[p] * mark, nuclear[p] * dapi)
            rgb[r0:r0 + STRIP_ROWS, :, p] = np.clip(np.rint(plane), 0, 255).astype(np.uint8)
    return rgb


def plane_indices(marker):
    """(nuclear plane, marker plane) in the CZI, resolved as 05c resolves them.

    The channel table when the study has one, `channels.dapi_index` and
    `channels.marker_index` when it does not - which is the paired LS study,
    and gives 0 and 1, the planes 01 drew the overviews from.
    """
    chans = CH.parse((CONFIG.get("acquisition") or {}).get("channels"))
    legacy = CONFIG.get("channels") or {}
    nuc = CH.nuclear(chans)
    n_idx = (int(nuc.index) if nuc is not None and nuc.index is not None
             else int(legacy.get("dapi_index", 0)))
    by_name = {c.name: c for c in chans}
    c = by_name.get(marker)
    m_idx = (int(c.index) if c is not None and c.index is not None
             else int(legacy.get("marker_index", 1)))
    return n_idx, m_idx


def czi_frame(rep, scene_rect, overview_um_px, native_um_px):
    """The 2x3 map canonical grid (u, v) -> absolute CZI pixel (x, y).

    Built exactly as 05a builds the matrix it writes to roi_geometry.csv, from
    the same `report` of the same 04a call, so the picture rendered through it
    and the boxes 05c measures are one geometry.
    """
    g2o = GEO.grid_to_overview(rep)
    scale = overview_um_px / native_um_px
    rx, ry = scene_rect[0], scene_rect[1]
    return GEO.affine_from(lambda u, v: (lambda p: (rx + p[0] * scale,
                                                    ry + p[1] * scale))(g2o(u, v)))


def render_side(M, native_um_px, out_um_px, grid=None):
    """Output edge in pixels, so that NO direction is sampled coarser than asked.

    The canonical frame is anisotropic - 04a squashes a rectangular overview
    square - so one grid step is a different length along its two axes. Sizing
    by the larger singular value puts `out_um_px` on the stretched axis and
    oversamples the other, rather than undersampling either.
    """
    grid = grid or RF.GRID
    s_max = float(np.linalg.svd(np.asarray(M, float)[:, :2], compute_uv=False)[0])
    return max(grid, int(np.ceil(grid * s_max * native_um_px / out_um_px)))


def output_grid(side, grid=None):
    """Canonical (u, v) of every output pixel centre, as two (side, side) arrays.

    The same pixel-centre convention as PIL's resize, which is what 05a's map
    assumes of the canonical grid: output pixel i is canonical (i + 0.5) * grid
    / side - 0.5. So this picture IS the canonical frame scaled by side/grid,
    which is the relation the curator's syncFrame and every export rely on.
    """
    grid = grid or RF.GRID
    t = (np.arange(side, dtype=np.float64) + 0.5) * grid / side - 0.5
    return np.meshgrid(t, t)


def bin_factor(native_um_px, out_um_px):
    """Whole native pixels averaged per sample: the anti-aliasing for a downsample."""
    return max(1, int(np.floor(out_um_px / native_um_px + 1e-9)))


#: Native rows fetched per read. The section is read in bands of this many rows
#: and each band block-averaged before the next is fetched, so the peak is one
#: band rather than the whole native section - which at 0.65 um/px is hundreds
#: of MB per plane before the reader's own buffers are counted.
READ_BAND_ROWS = 2048

#: The finest whole-section render 04o will make. Below this the picture is
#: one PNG of 10,000+ px a side: several GB to render, and more than a browser
#: holds comfortably as one image. Measurement never depends on it - 05c reads
#: native pixels whatever the curation picture is.
MIN_RENDER_UM_PX = 1.3


def read_region(read, bounds, scene_rect, b, band_rows=None):
    """The native rectangle covering `bounds` = (xmin, ymin, xmax, ymax),
    block-averaged b x b. Returns (array, x0, y0), or None when the bounds miss
    the scene.

    Read in bands of `band_rows` native rows, each averaged down before the
    next is read. The result is the same array a single read would give - a
    b x b block never straddles two bands - at a fraction of the peak memory.
    Kept as the scanner's uint16 when b == 1.
    """
    rx, ry, rw, rh = scene_rect
    xmin, ymin, xmax, ymax = bounds
    x0 = int(max(rx, np.floor(xmin) - b))
    y0 = int(max(ry, np.floor(ymin) - b))
    x1 = int(min(rx + rw, np.ceil(xmax) + b + 1))
    y1 = int(min(ry + rh, np.ceil(ymax) + b + 1))
    if x1 - x0 < b or y1 - y0 < b:
        return None
    w = (x1 - x0) // b * b
    h = (y1 - y0) // b * b
    step = max(b, (band_rows or READ_BAND_ROWS) // b * b)
    out = np.empty((h // b, w // b), np.uint16 if b == 1 else np.float32)
    for r0 in range(0, h, step):
        n = min(step, h - r0)
        raw = np.asarray(read(x0, y0 + r0, w, n))
        if b > 1:
            raw = raw.reshape(n // b, b, w // b, b).mean(axis=(1, 3), dtype=np.float32)
        out[r0 // b:(r0 + n) // b] = raw
        del raw
    return out, x0, y0


def sample_region(region, X, Y, scene_rect, b, field=None):
    """`region` (from read_region) sampled at absolute native (X, Y), float32.

    Bilinear on the block-averaged pixels - a single resampling of the
    scanner's values. Points outside the scene rectangle are 0, which is what
    01 writes for a corner that was never scanned.

    The tile field is divided out AFTER sampling, at each sample's own
    position in the tile fold. It is smooth across a 12 px field cell, so the
    order does not matter to the picture, and this way it costs one lookup per
    output pixel instead of a pass over the whole native rectangle.
    """
    rx, ry, rw, rh = scene_rect
    if region is None:
        return np.zeros(X.shape, np.float32)
    raw, x0, y0 = region
    # A block covers native [x0 + j*b, x0 + (j+1)*b); its centre, in the
    # pixel-centre coordinates X is in, is x0 + j*b + (b - 1)/2.
    cx = (X - x0 - (b - 1) / 2.0) / b
    cy = (Y - y0 - (b - 1) / 2.0) / b
    out = ndimage.map_coordinates(raw, [cy, cx], order=1, mode="nearest",
                                  output=np.float32)
    outside = (X < rx - 0.5) | (X > rx + rw - 0.5) | (Y < ry - 0.5) | (Y > ry + rh - 0.5)
    out[outside] = 0.0
    if field is not None:
        n = field.shape[0]
        fx = (np.round(((X - rx) % PITCH_PX) / FIELD_DIVISOR).astype(np.int64)) % n
        fy = (np.round(((Y - ry) % PITCH_PX) / FIELD_DIVISOR).astype(np.int64)) % n
        gain = field[fy, fx].astype(np.float32)
        ok = gain > 0.05
        out[ok] /= gain[ok]
        np.clip(out, 0, 65535, out=out)
    return out


def sample_plane(read, X, Y, scene_rect, b, field=None):
    """One CZI plane sampled at the absolute native coordinates (X, Y)."""
    region = read_region(read, (X.min(), Y.min(), X.max(), Y.max()), scene_rect, b)
    return sample_region(region, X, Y, scene_rect, b, field)


def work_mask(dapi_overview):
    """04a's tissue mask, in 04a's working frame, exactly as reformat() forms it."""
    img = Image.open(dapi_overview).convert("L")
    work = np.asarray(img.resize((RF.WORK_SIZE, RF.WORK_SIZE), Image.BILINEAR)).astype(np.float32)
    return RF.tissue_mask(work, False), img.size


def frame_masks(rep, U, V, wmask, artifact=None):
    """(tissue, artifact) on the output grid, both from 04a's own masks.

    The tissue mask is 04a's, so the picture is blanked where the 256 frame is
    and nowhere else; it is interpolated and cut at one half so its edge is not
    a staircase of WORK_SIZE cells. The artifact mask is 04g's, in the overview
    frame, read nearest - a mask is a decision, not a signal to smooth.
    """
    g2o = GEO.grid_to_overview(rep)
    px, py = g2o(U, V)
    ws = float(rep["work_size"])
    wx = (px + 0.5) * ws / rep["src_w"] - 0.5
    wy = (py + 0.5) * ws / rep["src_h"] - 0.5
    tissue = ndimage.map_coordinates(wmask.astype(np.float32), [wy, wx],
                                     order=1, mode="constant", cval=0.0) > 0.5
    art = None
    if artifact is not None:
        ah, aw = artifact.shape
        ax = (px + 0.5) * aw / rep["src_w"] - 0.5
        ay = (py + 0.5) * ah / rep["src_h"] - 0.5
        art = ndimage.map_coordinates(artifact.astype(np.uint8), [ay, ax],
                                      order=0, mode="constant", cval=0) > 0
    return tissue, art


#: The top of the display range is never below this percentile of in-tissue
#: pixels, so no more than this fraction of the tissue saturates.
STRETCH_TOP_PCT = 99.9
#: At most this many in-tissue pixels go into the statistics (an even stride).
STRETCH_SAMPLE = 4_000_000
#: Where the tissue median sits on the display, 0..1 - where 04a's own rule
#: (median - 1 MAD to median + 4 MAD) puts it.
STRETCH_MEDIAN_AT = 0.2
#: The strongest mid-tone lift allowed, so a section that is almost all
#: background cannot be blown up into noise.
STRETCH_GAMMA_MIN = 0.3


def display_gamma(median_at):
    """The exponent that moves a tissue median at `median_at` (0..1, after the
    linear stretch) to STRETCH_MEDIAN_AT. 1.0 when it is already there or above:
    the curve only ever lifts mid-tones, never darkens them."""
    if not 0.0 < median_at < STRETCH_MEDIAN_AT:
        return 1.0
    g = np.log(STRETCH_MEDIAN_AT) / np.log(median_at)
    return float(min(1.0, max(STRETCH_GAMMA_MIN, g)))


def stretch(values, tissue, art=None):
    """In-tissue display range, to uint8, IN PLACE on `values` (float32).

    The bottom is 04a's: median - 1 MAD of in-tissue, non-artifact pixels. The
    top is 04a's median + 4 MAD OR the 99.9th percentile, whichever is higher.

    04a's top alone was tuned on 8-bit pictures at about 8 um per pixel, where
    a nucleus is averaged with the neuropil around it. Rendered at 2.6 um on
    real sections it saturated 16-23% of the in-tissue DAPI - every nucleus a
    flat disc - and filled bright marker regions solid. Saturation is detail
    lost, so the top is lifted until at most 0.1% of the tissue reaches it.
    Where 04a's top already saturates less than that (the 768 route did), it is
    kept, so a picture is never dimmer than it needs to be.

    Lifting the top alone made the pictures dark: a few very bright objects
    (debris, a vessel, a bright cell) set the 99.9th percentile, and ordinary
    tissue landed in the bottom tenth - mean in-tissue brightness 17-18 of 255
    on the real LS sections against 59-81 on the old composites. So the
    mid-tones are lifted back with a gamma chosen to put the tissue median
    where 04a's rule puts it, a fifth of the way up (med - 1 MAD to med + 4 MAD
    places the median at exactly 1/5). Nothing is clipped to do it: the curve
    is monotonic and keeps the top, so every bright nucleus keeps its texture,
    and where 04a's own top was already high enough the gamma is exactly 1 and
    the picture is 04a's.
    """
    keep = tissue if art is None else (tissue & ~art)
    inside = values[keep]
    if inside.size > STRETCH_SAMPLE:
        inside = inside[:: inside.size // STRETCH_SAMPLE + 1]
    if inside.size > 50:
        med = float(np.median(inside))
        mad = float(np.median(np.abs(inside - med))) * 1.4826
        if mad <= 0:
            mad = max(float(inside.std()), 1.0)
        lo = med - mad
        hi = max(med + 4.0 * mad, float(np.percentile(inside, STRETCH_TOP_PCT)))
        med_at = (med - lo) / max(hi - lo, 1e-6)
    else:
        lo, hi = float(values.min()), float(values.max())
        med_at = STRETCH_MEDIAN_AT
    del inside
    span = max(hi - lo, 1e-6)
    values -= lo
    values *= 1.0 / span
    np.clip(values, 0, 1, out=values)
    g = display_gamma(med_at)
    if g != 1.0:
        np.power(values, g, out=values)
    values *= 255.0
    np.rint(values, out=values)
    out = values.astype(np.uint8)
    out[~tissue] = 0
    if art is not None:
        out[art] = 0
    return out


#: Output rows sampled per pass. Bounds the coordinate arrays, which are
#: float64 and would otherwise be four times the size of the picture.
STRIP_ROWS = 512


class _Now:
    """A read already done, in the shape of a Future (careful renders)."""

    def __init__(self, fn, *a):
        self._value = fn(*a)

    def result(self):
        return self._value

    def cancel(self):
        return False


def render_from_czi(read_dapi, read_mark, rep, scene_rect, overview_um_px,
                    native_um_px, out_um_px, wmask, artifact=None,
                    dapi_field=None, mark_field=None, parallel=True,
                    keep_raw=False):
    """(dapi8, mark8) for one section on the canonical frame at `out_um_px`.

    `keep_raw=True` adds a third item: the counterstain as sampled (tile field
    applied, float32, NOT display-stretched), the same size as dapi8. 04r
    traces the tissue outline on it - the 8-bit composite cannot give the
    counterstain back when a marker is drawn in a colour with blue in it.

    One plane at a time, read in bands of native rows and sampled in strips of
    output rows, so the peak is one band plus one float32 picture at the
    output resolution - never the whole native section at once.

    `parallel=False` reads the two planes one after the other on this thread:
    the same pixels, for a section whose fast render took its worker down.
    """
    M = czi_frame(rep, scene_rect, overview_um_px, native_um_px)
    side = render_side(M, native_um_px, out_um_px)
    b = bin_factor(native_um_px, out_um_px)
    t = (np.arange(side, dtype=np.float64) + 0.5) * RF.GRID / side - 0.5
    # The output square's corners bound everything it maps to (affine).
    cu = np.array([t[0], t[-1], t[0], t[-1]])
    cv = np.array([t[0], t[0], t[-1], t[-1]])
    CX, CY = GEO.apply_affine(M, cu, cv)
    bounds = (CX.min(), CY.min(), CX.max(), CY.max())

    tissue = np.zeros((side, side), bool)
    art = np.zeros((side, side), bool) if artifact is not None else None
    for r0 in range(0, side, STRIP_ROWS):
        U, V = np.meshgrid(t, t[r0:r0 + STRIP_ROWS])
        ts, ar = frame_masks(rep, U, V, wmask, artifact)
        tissue[r0:r0 + STRIP_ROWS] = ts
        if art is not None:
            art[r0:r0 + STRIP_ROWS] = ar

    # The marker's native pixels are read on a second thread while the
    # counterstain's are read and sampled here - libCZI decodes without the
    # GIL, so the two use two cores. Each plane is still read and sampled
    # exactly as before; only when its read happens has changed.
    if not parallel:
        return _sample_planes(read_dapi, _Now(read_region, read_mark, bounds, scene_rect, b),
                              bounds, scene_rect, b, M, t, side, tissue, art,
                              dapi_field, mark_field, keep_raw)
    with ThreadPoolExecutor(1) as ex:
        pending = ex.submit(read_region, read_mark, bounds, scene_rect, b)
        try:
            return _sample_planes(read_dapi, pending, bounds, scene_rect, b, M, t,
                                  side, tissue, art, dapi_field, mark_field, keep_raw)
        finally:
            pending.cancel()


def _sample_planes(read_dapi, pending, bounds, scene_rect, b, M, t, side, tissue,
                   art, dapi_field, mark_field, keep_raw=False):
    planes = []
    raw = None
    for which, field in (("dapi", dapi_field), ("mark", mark_field)):
        region = (read_region(read_dapi, bounds, scene_rect, b) if which == "dapi"
                  else pending.result())
        vals = np.zeros((side, side), np.float32)
        for r0 in range(0, side, STRIP_ROWS):
            U, V = np.meshgrid(t, t[r0:r0 + STRIP_ROWS])
            X, Y = GEO.apply_affine(M, U, V)
            vals[r0:r0 + STRIP_ROWS] = sample_region(region, X, Y, scene_rect, b, field)
        del region
        if keep_raw and which == "dapi":
            raw = vals.copy()            # stretch() works in place
        planes.append(stretch(vals, tissue, art))
        del vals
    if keep_raw:
        return planes[0], planes[1], raw
    return planes[0], planes[1]


def worklist_uid_column(marker, fields):
    """Which `roi_worklist.csv` column carries this marker's scene uid.

    The worklist is keyed on the pass being quantified, and reaches the other
    pass only through the pairing - so one marker reads the row's own uid and
    the other reads the partner's. Which is which was `args.marker == "AF488"`,
    a literal that was true for exactly one study; every marker of any other
    study took the `else` branch and both passes were built from the SAME uids,
    silently.

    `RF.DEFAULT_MARKER` is the comparison, not `MARKERS[1]` spelled out here:
    the partner column belongs to whichever pass owns the unsuffixed outputs,
    and 04a is where that is decided.

    NOT `RF.marker_paths(marker)["uid_col"]`, which the plan for this change
    suggested. That table names 04a's OVERRIDE columns - `perk_scene_uid` for
    the non-default marker, `scene_uid` for the default - and this file's
    columns are `scene_uid` and `partner_scene_uid`. Taking the name from
    there would ask a header that has never had a `perk_scene_uid` column for
    one, which `pick_column` would refuse, and would hand the DEFAULT marker
    `scene_uid`, which is the other pass's section.

    `pick_column`, not a literal and not `.get()`: 04n renamed this column from
    `pcna_scene_uid` to `partner_scene_uid`, so a worklist under either
    spelling has to keep working, and a `.get()` on the wrong one yields an
    empty uid list and a run that builds no composites at all without saying so.
    """
    if marker == RF.DEFAULT_MARKER:
        return IO.pick_column(fields, "partner_scene_uid", "pcna_scene_uid",
                              what=os.path.basename(WORKLIST_CSV))
    return "scene_uid"


def counterstain_dir(rgb_dir):
    """Where the 16-bit counterstain renders go: `<rgb_dir>_nuc`."""
    return rgb_dir + "_nuc"


def save_counterstain(raw, rgb_dir, uid):
    """The counterstain as sampled from the CZI, uint16, same size as the
    composite - never stretched, so nothing above the display range is lost."""
    d = counterstain_dir(rgb_dir)
    os.makedirs(d, exist_ok=True)
    arr = np.clip(np.rint(np.asarray(raw, np.float64)), 0, 65535).astype(np.uint16)
    IO.save_image(Image.fromarray(arr), os.path.join(d, uid + ".png"))


def write_thumbs(rgb_dir, size=RF.GRID, force=False, fill=False):
    """Downscale every composite in `rgb_dir` into `<rgb_dir>_thumb`.

    Reads the composites rather than rebuilding from the overviews: a thumbnail
    that went through its own render could differ from the picture the landmarks
    were placed on, and the whole point is that it cannot.

    LANCZOS because this is a 3:1 reduction of a sparse fluorescent signal -
    nearest or bilinear drop isolated positive nuclei entirely, which is exactly
    the thing the grid is being scanned for.
    """
    out_dir = rgb_dir + "_thumb"
    os.makedirs(out_dir, exist_ok=True)
    made = existing = failed = 0
    for name in sorted(os.listdir(rgb_dir)):
        if not name.endswith(".png"):
            continue
        dst = os.path.join(out_dir, name)
        if os.path.exists(dst) and not force:
            existing += 1
            continue
        try:
            with Image.open(os.path.join(rgb_dir, name)) as im, IO.atomic_save(dst) as tmp:
                im.convert("RGB").resize((size, size), Image.LANCZOS).save(tmp, format="PNG")
            made += 1
        except OSError:
            failed += 1
    if fill:
        # The pass after a build: each composite built above already shrank its
        # own thumbnail, so "N already there, left alone" read as if this run's
        # thumbnails had been skipped. They are current; only gaps are filled.
        print(f"thumbnails ({size}px) in {out_dir}: {existing} up to date"
              + (f", {made} missing one(s) written" if made else ""))
    else:
        print(f"wrote {made} thumbnails ({size}px) to {out_dir}")
    if existing and not fill:
        print(f"  {existing} already there, left alone (--force rebuilds them)")
    if failed:
        print(f"  {failed} could not be read")
    return made, existing, failed


class CziUnavailable(Exception):
    """This section cannot be rendered from its CZI; the reason says why."""


def load_artifact_native(uid):
    """04g's mask at its own size - the overview frame - or None.

    None too when the study has masking switched off (ls_steps): a mask left
    on the drive from before the switch must not reach the curator picture,
    as RF.load_artifact passes it by for the analysis pictures."""
    p = os.path.join(OUT_ROOT, "artifacts", uid + "_artifact.png")
    if not RF.step_on("mask_artifacts") or not os.path.exists(p):
        return None
    return np.asarray(Image.open(p).convert("L")) > 0


def save_thumb(pic, rgb_dir, uid, size):
    """Write one composite's thumbnail from the composite itself, if that
    marker has thumbnails.

    A thumbnail is a downscale of the composite (see write_thumbs), so one
    left from the old composite would be a picture of a different render. It
    is written before the composite (see build_one), from the picture in
    memory rather than read back from disk.
    """
    tdir = rgb_dir + "_thumb"
    if not os.path.isdir(tdir):
        return
    IO.save_image(pic.convert("RGB").resize((size, size), Image.LANCZOS),
                  os.path.join(tdir, uid + ".png"))


class CziSource:
    """Everything a CZI render needs that is per study, plus the open file."""

    def __init__(self, marker):
        try:
            from pylibCZIrw import czi as pyczi     # noqa: F401
        except ImportError:
            raise SystemExit(
                "rendering from the CZI needs pylibCZIrw, which this Python does "
                "not have - run this stage with work/czienv (the interpreter 01 "
                "runs on), or pass --source overview for the old 8-bit route.")
        self._pyczi = pyczi
        self.n_idx, self.m_idx = plane_indices(marker)
        with open(MANIFEST_CSV, newline="", encoding="utf-8") as fh:
            self.man = {r["scene_uid"]: r for r in csv.DictReader(fh)}
        self.fields = {}
        for idx in {self.n_idx, self.m_idx}:
            p = os.path.join(FIELD_DIR, f"tilefield_c{idx}.npy")
            if os.path.exists(p):
                self.fields[idx] = np.load(p)
        if not self.fields:
            print("  no tile fields found - rendering UNCORRECTED, as 01 would")
        self.native = float(GEO.BASE_PX_UM)
        self._path = None
        self._cm = None
        self._doc = None
        self._rects = None
        self._stack = self._plane_docs = None
        self._opened_at = 0

    def file_of(self, uid):
        m = self.man.get(uid)
        return m["file"] if m else None

    def _open(self, fname):
        # The file is kept open from one section to the next - unless the
        # drive went away since it was opened (a write that waited for it, say):
        # those handles are to a volume that went, so it is opened again.
        if fname == self._path and not (DR is not None
                                        and DR.disturbed_since(self._opened_at)):
            return
        self.reset()
        path = os.path.join(CONFIG["source_dir"], fname)
        if not os.path.exists(path):
            # Missing because the drive has just dropped is not "not found":
            # an OSError, so the render's per_slide waits and redoes it.
            if DR is not None and not DR.reachable()[0]:
                raise FileNotFoundError(path)
            raise CziUnavailable(f"CZI not found: {path}")
        # open_czi is a context manager; the document is what __enter__ returns.
        self._stack = contextlib.ExitStack()
        self._cm = self._pyczi.open_czi(path)
        self._doc = self._cm.__enter__()
        self._rects = {int(k): (int(r.x), int(r.y), int(r.w), int(r.h))
                       for k, r in self._doc.scenes_bounding_rectangle.items()}
        # One more handle per plane, each keeping the tiles it has decoded
        # (czi_read.open_czi), so the bands of a section that cross one tile
        # decode it once and the two planes can be read at the same time.
        widest = max([r[2] for r in self._rects.values()] or [1])
        self._plane_docs = {
            idx: self._stack.enter_context(
                CR.open_czi(path, widest, pyczi=self._pyczi))
            for idx in {self.n_idx, self.m_idx}}
        # Last: only a file whose every handle opened counts as open, so one
        # that failed part way is opened again rather than half reused.
        self._path = fname
        self._opened_at = DR.mark() if DR is not None else 0

    def _close_doc(self):
        stack, cm, doc = self._stack, self._cm, self._doc
        self._cm = self._doc = self._path = self._rects = None
        self._stack = self._plane_docs = None
        if doc is not None:
            try:
                if stack is not None:
                    stack.close()
            finally:
                cm.__exit__(None, None, None)

    def reset(self):
        """Forget the open file, so the next render opens it afresh.

        For a redo after the drive dropped: the handles opened before it are
        to a volume that went away, and closing them may fail too - which is
        not this render's failure, so it is not raised.
        """
        try:
            self._close_doc()
        except Exception:  # noqa: BLE001 - a dead handle; it is forgotten either way
            pass

    def render(self, uid, focus_row, dapi_png, extra, flip, art, cen, art_native, um_px,
               careful=False):
        """(img, comp, counterstain_raw) for one section, or None when no
        tissue mask forms. The third item is `render_from_czi(keep_raw=True)`'s.

        `careful` is for a section that already took a worker down (a native
        crash in pylibCZIrw, 0xC0000005): its planes are read one after the
        other on this thread, each through a handle of its own opened for this
        section with no tile cache - the plainest read pylibCZIrw has. Slower,
        the same pixels; the threads and the cache are what it rules out.
        """
        m = self.man.get(uid)
        if m is None:
            raise CziUnavailable("not in manifest_scenes.csv")
        self._open(m["file"])
        si = int(m["scene_index"])
        if si not in self._rects:
            raise CziUnavailable(f"scene {si} absent from {m['file']}")
        rect = self._rects[si]

        # The geometry, decided exactly as 04a and 05a decide it - S = 1.
        rep = {}
        if RF.reformat(dapi_png, light_background=False, extra_angle=extra, flip=flip,
                       artifact=art, censor=cen, report=rep) is None:
            return None
        ov_um = float(focus_row["um_px"])
        # 05a's own consistency check: the overview must be this scene
        # rectangle at the recorded scale, or the frame would be offset.
        scale = ov_um / self.native
        exp_w, exp_h = round(rect[2] / scale), round(rect[3] / scale)
        if abs(exp_w - rep["src_w"]) > 2 or abs(exp_h - rep["src_h"]) > 2:
            raise CziUnavailable(
                f"overview {rep['src_w']}x{rep['src_h']} does not match scene "
                f"rect {exp_w}x{exp_h} at {ov_um} um/px")
        wmask, _ = work_mask(dapi_png)
        if wmask is None:
            return None

        with contextlib.ExitStack() as stack:
            if careful:
                path = os.path.join(CONFIG["source_dir"], m["file"])
                docs = {idx: stack.enter_context(CR.open_czi(path, pyczi=self._pyczi))
                        for idx in {self.n_idx, self.m_idx}}
            else:
                docs = self._plane_docs

            def reader(idx):
                return lambda x, y, w, h: CR.read_plane(docs[idx], GEO._Rect(x, y, w, h),
                                                        idx, scene=si)

            return render_from_czi(reader(self.n_idx), reader(self.m_idx), rep, rect,
                                   ov_um, self.native, um_px, wmask, art_native,
                                   self.fields.get(self.n_idx), self.fields.get(self.m_idx),
                                   parallel=not careful, keep_raw=True)

    def log_row(self, uid, side, um_px):
        """This render's line in `<out_dir>_render.csv`: which picture is which."""
        return {"scene_uid": uid, "source": "czi", "um_per_px": um_px,
                "side_px": side, "czi_file": self.file_of(uid),
                "reader": "pylibCZIrw"}

    def close(self):
        self.reset()


#: The columns of `<out_dir>_render.csv`, in order (CziSource.log_row).
RENDER_KEYS = ["scene_uid", "source", "um_per_px", "side_px", "czi_file", "reader"]

#: RAM one worker process of this stage needs at most (`--workers`), from the
#: measured peak of a CZI render, with headroom.
WORKER_RAM = 2.0e9
#: Failures printed one per line at the end; the rest go to <out>_not_built.csv.
MAX_LISTED = 25


def append_render_rows(path, rows, journal):
    """Append `rows` to the render log `path`, header first if it is new.

    The same bytes the old in-place append wrote, but swapped in whole: the
    file is either as it was or has every row. The journal's commit marker
    records the size before, so a run killed between this and clearing the
    journal does not append the same rows twice when it is resumed.
    """
    existed = os.path.exists(path)
    old = b""
    if existed:
        with open(path, "rb") as fh:
            old = fh.read()
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=RENDER_KEYS)
    if not existed:
        w.writeheader()
    w.writerows(rows)
    journal.set_commit_marker({"pre_size": len(old)})
    with IO.atomic_save(path) as tmp:
        with open(tmp, "wb") as fh:
            fh.write(old + buf.getvalue().encode("utf-8"))


def settle_commit(path, journal):
    """Finish what a run killed while committing left: see append_render_rows."""
    m = journal.commit_marker()
    if m is None:
        return
    size = os.path.getsize(path) if os.path.exists(path) else 0
    if size > int(m.get("pre_size", 0)):
        journal.clear()          # the rows landed; only the clean-up was cut short
    else:
        try:
            os.remove(os.path.join(journal.folder, journal.COMMIT))
        except OSError:
            pass


def rgb_dir(marker):
    """Where this marker's composites go; the thumbnails are `<this>_thumb`.

    Not `<section directory>_rgb`, which is what this was. Under multiplex every
    marker's section directory is `sections`, and a scene's uid is the same for
    every marker, so the two `rgb_*` stages wrote the same `<uid>.png` - the
    second skipped every section as already built and the curator showed the
    first marker's picture under the second marker's name. ls_paths gives each
    marker its own directory; paired keeps the names already on the drive.

    LAYOUT re-read for the reason `RF._overrides_path` gives: a suite flips it.
    """
    names = (RF.NAMES if RF.LAYOUT == RF.NAMES.layout
             else RF.LP.Names(OUT_ROOT, MARKERS, RF.LAYOUT))
    return names.including(marker).path("sections_rgb", marker)


def main():
    ap = argparse.ArgumentParser()
    _default = MARKERS[0] if MARKERS else None
    ap.add_argument("--marker", choices=MARKERS, default=_default,
                    help=f"which marker to process (default {_default})")
    ap.add_argument("--tier", default=None, help="only this worklist tier")
    ap.add_argument("--scale", type=int, default=3, metavar="N",
                    help="render at N x the canonical 256 grid (default 3 = 768). "
                         "Sampling only - the mask, angle and frame are decided at "
                         "WORK_SIZE and do not change, so a landmark still means the "
                         "same thing once divided by N")
    ap.add_argument("--all", action="store_true",
                    help="build every section in this marker's own reformat index "
                         "instead of the pERK worklist. The worklist is keyed on "
                         "pERK and reaches PCNA only through the pairing, so it "
                         "cannot define the PCNA job - this can")
    ap.add_argument("--include-excluded", action="store_true",
                    help="build every SCANNED section for this marker, not just the "
                         "ones that survived. The excluded ones already have a "
                         "greyscale image from 04a --render-excluded and are shown "
                         "in Review mode; without this they are the only grey cells "
                         "in a colour grid. Adds no index row, so nothing downstream "
                         "picks them up")
    ap.add_argument("--force", action="store_true",
                    help="rebuild composites that already exist (default is to skip "
                         "them, so topping a set up costs only the missing ones)")
    ap.add_argument("--source", choices=["czi", "overview"], default=RENDER_SOURCE,
                    help="where the pixels come from (default from config "
                         f"curation_render.source: {RENDER_SOURCE}). czi renders "
                         "from the scan's own 16-bit planes in one resampling; "
                         "overview is the old 8-bit 5.2 um/px route")
    ap.add_argument("--um-px", type=float, default=RENDER_UM_PX, metavar="UM",
                    help="resolution of a czi render (default from config "
                         f"curation_render.um_per_px: {RENDER_UM_PX}); at least "
                         f"{MIN_RENDER_UM_PX}")
    ap.add_argument("--verify", action="store_true",
                    help="check the blue plane still equals the existing greyscale section")
    ap.add_argument("--thumbs", action="store_true",
                    help=f"also write the {RF.GRID}px review-grid thumbnails. With "
                         "--all, --include-excluded or --tier it builds the "
                         "composites first and then thumbnails them, so one run "
                         "does both; on its own it only shrinks the composites "
                         "already built")
    ap.add_argument("--thumb-size", type=int, default=RF.GRID, metavar="N",
                    help=f"thumbnail edge in pixels (default {RF.GRID})")
    ap.add_argument("--workers", type=int, default=1, metavar="N",
                    help="build with N worker processes, each taking whole CZI "
                         "files (default 1: in this process). Capped by the cores "
                         "and the free RAM. Not with --verify")
    ap.add_argument(LPAR.SHARD_FLAG, default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()

    paths = RF.marker_paths(args.marker)
    src_dir = paths["sections"]
    out_dir = rgb_dir(args.marker)
    index_path = paths["index"]

    # Thumbnails are a resize of what is already on disk, so they need none of
    # the overrides, focus table or worklist below.
    # --thumbs alone is the old thumbnails-only run. Named together with a set
    # to build, it is a rider on that build instead.
    build_too = args.all or args.include_excluded or args.tier
    if args.thumbs and not build_too:
        if not os.path.isdir(out_dir):
            print(f"no composites to shrink: {out_dir} does not exist")
            return
        write_thumbs(out_dir, args.thumb_size, args.force)
        return

    overrides, _ = RF.load_overrides(paths)
    os.makedirs(out_dir, exist_ok=True)

    # Selected the way 04a selects them (RF.frames_for), not by
    # `marker_channel == args.marker`. Under multiplex 00_manifest writes ONE
    # row per scan, its marker_channel the file's second channel - one marker
    # only - so that filter found nothing for every other marker, each indexed
    # section came out "not in focus.csv", and the run failed for good with
    # nothing the operator could do about it. Under paired it is the same
    # filter it always was.
    with open(FOCUS_CSV, newline="", encoding="utf-8") as fh:
        secs = {r["scene_uid"]: r
                for r in RF.frames_for(csv.DictReader(fh), args.marker)}

    if args.include_excluded:
        # focus.csv is the whole scanned set for this marker - the same list 04p
        # walks - so this reaches the sections the index deliberately omits.
        uids = sorted(secs)
    elif args.all:
        with open(paths["index"], newline="", encoding="utf-8") as fh:
            uids = [r["id"] for r in csv.DictReader(fh) if r["kind"] == "section"]
    else:
        with open(WORKLIST_CSV, newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            fields = list(rd.fieldnames or [])
            want = [r for r in rd if not args.tier or r["tier"] == args.tier]
        # The worklist is keyed on the measured pass. Building the other side
        # from it means following the pairing to the partner scene, which the
        # 30 unpaired sections do not have - hence --all, which reads the
        # marker's own index. Which column that is, see worklist_uid_column.
        uid_col = worklist_uid_column(args.marker, fields)
        uids = [u for u in ((w.get(uid_col) or "").strip() for w in want) if u]

    if not uids:
        # An empty list is a study where every section was excluded upstream;
        # "wrote 0 composites" would read as a stage that worked.
        raise SystemExit(f"no {args.marker} sections to composite: "
                         f"{'focus.csv' if args.include_excluded else 'the index' if args.all else 'the ROI worklist'} "
                         f"lists none. Check the exclusion step's results first.")

    # The index is the definition of "survived", so it is also the definition of
    # "was masked on the way in" - 04a writes an index row for exactly the
    # sections it reformatted under the analysis flags.
    with open(index_path, newline="", encoding="utf-8") as fh:
        in_index = {r["id"] for r in csv.DictReader(fh) if r["kind"] == "section"}

    colour = MARKER_COLOURS.get(args.marker)
    if colour is None:
        # Measured, but this study never said what colour to draw it in. Not a
        # loop body - this stage builds one marker per run - so it stops here
        # and says which markers DO have a colour. Picking one for it would be
        # a marker silently wearing another marker's colour, which is the
        # fault `display.colours` exists to remove; drawing it black would be
        # a picture of nothing that looks like a failed render.
        shown = ", ".join(sorted(MARKER_COLOURS))
        print(f"{args.marker} is not composited: this study gives a colour to "
              f"{shown or 'no marker'}, and the first two markers shown get "
              f"red and green by default.")
        print(f"  Give it one: `display.colours: {{\"{args.marker}\": "
              f"\"magenta\"}}` in config.json.")
        # Not built is not done. This returned None, which the app reads as a
        # finished stage - with no composite on disk for the curator to show.
        print(f"!! no {args.marker} composite was built: this marker has no "
              f"colour. Set display.colours for it and run this again.")
        return 1
    made = skipped = mismatched = existing = 0
    missing = []
    # EXCLUDED sections (reached only through --include-excluded) that got no
    # composite. Kept apart from `missing`, 04a --render-excluded's rule
    # (excl_failed there): an excluded section is never going into the
    # analysis, and excluded sections are exactly the torn, empty or debris
    # ones that form no tissue mask. Counted as a failure, the stage could
    # never pass - excluding the section again changes nothing - and Run all
    # stopped at it every time. What is missing is a picture to LOOK at in
    # Review mode, which is said, not failed.
    excl_failed = []

    def not_built(uid, why):
        # --verify keeps its own accounting: a section it could not check is
        # not a pass, excluded or not.
        if args.include_excluded and not args.verify and uid not in in_index:
            excl_failed.append((uid, why))
        else:
            missing.append((uid, why))
    if args.thumbs and not args.verify:
        os.makedirs(out_dir + "_thumb", exist_ok=True)

    # --verify is a statement about the 256 greyscale, which only the overview
    # route reproduces; it never renders from the CZI.
    czi = None
    if args.source == "czi" and not args.verify:
        if args.um_px < MIN_RENDER_UM_PX:
            raise SystemExit(
                f"--um-px {args.um_px}: the finest whole-section picture 04o "
                f"makes is {MIN_RENDER_UM_PX} um/px. Finer than that is one "
                f"image of 10,000+ px a side, more than a laptop renders or a "
                f"browser shows comfortably. Measurement is unaffected - 05c "
                f"always reads the native 0.65 um/px pixels.")
        czi = CziSource(args.marker)
        # One file open per CZI rather than one per section.
        uids = sorted(uids, key=lambda u: czi.file_of(u) or "")
        print(f"rendering from the CZI at {args.um_px} um/px "
              f"(native {GEO.BASE_PX_UM}); --source overview for the old route")

    journal = LPAR.Journal(out_dir + "_resume")

    # Switching masking or censoring on or off changes which masks a composite
    # reads without touching any file, so the switches are part of every key.
    steps_now = {n: RF.step_on(n) for n in ("mask_artifacts", "censor_clipped")}

    def key_of(uid):
        """What one composite depends on: its focus row, rotation override and
        masking, the render settings and colour, and the size and time of every
        file it reads (overviews, artifact and censor masks, the CZI and its
        tile fields). Nothing about the code, so a resume after an update reuses
        it; a section whose inputs changed since the stopped run is built again,
        as it would be by a run that was never stopped."""
        r = secs.get(uid) or {}
        base = os.path.join(OUT_ROOT, "overviews", r.get("animal", ""),
                            r.get("marker_channel", ""), uid)
        files = [base + "_DAPI.png", base + "_MARK.png",
                 os.path.join(OUT_ROOT, "artifacts", uid + "_artifact.png"),
                 os.path.join(OUT_ROOT, "censor", uid + "_censor.png")]
        man = None
        if czi is not None:
            man = czi.man.get(uid)
            if man:
                files.append(os.path.join(CONFIG["source_dir"], man["file"]))
            files += [os.path.join(FIELD_DIR, f"tilefield_c{i}.npy")
                      for i in sorted({czi.n_idx, czi.m_idx})]
        return LPAR.roundtrip({
            "row": r, "manifest": man, "override": list(overrides.get(uid, (0.0, False))),
            "excluded": uid not in in_index, "colour": list(colour),
            "source": "czi" if czi is not None else "overview",
            "um_px": args.um_px, "scale": args.scale, "inputs": LPAR.fingerprint(files),
            "steps": steps_now})

    def build_one(uid, route=None):
        """Build one composite (and its thumbnail) and journal the outcome.

        `route="overview"` builds it from the 01 overviews even on the CZI
        route - for a section the CZI reader crashed on every time (below).

        Order matters for a kill at any point: the thumbnail first, then the
        journal entry, then the composite - each swapped in whole. A composite
        on disk therefore always has its current thumbnail and its journal
        entry; an entry without a composite is redone.
        """
        def fail(why):
            journal.put(uid, {"why": why})

        # Before anything is looked for - the overviews, the CZI: a drive that
        # has dropped is waited for here, not reported as a file missing.
        use_czi = czi is not None and route != "overview"
        if use_czi:
            wait_if_gone(czi.file_of(uid) or uid)
        out_path = os.path.join(out_dir, uid + ".png")
        r = secs.get(uid)
        if r is None:
            return fail("not in focus.csv")
        # The row's own marker_channel, as 04a builds the path: that is the
        # folder 01 wrote this scan's overviews into. Under paired it IS
        # args.marker; under multiplex it is the scan's one overview folder, so
        # every marker's overview-route composite takes that scan's _MARK.png
        # (per-marker overview naming is the owner's open decision; the czi
        # route reads each marker's own plane).
        base = os.path.join(OUT_ROOT, "overviews", r["animal"], r["marker_channel"], uid)
        dapi, mark = base + "_DAPI.png", base + "_MARK.png"
        if not os.path.exists(dapi) or not os.path.exists(mark):
            return fail("overview PNG missing")

        extra, flip = overrides.get(uid, (0.0, False))
        # Masked exactly as this section's own greyscale was - see the module
        # docstring. Not a preference: the blue plane has to equal the picture
        # already on disk, and for an excluded section that picture is raw.
        excluded_here = uid not in in_index
        art = None if excluded_here else RF.load_artifact(uid, (RF.WORK_SIZE, RF.WORK_SIZE))
        cen = None if excluded_here else RF.load_censor(uid, (RF.WORK_SIZE, RF.WORK_SIZE))
        def save(img, comp, row, raw=None):
            # Thumbnail, journal entry, composite - in that order, each swapped
            # in whole (IO.save_image), so a kill between any two leaves
            # nothing a resumed run would wrongly keep.
            pic = Image.fromarray(composite(comp, img, colour, NUCLEAR_COLOUR))
            save_thumb(pic, out_dir, uid, args.thumb_size)
            # The counterstain as sampled, 16-bit, beside the composite: what
            # 04r traces the tissue outline on. Written with the thumbnail,
            # before the journal entry, for the same reason.
            if raw is not None:
                save_counterstain(raw, out_dir, uid)
            # Under --force an older composite is still there: it goes before
            # the entry, or a run killed between the two would resume counting
            # the old picture as this run's (entry + PNG = done) beside the
            # new thumbnail.
            if os.path.exists(out_path):
                os.remove(out_path)
            journal.put(uid, {"made": True, "row": row, "key": key_of(uid)})
            IO.save_image(pic, out_path)

        if use_czi:
            art_native = None if excluded_here else load_artifact_native(uid)
            tries = [0]
            careful = uid in crashed_before
            if careful:
                print(f"  {uid}: its last render crashed the reader - reading it "
                      f"again on one thread, without the tile cache", flush=True)

            # One section render is the unit a dropped drive redoes: read,
            # drawn and written whole each attempt, and a redo first forgets
            # the handles opened before the drop, so the CZI is opened again.
            # Every write in it goes to its final name whole, so a redo
            # overwrites them; the journal entry is keyed by section, so a
            # redo replaces it rather than adding a second log row.
            def unit():
                if tries[0]:
                    czi.reset()
                tries[0] += 1
                got = czi.render(uid, r, dapi, extra, flip, art, cen, art_native,
                                 args.um_px, careful=careful)
                if got is None:
                    return False
                img, comp, raw = got
                save(img, comp, czi.log_row(uid, img.shape[0], args.um_px), raw)
                return True

            try:
                ok = per_slide(unit, label=f"{uid} ({czi.file_of(uid) or 'no CZI'})")
            except CziUnavailable as exc:
                return fail(str(exc))
            except Exception as exc:  # noqa: BLE001 - see below
                # One section that cannot be read or drawn - a damaged tile in
                # its CZI, say (COM-ERROR from the JPEG-XR decoder) - is that
                # section's failure, not the pass's: it is recorded with its
                # file and the error, every other section is still built, and
                # the run fails at the end with the list. It used to end the
                # pass at the first one, and finding which section it was meant
                # comparing the section list with the PNGs by hand. A stop or a
                # dropped drive is not a failure: those pass through.
                if DR is not None and isinstance(exc, DR.Stopped):
                    raise
                why = (f"{type(exc).__name__}: {exc}".strip()[:300]
                       + f" (reading {czi.file_of(uid) or 'no CZI'})")
                print(f"  !! {uid}: {why}", flush=True)
                return fail(why)
            if not ok:
                return fail("no tissue mask could be formed")
            return
        out = RF.reformat(dapi, light_background=False, extra_angle=extra, flip=flip,
                          artifact=art, censor=cen, companion=mark,
                          render_scale=args.scale)
        if out is None:
            return fail("no tissue mask could be formed")
        img, _mask, _angle, _a, _c, comp = out
        save(img, comp, None if czi is None else {
            "scene_uid": uid, "source": "overview", "um_per_px": "",
            "side_px": img.shape[0], "czi_file": czi.file_of(uid) or "",
            "reader": "crashed; drawn from the 01 overview"})

    #: Sections that took a worker of this run down once already
    #: (ls_parallel.crashed_items); empty outside a restarted worker.
    crashed_before = LPAR.crashed_items()

    def crashed_out(uid, why):
        """A section the CZI reader crashed on every time: drawn from the 01
        overviews instead, so curation is not held up by one picture. Only
        the curator picture is affected - 05c measures from the CZI itself.
        This runs in this (parent) process and reads PNGs only."""
        print(f"  !! {uid}: {why} - drawing it from the 01 overview instead "
              f"(a softer picture; measuring is not affected)", flush=True)
        try:
            build_one(uid, route="overview")
        except Exception as exc:  # noqa: BLE001 - recorded as the section's failure
            journal.put(uid, {"why": f"{why}; the overview fallback failed too: "
                                     f"{type(exc).__name__}: {exc}"[:300]})
            return
        e = journal.entries().get(uid) or {}
        if e.get("made"):
            fell_back.append(uid)
        else:
            journal.put(uid, {"why": f"{why}; the overview fallback: {e.get('why', '?')}"})

    fell_back = []

    def build_safe(uid):
        """build_one, with any error the section's failure rather than the
        pass's - on every route, and before the CZI render's own handler
        (loading the artefact mask, say). A stop or a dropped drive passes
        through."""
        try:
            build_one(uid)
        except Exception as exc:  # noqa: BLE001
            if DR is not None and isinstance(exc, DR.Stopped):
                raise
            why = f"{type(exc).__name__}: {exc}".strip()[:300]
            print(f"  !! {uid}: {why}", flush=True)
            journal.put(uid, {"why": why})

    if args.shard_file:
        # A worker started by the run below: build its share, then exit
        # without any of the summary, render log or thumbnail pass.
        code = LPAR.worker_loop(LPAR.shard_uids(args.shard_file), build_safe)
        if czi is not None:
            czi.close()
        sys.exit(code)

    if args.verify:
        for n_done, uid in enumerate(uids):
            PG.report(n_done, len(uids), "sections")
            r = secs.get(uid)
            if r is None:
                not_built(uid, "not in focus.csv")
                continue
            base = os.path.join(OUT_ROOT, "overviews", r["animal"], r["marker_channel"], uid)
            dapi, mark = base + "_DAPI.png", base + "_MARK.png"
            if not os.path.exists(dapi) or not os.path.exists(mark):
                not_built(uid, "overview PNG missing")
                continue
            extra, flip = overrides.get(uid, (0.0, False))
            excluded_here = uid not in in_index
            art = None if excluded_here else RF.load_artifact(uid, (RF.WORK_SIZE, RF.WORK_SIZE))
            cen = None if excluded_here else RF.load_censor(uid, (RF.WORK_SIZE, RF.WORK_SIZE))
            out = RF.reformat(dapi, light_background=False, extra_angle=extra, flip=flip,
                              artifact=art, censor=cen, companion=mark, render_scale=1)
            if out is None:
                not_built(uid, "no tissue mask could be formed")
                continue
            img = out[0]
            # The blue plane must be the image the curator was already showing, or a
            # landmark placed on this picture does not mean what the exports say.
            prev = os.path.join(src_dir, uid + ".png")
            if os.path.exists(prev):
                if np.array_equal(img, np.array(Image.open(prev))):
                    skipped += 1
                else:
                    mismatched += 1
                    print(f"  MISMATCH {uid}")
            else:
                # Nothing to compare with. This used to fall through to the
                # save and write a 256 px render over the composite path - a
                # check that changed the output.
                not_built(uid, "no greyscale section to compare with")
    else:
        # Resumable: what a stopped or killed run finished is in the journal
        # (and on disk), so only the rest is built. See ls_parallel.
        # What is already on disk is looked at below, so if the output drive
        # dropped it is waited for first - or every composite on it would
        # read as missing. Only the output folder: an overview run must not
        # hang because the CZI source drive is unplugged.
        if DR is not None:
            DR.wait_for_drive("the composites", paths=[out_dir])
        render_csv = out_dir + "_render.csv"
        settle_commit(render_csv, journal)
        LPAR.consume_stop(out_dir)          # a STOP left from before is not for this run

        def png(uid):
            return os.path.join(out_dir, uid + ".png")

        # Finished by a stopped run AND made from what is there now. A stale
        # entry (inputs changed since, e.g. a re-export that makes the app add
        # --force) is not counted, so the section is built again.
        prior = {u for u, e in journal.entries().items()
                 if e.get("made") and os.path.exists(png(u)) and e.get("key") == key_of(u)}
        todo = [u for u in uids
                if u not in prior and (args.force or not os.path.exists(png(u)))]
        if prior:
            print(f"  resuming: {len(prior & set(uids))} section(s) finished by an "
                  f"earlier run that was stopped")
        n_workers = LPAR.worker_count(args.workers, WORKER_RAM, len(todo),
                                      threads_per_worker=2)
        done_before = len(uids) - len(todo)
        stopped = False
        # Even one worker runs in a child process when it reads CZIs and can:
        # a native crash in the CZI reader then costs the section it hit
        # (retried, then given up and listed), not the whole pass. The
        # overview route reads PNGs only and stays in this process. See
        # ls_parallel.isolate_single.
        isolate = bool(todo) and czi is not None and LPAR.isolate_single()
        if n_workers == 1 and not isolate:
            with LPAR.StopWatch(out_dir) as sw:
                for i, uid in enumerate(todo):
                    if sw.requested():
                        stopped = True
                        break
                    PG.report(done_before + i, len(uids), "sections")
                    build_safe(uid)
        else:
            groups = {}
            for u in todo:
                key = (czi.file_of(u) or u) if czi is not None else u
                groups.setdefault(key, []).append(u)
            shards = LPAR.balance(list(groups.values()), n_workers)
            stopped = LPAR.run_shards(os.path.abspath(__file__),
                                      LPAR.strip_workers(sys.argv[1:]), shards,
                                      journal, out_dir, done_before, len(uids),
                                      on_crash=crashed_out)
        if czi is not None:
            czi.close()
        if stopped:
            LPAR.consume_stop(out_dir)
            print(LPAR.stopped_message(f"{args.marker} colour composites", out_dir))
            return 1
        def drop_stale(uid):
            # Under --force the composite of an earlier run is still there.
            # Left, the next run without --force would count it as "already
            # there" and the stage would pass on an out-of-date picture.
            for p in (png(uid), os.path.join(out_dir + "_thumb", uid + ".png")):
                try:
                    os.remove(p)
                except FileNotFoundError:
                    pass

        entries = journal.entries()
        todo_set = set(todo)
        lost, rows = [], []
        for uid in uids:
            e = entries.get(uid) if (uid in prior or uid in todo_set) else None
            if e is None:
                if uid in todo_set:
                    lost.append(uid)
                    drop_stale(uid)
                    not_built(uid, "got no result: its worker failed (see above); "
                                   "running again builds it")
                else:
                    existing += 1
            elif e.get("made"):
                made += 1
                if e.get("row"):
                    rows.append(e["row"])
            else:
                drop_stale(uid)
                not_built(uid, e.get("why", "?"))
        if lost:
            print(f"!! {len(lost)} {args.marker} section(s) got no result (a worker "
                  f"failed - see above), e.g. {lost[0]}. What was built is kept.")
        if fell_back:
            print(f"!! {len(fell_back)} {args.marker} section(s) crashed the CZI reader "
                  f"every time and were drawn from the 01 overview instead, e.g. "
                  f"{fell_back[0]} (listed in {os.path.basename(render_csv)}). Redo the "
                  f"colour pictures to try the CZI again; 00d --deep checks the file.")
        if rows:
            append_render_rows(render_csv, rows, journal)
        journal.clear()
    if args.verify:
        print(f"verified {skipped} sections, {mismatched} mismatched")
    else:
        print(f"wrote {made} composites to {out_dir}")
        if existing:
            print(f"  {existing} already there, left alone (--force rebuilds them)")
    if missing:
        print(f"  {len(missing)} not {'verified' if args.verify else 'built'}:")
        for uid, why in missing[:MAX_LISTED]:
            print(f"    {uid}  {why}")
        if len(missing) > MAX_LISTED:
            print(f"    ... and {len(missing) - MAX_LISTED} more")
        # The whole list, with the reason for each, where it can be opened.
        if not args.verify:
            IO.atomic_write_csv(out_dir + "_not_built.csv",
                                [{"uid": u, "why": w} for u, w in missing],
                                ["uid", "why"])
            print(f"  full list: {out_dir}_not_built.csv")
    elif not args.verify and os.path.exists(out_dir + "_not_built.csv"):
        os.remove(out_dir + "_not_built.csv")       # from a run since fixed
    if excl_failed:
        # Not "N not built:" - that line is the failure's list, and these are
        # not a failure (see excl_failed above).
        print(f"  {len(excl_failed)} excluded section(s) got no composite for "
              f"Review mode (still excluded; nothing is lost from the analysis):")
        for uid, why in excl_failed[:10]:
            print(f"    {uid}  {why}")
        if len(excl_failed) > 10:
            print(f"    ... and {len(excl_failed) - 10} more")
    # Every composite rebuilt above already re-shrank its own thumbnail; this
    # fills in the ones that were left alone and never had one.
    if args.thumbs and not args.verify:
        write_thumbs(out_dir, args.thumb_size, force=False, fill=True)
    # A SECTION NOT BUILT FAILS THE RUN - 05c's rule. The list above used to be
    # the whole of it and the run returned None, so the app showed the stage
    # done and the curator showed those sections grey. What was built stays;
    # printed last, because app/runner.py shows the last line as the reason.
    # A KEPT section, that is: excluded ones are `excl_failed`, said above.
    if args.verify:
        # A check that finds a failure must not end in success (REVIEW.md
        # rule 2): a mismatch means a landmark placed on the composite does not
        # mean what the exports say, and a section it could not check is not
        # a pass.
        # The last line says WHICH failure it was: "does not reproduce" is a
        # finding about the pictures, "could not be checked" is not - and it
        # used to say the first whenever either happened.
        if mismatched and missing:
            print(f"!! {args.marker} --verify: {mismatched} section(s) MISMATCHED "
                  f"and {len(missing)} could not be checked (see above): the "
                  f"blue plane does not reproduce the greyscale sections.")
            return 1
        if mismatched:
            print(f"!! {args.marker} --verify: {mismatched} section(s) MISMATCHED "
                  f"(see above): the blue plane does not reproduce the "
                  f"greyscale sections.")
            return 1
        if missing:
            print(f"!! {args.marker} --verify: {len(missing)} section(s) could "
                  f"not be checked (see above); none of those checked "
                  f"mismatched, but the check is not complete.")
            return 1
        return None
    if missing:
        print(f"!! {len(missing)} {args.marker} composite(s) NOT BUILT (see above): "
              f"this stage is not complete. Fix the cause and run it again; it "
              f"builds only what is missing.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
