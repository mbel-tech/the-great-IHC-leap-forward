"""Stage 4q - the ROI curator's exported CSVs, turned back into its seed state.

The inverse of `04l_roi_curator.py`'s export(). The curator keeps its work in
localStorage and 04l seeds a fresh page from `curation/ls_roi_curator_v1.json`;
export writes three CSVs and, until this stage, nothing read them back. Work
done in a browser could only return to disk by hand.

That gap matters because localStorage is partitioned per origin AND per browser
profile. Curation done in one browser is invisible to the app and to the same
file opened anywhere else, so the CSVs are the only way it travels - and a
one-way door means the exports pile up in a Downloads folder while the page
keeps re-seeding from whatever the app last wrote.

Reads `roi_plates.csv` (one row per touched section), `roi_landmarks.csv` (every
landmark pair) and `roi_regions.csv` (the background discs live here too, told
apart by `roi_kind`, and the drawn REGIONS, told apart by `roi_shape`). Writes
the seed JSON 04l embeds.

A polygon is the one thing `roi_regions.csv` holds that the landmarks file
cannot supply. A disc row is a landmark seen from the other side; a polygon
answers no single point on the plate, so it exists in that file alone and a
round trip that ignored it would quietly undo an operator's region work.

THE SCALE IS PER SECTION
------------------------

Export divides section coordinates by `K = secImg.naturalWidth / SEC_GRID` so
the CSVs are always in canonical 256-pixel space. K is NOT a constant: the page
shows the 768px RGB composite where one exists and the 256px greyscale
otherwise, so K is 3 for most sections and 1 for the rest - and the two markers
do not share a directory (`sections_AF568{,_rgb}` against `sections{,_rgb}`).

A single global K is the quiet failure this stage exists to avoid: it reproduces
one set exactly and displaces every ROI in the other by 3x, on a page that loads
without complaint and puts the discs somewhere plausible. So K is resolved the
way 04l resolves it, per section, from the image the page would actually load.

Plate coordinates are in the plate's own frame and are NOT scaled. Only
`sec_x`, `sec_y` and `sec_r` pass through K.

WHAT IS NOT RECOVERABLE
-----------------------

`assigned` is read as "the export named a plate". Export collapses
`s.assigned || n > 0` into one plate_id column, so a section that got its plate
by having landmarks placed on it cannot be told from one assigned outright. A
section carrying landmarks had its plate chosen in the only sense that matters,
so that is how it is read.

Sections with no decision at all are absent from the export by design, and stay
absent here. Nothing is invented for them.

Writes `curation/ls_roi_curator_v1.json`. Reports and exits without writing
unless `--write` is passed.

AN IMPORT NEVER DISCARDS CURATION
---------------------------------

`--write` MERGES. A section the export holds takes the export's record - it is
the more recent statement about that section. A section only the stored state
holds is KEPT as it is. An export is whatever one browser session touched: a
session spent on one animal exports that animal, and replacing the stored state
with it used to drop every decision about the other eleven - from the app's
Import button, which runs this with `--write` and nothing else. `--replace`
restores the old behaviour for an operator who means it; the app never passes it.

Every write that changes an existing file first copies it beside itself as
`<name>.<YYYYMMDD-HHMMSS>.backup` (with a counter if two land in one second).
There used to be one `.backup`, overwritten by the next import, so the second
import destroyed the only copy of what the first replaced. Nothing prunes them:
they are small, and which one matters is not something this stage can know. The
write itself is atomic (ls_jsonio.write_json_atomic), so a crash leaves the old
file, never half of a new one.

Run:  python 04q_import_curation.py --plates roi_plates.csv
          --landmarks roi_landmarks.csv --regions roi_regions.csv --write
      ... --write --replace     # drop the sections this export does not hold
"""

import sys
import argparse
import csv
import json
import os
import re
import shutil

_HERE = os.path.dirname(os.path.abspath(__file__))
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
# ls_config resolves LS_CONFIG, applies the defaults and validates once for
# the whole process. Imported, not re-implemented: this block used to be four
# lines copy-pasted into every stage.
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402
import ls_config as LC  # noqa: E402
import ls_paths as LP  # noqa: E402
# The plate a row names is resolved by ONE rule, shared with
# app/import_exports.py. The two are mirrors, and the last time one of
# them was fixed alone the other put every ROI at a third of its true
# position for weeks.
import ls_atlas as AT  # noqa: E402
import atlas_polygons as AP  # noqa: E402
# The file mirrors the page's localStorage key, which is filed per study (one
# origin is shared by every study's page). Same rule as 04l and the app's import.
import ls_curation as CU  # noqa: E402
# The one "write .tmp, then os.replace" in the codebase. The seed used to be
# written with open(..., "w") and json.dump, so a crash mid-write left a
# truncated file where the operator's curation had been.
import ls_jsonio  # noqa: E402
import ls_io as IO  # noqa: E402
import ls_split as SP  # noqa: E402

OUT_ROOT = CONFIG["out_root"]
STUDY_ID = CU.study_id(OUT_ROOT)
# The study's own mark, which moves with out_root: what lets an entry filed under
# the folder this study had before a move be recognised as its own.
STUDY_TOKEN = CU.study_token(OUT_ROOT)
REFORMAT_DIR = os.path.join(OUT_ROOT, "reformatted")

# The one place the "sections/ or sections_<marker>/" rule lives. See
# marker_dir below for what this stage got wrong while it had its own copy.
NAMES = LP.for_config(CONFIG)
SEED_JSON = os.path.join(OUT_ROOT, "curation", "ls_roi_curator_v1.json")

# Mirrors 04l: the pair array is
# [sec_x, sec_y, plate_x, plate_y, seed_n, radius] and a background disc carries
# BG_MARK at index 6. A drawn region is NOT a pair - it sits in `polys` as
# {v:[x,y,...], region, part} - because a pair is a correspondence and a polygon
# corresponds to no single plate point. pairR() reads index 5, isBg() reads index 6; nothing else
# in the page inspects the tail, so a pair that is one element short silently
# becomes an ROI with a default radius.
BG_MARK = "bg"
SEC_GRID = 256

# The decision fields 04l keeps per section. The first five are
# `ls_atlas.STATE_FIELDS` - the plate is an identity now, not just an index
# into whatever array was loaded.
STATE_FIELDS = ("plate", "plate_id", "plate_fp", "plate_px", "verified",
                "pairs", "polys", "assigned", "noroi", "fav", "rot", "excl")


def num(v, default=0.0):
    """CSV cells are text and blanks are ordinary here - a section with no plate
    has no plate_index, a landmark with no seed has no seed_n."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def tidy(x):
    """0.0 -> 0, so the file reads like the one the page writes."""
    f = float(x)
    return int(f) if f.is_integer() else f


def marker_dir(marker):
    """The directory 04a wrote this marker's sections into. Not restated here.

    This function used to BE the rule, as `"sections_AF568" if marker ==
    "AF568" else "sections"` - the first study's answer written out as though it
    were everyone's. For any other study every marker resolved to `sections`,
    so `k_from_disk` probed a directory 04o had not written, missed the 768-px
    composite, and fell back to k=1.0 while the page had drawn at K=3. Every
    imported disc, landmark and polygon vertex then landed at one THIRD of its
    true coordinate, on a page that loads without complaint and puts them
    somewhere plausible - which is verbatim the failure the docstring at the
    top of this file says this stage exists to prevent.

    `including()` because `marker` comes out of a CSV a browser wrote, and a
    row naming a marker this config does not declare must not take down an
    import that has 400 good rows in it.
    """
    return NAMES.including(marker).basename("sections", marker)


def k_from_disk(reformat_dir=REFORMAT_DIR, rgb=True):
    """Build the k_of() the real page implies: the width of the image 04l would
    load for a section, over SEC_GRID.

    Returned as a callable so build() stays pure and the tests can pin the scale
    without needing images on disk.
    """
    cache = {}

    def k_of(uid, marker):
        # Keyed on the marker too: under multiplex a scene's uid is the same
        # for every marker, and each marker has its own composite.
        if (uid, marker) in cache:
            return cache[(uid, marker)]
        from PIL import Image
        base = marker_dir(marker)
        # 04o's directory for THIS marker, from ls_paths - not `base + "_rgb"`,
        # which under multiplex is one directory shared by every marker.
        own = NAMES.including(marker).basename("sections_rgb", marker)
        subs = ((own,) if rgb else ()) + (base,)
        k = 1.0
        for sub in subs:
            path = os.path.join(reformat_dir, sub, uid + ".png")
            if os.path.exists(path):
                try:
                    k = Image.open(path).size[0] / float(SEC_GRID)
                except OSError:
                    k = 1.0
                break
        cache[(uid, marker)] = k
        return k

    return k_of


def load(path):
    """utf-8-sig because these arrive via a browser download, and Excel is a
    common stop on the way back."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def cell(row, name):
    return (row.get(name) or "").strip()


def build(plates, landmarks, regions, k_of):
    """Rebuild the seed state. `k_of(uid, marker)` gives the section's scale.

    Returns (state, skipped); `skipped` lists (kind, uid) for coordinate rows
    naming a section with no plates row - which should not happen, since export
    writes a plates row for anything it emits coordinates for, and means the
    three files did not come from one export.
    """
    state, marker_of, skipped = {}, {}, []

    for r in plates:
        uid = cell(r, "scene_uid")
        if not uid:
            continue
        # A plate the curator suggested is not restored as a choice; the page
        # suggests it again from its anchors. See ls_atlas.without_suggestion.
        if AT.suggestion_only(r):
            continue
        r = AT.without_suggestion(r)
        marker_of[uid] = cell(r, "marker")
        idx = cell(r, "plate_index")
        # THE ID DECIDES WHICH PLATE, not the index - through ls_atlas, which
        # app/import_exports calls too. The index is kept as a record of what
        # the array looked like, and is the only thing an export from before
        # ids were kept has to offer. See ls_atlas.restore_plate.
        state[uid] = dict(
            AT.restore_plate(r, int(num(idx)) if idx else 0),
            pairs=[],
            polys=[],
            # Export collapses `assigned || n > 0` into plate_id - see the
            # module docstring; a named plate is read as a chosen one.
            assigned=bool(cell(r, "plate_id")),
            noroi=cell(r, "status") == "no_roi",
            fav=cell(r, "favorite") == "1",
            hard=cell(r, "difficult") == "1",
            rot=tidy(num(cell(r, "view_rotation_deg"))),
            # The operator's exclusion only; `not_carried` is deliberately not
            # read (a derived state, see app/import_exports.py, its mirror).
            excl=cell(r, "excluded") == "1",
        )
        # An interpolated plate drawn on keeps its flag (ls_atlas.kept_suggestion).
        kept = AT.kept_suggestion(r)
        if kept is not None:
            state[uid]["interp"] = kept

    def scaled(uid, r, key):
        # Round to the export's own 2dp: K is a small integer and the value it
        # multiplies already carries 2 decimals, so this removes float noise
        # (97.28 * 3 = 291.84000000000003) rather than losing precision.
        return tidy(round(num(cell(r, key)) * k_of(uid, marker_of.get(uid, "")), 2))

    for r in landmarks:
        uid = cell(r, "scene_uid")
        if uid not in state:
            skipped.append(("landmark", uid))
            continue
        sn = cell(r, "seed_n")
        state[uid]["pairs"].append([
            scaled(uid, r, "sec_x"), scaled(uid, r, "sec_y"),
            # The plate frame is the plate's own; K is a property of how the
            # SECTION is displayed and has nothing to say about it.
            tidy(num(cell(r, "plate_x"))), tidy(num(cell(r, "plate_y"))),
            int(num(sn)) if sn else 0,
            scaled(uid, r, "sec_r"),
        ])

    for r in regions:
        uid = cell(r, "scene_uid")
        # A drawn REGION is the one thing in this file that roi_landmarks.csv
        # cannot supply. A disc row is a landmark seen from the other side and
        # is already covered by the pairs above; a polygon answers no single
        # plate point and exists only here, so losing it would quietly undo an
        # operator's region work on every round trip.
        if cell(r, "roi_shape") == "polygon":
            if uid not in state:
                skipped.append(("polygon", uid))
                continue
            k = k_of(uid, marker_of.get(uid, ""))
            v = []
            for vtx in cell(r, "sec_poly").split(";"):
                xy = vtx.split()
                if len(xy) != 2:
                    continue
                v.append(tidy(round(num(xy[0]) * k, 2)))
                v.append(tidy(round(num(xy[1]) * k, 2)))
            # Under three corners is not a polygon. A row that lost its vertex
            # list somewhere would come back as a shape enclosing nothing, and
            # 05a would hand 05c a box with no area in it.
            if len(v) < 6:
                skipped.append(("polygon", uid))
                continue
            pt, rn = cell(r, "part"), cell(r, "roi_n")
            poly = {
                # Corrected for the set it was drawn on: an export made before
                # the Wullimann misreads were fixed says "Om" where it means Dm.
                "v": v, "region": AP.canonical_region(cell(r, "plate_set"), cell(r, "region")),
                "part": int(num(pt)) if pt else 1,
                # Which numbered ROI on the plate this area answers. Without it
                # the guided cursor cannot tell a re-imported section is already
                # done and would ask for every region again.
                "roi": int(num(rn)) if rn else 0,
            }
            # The order stamp, when the export carried one. An export written
            # before the column existed has no answer, and absent has to stay
            # absent: the curator reads an unstamped region as the newer of the
            # two, and a number invented here would assert an order the file
            # never recorded. "0" is a real stamp - a region drawn before any
            # landmark - so this tests for an empty cell, not for falsity.
            at = cell(r, "landmarks_at_draw")
            if at != "":
                poly["n"] = int(num(at))
            # An ROI that began as an accepted atlas proposal says so, and the
            # next export must say the same: the source, the fit's score (none
            # for a landmark fit) and the overlap with the shape as accepted.
            # The accepted shape itself is not in the file, so the overlap is
            # carried as the number it was. Absent columns, or a hand-drawn
            # row's blanks, leave no src key at all.
            src = cell(r, "roi_source")
            if src:
                sc, io = cell(r, "roi_source_score"), cell(r, "roi_source_iou")
                poly["src"] = src
                poly["src_score"] = num(sc) if sc != "" else None
                if io != "":
                    poly["src_iou"] = num(io)
            state[uid].setdefault("polys", []).append(poly)
            continue
        # roi_kind is the only thing separating a background disc from an ROI:
        # same columns, same units, same meaning. The ROI rows here are already
        # covered by roi_landmarks.csv, which carries every placed pair.
        if cell(r, "roi_kind") != "background":
            continue
        if uid not in state:
            skipped.append(("background", uid))
            continue
        state[uid]["pairs"].append([
            scaled(uid, r, "sec_x"), scaled(uid, r, "sec_y"),
            0, 0, 0,                      # a disc answers no plate point
            scaled(uid, r, "sec_r"), BG_MARK,
        ])

    return state, skipped


def read_stored(path):
    """The file as stored - flat, or filed per study - or None."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def compare(state, path):
    """What adopting this would change about THIS study's part of the file on disk.

    Only this study's part is replaced, so only it is compared: another study's
    entry, and anything still unclaimed from before the file was filed per study,
    are carried through the write untouched (see ls_curation.file_under).
    """
    stored = read_stored(path)
    if stored is None:
        return None
    old = CU.own(stored, STUDY_ID, STUDY_TOKEN) or {}
    moved = CU.carried_from(stored, STUDY_ID, STUDY_TOKEN)
    if moved:
        print("Curation from %s was carried over (this study's folder moved)" % moved)
    return {
        "old": len(old),
        "added": sorted(set(state) - set(old)),
        "only_on_disk": sorted(set(old) - set(state)),
        "changed": sorted(u for u in set(old) & set(state) if old[u] != state[u]),
    }


# How many names a report line carries before it counts the rest. The list is
# for a person checking "is that the animal I expected", not for a machine.
NAME_CAP = 10


def some(uids, cap=NAME_CAP):
    """`a, b, c` - or the first `cap` and "... and N more"."""
    uids = list(uids)
    shown = ", ".join(uids[:cap])
    return shown + (" ... and %d more" % (len(uids) - cap) if len(uids) > cap else "")


def merged(state, old, replace=False):
    """What this study's entry becomes: (records, kept uids).

    The export's record wins for every section it holds. Every section only the
    stored state holds is kept, untouched, unless `replace` - see the module
    docstring for why merging is the default.
    """
    old = old if isinstance(old, dict) else {}
    if replace:
        return dict(state), []
    kept = sorted(u for u in old if u not in state)
    return dict({u: old[u] for u in kept}, **state), kept


# `<path>.<YYYYMMDD-HHMMSS>.backup`, with a -N counter on a clash. It lives in
# ls_io now, because 04i backs up the overrides file by the same rule and
# importing this whole stage to reach one helper ran its top level on every
# 04i import. The name stays here for anything that reached it through 04q.
backup_path = IO.backup_path


def counts(state):
    vals = state.values()
    return {
        "sections": len(state),
        "excluded": sum(1 for v in vals if v["excl"]),
        "favourites": sum(1 for v in vals if v["fav"]),
        "difficult": sum(1 for v in vals if v.get("hard")),
        "assigned": sum(1 for v in vals if v["assigned"]),
        "landmarks": sum(1 for v in vals for p in v["pairs"] if len(p) <= 6),
        "background": sum(1 for v in vals for p in v["pairs"] if len(p) > 6),
        "regions": sum(len(v.get("polys") or ()) for v in vals),
        "region_sections": sum(1 for v in vals if v.get("polys")),
    }


# ---------------------------------------------------------------------------
# WHICH EXPORT
#
# The stage used to be handed reformatted/roi_{plates,landmarks,regions}.csv and
# nothing else. The app has not written there since exports went into their own
# DD.MM.YYYY_HH.MM folders under export_dir, so the Import button read either
# nothing or a leftover copy of an older curation. It finds the export itself
# now, the way 05a finds its regions file: every COMPLETE set (all three files,
# one folder, one stamp - never plates from one export and regions from
# another) in the reformat folder, export_dir and the backup folder the app
# records when the output folder cannot be written (`LC.backup_dir`), flat and
# one level deep. The newest set wins, and where it came from is said.

EXPORT_RE = re.compile(r"^roi_(plates|landmarks|regions)"
                       r"(?:_(\d{2}\.\d{2}\.\d{4}_\d{2}\.\d{2}))?\.csv$")
PARTS = ("plates", "landmarks", "regions")


def export_sets(root):
    """{(folder, stamp): {"plates": path, ...}} for every export file under root."""
    sets = {}
    if not root or not os.path.isdir(root):
        return sets
    folders = [root] + sorted(os.path.join(root, d) for d in os.listdir(root)
                              if os.path.isdir(os.path.join(root, d)))
    for folder in folders:
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            m = EXPORT_RE.match(name)
            if m:
                sets.setdefault((folder, m.group(2) or ""), {})[m.group(1)] = \
                    os.path.join(folder, name)
    return sets


def find_export(places):
    """The newest complete export among `places` [(label, root)], or None.

    Returns (label, folder, stamp, {"plates": path, "landmarks": ..., "regions": ...}).
    A set's age is its newest file's.
    """
    best, best_t = None, None
    seen = set()
    for label, root in places:
        if not root:
            continue
        key = os.path.normcase(os.path.abspath(root))
        if key in seen:
            continue
        seen.add(key)
        for (folder, stamp), files in export_sets(root).items():
            if not all(p in files for p in PARTS):
                continue
            t = max(os.path.getmtime(files[p]) for p in PARTS)
            if best_t is None or t > best_t:
                best, best_t = (label, folder, stamp, files), t
    return best


def export_places(cfg=None, reformat_dir=REFORMAT_DIR):
    """Where an export may be, as [(label, folder)], the usual places first."""
    cfg = cfg if cfg is not None else CONFIG
    return [("the output folder", reformat_dir),
            ("the exports folder", LC.export_dir(cfg)),
            ("the backup folder on this computer", LC.backup_dir(cfg))]


def resolve_inputs(args, cfg=None):
    """The three files to import, saying where they came from. Exits when there are none."""
    given = [args.plates, args.landmarks, args.regions]
    if any(given):
        # Named files are what is imported, or nothing: never another export
        # in their place, and never one of them mixed with files found elsewhere.
        if not all(given):
            print("Name all three files (--plates, --landmarks, --regions), or none "
                  "to import the newest export.")
            raise SystemExit(2)
        missing = [p for p in given if not os.path.isfile(p)]
        if missing:
            for p in missing:
                print("not found: %s" % p)
            raise SystemExit(1)
        return dict(zip(PARTS, given))
    places = export_places(cfg, args.reformat_dir)
    hit = find_export(places)
    if hit is None:
        print("No complete ROI curator export (roi_plates, roi_landmarks and "
              "roi_regions from one export) in:")
        for label, root in places:
            print("  %s: %s" % (label, root or "(none recorded)"))
        print("Export from the ROI curator first. If the output folder could not be "
              "written, use \"Save exports on this computer\" beside the red warning "
              "above the curator, then import again.")
        raise SystemExit(1)
    label, folder, stamp, files = hit
    if label == places[2][0]:
        print("The output folder holds no newer export: importing from %s, %s"
              % (label, folder))
    else:
        print("importing from %s, %s" % (label, folder))
    print("  export %s: %s" % (stamp or "(unstamped)",
                              ", ".join(os.path.basename(files[p]) for p in PARTS)))
    return files


def outlines(rows):
    """{uid: outline record} from tissue_outlines.csv, in the page's shape.

    The rows are on the canonical grid, so each outline is stored in the 256
    frame (`frame: 256`) and the page lifts it to whatever picture it shows,
    exactly as it lifts a section's polygons.
    """
    out, seen = {}, set()
    for r in rows:
        uid = cell(r, "scene_uid")
        # One row per (section, ring): an export from a page that wrote a
        # section once per marker must not double its rings.
        key = (uid, cell(r, "ring"))
        if key in seen:
            continue
        seen.add(key)
        v = []
        for vtx in cell(r, "poly").split(";"):
            xy = vtx.split()
            if len(xy) == 2:
                v += [tidy(round(num(xy[0]), 2)), tidy(round(num(xy[1]), 2))]
        if not uid or len(v) < 6:
            continue
        o = out.setdefault(uid, {"rings": [], "frame": SEC_GRID,
                                 "status": cell(r, "status") or "auto",
                                 "edited": cell(r, "edited") == "1",
                                 "src": cell(r, "src") or "auto"})
        o["rings"].append(v)
    return out


def outlines_file(files):
    """tissue_outlines.csv from the same export as `files`, or None."""
    plates = files.get("plates") or ""
    folder, name = os.path.split(plates)
    cand = os.path.join(folder, name.replace("roi_plates", "tissue_outlines", 1))
    return cand if cand != plates and os.path.isfile(cand) else None


def with_outlines(mine, found):
    """Fold the exported outlines into the merged records. A section with an
    outline and nothing else in the export keeps its stored record, with the
    outline set on it - never replaced by an empty one."""
    mine = dict(mine)
    for uid, o in found.items():
        rec = dict(mine.get(uid) or {"plate": 0, "pairs": [], "assigned": False,
                                     "noroi": False, "fav": False, "rot": 0,
                                     "excl": False})
        rec["outline"] = o
        mine[uid] = rec
    return mine


def drop_orphan_halves(state, rec):
    """(state without them, [uid]) - rows for a half of a scene no longer cut.

    A scene cut in two (ls_split, 04y) exports its halves as <uid>-1/-2, with
    split_of / split_part beside them. Those columns are informative only: the
    uid is the key, and the halves import like any section. But a join since
    the export means the halves are gone, and their curation would sit on
    sections no stage knows - so they are refused by name instead.
    """
    gone = SP.orphan_halves(state, rec)
    return {u: v for u, v in state.items() if u not in gone}, gone


def drop_cut_parents(state, rec):
    """(state without them, [uid]) - rows for a scene cut in two since the export.

    The uncut original is out of the analysis once it is cut; its halves are
    curated instead, so its old rows are refused by name.
    """
    gone = SP.cut_parents(state, rec)
    return {u: v for u, v in state.items() if u not in gone}, gone


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plates", help="roi_plates.csv (default: the newest export found)")
    ap.add_argument("--landmarks", help="roi_landmarks.csv (default: the newest export found)")
    ap.add_argument("--regions", help="roi_regions.csv (default: the newest export found)")
    ap.add_argument("--out", default=SEED_JSON, help="default " + SEED_JSON)
    ap.add_argument("--reformat-dir", default=REFORMAT_DIR)
    ap.add_argument("--no-rgb", action="store_true",
                    help="the page was built without --rgb, so K is 1 everywhere")
    ap.add_argument("--write", action="store_true",
                    help="write --out (merged: sections the export lacks are kept); "
                         "without this the run only reports")
    ap.add_argument("--replace", action="store_true",
                    help="with --write, drop this study's sections the export "
                         "does not hold instead of keeping them")
    args = ap.parse_args(argv)

    k_of = k_from_disk(args.reformat_dir, not args.no_rgb)
    files = resolve_inputs(args)
    state, skipped = build(load(files["plates"]), load(files["landmarks"]),
                           load(files["regions"]), k_of)
    state, orphans = drop_orphan_halves(state, SP.load(OUT_ROOT))
    for uid in orphans:
        print("  REFUSED: %s is a half of %s, which is not cut any more (joined back) "
              "- not imported" % (uid, SP.parent_of(uid)))
    state, parents = drop_cut_parents(state, SP.load(OUT_ROOT))
    for uid in parents:
        print("  REFUSED: %s has been cut in two - its halves are curated instead "
              "- not imported" % uid)
    ofile = outlines_file(files)
    found_outlines = outlines(load(ofile)) if ofile else {}
    if found_outlines:
        print("  %d tissue outlines (%d checked or corrected)"
              % (len(found_outlines), sum(1 for o in found_outlines.values()
                                          if o["status"] in ("checked", "corrected"))))
    c = counts(state)
    print("rebuilt {sections} sections: {excluded} excluded, {favourites} "
          "favourite, {assigned} with a plate".format(**c))
    print("  {landmarks} landmark pairs, {background} background discs".format(**c))
    # Said out loud rather than left to be inferred from the file size: a drawn
    # region exists in roi_regions.csv alone, so if this line reads 0 after an
    # export that had regions in it, the round trip lost them.
    if c["regions"]:
        print("  {regions} drawn regions on {region_sections} sections".format(**c))

    scales = {}
    for uid, v in state.items():
        if v["pairs"]:
            k = k_of(uid, "")
            scales[k] = scales.get(k, 0) + 1
    if scales:
        print("  scale on sections carrying pairs: "
              + ", ".join("K=%g on %d" % (k, n) for k, n in sorted(scales.items())))

    for kind, uid in skipped:
        print("  WARNING: %s row for %s, which has no roi_plates row - dropped "
              "(are these three files from one export?)" % (kind, uid))

    d = compare(state, args.out)
    if d:
        print("\nagainst %s: %d sections on disk" % (args.out, d["old"]))
        print("  %d new, %d only on disk, %d changed"
              % (len(d["added"]), len(d["only_on_disk"]), len(d["changed"])))
        # Work that exists ONLY on disk is the one thing this could destroy, so
        # what happens to it is said, and the sections are named.
        # A report-only run changes nothing, so it says what --write WOULD do
        # rather than "kept", which read as though it had already been done.
        only = d["only_on_disk"]
        if only and args.replace:
            print("  --replace: %d only on disk, %s DROPPED: %s"
                  % (len(only), "will be" if args.write else "would be",
                     some(only)))
        elif only:
            print("  %s %d only on disk (the export does not hold them): %s"
                  % ("keeping" if args.write else "would keep", len(only),
                     some(only)))

    if not args.write:
        # --replace alone used to do nothing and say nothing about it, so a
        # person who asked for the stored-only sections to go was left
        # believing they had.
        if args.replace:
            print("\n--replace needs --write: nothing was dropped")
        print("\n(report only - pass --write to save)")
        return 0

    # Into this study's entry, every other one kept: a flat file is this study's.
    # The merge is against this study's part as compare() read it - its own entry,
    # the one it had before its folder moved, or a flat file's whole value.
    stored = read_stored(args.out)
    if stored is None and os.path.exists(args.out):
        # Replaced below, after the backup: said, because what it held is not
        # merged into the new file - only the backup keeps it.
        print("\ncould not read %s (not valid JSON, or unreadable) - its "
              "contents are not merged; it is backed up and replaced"
              % args.out)
    mine, _ = merged(
        state, CU.own(stored, STUDY_ID, STUDY_TOKEN) if stored is not None else None,
        replace=args.replace)
    if found_outlines:
        mine = with_outlines(mine, found_outlines)
    value = CU.file_under(stored, STUDY_ID, mine, STUDY_TOKEN)

    if os.path.exists(args.out):
        if value == stored:
            # Nothing to say that the file does not already say. Writing anyway
            # would add a backup identical to the file, and enough of those
            # bury the one that matters.
            print("\n%s already holds this - not written" % args.out)
            return 0
        bak = backup_path(args.out)
        shutil.copy2(args.out, bak)
        print("\nbacked up %s -> %s"
              % (os.path.basename(args.out), os.path.basename(bak)))
    # Each study's records on one line: indented, a seed of a few hundred
    # sections is tens of thousands of lines nobody reads.
    ls_jsonio.write_json_atomic(args.out, value, compact=("_studies", "_legacy"))
    print("wrote " + args.out)
    print("Regenerate the page to pick it up: python scripts/04l_roi_curator.py ...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
