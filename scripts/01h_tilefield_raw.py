"""Stage 1b - illumination field measured from RAW tiles, then mapped to the
stitched domain.

`01f_tilefield.py` estimates the field by folding *stitched* sections at the
tile pitch. That works without raw tiles, but it can only ever see the composite
- anatomy has to be divided out first, and whatever the stitcher did in the
overlaps is baked in. It got the artifact from 18% down to 14.7%: real, but
short of the target.

This measures the thing directly. czifile exposes raw per-tile pixels, which
pylibCZIrw deliberately abstracts away and which Bio-Formats only offered
through the path that silently corrupted 238 sections. A per-pixel median across
many raw tiles (by default up to 16 files x 60 tiles = 960 for DAPI, and up to
8 x 60 = 480 per marker channel when there are two markers) *is* the
illumination profile: tissue sits at a random
position relative to the tile frame, so it averages out with no baseline model,
no detrending, and no folding assumption.

The catch is that a raw-tile field is 2040 px wide while the stitched image
repeats every 1836 px. Rather than assume which part of each tile survives
stitching, this reads the actual tile rectangles and their M indices and
reproduces the documented rule - within a scene, the subblock with the highest
M index wins - to derive the stitched-domain field exactly.

Reader: czifile (instrument characterisation only - no pixel value here reaches
a result). See LOGS.md.

Run:  python 01h_tilefield_raw.py
      python 01h_tilefield_raw.py --files 16 --tiles 60
"""

import sys
import argparse
import csv
import json
import os
import random
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import czifile

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_io as IO  # noqa: E402

# The one shared ls_drive, or None (then this stage behaves as it did before):
# a file read that fails because the USB drive went away waits for it and is
# read again from the start.
DR = IO.drive_module()


def per_slide(fn, *, label):
    """Run one self-contained file unit, redoing it after a dropped drive - also
    when the drive went during it without the unit failing (ls_drive's
    per_slide_settled)."""
    return DR.per_slide_settled(fn, label=label) if DR is not None else fn()


def present(path, label):
    """os.path.exists for a file on the drive (ls_drive's present): one that is
    absent because the drive has dropped is waited for and looked for again,
    never reported missing - even when the drive drops as it is looked for."""
    return DR.present(path, label) if DR is not None else os.path.exists(path)

SOURCE_DIR = CONFIG["source_dir"]
OUT_ROOT = CONFIG["out_root"]
FIELD_DIR = os.path.join(OUT_ROOT, "qc", "flatfield")

TILE_PX = 2040
PITCH_PX = 1836
# Same divisor the rest of the pipeline uses, so the output is drop-in
# compatible with the existing apply path. 2040/12 = 170, 1836/12 = 153.
FIELD_DIVISOR = 12
TILE_N = TILE_PX // FIELD_DIVISOR
PITCH_N = PITCH_PX // FIELD_DIVISOR

SEED = 20260812
# A tile that is almost entirely empty carries no illumination information.
MIN_TILE_MEDIAN = 50


def block_median(tile, n):
    """Reduce a 2040x2040 tile to n x n by block median.

    Median rather than mean: a bright speck or a saturated nucleus inside one
    block should not drag that block's estimate.
    """
    f = tile.shape[0] // n
    trimmed = tile[: n * f, : n * f]
    return np.median(trimmed.reshape(n, f, n, f), axis=(1, 3))


def collect_tiles(paths, tiles_per_file, rng, failed=None):
    """Per-channel stacks of reduced raw tiles.

    `failed`, a list, receives (file name, reason) for every file that raised.
    One bad file must not stop the sample, but it is counted: it used to be a
    printed line in a run that exited 0."""
    failed = failed if failed is not None else []
    stacks = defaultdict(list)
    for i, (path, marker) in enumerate(paths, 1):
        # Which tiles are picked comes from `rng`, shared across files. A redo
        # after a dropped drive restores the state it had when this file
        # began, so it picks the very same tiles - and so does every later
        # file - as an uninterrupted run.
        state = rng.getstate()
        # This attempt's tiles, started afresh by every attempt and added to
        # `stacks` only once it is over - so a redo cannot add a tile twice.
        got = []

        def unit(path=path, marker=marker, state=state):
            rng.setstate(state)
            got.clear()
            with czifile.CziFile(path, memmap=True) as czi:
                base = [e for e in czi.subblock_directory if not e.is_pyramid]
                by_channel = defaultdict(list)
                for e in base:
                    ch = dict(zip(e.dims, e.start)).get("C", 0)
                    by_channel[ch].append(e)

                for ch, name in ((0, "DAPI"), (1, marker)):
                    entries = by_channel.get(ch, [])
                    if not entries:
                        continue
                    picks = rng.sample(entries, min(tiles_per_file, len(entries)))
                    for e in picks:
                        arr = e.asimage(czi).asarray()
                        if arr.ndim != 2 or arr.shape != (TILE_PX, TILE_PX):
                            continue
                        if np.median(arr) < MIN_TILE_MEDIAN:
                            continue
                        got.append((name, block_median(arr, TILE_N)))

        error = None
        try:
            per_slide(unit, label=os.path.basename(path))
        except Exception as exc:  # noqa: BLE001
            if DR is not None and isinstance(exc, DR.Stopped):
                raise
            error = exc
        # A file that fails with its folder reachable is the file's own
        # failure, and the tiles it gave before failing stay in the sample,
        # as they always did.
        for name, reduced in got:
            stacks[name].append(reduced)
        if error is not None:
            print(f"  !! {os.path.basename(path)}: {error}")
            failed.append((os.path.basename(path), str(error)))
            continue
        print(f"\r  [{i}/{len(paths)}] {os.path.basename(path):<20} "
              f"{ {k: len(v) for k, v in stacks.items()} }", end="")
    print()
    return stacks


def stitch_map(path):
    """Which position within a pitch cell comes from which tile offset.

    Reads the real tile rectangles and M indices and applies the documented
    overlap rule (highest M wins) rather than assuming that stitching keeps a
    tile's leading edge. Returns an index array of shape (PITCH_N, PITCH_N)
    giving, for each position in a pitch cell, the corresponding position in
    the tile frame.
    """
    with czifile.CziFile(path, memmap=True) as czi:
        base = [e for e in czi.subblock_directory if not e.is_pyramid]
        by_scene = defaultdict(list)
        for e in base:
            d = dict(zip(e.dims, e.start))
            if d.get("C", 0) != 0:
                continue
            by_scene[e.scene_index].append((d.get("X", 0), d.get("Y", 0), e.mosaic_index))
        if not by_scene:
            return None
        tiles = by_scene[sorted(by_scene)[0]]

    xs = sorted({t[0] for t in tiles})
    ys = sorted({t[1] for t in tiles})
    if len(xs) < 2 or len(ys) < 2:
        return None
    x0, y0 = xs[0], ys[0]

    # Work in the interior of the grid, where every position is covered by the
    # full complement of overlapping tiles.
    col, row = len(xs) // 2, len(ys) // 2
    cell_x, cell_y = xs[col], ys[row]
    m_of = {(t[0], t[1]): t[2] for t in tiles}

    tile_u = np.zeros((PITCH_N, PITCH_N), dtype=np.int64)
    tile_v = np.zeros((PITCH_N, PITCH_N), dtype=np.int64)
    for vi in range(PITCH_N):
        for ui in range(PITCH_N):
            gx = cell_x + ui * FIELD_DIVISOR
            gy = cell_y + vi * FIELD_DIVISOR
            best_m, best = None, None
            # Any tile whose frame contains this global position is a candidate.
            for tx in (cell_x - PITCH_PX, cell_x):
                for ty in (cell_y - PITCH_PX, cell_y):
                    if (tx, ty) not in m_of:
                        continue
                    du, dv = gx - tx, gy - ty
                    if 0 <= du < TILE_PX and 0 <= dv < TILE_PX:
                        m = m_of[(tx, ty)]
                        if best_m is None or m > best_m:
                            best_m, best = m, (du, dv)
            if best is None:
                best = (ui * FIELD_DIVISOR, vi * FIELD_DIVISOR)
            tile_u[vi, ui] = min(best[0] // FIELD_DIVISOR, TILE_N - 1)
            tile_v[vi, ui] = min(best[1] // FIELD_DIVISOR, TILE_N - 1)
    return tile_v, tile_u


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", type=int, default=16)
    ap.add_argument("--tiles", type=int, default=60)
    args = ap.parse_args()
    os.makedirs(FIELD_DIR, exist_ok=True)
    rng = random.Random(SEED)

    with open(os.path.join(OUT_ROOT, "manifest", "manifest_files.csv"),
              newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["is_redundant_copy"] == "0"]

    by_marker = defaultdict(list)
    absent = []
    for r in rows:
        p = os.path.join(SOURCE_DIR, r["file"])
        # A file "absent" because the drive has just dropped is waited for:
        # leaving it out would change the pool, and so which files are sampled.
        if present(p, r["file"]):
            by_marker[r["marker_channel"]].append((p, r["marker_channel"]))
        else:
            absent.append(r["file"])
    # czifile reads loose files only - like every pixel stage, this reads
    # EXTRACTED CZIs (00_manifest reads only the headers from zips). A CZI
    # still inside its zip, or on a drive that is not mounted, is not sampled
    # - said, not silently dropped.
    if absent:
        print(f"{len(absent)} of {len(rows)} file(s) in the manifest are not in "
              f"{SOURCE_DIR} and cannot be sampled (first: {absent[:3]})")

    chosen = []
    for marker, pool in sorted(by_marker.items()):
        rng.shuffle(pool)
        chosen.extend(pool[: args.files // max(len(by_marker), 1)])
    print(f"sampling {len(chosen)} files x up to {args.tiles} tiles/channel\n")

    failed = []
    stacks = collect_tiles(chosen, args.tiles, rng, failed)
    if not stacks:
        # The absent count is often the whole reason: a study that keeps its
        # CZIs inside zips has none on disk for czifile to read - 00 read their
        # headers from the zips, but the slides must be extracted before 01
        # (00b does it).
        why = []
        if absent:
            why.append(f"{len(absent)} of {len(rows)} manifest file(s) are not in "
                       f"{SOURCE_DIR} (czifile reads loose CZIs only; 00b "
                       f"extracts zipped slides)")
        if failed:
            why.append(f"{len(failed)} file(s) could not be read")
        raise SystemExit("no tiles collected" + (": " + "; ".join(why) if why else ""))

    print("\nderiving the stitched-domain mapping from real tile geometry ...")
    mapping = per_slide(lambda: stitch_map(chosen[0][0]),
                        label=f"{os.path.basename(chosen[0][0])} (tile geometry)")
    if mapping is None:
        print("  !! could not derive mapping; writing tile-domain field only")
    else:
        tv, tu = mapping
        overlap_frac = float((tu >= (PITCH_N - (TILE_PX - PITCH_PX) // FIELD_DIVISOR)).mean())
        print(f"  mapping derived; {100 * overlap_frac:.0f}% of a pitch cell comes "
              f"from a tile's trailing region")

    too_few = []
    for name, stack in sorted(stacks.items()):
        arr = np.stack(stack)
        print(f"\n{name}: {arr.shape[0]} raw tiles")
        if arr.shape[0] < 40:
            print("  !! too few tiles for a stable median, skipping")
            too_few.append(name)
            continue

        tile_field = np.median(arr, axis=0)
        tile_field /= tile_field.mean()
        np.save(os.path.join(FIELD_DIR, f"tilefield_raw_{name}_tiledomain.npy"), tile_field)

        if mapping is not None:
            field = tile_field[tv, tu]
        else:
            field = tile_field[:PITCH_N, :PITCH_N]
        field = field / field.mean()

        lo, hi = np.percentile(field, [1, 99])
        print(f"  gain p1-p99 {lo:.3f}-{hi:.3f}  ({(hi / lo - 1) * 100:.0f}% across a tile)")

        # Named by CHANNEL, not by slot. The existing apply path loads
        # `tilefield_c1` as "the marker channel of this file", which silently
        # gives AF568 files and AF488 files the same correction even though
        # their measured fields differ substantially. Writing per-channel names
        # makes that impossible; the apply path selects by marker.
        #
        # Deliberately NOT written as tilefield_c0/c1: these are unvalidated
        # until 01c reports prominence < 2.0x at the pitch. Promote them only
        # after they pass.
        np.save(os.path.join(FIELD_DIR, f"tilefield_raw_{name}.npy"), field)
        try:
            import tifffile
            tifffile.imwrite(os.path.join(FIELD_DIR, f"tilefield_raw_{name}.tif"),
                             field.astype(np.float32))
        except ImportError:
            pass

        fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
        im = ax[0].imshow(tile_field, cmap="viridis")
        ax[0].set_title(f"{name}: raw-tile field ({TILE_PX} px tile)")
        fig.colorbar(im, ax=ax[0], fraction=0.046)
        im = ax[1].imshow(field, cmap="viridis")
        ax[1].set_title(f"{name}: stitched-domain field ({PITCH_PX} px pitch)")
        fig.colorbar(im, ax=ax[1], fraction=0.046)
        ax[2].plot(tile_field[TILE_N // 2, :], label=f"raw tile, horizontal")
        ax[2].plot(field[PITCH_N // 2, :], label="stitched, horizontal")
        ax[2].axhline(1.0, color="#909090", lw=0.7)
        ax[2].legend()
        ax[2].set_title(f"p1-p99 {lo:.2f}-{hi:.2f}")
        fig.tight_layout()
        fig.savefig(os.path.join(FIELD_DIR, f"tilefield_raw_{name}.png"), dpi=110)
        plt.close(fig)

    print()
    print("=" * 72)
    print("Written as tilefield_raw_<CHANNEL>.npy - NOT yet promoted to the")
    print("tilefield_c{0,1} names the apply path reads. Promote only after:")
    print("  01f_tilefield.py verify  &&  01c_measure_tile_artifact.py")
    print("PASS = prominence < 2.0x at the 1836 px pitch AND amplitude < 6%.")
    print()
    print("A gain range far outside roughly 0.6-1.4 means the median has not")
    print("converged - raise --tiles rather than trusting it. AF568 in")
    print("particular needs many more tiles: its background outshines the")
    print("tissue, so individual tiles are dominated by whatever is behind")
    print("the section rather than by the illumination profile.")
    print("=" * 72)

    # A channel with no field, or a file that could not be read, is work this
    # run did not do; the fields it did write stay, and the run says so.
    problems = []
    if too_few:
        problems.append(f"no field for {', '.join(too_few)} (fewer than 40 usable "
                        f"tiles; raise --files or --tiles)")
    if failed:
        problems.append(f"{len(failed)} of {len(chosen)} sampled file(s) could not "
                        f"be read: {', '.join(f for f, _ in failed[:5])}")
    if problems:
        print("01h incomplete: " + "; ".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
