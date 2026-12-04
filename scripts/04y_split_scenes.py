"""Stage 4y - cut a scene that holds two tissue sections into two, or join it back.

The ROI curator's Scissors save what the operator asked for under the curator
key `ls_roi_curator_v1_cuts` (curation/ls_roi_curator_v1_cuts.json):

    {"LS53_s02a_sc03": {"ask": "cut", "clicks": [[u, v], ...]},
     "LS53_s02a_sc07": {"ask": "join"}}

The clicks are in the curator's canonical frame, the same coordinates its
ROIs are exported in. This stage makes each ask true on disk, and nothing
else; the page itself already set the parent's curation aside (both halves
start blank - the owner's choice) and puts it back on a join.

A CUT
  1. The clicks go back to the parent's OVERVIEW pixels through the reformat
     04a ran, rebuilt exactly as 05a rebuilds it (`section_frame`): the index's
     rotation and flip, the current artifact and censor masks, and the angle
     checked against the recorded one. If it no longer reproduces, the cut is
     refused rather than guessed at - the operator redraws it on a fresh page.
  2. The line, extended to the edges, splits the overview in two (ls_split).
     A half with almost no tissue is refused: the line missed the gap.
  3. manifest_scenes.csv, focus.csv and saturation_raw.csv get `<uid>-1` and
     `<uid>-2` in the parent's place, every other row untouched; each half's
     overview PNGs are the parent's with the other side set to 0, at full
     size (01.write_halves - the same function 01 uses, so a re-run of 01
     writes the same thing). No CZI is read.
  4. manifest/scene_splits.json is written LAST, with the line and the
     parent's rows, so a crash part-way leaves no record of a cut that is not
     on disk.

A JOIN puts the parent's rows back byte for byte and removes the halves'
pictures. The parent's own pictures were never touched.

Status for the page goes into the record too: an ask that was refused is
listed under "refused" with the reason, and 04l shows it on the section.
This stage never writes a curator key - the page owns those.

After a cut or a join the normal preparation stages run (the app's Apply cuts
button does that): 04a onward, which work one uid at a time and treat each
half as an ordinary section.

Run:  python 04y_split_scenes.py --apply      # every pending cut and join
      python 04y_split_scenes.py --list
"""

import argparse
import csv
import datetime
import importlib.util
import os
import sys

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import ls_io as IO  # noqa: E402
import ls_split as SP  # noqa: E402


def _load(script, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, script))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RF = _load("04a_reformat.py", "_rf4y")
GEO = _load("05a_roi_geometry.py", "_geo4y")

OUT_ROOT = CONFIG["out_root"]
MANIFEST_CSV = os.path.join(OUT_ROOT, "manifest", "manifest_scenes.csv")
FOCUS_CSV = os.path.join(OUT_ROOT, "qc", "focus.csv")
SAT_CSV = os.path.join(OUT_ROOT, "qc", "saturation_raw.csv")
OVERVIEW_DIR = os.path.join(OUT_ROOT, "overviews")
CENSOR_RAW_DIR = os.path.join(OUT_ROOT, "qc", "censor_raw")
KINDS = ("DAPI", "MARK", "RGB")
#: Each half must hold at least this share of the scene's tissue; less means
#: the line ran along the tissue rather than through the gap between sections.
MIN_TISSUE_SHARE = 0.05
#: Recorded angle vs rebuilt angle, degrees: 04a rounds to 1 dp (as 05a).
ANGLE_TOL = 0.06


def _ov():
    """01_overviews, for write_halves. Loaded only when a cut is applied."""
    return _load("01_overviews.py", "_ov4y")


# ------------------------------------------------------------------ tables

def read_table(path):
    """(columns, rows) of a CSV, or ([], []) when it is not there."""
    if not os.path.exists(path):
        return [], []
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        return list(rd.fieldnames or []), list(rd)


def write_table(path, keys, rows):
    keys = list(keys)
    for r in rows:
        keys += [k for k in r if k not in keys]
    IO.atomic_write_csv(path, rows, keys)


def asks():
    """What the curator asked for, this study's entry (ls_split.read_asks)."""
    return SP.read_asks(OUT_ROOT)


# ------------------------------------------------------------------ geometry

def parent_frame(uid):
    """(rep, overview path) for `uid` as 04a built its frame; raises SplitError."""
    focus, man, index = GEO.frame_tables()
    f, m, ix = focus.get(uid), man.get(uid), index.get(uid)
    if not (f and m and ix):
        raise SP.SplitError(f"{uid} is not in focus.csv, the manifest and the reformat "
                            f"index - run the preparation stages first")
    src = os.path.join(OVERVIEW_DIR, f["animal"], f["marker_channel"], uid + "_DAPI.png")
    if not os.path.exists(src):
        raise SP.SplitError(f"{uid}: its overview picture is missing ({src})")
    rep = {}
    out = RF.reformat(src, light_background=False,
                      extra_angle=float(ix.get("manual_rotation") or 0),
                      flip=(ix.get("manual_flip") or "0") in ("1", 1, "True"),
                      artifact=RF.load_artifact(uid, (RF.WORK_SIZE, RF.WORK_SIZE)),
                      censor=RF.load_censor(uid, (RF.WORK_SIZE, RF.WORK_SIZE)),
                      report=rep)
    if out is None:
        raise SP.SplitError(f"{uid}: no tissue found in its overview")
    recorded = float(ix["angle"])
    if abs(((rep["angle"] - recorded + 180) % 360) - 180) > ANGLE_TOL:
        raise SP.SplitError(
            f"{uid}: its picture no longer matches the reformat on record (angle "
            f"{rep['angle']:.1f} now, {recorded:.1f} recorded) - run the preparation "
            f"stages, reload the curator and draw the cut again")
    return rep, src


def clicks_to_overview(uid, clicks):
    """The curator's clicks on `uid`, as points in its overview's pixels."""
    rep, _src = parent_frame(uid)
    g2o = GEO.grid_to_overview(rep)
    u, v = GEO.curator_to_grid([c[0] for c in clicks], [c[1] for c in clicks])
    x, y = g2o(np.asarray(u, float), np.asarray(v, float))
    return [(float(a), float(b)) for a, b in zip(np.ravel(x), np.ravel(y))]


def line_in_frame(uid):
    """The cut line through half `uid`, in that half's own curator frame.

    [[u, v], ...] in curator pixels (the frame its ROIs are drawn and exported
    in), the line carried to the overview's edges first; None for a section
    that is not a half. 04l hands it to the page, which warns about a region
    drawn across it. The points may lie outside 0..256: the half's frame is
    cropped to its own tissue, and the line runs beside it.
    """
    lo = SP.line_of(SP.load(OUT_ROOT), uid)
    if SP.parent_of(uid) is None or lo is None:
        return None
    pts, (w, h) = lo
    ext = SP.extend_to_edges(pts, w, h)
    rep, _src = parent_frame(uid)
    inv = GEO.invert_affine(GEO.affine_from(GEO.grid_to_overview(rep)))
    u, v = GEO.apply_affine(inv, [p[0] for p in ext], [p[1] for p in ext])
    off = GEO.CURATOR_PX_OFFSET
    return [[round(float(a) + off, 3), round(float(b) + off, 3)]
            for a, b in zip(np.ravel(u), np.ravel(v))]


def tissue_shares(dapi, line, size):
    """Each half's share of the scene's tissue, by 04a's own mask rule."""
    work = np.asarray(Image.fromarray(dapi).resize((RF.WORK_SIZE, RF.WORK_SIZE),
                                                   Image.BILINEAR)).astype(np.float32)
    mask = RF.tissue_mask(work, False)
    if mask is None or not mask.any():
        return 0.0, 0.0
    one = SP.half_mask(line, size, 1, shape=mask.shape)
    total = float(mask.sum())
    return float((mask & one).sum()) / total, float((mask & ~one).sum()) / total


# ------------------------------------------------------------------ apply

def _pictures(row, uid):
    d = os.path.join(OVERVIEW_DIR, row["animal"], row["marker_channel"])
    return d, {k: os.path.join(d, f"{uid}_{k}.png") for k in KINDS}


def apply_cut(parent, clicks):
    """Cut `parent` along `clicks`. Returns the two half uids; raises SplitError."""
    rec = SP.load(OUT_ROOT)
    if parent in SP.cuts(rec):
        raise SP.SplitError(f"{parent} is already cut")
    man_keys, man = read_table(MANIFEST_CSV)
    foc_keys, foc = read_table(FOCUS_CSV)
    sat_keys, sat = read_table(SAT_CSV)
    mrow = next((r for r in man if r["scene_uid"] == parent), None)
    frow = next((r for r in foc if r["scene_uid"] == parent), None)
    srow = next((r for r in sat if r["scene_uid"] == parent), None)
    if mrow is None or frow is None:
        raise SP.SplitError(f"{parent} is not in the manifest and focus.csv")

    pts = clicks_to_overview(parent, clicks)
    out_dir, pics = _pictures(frow, parent)
    d8 = np.asarray(Image.open(pics["DAPI"]).convert("L"))
    h, w = d8.shape
    line = SP.extend_to_edges(pts, w, h)
    a, b = tissue_shares(d8, line, (w, h))
    if min(a, b) < MIN_TISSUE_SHARE:
        raise SP.SplitError(
            f"{parent}: one side of the cut has almost no tissue "
            f"({100 * min(a, b):.0f}% of it) - draw the line through the gap "
            f"between the two sections")

    halves = [SP.half_uid(parent, 1), SP.half_uid(parent, 2)]
    cut = {"line_overview_px": [[round(x, 3), round(y, 3)] for x, y in line],
           "overview_size": [w, h], "halves": halves,
           "clicks": [list(c) for c in clicks],
           "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "parent_rows": {"manifest": mrow, "focus": frow, "sat": srow}}
    one = {"version": 1, "cuts": {parent: cut}}

    # Anything left under these names by an earlier cut of the same scene goes
    # first (purge_derived), then the pictures: new files that harm nothing.
    purge_derived(halves)
    m8 = (np.asarray(Image.open(pics["MARK"]).convert("L"))
          if os.path.exists(pics["MARK"]) else np.zeros_like(d8))
    rgb = (np.asarray(Image.open(pics["RGB"]).convert("RGB"))
           if os.path.exists(pics["RGB"]) else np.dstack([d8, d8, d8]))
    clip_path = os.path.join(CENSOR_RAW_DIR, parent + "_clipped.png")
    clipped = (np.asarray(Image.open(clip_path)) > 0) if os.path.exists(clip_path) else None
    half_rows = SP.expand_scene_rows([dict(mrow)], one)
    q, s = _ov().write_halves(parent, half_rows, out_dir, d8, m8, rgb, clipped,
                              frow, dict(srow or {}, mask_path=(srow or {}).get("mask_path", "")),
                              line=(line, (w, h)))

    # Then the tables, each in the parent's place.
    def swap(rows, new):
        out = []
        for r in rows:
            if r["scene_uid"] == parent:
                out.extend(new)
            else:
                out.append(r)
        return out
    write_table(MANIFEST_CSV, man_keys, swap(man, half_rows))
    write_table(FOCUS_CSV, foc_keys, swap(foc, [q[u] for u in halves]))
    if srow is not None:
        write_table(SAT_CSV, sat_keys, swap(sat, [s[u] for u in halves]))

    # The record last.
    rec = SP.load(OUT_ROOT)
    rec["cuts"][parent] = cut
    rec.setdefault("refused", {}).pop(parent, None)
    SP.save(OUT_ROOT, rec)
    return halves


#: Folders under out_root a purge never touches: the operator's curation and
#: exports, and the record of the cuts itself.
KEEP_DIRS = ("curation", "exports", "manifest")


def purge_derived(halves):
    """Delete every file a stage made for `halves`, by name, under out_root.

    A half's name is reused when the same scene is cut again, and the stages
    after 04a keep a file that is already there (04o's composites, 04r's
    outlines, the scene and ROI pictures...). Pictures from an earlier cut
    would then show under the new halves while 04a maps their ROIs with the
    new frame - ROIs placed on the wrong tissue. So a join, and a cut, clear
    them. Matched as `<half>.` or `<half>_` so `-1` never takes `-10`.
    The curation, the exports and the manifest folder are never touched.
    """
    heads = tuple(h + "." for h in halves) + tuple(h + "_" for h in halves)
    gone = 0
    for root, dirs, files in os.walk(OUT_ROOT):
        if os.path.normpath(root) == os.path.normpath(OUT_ROOT):
            dirs[:] = [d for d in dirs if d not in KEEP_DIRS]
        for f in files:
            if f.startswith(heads):
                try:
                    os.remove(os.path.join(root, f))
                    gone += 1
                except OSError as exc:
                    print(f"  !! could not remove {os.path.join(root, f)}: {exc}")
    return gone


def join_back(uid):
    """Undo the cut `uid` belongs to. Returns the parent uid."""
    rec = SP.load(OUT_ROOT)
    parent = SP.parent_of(uid) or uid
    cut = SP.cuts(rec).get(parent)
    if not cut:
        raise SP.SplitError(f"{parent} is not cut")
    halves = set(cut["halves"])
    pr = cut["parent_rows"]
    for path, key in ((MANIFEST_CSV, "manifest"), (FOCUS_CSV, "focus"), (SAT_CSV, "sat")):
        keys, rows = read_table(path)
        if not rows and not keys:
            continue
        out, put = [], False
        for r in rows:
            if r["scene_uid"] in halves:
                if not put and pr.get(key) is not None:
                    out.append(pr[key])
                put = True
            else:
                out.append(r)
        if key == "manifest" and not any(SP.cuts(rec).get(p) for p in SP.cuts(rec) if p != parent):
            keys = [k for k in keys if k not in SP.SPLIT_COLUMNS]
            out = [{k: v for k, v in r.items() if k not in SP.SPLIT_COLUMNS} for r in out]
        write_table(path, keys, out)
    frow = pr.get("focus") or {}
    if frow:
        _d, _p = _pictures(frow, parent)
        for h in halves:
            for p in _pictures(frow, h)[1].values():
                if os.path.exists(p):
                    os.remove(p)
            c = os.path.join(CENSOR_RAW_DIR, h + "_clipped.png")
            if os.path.exists(c):
                os.remove(c)
    purge_derived(halves)
    del rec["cuts"][parent]
    rec.setdefault("refused", {}).pop(parent, None)
    SP.save(OUT_ROOT, rec)
    return parent


def refuse(parent, why):
    rec = SP.load(OUT_ROOT)
    rec.setdefault("refused", {})[parent] = {"why": why}
    SP.save(OUT_ROOT, rec)


# ------------------------------------------------------------------ main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true",
                    help="make every cut and join the ROI curator asked for")
    ap.add_argument("--list", action="store_true", help="list the cut scenes")
    args = ap.parse_args(argv)

    rec = SP.load(OUT_ROOT)
    if args.list or not args.apply:
        for parent, c in sorted(SP.cuts(rec).items()):
            print(f"  {parent} -> {', '.join(c['halves'])}  (cut {c.get('at', '')})")
        for parent, r in sorted(rec.get("refused", {}).items()):
            print(f"  {parent}: refused - {r.get('why', '')}")
        if not SP.cuts(rec):
            print("No scene has been cut.")
        return 0

    done, refused = [], []
    for parent, a in sorted(asks().items()):
        ask = (a or {}).get("ask")
        cut = SP.cuts(rec).get(parent)
        try:
            if ask == "cut":
                clicks = SP._clicks(a)
                if cut and cut.get("clicks") == clicks:
                    continue                       # already made
                drawn_on = a.get("frame")
                if drawn_on and drawn_on != SP.frame_id(GEO.frame_tables()[2].get(parent)):
                    raise SP.SplitError(
                        f"{parent}: its picture changed since the cut was drawn - "
                        f"Undo cut and draw it again")
                if cut:
                    join_back(parent)
                halves = apply_cut(parent, clicks)
                done.append(f"cut {parent} into {halves[0]} and {halves[1]}")
            elif ask == "join" and cut:
                join_back(parent)
                done.append(f"joined {parent} back together")
        except SP.SplitError as exc:
            refuse(parent, str(exc))
            refused.append(str(exc))
        rec = SP.load(OUT_ROOT)

    for line in done:
        print(f"  {line}")
    for line in refused:
        print(f"  !! refused: {line}")
    if not done and not refused:
        print("Nothing new to cut or join from the ROI curator.")
    if done:
        print("Now run the preparation stages again (the app's Apply cuts does this), "
              "so the halves get their own pictures in the ROI curator.")
    # A refusal does not fail the run: the cuts that were made still need the
    # preparation stages after this one, and the page they rebuild is where the
    # operator reads why the other was refused (04l passes it on).
    return 0


if __name__ == "__main__":
    sys.exit(main())
