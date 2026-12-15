"""Stage 5a - where each placed ROI actually is on the slide.

The operator draws ROIs on a 256 px normalised frame. Nothing can be counted
there: 256 px spans a whole section, about 25 um per pixel, and a nucleus is
7 um. Detection has to read the CZI at native 0.65 um/px, so every ROI has to
come back out of the normalised frame and land on real slide pixels.

`04a_reformat` built that frame by composing six operations, and this stage
inverts them:

    overview PNG  ->  square 400 grid  ->  rotate  ->  flip  ->  crop to the
    tissue bounding box  ->  square pad  ->  resize to 256

Every one is affine, so the composition is affine, and the whole thing reduces
to one 2x3 matrix per section. Rather than expand that algebra by hand - six
chances to transpose an axis, and a wrong answer that still looks plausible -
the matrix is obtained by evaluating the composition at three points and reading
off the columns.

`--verify` checks it against the real thing: two coordinate planes are pushed
through the SAME rotate, flip, crop, pad and resize, and compared with what the
matrix predicts, over every pixel of the frame. Agreement is 0.04-0.15 px, and
that residual is `reformat`'s own PIL downscale rather than the inverse - the
same filter deviates from an ideal centre-aligned mapping by 0.12 px on a plain
linear ramp with no composition involved at all.

**The parameters come from the run that produced the image, not a recomputation.**
`reformat(report=...)` fills them in as it goes. The mask decides the angle and
the angle decides the crop, so a second opinion about the mask would move every
ROI on the section. The reported angle is checked against the one
`reformat_index` recorded at the time, and a section where they disagree is
refused rather than guessed at.

**A circle here is an ellipse on the slide.** Step one resizes the overview to a
SQUARE 400 grid, and scan boxes are hand-drawn and rarely square - 944x1404 on
the first section tried, a 49% axis ratio. Anything that carries `sec_r` forward
as a radius is wrong. What this stage writes is a bounding box; membership is
decided per pixel by mapping back, which is exact and needs no ellipse algebra.

Reads the ROIs from a `roi_regions.csv` export, which already carries them in
canonical 256 coordinates with their region, seed number and kind.

Writes, PER MARKER - see the note on the paths below, which is the whole
reason the suffix exists:
    reformatted/roi_geometry_<MARKER>.csv   one row per section: the six
                                   parameters, the CZI scene rectangle, and the
                                   composed matrix
    reformatted/roi_boxes_<MARKER>.csv      one row per ROI: its CZI pixel
                                   bounding box
    reformatted/roi_regions_used_<MARKER>.csv  the export these came from

`--limit N` places the first N sections only and writes them to
`roi_geometry_<MARKER>.trialN.csv` / `roi_boxes_<MARKER>.trialN.csv` beside
the real pair, which it leaves as it was (see trial_path).

The marker is read from the export's own `marker` column, not passed in. An
export carrying both markers (the curator's normal output for a paired study)
is placed one marker at a time, each into its own files.

Run:  python 05a_roi_geometry.py
      python 05a_roi_geometry.py path/to/roi_regions.csv
      python 05a_roi_geometry.py --verify
"""

import sys
import argparse
import csv
import datetime
import glob
import importlib.util
import json
import os
import re
import shutil

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("_rf", os.path.join(_HERE, "04a_reformat.py"))
RF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RF)

_lsio = importlib.util.spec_from_file_location(
    "_lsio", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ls_io.py"))
IO = importlib.util.module_from_spec(_lsio)
_lsio.loader.exec_module(IO)

# The one shared ls_drive (None when it cannot be loaded, and then this stage
# behaves as it did before it existed): a CZI read that fails because the USB
# drive went away waits for it and is redone.
DR = IO.drive_module()


def per_slide(fn, *, label):
    """Run one self-contained CZI read, redoing it after a dropped drive - also
    when the drive went during it without the read failing (ls_drive's
    per_slide_settled)."""
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def wait_if_gone(label):
    """Wait while a watched folder is unreachable; 0.0 at once otherwise."""
    return DR.wait_if_gone(label) if DR is not None else 0.0


def present(path, label):
    """os.path.exists for a file on the drive (ls_drive's present): one that is
    absent because the drive has dropped is waited for and looked for again,
    never reported missing - even when the drive drops as it is looked for."""
    return DR.present(path, label) if DR is not None else os.path.exists(path)


def is_stop(exc):
    """True for ls_drive.Stopped, which a per-file `except Exception` must not
    record as that file's failure: the operator asked the stage to stop."""
    return DR is not None and isinstance(exc, DR.Stopped)

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
import ls_config as LC  # noqa: E402
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_split as SP  # noqa: E402
import atlas_polygons as AP  # noqa: E402
import czi_read as CR  # noqa: E402
OUT_ROOT = RF.OUT_ROOT
REFORMAT_DIR = RF.REFORMAT_DIR
# Where the curator files its exports, one DD.MM.YYYY_HH.MM folder per export.
# Same key 04l and the app read, so all three look in one place.
EXPORT_DIR = LC.export_dir(CONFIG)
# Where the app saved exports when the output folder could not be written.
BACKUP_DIR = LC.backup_dir(CONFIG)
OVERVIEW_DIR = RF.OVERVIEW_DIR
FOCUS_CSV = os.path.join(OUT_ROOT, "qc", "focus.csv")
MANIFEST_CSV = os.path.join(OUT_ROOT, "manifest", "manifest_scenes.csv")

# Plane 0 under the paired layout. The multiplex layout resolves this from the
# channel table instead - see plan 2.
DAPI_PLANE = 0


class _Rect:
    """czi_read takes a rectangle object; this file has loose coordinates."""

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

# ---- output paths are PER MARKER, and that is not cosmetic ------------------
#
# This stage writes its outputs with mode "w" from ONE roi_regions.csv export.
# While both markers shared `roi_boxes.csv`, running it against a PCNA export
# would have replaced the pERK boxes outright - and roi_nuclei.csv joins to that
# file by (scene_uid, roi_index) in 06a and 06c, so 883,000 measured rows would
# have quietly lost the geometry they were measured against. Nothing would have
# errored.
#
# The markers of a `paired` study have DISJOINT scene_uids - they are separate
# acquisitions - so the two files never overlap and downstream stages that want
# everything can simply read both. Under `multiplex` they are the SAME scan, so
# the uids collide by construction; all_boxes() knows the difference.
MARKERS = tuple(CH.marker_names(CONFIG))
LAYOUT = (CONFIG.get("acquisition") or {}).get("layout", CH.LAYOUT_MULTIPLEX)

# Everything written before 2026-09-01 is AF568 and has no suffix. Read as a
# fallback so an existing out_root keeps working; never written to again.
LEGACY_GEOM = os.path.join(REFORMAT_DIR, "roi_geometry.csv")
LEGACY_BOX = os.path.join(REFORMAT_DIR, "roi_boxes.csv")


def geom_csv(marker):
    return os.path.join(REFORMAT_DIR, f"roi_geometry_{marker}.csv")


def box_csv(marker):
    return os.path.join(REFORMAT_DIR, f"roi_boxes_{marker}.csv")


def trial_path(path, limit):
    """Where a `--limit N` run writes instead of `path`: `<name>.trialN.csv`.

    A trial places the first N sections only. Written over the real file it
    would replace every other section's boxes with nothing - 05c then measures
    N sections, 06a reports the rest as never curated, and the app shows the
    stage as done because the file exists. 04i's `--limit` already writes its
    trial beside the real file; this is the same rule. The trial name is not
    one any reader or the app's done check looks for.
    """
    if not limit:
        return path
    root, ext = os.path.splitext(path)
    return f"{root}.trial{limit}{ext}"


def resolve_paths(marker):
    """The pair to READ for this marker, preferring the suffixed files."""
    g, b = geom_csv(marker), box_csv(marker)
    # Both legacy files or neither. Deciding on the box file alone would hand
    # back LEGACY_GEOM for a repo that already has roi_geometry_AF568.csv, and
    # that path may not exist.
    #
    # The literal is deliberate: these are files that exist on disk from before
    # 2026-09-01, under that exact name. It is a fact about this out_root, not
    # a fact about the study's markers.
    if (marker == "AF568" and not os.path.exists(b) and not os.path.exists(g)
            and os.path.exists(LEGACY_BOX) and os.path.exists(LEGACY_GEOM)):
        return LEGACY_GEOM, LEGACY_BOX
    return g, b


# The first declared marker is the default, so a study that declares one marker
# needs no --marker anywhere. For the first study that is AF568, which is what this was.
MARKER = MARKERS[0] if MARKERS else None
GEOM_CSV, BOX_CSV = resolve_paths(MARKER)


def use_marker(marker):
    """Point the module-level paths at one marker. Importers call this."""
    global MARKER, GEOM_CSV, BOX_CSV
    if marker not in MARKERS:
        raise ValueError(f"unknown marker {marker!r}; expected one of {MARKERS}")
    MARKER = marker
    GEOM_CSV, BOX_CSV = resolve_paths(marker)
    return MARKER


def refuse_stale_markers(path, marker, rows):
    """Stop when a multiplex box file holds rows that name another marker.

    Until 2026-11-15 build() stamped every multiplex box with focus.csv's one
    `marker_channel`, so a study placed before then still has a
    roi_boxes_<second>.csv whose every row says <first>. Nothing else compares
    a row's marker with its file's, and both readers trust the row: 06a's
    split_by_marker would pool those rows with the first marker's real discs,
    and 05c reads the plane `plane_index_for(row marker)` names - the first
    marker's pixels, written out as the first marker's nuclei. Refused rather
    than relabelled: whether a stale file's discs are still the curation is
    for a fresh 05a run to say, not for a reader to assume.

    Under `paired` a section belongs to one marker and the row's marker is the
    scan's own, so this checks nothing there.
    """
    if LAYOUT != CH.LAYOUT_MULTIPLEX:
        return
    found = sorted({(r.get("marker") or "").strip() for r in rows})
    if found and found != [marker]:
        raise SystemExit(
            f"{path} is {marker}'s box file, but its rows name the marker(s) "
            f"{found}. It was written before 05a stamped each box with the "
            f"marker it was placed for, so its discs would be joined to the "
            f"wrong marker. Re-run 05a_roi_geometry.py --marker {marker} to "
            f"rewrite it.")


def all_boxes():
    """Every marker's boxes, concatenated, for stages that span both.

    06a, 06c and 06d work off `roi_nuclei.csv`, which holds every marker once
    the second pass has run, so they need every box rather than one marker's.
    This is a concatenation, never a merge: under `paired` the scene uids are
    disjoint and the check below proves it; under `multiplex` they collide by
    construction, because the markers are one scan of one section.
    """
    out, uids = [], {}
    for m in MARKERS:
        p = resolve_paths(m)[1]
        if not os.path.exists(p):
            continue
        rows = load_csv(p)
        refuse_stale_markers(p, m, rows)
        for r in rows:
            u = r["scene_uid"]
            # THE DISJOINTNESS IS CHECKED, NOT ASSUMED - under `paired`. 06a
            # joins a nucleus to its disc by (scene_uid, roi_index), where the
            # index is the position of the box in this list for that uid. If
            # two PAIRED markers ever shared a uid their boxes would interleave
            # and every nucleus on that section would be measured against the
            # wrong disc - silently, with plausible numbers.
            #
            # Under `multiplex` the markers are one scan of one section, so a
            # shared uid is what the data IS. The union below is then a
            # concatenation of the same sections' boxes, and roi_index stays
            # meaningful ONLY BECAUSE the consumers split this list back out
            # per marker before enumerating it: 06a.split_by_marker, and the
            # same counter in 06c. Their join key is (scene_uid, marker,
            # roi_index). Relaxing the guard here without that split pooled
            # both markers' nuclei onto the first marker's discs and reported
            # the second as empty - see 06a.split_by_marker for the shape of
            # it. Anything new that consumes all_boxes() positionally must do
            # the same split.
            if LAYOUT == CH.LAYOUT_PAIRED and uids.get(u, m) != m:
                raise SystemExit(
                    f"scene_uid {u} appears under both {uids[u]} and {m}. "
                    f"Under the `paired` layout the per-marker box files must "
                    f"not overlap - every downstream join is by (scene_uid, "
                    f"roi_index) and would silently pair nuclei with the wrong "
                    f"discs. If these markers are one multi-channel scan, the "
                    f"study's acquisition.layout should be `multiplex`.")
            uids[u] = m
        out.extend(rows)
    return out

BASE_PX_UM = CONFIG["pixel_size_um"]

# The curator writes sec_x/sec_y/sec_r already divided by the render scale, so
# they are canonical-grid pixels and this stage needs no scale factor of its own.
SEC_GRID = RF.GRID

#: The curator and this stage count pixels differently, and the difference is
#: half a grid pixel - about 16 um on a section, diagonally. The curator stores
#: what the mouse hit in canvas coordinates, where pixel i spans [i, i+1] and
#: its centre is i + 0.5 (04l: `(e.clientX - ox) / k`, exported as `v / K`).
#: Everything here - `grid_to_overview`, the matrix, 05c's membership test,
#: the 256 masks - indexes pixel CENTRES: pixel i is at i. Measured on the first
#: study before this was fixed: 3% of ROI nuclei and 6% of background-disc
#: nuclei sat on the wrong side of their shape's edge, with about as many
#: missing on the far side, so counts barely moved but the nuclei were the
#: wrong ones at the boundary.
CURATOR_PX_OFFSET = 0.5


def curator_to_grid(u, v):
    """A point as the curator stored it -> the same point as a grid index.

    Applied to every curated position (sec_x/sec_y and every sec_poly vertex)
    before it meets the matrix or a grid-indexed nucleus. Not to sec_r: a
    radius is a length, and a length has no origin to shift.
    """
    return (np.asarray(u, float) - CURATOR_PX_OFFSET,
            np.asarray(v, float) - CURATOR_PX_OFFSET)


# --------------------------------------------------------------------------
# the composition


def affine_from(fn):
    """The 2x3 matrix of an affine map, read off by evaluating it three times.

    `fn(u, v) -> (x, y)`. Composing six transforms symbolically is six chances
    to flip a sign or swap an axis, and every one of those errors produces a
    matrix that still looks like a matrix. Evaluating instead means the code
    that builds the map and the code that uses it are the same code.
    """
    o = np.asarray(fn(0.0, 0.0), float)
    du = np.asarray(fn(1.0, 0.0), float) - o
    dv = np.asarray(fn(0.0, 1.0), float) - o
    return np.array([[du[0], dv[0], o[0]],
                     [du[1], dv[1], o[1]]], float)


def apply_affine(M, u, v):
    u = np.asarray(u, float)
    v = np.asarray(v, float)
    return (M[0, 0] * u + M[0, 1] * v + M[0, 2],
            M[1, 0] * u + M[1, 1] * v + M[1, 2])


def invert_affine(M):
    A = M[:, :2]
    inv = np.linalg.inv(A)
    t = -inv @ M[:, 2]
    return np.hstack([inv, t.reshape(2, 1)])


#: The study's per-plate region renames (Atlas curator / Update atlas), read
#: once from <out_root>/atlas/<set>/changes.csv; misreads corrected first.
RENAMES = AP.RenameBook(OUT_ROOT)

#: What 05a appends to a region measured one side at a time.
SIDES = ("left", "right")


def measured_region(row):
    """The region a curated ROI is measured as: its own, or `<region>_left` /
    `<region>_right` when the export asked for the two sides of a bilateral
    region to be kept apart.

    The curator writes `side` (left/right as seen on the atlas plate, blank
    where the region is not drawn on both sides) and `split_sides` (1 when
    "Keep left and right separate" was ticked at export). The region column of
    the export itself is never suffixed - the curation has to find its atlas
    outline again when imported back - so the split happens here, and an
    export from before these columns existed measures as it always did.
    A known misread region name is corrected for the row's `plate_set`, and a
    region this study renamed on that plate in the Atlas curator (or that an
    Update atlas renamed) counts under its new name: `RENAMES`."""
    # Corrected for the plate set it was drawn on (atlas_polygons.REGION_ALIASES):
    # an export from before the Wullimann misreads were fixed names Dm "Om";
    # then the study's own per-plate renames (atlas_polygons.plate_renames).
    region = RENAMES.name(row.get("plate_set", ""), row.get("plate_id", ""), row.get("region", "") or "")
    side = (row.get("side") or "").strip().lower()
    if str(row.get("split_sides") or "").strip() in ("1", "true", "True") \
            and side in SIDES and region and not region.startswith("__"):
        return f"{region}_{side}"
    return region


def parse_poly(text):
    """The `sec_poly` cell as an (N, 2) array of canonical-grid points, or None.

    The curator writes `"x y;x y;..."` at 2dp in the canonical 256 frame - one
    cell rather than one row per vertex, so `roi_regions.csv` keeps its promise
    of one row per ROI and every downstream join by (scene_uid, roi_index) goes
    on meaning what it meant.

    Under three points is not a polygon and is treated as no polygon at all, so
    the caller refuses the row rather than bounding a shape with no interior.
    """
    if not text:
        return None
    pts = []
    for vtx in str(text).split(";"):
        xy = vtx.split()
        if len(xy) != 2:
            continue
        try:
            pts.append((float(xy[0]), float(xy[1])))
        except ValueError:
            return None
    return np.asarray(pts, float) if len(pts) >= 3 else None


def ring_crosses(pts):
    """True when the closed ring `pts` ((N, 2) array) crosses or touches itself.

    A crossed outline has no single area. `outline_area` takes the shoelace, in
    which a bowtie's two lobes cancel (area about 0), while 05c counts nuclei by
    even-odd membership, in which both lobes count - so the density 06a divides
    out of the two is inflated or infinite. The curator refuses such an outline
    since 2026-11-16; this catches one in an export written before that.

    The same test as the page's `ringCrosses`: consecutive repeats are dropped
    first (a double-click to close places one point twice), then every pair of
    non-neighbouring edges is checked, touching included - a ring pinched to a
    point can wind its two halves opposite ways, the same disagreement.
    """
    p = []
    for x, y in np.asarray(pts, float).tolist():
        if not p or p[-1] != [x, y]:
            p.append([x, y])
    while len(p) > 1 and p[0] == p[-1]:
        p.pop()
    n = len(p)
    if n < 4:
        return False

    def o(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return (v > 0) - (v < 0)

    def on(a, b, c):
        return (min(a[0], b[0]) <= c[0] <= max(a[0], b[0])
                and min(a[1], b[1]) <= c[1] <= max(a[1], b[1]))

    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue                    # neighbours through the closing edge
            c, d = p[j], p[(j + 1) % n]
            d1, d2, d3, d4 = o(c, d, a), o(c, d, b), o(a, b, c), o(a, b, d)
            if d1 * d2 < 0 and d3 * d4 < 0:
                return True
            if ((d1 == 0 and on(c, d, a)) or (d2 == 0 and on(c, d, b))
                    or (d3 == 0 and on(a, b, c)) or (d4 == 0 and on(a, b, d))):
                return True
    return False


def outline_area(X, Y):
    """Shoelace area of a closed outline, in the units of X and Y.

    Taken AFTER the map rather than before it and scaled: an affine multiplies
    every area by |det A|, so both routes agree, but doing it here means the
    same function measures a mapped circle and a mapped polygon and there is no
    second formula to keep in step.
    """
    return 0.5 * abs(float(np.dot(X, np.roll(Y, -1)) - np.dot(Y, np.roll(X, -1))))


def ellipse_axes(M, sr):
    """The two semi-axes, larger first, of the ellipse a grid circle of radius
    `sr` becomes under `M`, in the units of M's output.

    They are the singular values of the linear part, not the norms of its
    columns. The columns are the images of the grid's unit vectors, and their
    lengths equal the semi-axes only while they stay orthogonal - angle 0, 90,
    180 or 270. Rotate the same rectangular box by 45 degrees and the two
    columns come out the SAME length while the section is exactly as stretched
    as before: the column-norm reading says "circle" and overstates the area
    by 15% on a 944x1632 box. The singular values do not move with the angle.
    """
    s = np.linalg.svd(np.asarray(M, float)[:, :2], compute_uv=False)
    return float(s[0] * sr), float(s[1] * sr)


def anisotropy(M):
    """s_max / s_min of the linear part: 1.0 means a circle stays a circle."""
    a, b = ellipse_axes(M, 1.0)
    return a / b


def grid_to_overview(rep):
    """Map a point on the normalised 256 grid back to a pixel of the overview PNG.

    The inverse of `04a_reformat.reformat`, step by step and in reverse. The
    rotation convention is scipy's, measured rather than assumed: a point offset
    (dx, dy) from the input centre lands at

        x' =  dx*cos(a) + dy*sin(a)
        y' = -dx*sin(a) + dy*cos(a)

    from the centre of the reshaped output. Verified against
    `ndimage.rotate` over 16 angle/point combinations, worst error 0.08 px.
    """
    ws = rep["work_size"]
    th = np.radians(rep["angle"])
    cos, sin = np.cos(th), np.sin(th)
    cx_r, cy_r = (rep["rot_w"] - 1) / 2.0, (rep["rot_h"] - 1) / 2.0
    cw = (ws - 1) / 2.0

    def fn(u, v):
        # 6. resize side -> grid, undone. PIL maps source [0, side] onto
        #    [0, grid], so pixel CENTRES sit at (i + 0.5) * side/grid - 0.5.
        k = rep["side"] / float(rep["grid"])
        x = (u + 0.5) * k - 0.5
        y = (v + 0.5) * k - 0.5
        # 5. square pad
        x -= rep["ox"]
        y -= rep["oy"]
        # 4. crop to the tissue bounding box
        x += rep["x0"]
        y += rep["y0"]
        # 3. horizontal flip
        if rep["flip"]:
            x = (rep["rot_w"] - 1) - x
        # 2. rotation, about the centre of the working grid
        dx, dy = x - cx_r, y - cy_r
        wx = cw + (dx * cos - dy * sin)
        wy = cw + (dx * sin + dy * cos)
        # 1. the square resize of a rectangular overview - the anisotropic step
        px = (wx + 0.5) * rep["src_w"] / float(ws) - 0.5
        py = (wy + 0.5) * rep["src_h"] / float(ws) - 0.5
        return px, py

    return fn


# --------------------------------------------------------------------------
# inputs


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _about_this_study(path):
    """True when `path` names sections and all of them are in qc/focus.csv."""
    try:
        uids = {r.get("scene_uid", "") for r in load_csv(path)} - {""}
        known = {r["scene_uid"] for r in load_csv(FOCUS_CSV)}
    except (OSError, KeyError, csv.Error, UnicodeDecodeError):
        return False
    return bool(uids) and uids <= known


#: The copy main() keeps of the export it read, `roi_regions_used_<marker>.csv`
#: in REFORMAT_DIR. find_regions_csv (and the app's decision_file) skip it.
USED_COPY = re.compile(r"roi_regions_used_[^.]+\.csv\Z")


def used_copy_csv(marker):
    return os.path.join(REFORMAT_DIR, f"roi_regions_used_{marker}.csv")


def find_regions_csv(explicit):
    """Where the ROIs come from. The newest export wins.

    The curator runs in a browser and cannot be handed a path, so an export
    turns up in one of four places: the folder the operator picked for it, the
    reformat directory when the app filed it, the backup folder on this
    computer the app records when the output folder cannot be written
    (`curator_backup_dir`), or the download folder. Since
    2026-09-06 each export goes into its own `DD.MM.YYYY_HH.MM` folder and every
    file in it carries that stamp, so the search runs one level deep as well as
    flat - `roi_regions*.csv` still matches the stamped name, but not through a
    directory.

    Every candidate is collected and the newest mtime wins, rather than the
    reformat directory short-circuiting the search. That mattered the moment
    exports stopped writing an unsuffixed file there: the copy left over from
    the previous run is still on disk, and taking it because it exists would
    quietly analyse the old curation while a fresh export sat unread.
    """
    if explicit:
        return explicit
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    cand = []
    for root in (REFORMAT_DIR, EXPORT_DIR, BACKUP_DIR, downloads):
        if not root:
            continue
        found = (glob.glob(os.path.join(root, "roi_regions*.csv"))
                 + glob.glob(os.path.join(root, "*", "roi_regions*.csv")))
        # The download folder is shared with everything else the browser
        # saved, other studies' exports included. A file there is taken only
        # when every section it names is one of THIS study's - otherwise the
        # newest download, whatever it was, would be measured as this curation.
        if root == downloads:
            found = [p for p in found if _about_this_study(p)]
        # main() keeps a copy of the export it read under USED_COPY's name.
        # That matches the glob and is written after the export, so it is
        # always the newest file here: taken as an export, the next run would
        # re-read the last one without the roi_plates beside it - every
        # exclusion lost - however stale it is.
        cand += [p for p in found if not USED_COPY.match(os.path.basename(p))]
    if cand:
        return max(cand, key=os.path.getmtime)
    return None


def scene_rects(czi_path):
    """The scene bounding rectangles of one CZI, in native pixels.

    This is the only piece that cannot come from a CSV: the overview export
    read `czidoc.scenes_bounding_rectangle` at the time and did not record it.
    Header read only - it does not decode any pixels.
    """
    from pylibCZIrw import czi as pyczi
    with pyczi.open_czi(czi_path) as doc:
        return {int(k): (int(r.x), int(r.y), int(r.w), int(r.h))
                for k, r in doc.scenes_bounding_rectangle.items()}


# --------------------------------------------------------------------------


def analysis_set(regions, plates):
    """Which sections are measurable, and a full account of what was dropped.

    Four conditions, and each rejects for a different reason:

      * at least one ROI - there is nothing to measure otherwise;
      * at least one BACKGROUND disc - the positivity cut is per section and is
        read against that section's own background, so a section without one has
        no reference of its own. Borrowing another section's would silently
        substitute a different piece of tissue for the control;
      * not excluded - `excluded` is the operator's own judgement recorded in
        roi_plates.csv, and measuring a section they threw out would quietly
        overrule it;
      * still carried - `not_carried` marks a curated section no reformat_index
        holds any more, which build() could not place.

    Reported rather than filtered silently, because the counts are a result in
    their own right: how many sections were curated but cannot be used, and why,
    is exactly what someone reading the dataset will ask.
    """
    roi, bg = {}, {}
    for r in regions:
        u = r["scene_uid"]
        d = bg if r.get("roi_kind") == "background" else roi
        d[u] = d.get(u, 0) + 1
    excluded = {r["scene_uid"] for r in plates if r.get("excluded") == "1"}
    # `not_carried` (04l, since 2026-11-16): a curated section that no
    # reformat_index carries any more - 04a has excluded it or never made it.
    # Not the operator's exclusion, so not folded into `excluded`, but just as
    # unplaceable: build() would find no index row and fail the run on it.
    gone = {r["scene_uid"] for r in plates if r.get("not_carried") == "1"}

    keep, dropped = [], []
    for u in sorted(set(roi) | set(bg)):
        if u in excluded:
            dropped.append((u, "excluded by the operator"))
        elif u in gone:
            dropped.append((u, "not carried by the pipeline (in no reformat_index)"))
        elif not roi.get(u):
            dropped.append((u, f"no ROI ({bg.get(u, 0)} background only)"))
        elif not bg.get(u):
            dropped.append((u, f"no background disc ({roi[u]} ROIs)"))
        else:
            keep.append(u)
    return keep, dropped, roi, bg


def frame_tables():
    """(focus, manifest, reformat index) by uid: what section_frame reads."""
    focus = {r["scene_uid"]: r for r in load_csv(FOCUS_CSV)}
    man = {r["scene_uid"]: r for r in load_csv(MANIFEST_CSV)}

    # manual_rotation / manual_flip are what 04a passed as extra_angle / flip,
    # and `angle` is what came out. Both are needed: the first to reproduce the
    # geometry, the second to prove it was reproduced.
    #
    # EVERY marker's index, from the writer's own expression. This was the
    # literal pair ("AF568", "AF488") with the filename chosen by a literal
    # `if marker == "AF488"`, so for any other study only the UNSUFFIXED index
    # was opened - and under `paired` that file belongs to the SECOND declared
    # marker. Every uid of the first then fell into `skipped` as "not in
    # focus.csv / manifest / reformat_index", and an EMPTY roi_boxes_<marker>.csv
    # reached 05c. A CSV with a header and no rows raises nothing.
    #
    # Under `multiplex` marker_paths hands back the same unsuffixed file for
    # every marker, so this reads it once per marker and overwrites each id
    # with itself - harmless, and cheaper than a special case that could drift.
    index = {}
    for _m in MARKERS:
        p = RF.marker_paths(_m)["index"]
        if os.path.exists(p):
            for r in load_csv(p):
                if r["kind"] == "section":
                    index[r["id"]] = r
    return focus, man, index


def section_rep(uid, focus, man, index):
    """The reformat half of `section_frame`: 04a's geometry of one section
    rebuilt and checked against the recorded angle, with no CZI touched.

    Returns ({"f", "m", "ix", "rep", "extra", "um_px"}, None) or (None, reason).
    The ROI curator's area warning (04l) needs only this much: the area factor
    below depends on the grid -> overview map, not on where the scene sits.
    """
    wait_if_gone(uid)
    f, m, ix = focus.get(uid), man.get(uid), index.get(uid)
    if not (f and m and ix):
        return None, "not in focus.csv / manifest / reformat_index"
    src = os.path.join(OVERVIEW_DIR, f["animal"], f["marker_channel"],
                       uid + "_DAPI.png")
    if not present(src, uid):
        return None, "overview PNG missing"

    extra = float(ix.get("manual_rotation") or 0)
    flip = (ix.get("manual_flip") or "0") == "1"
    art = RF.load_artifact(uid, (RF.WORK_SIZE, RF.WORK_SIZE))
    cen = RF.load_censor(uid, (RF.WORK_SIZE, RF.WORK_SIZE))
    rep = {}
    out = RF.reformat(src, light_background=False, extra_angle=extra, flip=flip,
                      artifact=art, censor=cen, report=rep)
    if out is None:
        return None, "reformat produced no tissue mask"

    # The one check that says the geometry reproduced is the RECORDED one.
    # 04a rounded it to 1 dp on the way into the index.
    recorded = float(ix["angle"])
    if abs(((rep["angle"] - recorded + 180) % 360) - 180) > 0.06:
        return None, f"angle {rep['angle']:.2f} != recorded {recorded:.2f}"
    return {"f": f, "m": m, "ix": ix, "rep": rep, "extra": extra,
            "um_px": float(f["um_px"])}, None


def area_factor(rep, um_px):
    """um^2 on the slide per curator grid unit^2, for one section.

    The curator draws each section in its own 256 grid - cropped to the tissue
    and resized - so a grid area means a different slide area on every section.
    An affine scales every area by |det| of its linear part, and the grid ->
    overview map times the overview's um/px is that linear part in um.
    """
    L = affine_from(grid_to_overview(rep))[:, :2]
    return abs(float(np.linalg.det(L))) * float(um_px) ** 2


def area_factor_from_geometry(row):
    """The same factor read off a roi_geometry row (grid -> CZI pixel matrix)."""
    det = (float(row["m00"]) * float(row["m11"])
           - float(row["m01"]) * float(row["m10"]))
    return abs(det) * float(row["native_um_px"]) ** 2


def section_frame(uid, focus, man, index, rect_cache):
    """The grid -> CZI map of one section, rebuilt exactly as 04a built it.

    Returns (frame, None), frame = {"f", "m", "rep", "extra", "um_px", "czi",
    "si", "rect": (rx, ry, rw, rh), "M"} with M the 2x3 canonical grid (u, v)
    -> absolute CZI pixel map, or (None, reason) when the section cannot be
    placed. `rect_cache` is {czi file: scene rectangles} shared across calls.
    Shared by build() and 04s (the tissue outlines), so the outlines and the
    ROIs are carried to the slide by one geometry.
    """
    sr, why = section_rep(uid, focus, man, index)
    if sr is None:
        return None, why
    f, m, rep, extra = sr["f"], sr["m"], sr["rep"], sr["extra"]

    # overview pixel -> CZI pixel. The overview was read with
    # zoom = pixel_size_um / um_px over the scene's bounding rectangle, so
    # undoing it is a scale and an origin shift.
    um_px = float(f["um_px"])
    scale = um_px / BASE_PX_UM
    czi = m["file"]
    if czi not in rect_cache:
        path = os.path.join(CONFIG["source_dir"], czi)
        # A CZI that cannot be opened because the drive dropped is waited
        # for and read again, not cached as an error: that would skip
        # every section on it. One that fails with the folder there is.
        wait_if_gone(czi)
        try:
            rect_cache[czi] = per_slide(lambda path=path: scene_rects(path),
                                        label=f"{czi} (scene rectangles)")
        except Exception as exc:                      # noqa: BLE001
            if is_stop(exc):
                raise
            rect_cache[czi] = {"_error": str(exc)}
    rects = rect_cache[czi]
    si = int(m["scene_index"])
    if "_error" in rects or si not in rects:
        return None, ("no scene rectangle: "
                       + rects.get("_error", f"scene {si} absent"))
    rx, ry, rw, rh = rects[si]

    # A cheap consistency check on the whole chain: the overview PNG should
    # be the scene rectangle at the recorded scale. If these disagree the
    # section was exported against a different rectangle than the one being
    # read now, and every coordinate below would be silently offset.
    exp_w, exp_h = round(rw / scale), round(rh / scale)
    if abs(exp_w - rep["src_w"]) > 2 or abs(exp_h - rep["src_h"]) > 2:
        return None, (f"overview {rep['src_w']}x{rep['src_h']} does not "
                       f"match scene rect {exp_w}x{exp_h} at {um_px} um/px")

    g2o = grid_to_overview(rep)
    M = affine_from(lambda u, v: (lambda p: (rx + p[0] * scale,
                                             ry + p[1] * scale))(g2o(u, v)))
    return {"f": f, "m": m, "rep": rep, "extra": extra, "um_px": um_px,
            "czi": czi, "si": si, "rect": (rx, ry, rw, rh), "M": M}, None


#: The most of an ROI's area, on a half of a scene cut in two (ls_split), that
#: may lie over the cut line. 05c reads every ROI box whole for the section's
#: brightness range, so more would pull the neighbour section into the half.
SPLIT_SPILL_MAX = 0.05


def spill_fraction(uid, rep, U, V, rec):
    """The share of the ROI outline (U, V) on half `uid` lying in the other half.

    None for a section that was never cut, without looking at the record. The
    ROI's inside is sampled on a 48 x 48 grid over its bounding box in the
    curator frame, mapped to the overview with the section's own reformat.
    """
    if SP.parent_of(uid) is None:
        return None
    lo = SP.line_of(rec, uid)
    if lo is None:
        return None
    pts, size = lo
    U, V = np.asarray(U, float), np.asarray(V, float)
    gu, gv = np.meshgrid(np.linspace(U.min(), U.max(), 48),
                         np.linspace(V.min(), V.max(), 48))
    ring = list(zip(U.tolist(), V.tolist()))
    keep = SP._inside(ring, gu, gv)
    if not keep.any():
        return 0.0
    x, y = grid_to_overview(rep)(*curator_to_grid(gu[keep], gv[keep]))
    return float((~SP.in_half(pts, size, SP.part_of(uid), x, y)).mean())


def build(regions_csv, limit=None, plates_csv=None, require_background=True,
          marker=None, refused=None, no_shape=None, spilled=None):
    regions = load_csv(regions_csv)
    # One marker's rows of an export that carries several - see main(). The
    # paired markers' uids are disjoint, so the plates' `excluded` flags need no
    # such filter: another marker's uid never matches one of these.
    if marker is not None:
        regions = [r for r in regions if (r.get("marker") or "").strip() == marker]
    # THE MARKER THESE BOXES ARE FOR, which is the one this run is placing -
    # `marker` when main() split a several-marker export, else the one
    # use_marker() pointed the paths at. Captured here, before the index loop
    # below rebinds a name of the same spelling.
    placing = marker if marker is not None else MARKER
    plates = load_csv(plates_csv) if (plates_csv and os.path.exists(plates_csv)) else []
    # Per section, whether its plate is an interpolated suggestion (04l), for
    # the ROI area check. Blank when the export has no such column.
    interp = {p["scene_uid"]: (p.get("plate_interpolated") or "").strip()
              for p in plates if p.get("scene_uid")}

    if require_background:
        keep, dropped, n_roi, n_bg = analysis_set(regions, plates)
        by_reason = {}
        for _u, wh in dropped:
            k = wh.split(" (")[0]
            by_reason[k] = by_reason.get(k, 0) + 1
        print(f"analysis set: {len(keep)} sections of {len(keep) + len(dropped)} curated")
        for k, n in sorted(by_reason.items()):
            print(f"    dropped {n:3d}: {k}")
        kept = set(keep)
        regions = [r for r in regions if r["scene_uid"] in kept]
    else:
        # --all-sections takes every section the curation names, excluded or
        # not - but a not_carried one has no reformat_index row to be placed
        # from, so it is left out here too, and said.
        gone = {r["scene_uid"] for r in plates if r.get("not_carried") == "1"}
        n_gone = len({r["scene_uid"] for r in regions} & gone)
        if n_gone:
            print(f"    dropped {n_gone:3d}: not carried by the pipeline")
            regions = [r for r in regions if r["scene_uid"] not in gone]
    focus, man, index = frame_tables()

    uids = sorted({r["scene_uid"] for r in regions if r.get("scene_uid")})
    if limit:
        uids = uids[:limit]

    geom_rows, box_rows, skipped = [], [], []
    # ROI rows carrying no geometry at all - see below. The caller's list when
    # it passes one (`no_shape`), for the same reason as `refused`.
    shapeless = no_shape if no_shape is not None else []
    # Polygon rows whose outline crosses itself. The caller's list when it
    # passes one (`refused`), so _place_marker can fail the run on them without
    # build() changing what it returns to every other caller.
    crossed = refused if refused is not None else []
    # ROIs on a half of a cut scene reaching over the cut line (spill_fraction).
    over_cut = spilled if spilled is not None else []
    split_rec = SP.load(OUT_ROOT)
    rect_cache = {}

    for n, uid in enumerate(uids, 1):
        # Before anything is looked for - the overview, the CZI: a drive that
        # has dropped is waited for here, not reported as a file missing.
        fr, why = section_frame(uid, focus, man, index, rect_cache)
        if fr is None:
            skipped.append((uid, why))
            continue
        f, rep, extra, um_px = fr["f"], fr["rep"], fr["extra"], fr["um_px"]
        czi, si, M = fr["czi"], fr["si"], fr["M"]
        rx, ry, rw, rh = fr["rect"]

        # The `marker` column every row below carries, and 06a's join key.
        # Under `paired` a section belongs to one marker and focus.csv says
        # which, so that is kept exactly as it was. Under `multiplex` focus.csv
        # has ONE row per scan and its `marker_channel` is the scan's second
        # channel - the same marker for every pass. Stamping that put the first
        # marker's name on every marker's boxes: roi_boxes_<second>.csv said
        # <first> on every row, 06a.split_by_marker pooled both files into one
        # group, and the second marker's nuclei had no discs. The directory the
        # overview is read from above stays focus.csv's; only the label is the
        # run's.
        stamp = (f["marker_channel"] if LAYOUT == CH.LAYOUT_PAIRED
                 else placing)

        geom_rows.append({
            "scene_uid": uid, "animal": f["animal"], "marker": stamp,
            "czi_file": czi, "scene_index": si,
            "scene_x": rx, "scene_y": ry, "scene_w": rw, "scene_h": rh,
            "overview_um_px": um_px, "native_um_px": BASE_PX_UM,
            "src_w": rep["src_w"], "src_h": rep["src_h"],
            "work_size": rep["work_size"],
            "angle_deg": round(rep["angle"], 4), "flip": int(rep["flip"]),
            "manual_rotation_deg": extra,
            "rot_w": rep["rot_w"], "rot_h": rep["rot_h"],
            "crop_x0": rep["x0"], "crop_y0": rep["y0"],
            "crop_w": rep["crop_w"], "crop_h": rep["crop_h"],
            "pad_side": rep["side"], "pad_ox": rep["ox"], "pad_oy": rep["oy"],
            "grid": rep["grid"],
            # grid (u,v) -> CZI absolute pixel (x,y)
            "m00": M[0, 0], "m01": M[0, 1], "m02": M[0, 2],
            "m10": M[1, 0], "m11": M[1, 1], "m12": M[1, 2],
            # How anisotropic this section is: the ratio of the two singular
            # values of the linear part (see `ellipse_axes` for why not the
            # column norms). 1.0 would mean a circle stays a circle.
            "anisotropy": round(anisotropy(M), 4),
        })

        for r in regions:
            if r["scene_uid"] != uid:
                continue
            sx, sy = float(r["sec_x"]), float(r["sec_y"])
            sr = float(r["sec_r"] or 0)
            poly = parse_poly(r.get("sec_poly", ""))
            # The ROI outline mapped point by point, then bounded. Mapping a
            # radius would assume the map is a similarity, and it is not - and
            # that is exactly why a polygon needs nothing new here. A disc was
            # already being turned into a 128-point outline before it was
            # mapped; a drawn region arrives as an outline already.
            # A crossed outline is refused, not measured: its shoelace area
            # and 05c's even-odd count disagree (see ring_crosses), so any
            # density built from the two would be wrong. Named, like a
            # shapeless row, so the operator knows which region to redraw.
            if poly is not None and ring_crosses(poly):
                crossed.append((uid, r.get("region", "")))
                continue
            if poly is not None:
                U, V = poly[:, 0], poly[:, 1]
            elif sr > 0:
                t = np.linspace(0, 2 * np.pi, 128, endpoint=False)
                U, V = sx + sr * np.cos(t), sy + sr * np.sin(t)
            else:
                # Neither a radius nor a ring. Refused rather than guessed at,
                # the same way a section whose geometry cannot be reconstructed
                # is refused: a zero-area ROI would reach 06a as a division by
                # zero, or worse, as a density of nothing per nothing.
                #
                # Counted apart from `skipped`, which everywhere else in this
                # stage means a whole SECTION was dropped. Folding a bad row
                # into that number would report a section as lost when it was
                # measured perfectly well.
                shapeless.append((uid, r.get("region", "")))
                continue
            spill = spill_fraction(uid, rep, U, V, split_rec)
            if spill is not None and spill > SPLIT_SPILL_MAX:
                over_cut.append((uid, r.get("region", ""), spill))
                continue
            X, Y = apply_affine(M, *curator_to_grid(U, V))
            cx, cy = apply_affine(M, *curator_to_grid(sx, sy))
            x0, x1 = int(np.floor(X.min())), int(np.ceil(X.max()))
            y0, y1 = int(np.floor(Y.min())), int(np.ceil(Y.max()))
            # A polygon has no semi-axes. They describe the ellipse a CIRCLE
            # becomes, and leaving them blank is the honest way to say the
            # question does not apply - writing the bounding box's half-widths
            # there would put a number in a column 06a reads as an area.
            ax_a, ax_b = ellipse_axes(M, sr) if poly is None else (None, None)
            box_rows.append({
                "scene_uid": uid, "animal": f["animal"], "marker": stamp,
                "roi_kind": r.get("roi_kind") or "roi",
                "region": measured_region(r), "seed_n": r.get("seed_n", ""),
                "sec_x": sx, "sec_y": sy, "sec_r": sr,
                "czi_file": czi, "scene_index": si,
                "czi_cx": round(float(cx), 2), "czi_cy": round(float(cy), 2),
                "czi_x0": x0, "czi_y0": y0,
                "czi_w": x1 - x0, "czi_h": y1 - y0,
                # The two semi-axes in um, larger first, so a glance says how
                # big the ROI really is and how far from circular the mapping
                # made it. 06a takes pi*a*b from these as the ROI area.
                "axis_a_um": "" if ax_a is None else round(ax_a * BASE_PX_UM, 1),
                "axis_b_um": "" if ax_b is None else round(ax_b * BASE_PX_UM, 1),
                # The area as measured, whatever the shape. pi*a*b for a disc,
                # the shoelace over the mapped vertices for a polygon - which is
                # the true area of the mapped shape, since an affine scales
                # every area by |det A| and the shoelace is taken AFTER the map.
                "area_um2": round(outline_area(X, Y) * BASE_PX_UM ** 2, 1)
                            if poly is not None
                            else round(np.pi * ax_a * ax_b * BASE_PX_UM ** 2, 1),
                # The shape carried through, so 05c can decide membership with
                # the same outline this box was cut from.
                "roi_shape": "polygon" if poly is not None else "disc",
                "sec_poly": r.get("sec_poly", "") or "",
                # For the ROI area check (05d): which plate, side and lobe this
                # box is, as the curator exported them, so 05d joins by row and
                # not by position. APPENDED, blank from an export that predates
                # them; nothing measured reads them.
                "plate_id": r.get("plate_id", "") or "",
                "side": r.get("side", "") or "",
                "part": r.get("part", "") or "",
                "roi_n": r.get("roi_n", "") or "",
                "plate_interpolated": interp.get(uid, ""),
            })

        if n % 25 == 0:
            print(f"\r  {n}/{len(uids)} sections", end="")

    print(f"\r  {len(uids)} sections                    ")
    if shapeless:
        print(f"  REFUSED {len(shapeless)} ROI rows carrying neither sec_r nor "
              f"sec_poly - no shape, so no area and no box:")
        for _u, _reg in shapeless[:10]:
            print(f"    {_u} {_reg}")
        if len(shapeless) > 10:
            print(f"    ... and {len(shapeless) - 10} more")
    if over_cut:
        print(f"  REFUSED {len(over_cut)} ROI row(s) on a cut scene reaching more than "
              f"{100 * SPLIT_SPILL_MAX:.0f}% over the cut line into the other section:")
        for _u, _reg, _f in over_cut[:10]:
            print(f"    {_u} {_reg} ({100 * _f:.0f}% over the line)")
        if len(over_cut) > 10:
            print(f"    ... and {len(over_cut) - 10} more")
    if crossed:
        print(f"  REFUSED {len(crossed)} polygon ROI row(s) whose outline crosses or touches "
              f"itself - no single area, so not placed:")
        for _u, _reg in crossed[:10]:
            print(f"    {_u} {_reg}")
        if len(crossed) > 10:
            print(f"    ... and {len(crossed) - 10} more")
    return geom_rows, box_rows, skipped


# --------------------------------------------------------------------------
# verification


def verify(n_sections=6):
    """Check the composed map against the transform it claims to invert.

    Push two coordinate planes - one holding x, one holding y - through the
    SAME rotate, flip, crop, pad and resize that `reformat` applied, then ask
    the analytic map for the same answer. A linear ramp under linear
    interpolation is exact, so in the interior the two should agree to floating
    point. Where the rotation's NaN border bleeds in, the planes go NaN and
    those pixels exclude themselves.

    This replaced a dot-planting test that measured its own noise. Planting a
    bright disc in the overview and finding it again sounds direct, but the
    centroid of a blob that has been rotated, cropped and downsampled twice is
    good to about a pixel, and near the tissue edge - where `reformat` zeroes
    everything outside the silhouette - it is dragged inward by five. That read
    as a 148 um transform error and was nothing of the kind. Coordinate planes
    have no such problem: they perturb nothing and they cover every pixel of the
    frame rather than six of them.

    **The floor is PIL, and it is not zero.** Measured on a pure linear ramp,
    with no composition involved at all:

        ndimage.rotate(order=1)     mean 4.4e-06  max 1.5e-05   (float32 noise)
        PIL resize BILINEAR 313->256  mean 4.0e-02  max 1.2e-01

    So `reformat`'s own downscale deviates from the ideal centre-aligned mapping
    by up to about 0.12 px, and no inverse can do better than that. The whole
    residual below is that filter. 0.15 grid px is 3.7 um on the slide - half a
    nucleus, 1% of an ROI radius - so the tolerance is set to catch a broken
    composition, which would be a whole pixel or more, rather than to chase a
    number the resampler will not give back.
    """
    focus = {r["scene_uid"]: r for r in load_csv(FOCUS_CSV)}
    # Every marker's index, named by the writer. The literal pair that was here
    # undid the filter below one level up: it only ever found the unsuffixed
    # file, so for any study but the first `want` came out empty, the fallback took
    # the OTHER marker's sections, and main() had already printed the requested
    # marker as the heading. The filter was fixed; the list feeding it was not.
    index = {}
    for marker in MARKERS:
        p = RF.marker_paths(marker)["index"]
        if os.path.exists(p):
            for r in load_csv(p):
                if r["kind"] == "section":
                    index[r["id"]] = r

    from scipy import ndimage

    # THIS MARKER'S SECTIONS. Both reformat indices are loaded above, so
    # without the filter the sample is whichever uids happen to come first in a
    # merged dict - which made `--verify --marker AF488` print AF488 and then
    # check a mixture. The composed map is the same code for both markers, so
    # this changes nothing about what is being tested; it changes whether the
    # heading is true.
    want = [u for u in index if u in focus
            and focus[u].get("marker_channel") == MARKER]
    uids = (want or [u for u in index if u in focus])[:n_sections]
    if not want:
        print(f"  (no {MARKER} sections in focus.csv - sampling whatever is there)")
    worst = 0.0
    checked = 0
    for uid in uids:
        f, ix = focus[uid], index[uid]
        src = os.path.join(OVERVIEW_DIR, f["animal"], f["marker_channel"],
                           uid + "_DAPI.png")
        if not os.path.exists(src):
            continue
        extra = float(ix.get("manual_rotation") or 0)
        flip = (ix.get("manual_flip") or "0") == "1"
        rep = {}
        if RF.reformat(src, light_background=False, extra_angle=extra, flip=flip,
                       report=rep) is None:
            continue

        ws = rep["work_size"]
        ramp_x = np.tile(np.arange(ws, dtype=np.float32), (ws, 1))
        ramp_y = np.tile(np.arange(ws, dtype=np.float32).reshape(-1, 1), (1, ws))

        def carry(A):
            R = ndimage.rotate(A, rep["angle"], order=1, reshape=True, cval=np.nan)
            if R.shape != (rep["rot_h"], rep["rot_w"]):
                return None
            if rep["flip"]:
                R = R[:, ::-1]
            C = R[rep["y0"]:rep["y0"] + rep["crop_h"],
                  rep["x0"]:rep["x0"] + rep["crop_w"]]
            P = np.full((rep["side"], rep["side"]), np.nan, np.float32)
            P[rep["oy"]:rep["oy"] + rep["crop_h"],
              rep["ox"]:rep["ox"] + rep["crop_w"]] = C
            return np.asarray(Image.fromarray(P).resize(
                (rep["grid"], rep["grid"]), Image.BILINEAR))

        XG, YG = carry(ramp_x), carry(ramp_y)
        if XG is None or YG is None:
            print(f"  {uid}: rotation shape disagreed - skipped")
            continue

        # The analytic map, stopped before the anisotropic overview rescale so
        # both sides are in the same 400-grid units.
        th = np.radians(rep["angle"])
        cos, sin = np.cos(th), np.sin(th)
        cxr, cyr = (rep["rot_w"] - 1) / 2.0, (rep["rot_h"] - 1) / 2.0
        cw = (ws - 1) / 2.0
        k = rep["side"] / float(rep["grid"])
        vs, us = np.mgrid[:rep["grid"], :rep["grid"]]
        x = (us + 0.5) * k - 0.5 - rep["ox"] + rep["x0"]
        y = (vs + 0.5) * k - 0.5 - rep["oy"] + rep["y0"]
        if rep["flip"]:
            x = (rep["rot_w"] - 1) - x
        dx, dy = x - cxr, y - cyr
        pu = cw + (dx * cos - dy * sin)
        pv = cw + (dx * sin + dy * cos)

        ok = np.isfinite(XG) & np.isfinite(YG)
        if ok.sum() < 1000:
            continue
        err = np.hypot(pu - XG, pv - YG)[ok]
        w = float(np.percentile(err, 99.9))
        worst = max(worst, w)
        checked += 1
        print(f"  {uid}  angle {rep['angle']:7.2f}  flip {int(rep['flip'])}  "
              f"{ok.sum():6d} px checked   mean {err.mean():.2e}  "
              f"p99.9 {w:.2e}  max {err.max():.2e}")

    print(f"\n  {checked} sections, worst p99.9 error {worst:.2e} grid px")
    return worst, checked


def verify_czi(limit=4):
    """Check the other half of the chain: overview pixel -> CZI pixel.

    The coordinate-plane test above proves the map from the 256 grid back to the
    overview PNG. It says nothing about the step after it, which is where a
    wrong scene rectangle would hide - and that step is the one carrying every
    coordinate onto the actual slide.

    So re-read the CZI over the recorded scene rectangle at the recorded zoom
    and compare with the overview PNG that was exported at the time. Shape must
    match exactly. Correlation is compared against the same images offset by
    20 px, because a high correlation on its own proves very little about
    alignment: two pictures of the same section correlate whatever the offset,
    and only the DROP when shifted says the registration is real.

    It does not reach 1.0 and should not - the export applied a frozen display
    range and the tile-field correction, so the stored PNG is a processed copy,
    not the raw read.
    """
    if not os.path.exists(GEOM_CSV):
        print(f"  (no {os.path.basename(GEOM_CSV)} yet - run the stage first)")
        return None, 0
    rows = load_csv(GEOM_CSV)[:limit]
    worst_drop = 1.0
    checked = 0
    for g in rows:
        uid = g["scene_uid"]
        ov = os.path.join(OVERVIEW_DIR, g["animal"], g["marker"], uid + "_DAPI.png")
        path = os.path.join(CONFIG["source_dir"], g["czi_file"])
        # A CZI on a drive that has just dropped is waited for, not passed
        # over.
        if not (present(ov, uid) and present(path, g["czi_file"])):
            continue
        stored = np.asarray(Image.open(ov).convert("L")).astype(np.float64)
        rx, ry, rw, rh = (int(g[k]) for k in ("scene_x", "scene_y", "scene_w", "scene_h"))
        zoom = float(g["native_um_px"]) / float(g["overview_um_px"])
        from pylibCZIrw import czi as pyczi

        def unit(path=path, rx=rx, ry=ry, rw=rw, rh=rh, zoom=zoom, g=g):
            # Self-contained: a redo after a dropped drive opens the file again.
            with pyczi.open_czi(path) as doc:
                return CR.read_plane(doc, _Rect(rx, ry, rw, rh), DAPI_PLANE,
                                     scene=int(g["scene_index"]),
                                     zoom=zoom).astype(np.float64)

        a = per_slide(unit, label=f"{g['czi_file']} ({uid}, --verify)")
        same_shape = a.shape == stored.shape
        h, w = min(stored.shape[0], a.shape[0]), min(stored.shape[1], a.shape[1])
        r = np.corrcoef(stored[:h, :w].ravel(), a[:h, :w].ravel())[0, 1]
        rs = np.corrcoef(stored[:h - 20, :w - 20].ravel(),
                         a[20:h, 20:w].ravel())[0, 1]
        worst_drop = min(worst_drop, r - rs)
        checked += 1
        print(f"  {uid}  shape {'match' if same_shape else 'MISMATCH'} "
              f"{a.shape} vs {stored.shape}   aligned r={r:.3f}  "
              f"shifted r={rs:.3f}   drop {r - rs:.3f}")
        if not same_shape:
            worst_drop = -1.0
    print(f"\n  {checked} sections, smallest alignment margin {worst_drop:.3f}")
    return worst_drop, checked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="?", help="roi_regions.csv from the curator")
    ap.add_argument("--plates", help="roi_plates.csv, for the excluded flag "
                                     "(default: the sibling of the regions file)")
    ap.add_argument("--all-sections", action="store_true",
                    help="skip the analysis-set rule and take every section with "
                         "an ROI, background disc or not")
    ap.add_argument("--verify", action="store_true",
                    help="check the composed map against the real reformat")
    ap.add_argument("--limit", type=int, help="only the first N sections")
    ap.add_argument("--marker", choices=MARKERS, default=None,
                    help="which marker this export is for; inferred from the "
                         "export's own marker column when omitted")
    args = ap.parse_args()

    if args.verify:
        # --verify reads GEOM_CSV, and the marker is normally inferred from the
        # export - which --verify does not read. Without this it would check the
        # first marker's geometry and print PASS whatever --marker said.
        use_marker(args.marker or MARKER)
        print(f"marker: {MARKER}  ({os.path.basename(GEOM_CSV)})")
        print("grid -> overview  (coordinate planes through the same transform)")
        worst, checked = verify()
        if not checked:
            print("\nnothing could be checked")
            return 1
        # 0.3 grid px = 7.5 um on the slide. The measured floor is 0.15, set
        # entirely by PIL's resize filter (see verify's docstring), so this
        # leaves headroom over the floor while still failing loudly on a
        # composition error - a transposed axis or a dropped flip moves things
        # by tens of pixels, not tenths.
        ok = worst < 0.3
        print("  PASS" if ok else "  FAIL - the composed map does not match reformat")

        # The half the coordinate planes cannot reach.
        print("\noverview -> CZI  (re-read the scene rectangle and compare)")
        drop, n_czi = verify_czi()
        if n_czi:
            czi_ok = drop >= 0.3
            print("  PASS" if czi_ok else
                  "  FAIL - the scene rectangle does not align with the overview")
            ok = ok and czi_ok
        return 0 if ok else 1

    regions = find_regions_csv(args.regions)
    if not regions or not os.path.exists(regions):
        print("no roi_regions.csv found.\n"
              "Export from the ROI curator, then pass the path:\n"
              "    python 05a_roi_geometry.py \"C:/Users/you/Downloads/roi_regions.csv\"")
        return 1
    # THE MARKER COMES FROM THE EXPORT. The curator stamps it into every row,
    # so asking the operator to repeat it here is one more thing to get wrong -
    # and getting it wrong would write one marker's boxes to the other's file,
    # which is the exact failure the per-marker paths exist to prevent.
    # --marker is kept as an assertion, not as the source of truth.
    #
    # ONE EXPORT CAN CARRY BOTH MARKERS, and for a paired study that is the
    # normal case: 04l loads every marker into one page and its export walks
    # every section in it, while its --marker only picks the channel the page
    # opens on. This used to refuse such an export and ask for a single-marker
    # one that nothing can produce, so curating PCNA blocked 05a for the whole
    # study. Each marker's rows are now placed on their own, into that marker's
    # own files, exactly as a single-marker export would be.
    all_rows = load_csv(regions)
    seen_markers = sorted({(r.get("marker") or "").strip() for r in all_rows} - {""})
    if args.marker and seen_markers and args.marker not in seen_markers:
        print(f"--marker {args.marker} but the export says {seen_markers}. "
              f"Refusing rather than writing one marker's boxes to the other's "
              f"file.")
        return 1
    todo = [args.marker] if args.marker else (seen_markers or [MARKER])
    for marker in todo:
        if marker not in MARKERS:
            print(f"the export's marker is {marker!r}, not one of {MARKERS}")
            return 1
    # Filter by marker only when the export names more than one. A single-
    # marker export is taken whole, exactly as before - including an old one
    # whose rows carry no marker at all.
    split = len(seen_markers) > 1
    if split:
        unstamped = sum(1 for r in all_rows if not (r.get("marker") or "").strip())
        print(f"the export carries markers {seen_markers}; placing "
              f"{', '.join(todo)} each into its own files")
        if unstamped:
            print(f"  {unstamped} row(s) name no marker, so belong to none of "
                  f"them - not placed")

    plates = args.plates or regions.replace("roi_regions", "roi_plates")
    print(f"ROIs from {regions}")
    if os.path.exists(plates):
        print(f"exclusions from {plates}")
    else:
        print(f"NO plates CSV beside it ({os.path.basename(plates)}) - the operator's "
              f"exclusions cannot be honoured; pass --plates")

    # Every marker is attempted even when an earlier one fails, and a marker
    # that places nothing is NOT written: its existing boxes are curation-
    # derived work, and an empty file would silently replace them.
    failed = []
    for marker in todo:
        if _place_marker(marker, regions, plates, args,
                         only=marker if split else None):
            failed.append(marker)
    # The reason goes LAST, after every marker has printed its summary.
    # app/runner.py shows the last line printed as the failure, and the app
    # runs this with no --marker, so under `paired` a marker that failed and
    # one placed cleanly after it used to leave the second marker's "====="
    # separator as the reason.
    if failed and len(todo) > 1:
        print(not_placed_line(failed, todo))
    return 1 if failed else 0


def not_placed_line(failed, todo):
    """The closing "!!" line of a run over several markers, some failed.

    It used to say "the other marker(s) were placed" whatever happened - also
    when every marker failed and nothing was placed at all. Placed markers are
    named only when there are some.
    """
    placed = [m for m in todo if m not in failed]
    return (f"!! ROIs not placed for {', '.join(failed)} (see "
            f"{'that marker' if len(failed) == 1 else 'each marker'}'s output "
            f"above)"
            + (f"; {', '.join(placed)} {'was' if len(placed) == 1 else 'were'} "
               f"placed" if placed else "; no marker was placed")
            + ". This stage is not complete: fix the cause and run it again.")


def _place_marker(marker, regions, plates, args, only=None):
    """Place one marker's ROIs and write that marker's files. 1 on failure."""
    use_marker(marker)
    print(f"marker: {marker}")
    crossed, shapeless, spilled = [], [], []
    geom, boxes, skipped = build(regions, limit=args.limit, plates_csv=plates,
                                 require_background=not args.all_sections,
                                 marker=only, refused=crossed, no_shape=shapeless,
                                 spilled=spilled)
    if not geom:
        print(f"no {marker} section could be placed")
        if skipped:
            for uid, why in skipped[:10]:
                print(f"    {uid}: {why}")
        not_placed(marker, skipped, crossed, shapeless, spilled)
        return 1

    # Written to the SUFFIXED pair always, even when the legacy unsuffixed file
    # is what was read: the point is that a second marker cannot overwrite the
    # first, and that only holds once both live under their own names.
    #
    # A --limit run writes its pair beside the real one (trial_path) and stops
    # there: the archived export below describes the REAL boxes, and a trial
    # that replaced it would leave the record naming an export the boxes on
    # disk were not built from.
    geom_out = trial_path(geom_csv(marker), args.limit)
    box_out = trial_path(box_csv(marker), args.limit)
    for path, rows in ((geom_out, geom), (box_out, boxes)):
        IO.atomic_write_csv(path, rows, list(rows[0].keys()))
    if args.limit:
        print("=" * 72)
        print(f"--limit trial: {len(geom)} sections -> {geom_out}")
        print(f"               {len(boxes)} ROIs     -> {box_out}")
        print(f"  {os.path.basename(box_csv(marker))} is untouched; run without "
              f"--limit to write it")
        # A trial is for finding problems, so it names what it skipped too.
        if skipped:
            print(f"  SKIPPED {len(skipped)}:")
            for uid, why in skipped[:10]:
                print(f"    {uid}: {why}")
        print("=" * 72)
        # Only the N sections the trial was told to place can be skipped
        # here; the rest were never asked for, and are no failure.
        return not_placed(marker, skipped, crossed, shapeless, spilled)

    # Keep the export these boxes were built from, beside them.
    #
    # The default input is the newest ~/Downloads/roi_regions*.csv, which is
    # convenient and is not a record: the operator's download folder is not part
    # of the dataset, the file is one Ctrl+A away from being cleared, and
    # `roi_regions(7).csv` says nothing about which run consumed it. Every
    # number downstream traces back to this one file, so a copy of it lands in
    # out_root with a note saying where it came from and when.
    #
    # Copied, not moved: the browser may still be pointed at the original, and
    # taking it away would be a surprise. Overwritten each run, because the
    # boxes are too - the pair has to stay consistent, and a stale source
    # alongside fresh boxes would be worse than none.
    try:
        used = used_copy_csv(marker)
        if os.path.abspath(regions) != os.path.abspath(used):
            shutil.copyfile(regions, used)
        with open(os.path.join(REFORMAT_DIR, f"roi_regions_used_{marker}.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(
                f"source   : {os.path.abspath(regions)}\n"
                f"modified : {datetime.datetime.fromtimestamp(os.path.getmtime(regions)):%Y-%m-%d %H:%M:%S}\n"
                f"consumed : {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n"
                f"produced : {len(boxes)} boxes over {len(geom)} sections\n")
        print(f"  source     : {regions}")
        print(f"               copied to {used}")
    except OSError as exc:                                   # noqa: BLE001
        # Provenance is worth having and is not worth losing the run over.
        print(f"  (could not archive the source export: {exc})")

    kinds = {}
    for b in boxes:
        kinds[b["roi_kind"]] = kinds.get(b["roi_kind"], 0) + 1
    an = [g["anisotropy"] for g in geom]
    print("=" * 72)
    print(f"{len(geom)} sections -> {geom_csv(marker)}")
    print(f"{len(boxes)} ROIs     -> {box_csv(marker)}")
    print(f"  by kind    : {kinds}")
    print(f"  anisotropy : median {np.median(an):.2f}, range "
          f"{min(an):.2f}-{max(an):.2f}   (1.00 would mean circles stay circles)")
    if boxes:
        wpx = [b["czi_w"] for b in boxes]
        print(f"  ROI boxes  : median {int(np.median(wpx))} px across at "
              f"{BASE_PX_UM} um/px")
    if skipped:
        print(f"  SKIPPED {len(skipped)}:")
        for uid, why in skipped[:10]:
            print(f"    {uid}: {why}")
    print("=" * 72)
    return not_placed(marker, skipped, crossed, shapeless, spilled)


def not_placed(marker, skipped, crossed=(), shapeless=(), spilled=()):
    """1, with the reason as the last line printed, when sections were skipped.

    A section in `skipped` has ROIs the operator drew and no box: its angle
    did not reproduce, its overview or scene rectangle is missing, or it has
    no row to place it from. "SKIPPED n" used to be the whole of it and the
    run returned 0, so the app showed 05a done and 05c then measured a study
    with those sections silently missing. The boxes that were placed are
    written and stay; this only makes the gap a failure someone has to read.
    Sections left out by the analysis-set rule (no background disc) are not
    in `skipped` - that is the curation's own decision, printed by build().

    `crossed` are polygon ROIs refused because their outline crosses itself
    (see ring_crosses). The rest of their section is placed - its background
    disc included - so without this the section would look complete downstream
    with a region the operator drew silently missing. Same rule: the boxes that
    were placed are written, and the run fails with the count as its last line.

    `shapeless` are ROI rows with neither a radius nor an outline (only a
    damaged or legacy export has one). They are curated regions that will not
    be measured, exactly as a crossed polygon is, so they fail the run the same
    way; they were printed as REFUSED and the run returned 0.
    """
    if skipped:
        print(f"!! {len(skipped)} {marker} section(s) with ROIs NOT PLACED (see "
              f"SKIPPED above): their ROIs have no boxes, so 05c would not measure "
              f"them. Fix the cause and run this again.")
    if crossed:
        print(f"!! {len(crossed)} {marker} polygon ROI(s) REFUSED (outline crosses "
              f"or touches itself; see REFUSED above) - redraw them in the curator and export "
              f"again.")
    if shapeless:
        print(f"!! {len(shapeless)} {marker} ROI row(s) REFUSED (no shape: neither "
              f"sec_r nor sec_poly; see REFUSED above) - their regions will not be "
              f"measured. Redraw them in the curator and export again.")
    if spilled:
        print(f"!! {len(spilled)} {marker} ROI(s) REFUSED (on a scene cut in two, reaching "
              f"over the cut line; see REFUSED above) - redraw them inside their own "
              f"section in the curator and export again.")
    return 1 if (skipped or crossed or shapeless or spilled) else 0


if __name__ == "__main__":
    raise SystemExit(main())
