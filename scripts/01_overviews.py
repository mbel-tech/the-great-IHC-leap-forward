"""Stage 1 - export a browsable overview of every section, plus per-section QC.

Port of 01_overviews.groovy from Bio-Formats/Fiji to pylibCZIrw. Motivation:

  speed        0.25 s to open a file and 0.26 s per section, against ~56 s and
               ~9 s through Bio-Formats. The full dataset drops from ~5 hours
               to roughly 12 minutes.

  correctness  Bio-Formats' Memoizer caches reader state keyed on file path
               alone, so a reader saved in tile mode by another script came
               back in tile mode here and 238 sections silently exported as
               single 2040x2040 tiles instead of whole sections. pylibCZIrw has
               no such cache and no autostitch flag to get restored wrongly.

  exactness    sections come out at exactly 5.20 um/px. At zoom < 1 pylibCZIrw
               reads the stored ZEISS pyramid level and scales it; 5.2 um/px
               (zoom 1/8) lands exactly on a stored level, so these pixels ARE
               the 1/8 pyramid level (docs/czi-reading-audit.md, finding 2).
               The pixel SIZE is exact; snapping to the nearest stored level
               without that guarantee is why tissue_area_mm2 previously
               ranged 0.18-28.83 mm2 within one brain.

Display ranges are computed once from TISSUE pixels and then frozen dataset-wide.
Sampling the whole frame let the AF568 background - brighter than the brain on
many sections - pin the top of the range at 65535, leaving real tissue rendering
around 20/255.

Requires the Python 3.13 venv at <root>/work/czienv (pylibCZIrw has no cp314 wheel).

Run:  <root>/work/czienv/Scripts/python.exe 01_overviews.py
      ... --limit 20 --force
"""

import argparse
import csv
import hashlib
import json
import os
import sys
import time

import numpy as np
from PIL import Image
from pylibCZIrw import czi as pyczi

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import czi_read as CR  # noqa: E402
import ls_channels as CH  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_jsonio as JS  # noqa: E402
import ls_reagent_controls as RC  # noqa: E402
import ls_split as SP  # noqa: E402

# The one shared ls_drive (None when it cannot be loaded, and then every
# helper below behaves as this stage did before it existed): a slide read that
# fails because the USB drive went away waits for it and is redone.
DR = IO.drive_module()


def per_slide(fn, *, label):
    """Run one self-contained slide unit, redoing it after a dropped drive - also
    when the drive went during it without the unit failing (ls_drive's
    per_slide_settled): an atomic write inside it that waited for the drive
    leaves the slide's open CZI handles dead, and the next scene's read would
    otherwise be recorded as that scene's failure."""
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def present(path, label):
    """os.path.exists for a file on the drive (ls_drive's present): one that is
    absent because the drive has dropped is waited for and looked for again,
    never reported missing - even when the drive drops as it is looked for."""
    return DR.present(path, label) if DR is not None else os.path.exists(path)


def is_stop(exc):
    """True for ls_drive.Stopped, which a per-file `except Exception` must not
    record as that file's failure: the operator asked the stage to stop."""
    return DR is not None and isinstance(exc, DR.Stopped)


SOURCE_DIR = CONFIG["source_dir"]
OUT_ROOT = CONFIG["out_root"]
BASE_PX_UM = CONFIG["pixel_size_um"]
TARGET_UM = CONFIG["overview_target_um_per_px"]

OVERVIEW_DIR = os.path.join(OUT_ROOT, "overviews")
QC_DIR = os.path.join(OUT_ROOT, "qc")
RANGES_PATH = os.path.join(QC_DIR, "display_ranges.json")
QC_CSV = os.path.join(QC_DIR, "focus.csv")
# What 01k_saturation_raw.py used to be the only writer of. This stage reads the
# same two raw planes at the same zoom, so it writes them from the array it
# already holds; 01k is left as a backfill for sections exported before it did.
SAT_RAW_CSV = os.path.join(QC_DIR, "saturation_raw.csv")
# Every section this run could not export, and why. 04a's "unaccounted" check
# is built from focus.csv, so a section that never reached focus.csv - its CZI
# unplugged, still inside a zip, or unreadable - is invisible to it; this is
# where it is named instead. Rewritten every run, header only when nothing
# failed, so an old list cannot outlive the fix.
FAILURES_CSV = os.path.join(QC_DIR, "overview_failures.csv")
FAILURE_KEYS = ["scene_uid", "file", "animal", "marker_channel", "scene_index", "reason"]
CENSOR_RAW_DIR = os.path.join(QC_DIR, "censor_raw")
# Masks are written for every declared marker - see 01k on why AF488 too.
MASK_MARKERS = tuple(CH.marker_names(CONFIG))
SAT_RAW_KEYS = [
    "scene_uid", "file", "animal", "slide", "variant", "marker_channel",
    "scene_index", "section_order", "width", "height", "um_px", "zoom",
    # The scene origin in CZI stage pixels. Recorded here so 06f can map a
    # nucleus from czi_x/czi_y into this mask without reopening 222 CZIs.
    "rect_x", "rect_y", "rect_w", "rect_h",
    "saturated_fraction_raw", "saturated_fraction_dapi_raw",
    "saturated_fraction_corrected", "raw_over_corrected",
    "mask_path", "tilefield_applied", "reader",
    # The clip ceiling this row was measured against. 01k resumes past a row
    # only while the ceiling is still the same (01k.is_current).
    "ceiling"]

SAMPLE_SECTIONS = 120
SEED = 20260811
# Pulled in from 0.1/99.9: a few clipped pixels inside the mask would otherwise
# drag the top of the range back to 65535.
LO_PCT, HI_PCT = 1.0, 99.5

# Exact geometry, confirmed independently by pylibCZIrw's subblock enumeration
# and by parsing the CZI directory: 2040 px tiles on an 1836 px pitch.
PITCH_PX = 1836
FIELD_DIVISOR = 12

QC_KEYS = ["scene_uid", "file", "animal", "slide", "variant", "marker_channel",
           "scene_index", "section_order", "width", "height", "um_px",
           "tissue_threshold", "tissue_fraction", "tissue_area_mm2", "tissue_mean",
           "background_mean", "contrast", "focus_score", "saturated_fraction",
           "saturated_fraction_raw", "saturated_fraction_dapi_raw",
           "tilefield_applied", "reader",
           # Which display_ranges.json this section's PNGs were drawn with
           # (ranges_id). Resume skips a row only while it still matches - see
           # is_current.
           "display_ranges_id"]

#: The display_ranges_id of a row whose section failed in a run that had
#: already replaced it, e.g. a forced re-export. The row is kept - focus.csv
#: is the list of what was scanned - but it never reads as current, so the
#: next run retries the section and reports it again if it still fails.
FAILED_ID = "failed"


# ---------------------------------------------------------------- image helpers

def otsu(values):
    hist, edges = np.histogram(values, bins=512)
    hist = hist.astype(np.float64)
    centres = (edges[:-1] + edges[1:]) / 2.0
    w1, w2 = np.cumsum(hist), np.cumsum(hist[::-1])[::-1]
    valid = (w1 > 0) & (w2 > 0)
    m1 = np.cumsum(hist * centres) / np.maximum(w1, 1e-9)
    m2 = (np.cumsum((hist * centres)[::-1]) / np.maximum(w2[::-1], 1e-9))[::-1]
    var = w1 * w2 * (m1 - m2) ** 2
    var[~valid] = -1
    return float(centres[int(np.argmax(var))])


def tissue_threshold(image):
    """Log-space Otsu.

    DAPI runs a median near 500 against a 99.9th percentile near 30000. Plain
    Otsu maximises between-class variance by chasing that tail and returns a
    threshold above nearly every pixel; logs make the two populations
    comparably wide so the split lands between them.
    """
    sample = image[::3, ::3].ravel()
    positive = sample[sample > 0].astype(np.float64)
    if positive.size < 500:
        return float(image.max())
    return float(np.expm1(otsu(np.log1p(positive))))


def fold_index(length, downsample, field_n):
    """Field-grid index per pixel along one axis.

    Tile starts sit on exact multiples of the pitch from the scene origin, so
    the fold phase is zero and no alignment search is needed.
    """
    native = np.arange(length, dtype=np.float64) * downsample
    return (np.round((native % PITCH_PX) / FIELD_DIVISOR).astype(np.int64)) % field_n


def apply_tile_field(image, field, downsample):
    if field is None:
        return image
    n = field.shape[0]
    gain = field[np.ix_(fold_index(image.shape[0], downsample, n),
                        fold_index(image.shape[1], downsample, n))]
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(gain > 0.05, image.astype(np.float32) / gain, image)
    return np.clip(out, 0, 65535).astype(np.uint16)


def focus_score(image, mask):
    """Sobel-style edge energy inside tissue, normalised by brightness.

    Normalising stops a dim section being mistaken for a blurred one.
    """
    if not mask.any():
        return 0.0
    a = image.astype(np.float32)
    gy = np.abs(np.diff(a, axis=0, prepend=a[:1]))
    gx = np.abs(np.diff(a, axis=1, prepend=a[:, :1]))
    mean = float(a[mask].mean())
    if mean <= 0:
        return 0.0
    return float((gx + gy)[mask].mean() / mean)


def to_8bit(image, lo, hi):
    if hi <= lo:
        hi = lo + 1
    scaled = (image.astype(np.float32) - lo) * (255.0 / (hi - lo))
    return np.clip(scaled, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- czi access

def read_scene(czidoc, rect, channel, zoom, *, scene):
    """One scene, one channel, at the requested zoom, as 2-D uint16.

    Delegates to czi_read, which names the scene. Without that, a read of this
    rectangle composites whichever neighbouring scenes overlap it - which is
    2241 of the 2572 scenes in this dataset.
    """
    return CR.read_plane(czidoc, rect, channel, scene=scene, zoom=zoom)


def load_manifest():
    with open(os.path.join(OUT_ROOT, "manifest", "manifest_scenes.csv"),
              newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    # A marker list that names no scan writes no clipping masks here or in 01k,
    # and nothing says so until the ROI worklist comes out empty.
    CH.require_manifest_markers(CONFIG, rows, CONFIG_PATH)
    return rows


def load_tile_fields():
    fields = {}
    for c in (0, 1):
        p = os.path.join(QC_DIR, "flatfield", f"tilefield_c{c}.npy")
        if os.path.exists(p):
            fields[c] = np.load(p)
    if fields:
        print(f"tile fields loaded for channels {sorted(fields)}")
    else:
        print("no tile fields found - exporting UNCORRECTED")
    return fields


def load_ceilings():
    """file name -> clip ceiling, from the manifest.

    Recorded rather than assumed: 65535 is right here only because every channel
    of every file is genuinely 16-bit. A manifest written before 00_manifest
    recorded the column falls back to 65535 with a warning, so an old output
    directory still runs.
    """
    path = os.path.join(OUT_ROOT, "manifest", "manifest_files.csv")
    out = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                try:
                    out[r["file"]] = int(r["clip_ceiling"])
                except (KeyError, TypeError, ValueError):
                    continue
    if not out:
        print("  !! no clip_ceiling in the manifest - falling back to 65535; "
              "re-run 00_manifest.py to record it")
    return out


def ceiling_for(ceilings, fname):
    return ceilings.get(fname, 65535)


def write_qc(rows):
    """Atomic write, so an interrupted write cannot truncate the checkpoint."""
    if not rows:
        return
    tmp = QC_CSV + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=QC_KEYS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, QC_CSV)


def raw_clip_record(r, fname, rect, s, zoom, dapi_raw, mark_raw, mark_corrected,
                    ceiling):
    """One saturation_raw.csv row, writing the raw clipping mask on the way.

    Shared with 01k_saturation_raw.py, so the export and the backfill write the
    same row and the same mask from the same arrays: the 16-bit planes as read,
    before the tile field. Nothing here is resampled or rescaled further - but
    the planes are the stored 1/8 pyramid level (zoom 0.125), not native
    pixels, so a pixel counts as clipped only where the pyramid value reached
    the ceiling (docs/czi-reading-audit.md, finding 2; 01k measures the
    native/overview ratio).
    """
    clipped = mark_raw >= ceiling
    raw = float(clipped.mean())
    corrected = float((mark_corrected >= ceiling).mean())
    mask_path = ""
    if r["marker_channel"] in MASK_MARKERS:
        os.makedirs(CENSOR_RAW_DIR, exist_ok=True)
        mask_path = os.path.join(CENSOR_RAW_DIR, r["scene_uid"] + "_clipped.png")
        with IO.atomic_save(mask_path) as tmp:
            Image.fromarray((clipped * 255).astype(np.uint8)).save(tmp, format="PNG")
    h, w = mark_raw.shape
    return {
        "scene_uid": r["scene_uid"], "file": fname, "animal": r["animal"],
        "slide": r["slide"], "variant": r["variant"],
        "marker_channel": r["marker_channel"], "scene_index": s,
        "section_order": r["section_order"],
        "width": w, "height": h,
        "rect_x": rect.x, "rect_y": rect.y, "rect_w": rect.w, "rect_h": rect.h,
        "um_px": "%.2f" % (BASE_PX_UM / zoom), "zoom": "%.4f" % zoom,
        "saturated_fraction_raw": "%.6f" % raw,
        "saturated_fraction_dapi_raw": "%.6f" % float((dapi_raw >= ceiling).mean()),
        "saturated_fraction_corrected": "%.6f" % corrected,
        "raw_over_corrected": "%.3f" % (raw / corrected) if corrected > 0 else "",
        "mask_path": os.path.relpath(mask_path, OUT_ROOT) if mask_path else "",
        # The mask and the _raw columns are measured before the field.
        "tilefield_applied": 0,
        "reader": "pylibCZIrw",
        "ceiling": ceiling,
    }


def load_sat_raw():
    """saturation_raw.csv as uid -> row, or empty when there is none yet."""
    if not os.path.exists(SAT_RAW_CSV):
        return {}
    with open(SAT_RAW_CSV, newline="", encoding="utf-8") as fh:
        return {r["scene_uid"]: r for r in csv.DictReader(fh)}


def record_failures(failures, fname, rows, reason):
    """Name the file and every section lost with it, on screen and in the CSV."""
    print(f"\n  !! {fname}: {reason} - {len(rows)} section(s) not exported: "
          + ", ".join(r["scene_uid"] for r in rows))
    for r in rows:
        failures.append({**{k: r.get(k, "") for k in FAILURE_KEYS},
                         "file": fname, "reason": reason})


def mark_failed(qc_rows, failures):
    """focus.csv's rows, with every section that failed this run marked so it
    is retried. Returns the rows as a list, ready for write_qc.

    A section kept from an earlier run that this run tried and could not
    export - a forced re-export that hit a broken file - would otherwise keep
    a row that reads as done: the next plain run skipped it, rewrote
    overview_failures.csv without it, and the failure was gone.
    """
    for f in failures:
        row = qc_rows.get(f["scene_uid"])
        if row is not None:
            row["display_ranges_id"] = FAILED_ID
    return list(qc_rows.values())


#: The columns a kept row copies from the manifest on every run. They are not
#: measured from the image: 00 decides them, and a re-run of 00 (a confirmed
#: mounting convention, changed overrides, a re-scanned slide) can move them.
IDENTITY_KEYS = ("section_order", "slide", "variant")


def refresh_identity(by_uid, scenes, label):
    """Bring kept rows into line with the manifest as it is now, in place.

    Resume used to keep every row exactly as it was written, so after 00 was
    re-run focus.csv and saturation_raw.csv carried the old section_order,
    slide and variant - and 01d, 04b and every stage after them sort by
    section_order - and a row whose uid had left the manifest was never
    removed. Each kept row now takes IDENTITY_KEYS from its manifest row, and
    a row with no manifest row is dropped. Returns (refreshed, dropped).
    """
    current = {r["scene_uid"]: r for r in scenes}
    dropped = [u for u in by_uid if u not in current]
    for u in dropped:
        del by_uid[u]
    refreshed = 0
    for u, row in by_uid.items():
        want = {k: str(current[u].get(k, "")) for k in IDENTITY_KEYS}
        if any(str(row.get(k, "")) != v for k, v in want.items()):
            row.update(want)
            refreshed += 1
    if refreshed or dropped:
        print(f"  {label}: refreshed {refreshed} kept row(s) from the manifest "
              f"({', '.join(IDENTITY_KEYS)}), dropped {len(dropped)} whose section "
              f"is no longer in it")
    return refreshed, len(dropped)


def write_halves(parent_uid, halves, out_dir, d8, m8, rgb, clipped, qc_row, sat_row,
                 line=None):
    """Write the two halves of a scene cut in two (ls_split), from its pictures.

    Each half's overview PNGs (`_DAPI`, `_MARK`, `_RGB`) and its raw clipping
    mask are the parent's with the other side set to 0, at the parent's full
    size - 05a and 04o check an overview against the scene rectangle, and a
    cropped one would be refused. Nothing is resampled. Each half's focus.csv
    and saturation_raw.csv rows are the parent's measurement, copied with its
    own uid and section_order: an 8-bit picture cannot be measured again, and
    copying keeps a re-run of 01 identical to what 04y wrote.

    `line` = (points, (w, h)) in overview pixels; read from the record when
    not given (04y passes it before the record is written).

    Returns ({uid: focus row}, {uid: saturation row}).
    """
    line = line or SP.line_of(SP.load(OUT_ROOT), parent_uid)
    if line is None:
        raise RuntimeError(f"{parent_uid} has halves in the manifest but no cut in "
                           f"{SP.SPLITS_JSON} - re-run 04y or 00")
    pts, size = line
    h, w = d8.shape[:2]
    qc, sat = {}, {}
    for half in halves:
        u = half["scene_uid"]
        part = int(half.get("split_part") or SP.part_of(u))
        keep = SP.half_mask(pts, size, part, shape=(h, w))
        for img, kind in ((d8, "DAPI"), (m8, "MARK"), (rgb, "RGB")):
            out = img.copy()
            out[~keep] = 0
            IO.save_image(out, os.path.join(out_dir, f"{u}_{kind}.png"))
        if sat_row.get("mask_path") and clipped is not None:
            mask_path = os.path.join(CENSOR_RAW_DIR, u + "_clipped.png")
            with IO.atomic_save(mask_path) as tmp:
                Image.fromarray(((clipped & keep) * 255).astype(np.uint8)).save(tmp, format="PNG")
        qc[u] = dict(qc_row, scene_uid=u, section_order=half["section_order"])
        t = dict(sat_row, scene_uid=u, section_order=half["section_order"])
        if t.get("mask_path"):
            t["mask_path"] = (os.path.relpath(os.path.join(CENSOR_RAW_DIR, u + "_clipped.png"),
                                              OUT_ROOT) if clipped is not None else "")
        sat[u] = t
    return qc, sat


def write_sat_raw(by_uid):
    if by_uid:
        IO.atomic_write_csv(SAT_RAW_CSV, list(by_uid.values()), SAT_RAW_KEYS)


# ---------------------------------------------------------------- passes

def display_sample(scenes, lookup):
    """The sections the frozen display range is sampled from: SAMPLE_SECTIONS
    drawn with SEED from the stained scenes only.

    A reagent control (no primary, isotype, unstained) is dim by design, so
    drawing it into the sample would pull every stained section's range down.
    Which scenes are controls comes from config through `lookup`
    (ls_reagent_controls.expand), per scene and marker: a multiplex scene that
    is a control for one marker is still drawn for the other.
    """
    # A scene cut in two (ls_split) is drawn as the one scene it is, so a cut
    # never changes which sections set every other section's range.
    scenes = SP.collapse_rows(scenes)[0]
    pool = [r for r in scenes
            if not RC.is_control(lookup, r["scene_uid"], r["marker_channel"])]
    if scenes and not pool:
        raise SystemExit(
            f"every one of the {len(scenes)} section(s) in the manifest is a negative "
            f"reagent control, so there is no stained section to set the display range from. "
            f"Check reagent_controls in Set up.")
    rng = np.random.default_rng(SEED)
    rng.shuffle(pool)
    return pool[:SAMPLE_SECTIONS]


#: The key in display_ranges.json recording which (scene_uid, marker) the ranges
#: were sampled from. Not a channel: ranges_id and the readers skip "_" keys.
SAMPLED_KEY = "_sampled"


def channel_ranges(ranges):
    """The channel entries of display_ranges.json, without the sample record."""
    return {k: v for k, v in (ranges or {}).items() if not str(k).startswith("_")}


def sampled_controls(ranges, lookup):
    """The (uid, marker) a cached range was sampled from that are now confirmed
    reagent controls; None for a file written before the sample was recorded."""
    rec = (ranges or {}).get(SAMPLED_KEY)
    if rec is None:
        return None
    return [(u, m) for u, m in rec if RC.is_control(lookup, u, m)]


def sample_display_ranges(scenes, fields, zoom, force, narrowed=False):
    """The frozen display ranges: display_ranges.json as it is, or sampled again.

    Sampled again on `force`, and on its own when the cached file was drawn
    from a section that has since been confirmed as a reagent control (its
    `_sampled` record says which sections it used) - a control is dim by
    design and pulls every stained section's range down. Not on a `narrowed`
    (--limit) run, which says to run without it. A file from before the record
    existed cannot be checked, and says to run with --force when the study has
    confirmed reagent controls.
    """
    lookup = RC.expand(CONFIG, scenes)
    cached = None
    if os.path.exists(RANGES_PATH) and not force:
        with open(RANGES_PATH, encoding="utf-8") as fh:
            ranges = json.load(fh)
        print(f"display ranges loaded: {channel_ranges(ranges)}")
        bad = sampled_controls(ranges, lookup)
        if bad is None:
            if lookup:
                print(f"  note: {os.path.basename(RANGES_PATH)} was sampled before 01 "
                      f"recorded which sections it drew from, so it cannot tell whether a "
                      f"section now confirmed as a negative reagent control was among them. Run 01 "
                      f"with --force to sample it again from stained sections only.")
            return ranges
        if not bad:
            return ranges
        shown = ", ".join(f"{u} [{m}]" for u, m in bad[:5]) + (" ..." if len(bad) > 5 else "")
        if narrowed:
            print(f"  !! the display ranges were sampled from {len(bad)} section(s) now "
                  f"confirmed as negative reagent controls ({shown}); --limit keeps them as they "
                  f"are - run without --limit to sample them again")
            return ranges
        print(f"  !! the display ranges were sampled from {len(bad)} section(s) now "
              f"confirmed as negative reagent controls ({shown}): sampling them again from "
              f"stained sections only, and drawing every section again with them")
        cached = ranges

    sample = display_sample(scenes, lookup)
    by_file = {}
    for r in sample:
        by_file.setdefault(r["file"], []).append(r)

    print(f"sampling {len(sample)} sections for the display range (tissue pixels only) ...")
    values = {}
    done = 0
    for fname, rows in by_file.items():
        path = os.path.join(SOURCE_DIR, fname)
        # A CZI that is "missing" because the drive dropped is waited for, not
        # skipped: a skipped file changes the ranges every section is drawn with.
        if not present(path, fname):
            continue

        def unit(path=path, rows=rows):
            # Self-contained, so a redo after a dropped drive starts the file
            # over: the chunks are merged only once the whole file is read.
            chunks = []
            with pyczi.open_czi(path) as czidoc:
                rects = czidoc.scenes_bounding_rectangle
                for r in rows:
                    s = int(r["scene_index"])
                    if s not in rects:
                        continue
                    dapi = apply_tile_field(read_scene(czidoc, rects[s], 0, zoom, scene=s), fields.get(0), 1 / zoom)
                    mark = apply_tile_field(read_scene(czidoc, rects[s], 1, zoom, scene=s), fields.get(1), 1 / zoom)
                    mask = dapi > tissue_threshold(dapi)
                    if mask.sum() < 500:
                        continue
                    chunks.append(("DAPI", dapi[mask][::7]))
                    chunks.append((r["marker_channel"], mark[mask][::7]))
            return chunks

        chunks = per_slide(unit, label=f"{fname} (display range sample)")
        for name, chunk in chunks:
            values.setdefault(name, []).append(chunk)
        done += len(chunks) // 2
        print(f"\r  sampled {done}/{len(sample)}", end="")
    print()

    if not values and cached is not None:
        # Resampling on our own initiative and nothing could be read (the
        # slides folder unreachable, say): an empty file would stop every
        # export. Keep the old ranges and say so; the next run tries again.
        print(f"  !! no sampled section could be read, so the display ranges were NOT "
              f"sampled again; keeping {os.path.basename(RANGES_PATH)} as it is. Run 01 "
              f"again once the slides can be read.")
        return cached

    ranges = {}
    for name, chunks in values.items():
        v = np.concatenate(chunks)
        ranges[name] = {"lo": int(np.percentile(v, LO_PCT)), "hi": int(np.percentile(v, HI_PCT))}
        print(f"  {name}: {ranges[name]['lo']} .. {ranges[name]['hi']}  (n={v.size})")
    # Which sections the ranges were drawn from, so a later run can tell when
    # one of them has since been confirmed as a reagent control.
    ranges[SAMPLED_KEY] = [[r["scene_uid"], r["marker_channel"]] for r in sample]
    # Atomic: a truncated display_ranges.json still exists, so the next run
    # skips sampling and dies parsing it instead of resampling.
    JS.write_json_atomic(RANGES_PATH, ranges)
    return ranges


def ranges_id(ranges):
    """A short fingerprint of the display ranges, stamped on every focus.csv
    row as `display_ranges_id`.

    The ranges are frozen for the whole study so that brightness differences
    between sections are real. That only holds while every section's PNGs were
    drawn with the same ranges, and a forced re-export that resamples them and
    stops part way - a crash, a dropped drive - leaves the rest drawn with the
    old ones. The stamp is how the next run tells those rows apart.
    """
    blob = json.dumps(channel_ranges(ranges), sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def is_current(row, rid):
    """True when this focus.csv row can be resumed past.

    A row with no stamp was written before the stamp existed. It counts as
    current, so an existing study is not re-exported wholesale on the first
    run after this change; a `--force` run stamps everything.
    """
    have = row.get("display_ranges_id") or ""
    return have == "" or have == rid


def channel_range(ranges, name):
    """(lo, hi) for a channel, or a clear stop when display_ranges.json predates it."""
    if name not in ranges:
        raise SystemExit(f"{RANGES_PATH} has no entry for {name} - it was sampled before "
                         f"this marker existed. Delete it and rerun to resample.")
    return ranges[name]["lo"], ranges[name]["hi"]


def load_qc():
    """focus.csv as uid -> row, in file order, or empty when there is none yet.

    Read on EVERY run, --force included. --force decides which sections are
    exported again, not which rows survive: a forced run that stops early -
    `--force --limit N`, a crash, a drive dropped - used to checkpoint its N
    fresh rows over the whole file, and every other section vanished from
    focus.csv, which every later stage reads as the list of what was scanned.
    A section exported now replaces its own row; the rest stay as they were,
    the same rule write_sat_raw's rows already follow.

    Kept is not the same as done: a kept row drawn with other display ranges,
    or one whose section failed (FAILED_ID), is exported again by the next
    run. See is_current.
    """
    if not os.path.exists(QC_CSV):
        return {}
    with open(QC_CSV, newline="", encoding="utf-8") as fh:
        return {r["scene_uid"]: r for r in csv.DictReader(fh)}


def export(scenes, fields, ranges, ceilings, zoom, limit, force):
    qc_rows = load_qc()
    # Kept rows, --force included, follow the manifest as it is now.
    refresh_identity(qc_rows, scenes, "focus.csv")
    rid = ranges_id(ranges)
    done_uids = set()
    if qc_rows and not force:
        done_uids = {u for u, r in qc_rows.items() if is_current(r, rid)}
        print(f"resuming: {len(done_uids)} sections already exported")
        stale = len(qc_rows) - len(done_uids)
        if stale:
            print(f"  {stale} kept row(s) were drawn with other display ranges "
                  f"or failed last time, and will be exported again")

    by_file = {}
    for r in scenes:
        if r["scene_uid"] not in done_uids:
            by_file.setdefault(r["file"], []).append(r)

    total = sum(len(v) for v in by_file.values())
    print(f"{total} sections to export across {len(by_file)} files")
    # Rows for sections exported earlier are kept; a section exported now
    # replaces its row, so --force cannot leave a stale mask row behind.
    sat_raw = load_sat_raw()
    refresh_identity(sat_raw, scenes, "saturation_raw.csv")

    exported = failed = 0
    failures = []
    t0 = time.time()
    for fname, rows in by_file.items():
        if limit and exported >= limit:
            break
        path = os.path.join(SOURCE_DIR, fname)
        # A CZI on a drive that has just dropped is waited for, not recorded
        # as missing.
        if not present(path, fname):
            failed += len(rows)
            record_failures(failures, fname, rows,
                            f"CZI missing from {SOURCE_DIR} (drive unplugged, or still "
                            f"zipped? run 00b to extract zipped slides)")
            continue

        marker = rows[0]["marker_channel"]
        ceiling = ceiling_for(ceilings, fname)
        out_dir = os.path.join(OVERVIEW_DIR, rows[0]["animal"], marker)
        os.makedirs(out_dir, exist_ok=True)
        d_lo, d_hi = channel_range(ranges, "DAPI")
        m_lo, m_hi = channel_range(ranges, marker)

        # One file is the unit a dropped drive redoes. Everything it measures
        # goes into `acc`, which each attempt starts afresh; nothing reaches
        # qc_rows, sat_raw or the failure list until the attempt is over. So a
        # redo cannot duplicate a row, and an ordinary failure on the fifth
        # scene still keeps the first four, exactly as before. The PNGs are
        # written to their final names atomically and simply overwritten.
        acc = {}

        def unit(path=path, rows=rows, fname=fname, marker=marker, ceiling=ceiling,
                 out_dir=out_dir, d_lo=d_lo, d_hi=d_hi, m_lo=m_lo, m_hi=m_hi):
            acc.clear()
            acc.update(qc={}, sat={}, missing=[])
            # A scene cut in two is read once, as its parent, and written as
            # its two halves (write_halves).
            parents, halves_of = SP.collapse_rows(rows)
            with pyczi.open_czi(path) as czidoc:
                rects = czidoc.scenes_bounding_rectangle
                for r in parents:
                    if limit and exported + len(acc["qc"]) >= limit:
                        break
                    s = int(r["scene_index"])
                    halves = halves_of.get(r["scene_uid"])
                    if s not in rects:
                        acc["missing"].extend(halves or [r])
                        continue

                    dapi_raw = read_scene(czidoc, rects[s], 0, zoom, scene=s)
                    mark_raw = read_scene(czidoc, rects[s], 1, zoom, scene=s)
                    # Clipping is measured HERE, before the field is applied.
                    # Dividing by a gain above 1 lifts a pixel off the 16-bit
                    # ceiling and it stops counting as clipped - but the value is
                    # still gone, because no correction puts back what the sensor
                    # never recorded. tilefield_c1 exceeds 1.0 over 54% of its
                    # area, which halved every clipping number reported here.
                    sat_mark_raw = float((mark_raw >= ceiling).mean())
                    sat_dapi_raw = float((dapi_raw >= ceiling).mean())
                    dapi = apply_tile_field(dapi_raw, fields.get(0), 1 / zoom)
                    mark = apply_tile_field(mark_raw, fields.get(1), 1 / zoom)
                    # The raw clipping mask 04j censors from, written here from
                    # the planes just read rather than by a second pass over
                    # every CZI in 01k.
                    # For a cut scene the mask is written under half 1's name
                    # and then replaced, blanked, by write_halves - so no file
                    # is left under the parent's uid.
                    sat_row = raw_clip_record(
                        halves[0] if halves else r, fname, rects[s], s, zoom,
                        dapi_raw, mark_raw, mark, ceiling)
                    if not halves:
                        acc["sat"][r["scene_uid"]] = sat_row
                    h, w = dapi.shape
                    um_px = BASE_PX_UM / zoom

                    thr = tissue_threshold(dapi)
                    mask = dapi > thr
                    # No-data corners are exactly zero in both channels and are
                    # not background - they were never scanned.
                    scanned = (dapi > 0) | (mark > 0)
                    background = (~mask) & scanned

                    n_tissue = int(mask.sum())
                    tissue_mean = float(mark[mask].mean()) if n_tissue else 0.0
                    bg_mean = float(mark[background].mean()) if background.sum() > 500 else float("nan")

                    uid = r["scene_uid"]
                    d8, m8 = to_8bit(dapi, d_lo, d_hi), to_8bit(mark, m_lo, m_hi)
                    # Blue nuclei, yellow marker: the most separable pairing and
                    # it survives the common forms of colour blindness.
                    rgb = np.dstack([m8, m8, d8])
                    if not halves:
                        IO.save_image(d8, os.path.join(out_dir, f"{uid}_DAPI.png"))
                        IO.save_image(m8, os.path.join(out_dir, f"{uid}_MARK.png"))
                        IO.save_image(rgb, os.path.join(out_dir, f"{uid}_RGB.png"))

                    qc_row = {
                        "scene_uid": uid, "file": fname, "animal": r["animal"],
                        "slide": r["slide"], "variant": r["variant"],
                        "marker_channel": marker, "scene_index": s,
                        "section_order": r["section_order"],
                        "width": w, "height": h, "um_px": f"{um_px:.2f}",
                        "tissue_threshold": f"{thr:.0f}",
                        "tissue_fraction": f"{n_tissue / dapi.size:.4f}",
                        "tissue_area_mm2": f"{n_tissue * um_px * um_px / 1e6:.3f}",
                        "tissue_mean": f"{tissue_mean:.1f}",
                        "background_mean": "" if np.isnan(bg_mean) else f"{bg_mean:.1f}",
                        "contrast": "" if (np.isnan(bg_mean) or bg_mean <= 0)
                                    else f"{tissue_mean / bg_mean:.3f}",
                        "focus_score": f"{focus_score(dapi, mask):.4f}",
                        # Kept as-is so nothing downstream breaks, and so the
                        # pair stays directly comparable. It measures clipping
                        # AFTER correction and is therefore an undercount; the
                        # _raw columns are the honest number.
                        "saturated_fraction": f"{float((mark >= ceiling).mean()):.6f}",
                        "saturated_fraction_raw": f"{sat_mark_raw:.6f}",
                        "saturated_fraction_dapi_raw": f"{sat_dapi_raw:.6f}",
                        "tilefield_applied": int(bool(fields)),
                        "reader": "pylibCZIrw",
                        "display_ranges_id": rid,
                    }
                    if halves:
                        q, t = write_halves(uid, halves, out_dir, d8, m8, rgb,
                                            mark_raw >= ceiling, qc_row, sat_row)
                        acc["qc"].update(q)
                        acc["sat"].update(t)
                    else:
                        acc["qc"][uid] = qc_row

        error = None
        try:
            per_slide(unit, label=fname)
        except Exception as exc:  # noqa: BLE001 - one bad file must not kill the run
            if is_stop(exc):
                raise
            error = exc
        # The attempt's results, in scene order - all of them on success, the
        # scenes before the failure otherwise (as before this was a unit).
        for r in acc.get("missing", []):
            failed += 1
            record_failures(failures, fname, [r], f"scene {r['scene_index']} not in the CZI")
        sat_raw.update(acc.get("sat", {}))
        qc_rows.update(acc.get("qc", {}))
        exported += len(acc.get("qc", {}))
        if error is not None:
            # Only the sections not already written or already recorded: a file
            # that fails on its fifth scene still exported the first four.
            done_here = set(acc.get("qc", {})) | {r["scene_uid"] for r in acc.get("missing", [])}
            lost = [r for r in rows if r["scene_uid"] not in done_here]
            failed += len(lost)
            record_failures(failures, fname, lost, f"{type(error).__name__}: {error}")

        # Checkpoint per file: this runs unattended against an external drive
        # that has already dropped writes once.
        write_qc(mark_failed(qc_rows, failures))
        write_sat_raw(sat_raw)
        rate = exported / max(time.time() - t0, 1e-9)
        print(f"\r  exported {exported}/{total}  failed {failed}  "
              f"({rate:.1f}/s, {(time.time() - t0) / 60:.1f} min)", end="")

    print()
    write_qc(mark_failed(qc_rows, failures))
    write_sat_raw(sat_raw)
    os.makedirs(QC_DIR, exist_ok=True)
    IO.atomic_write_csv(FAILURES_CSV, failures, FAILURE_KEYS)
    return exported, failed, len(qc_rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    zoom = BASE_PX_UM / TARGET_UM
    print(f"target {TARGET_UM} um/px -> zoom {zoom:.4f} (exact pixel size; read from the stored pyramid level)")

    scenes = load_manifest()
    print(f"manifest: {len(scenes)} sections")
    fields = load_tile_fields()
    ceilings = load_ceilings()

    # A narrowed run does not resample the study-wide display ranges. They are
    # the one input every section's PNGs share, and `--force --limit N` used to
    # resample them from the whole study and then redraw N sections with them -
    # leaving every other section drawn with ranges that no longer exist.
    # --force --limit redraws N sections with the ranges already on disk;
    # resampling is what a full --force run is for.
    resample = args.force and not args.limit
    if args.force and args.limit and os.path.exists(RANGES_PATH):
        print(f"--limit: keeping {os.path.basename(RANGES_PATH)} as it is; "
              f"run --force without --limit to resample it")
    ranges = sample_display_ranges(scenes, fields, zoom, resample, narrowed=bool(args.limit))
    exported, failed, total_rows = export(scenes, fields, ranges, ceilings, zoom, args.limit, args.force)

    print()
    print("=" * 72)
    print(f"exported {exported}, failed {failed}, focus.csv now holds {total_rows} sections")
    print("=" * 72)
    if failed:
        # A message rather than a bare `return 1`: app/runner.py ignores what
        # main() returns and reports a SystemExit message as the step failing.
        # From the command line it is still exit status 1.
        raise SystemExit(f"{failed} section(s) not exported - listed above "
                         f"and in {FAILURES_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
