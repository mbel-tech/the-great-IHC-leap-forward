"""Rebuild curator state from exported CSVs.

The exports are the durable form of a curation session - `roi_plates.csv` holds
one row per decided section and `roi_landmarks.csv` one row per placed pair. If
the browser storage behind them is gone, unreachable or on an origin nothing else
can see, these files are still a complete record of what was decided, and the
curator's working state can be rebuilt from them exactly.

This is the other half of the migration story. `collect_state` gets the state out
of a browser that will talk to us; this gets it back out of the exports when the
browser will not, which - given localStorage is partitioned per origin and per
browser profile, and a `file://` page may have an opaque origin no other page can
read - is the more reliable of the two.

Run:  python -m app.import_exports C:\\path\\to\\downloads
      python -m app.import_exports <dir> --merge
      python -m app.import_exports <dir> --replace   # drop what it omits
      python -m app.import_exports "C:/.../roi_plates(1).csv" --merge
      python -m app.import_exports <dir> --dry-run
      python -m app.import_exports <dir> --no-rgb    # the page was run without them

A path to a plates CSV works as well as a directory, because a second export
lands as `roi_plates(1).csv` and that is exactly when it is needed.

Without --merge the store is REPLACED, and one store holds both markers - so a
PCNA-only export would drop every pERK placement. That is refused rather than
warned about: pass --merge to keep them, or --replace if the loss is intended.

The scale each section's coordinates come back at is read off `reformatted/`,
per section: 04l shows the 768 px composite where 04o built one and the 256 px
greyscale where it did not, and the CSVs are written in the canonical 256 grid
either way. --no-rgb says the page was run without composites, so every section
is read in the greyscale frame.

--merge keeps sections the export does not mention. A session spent on one animal
exports only that animal, so a plain import would silently drop every decision
made about the other eleven; the export wins only where the two overlap, being
the more recent statement about those sections. What a write replaces is kept
first as `<store>.<YYYYMMDD-HHMMSS>.backup` beside it, as 04q does.
"""

import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _active_config():
    """The study in use (LS_CONFIG, else the last one opened, else the repo's config.json).

    These two used to open the repo-root config.json directly, which is the wrong
    study - or no file at all - once studies live in their own folder.
    """
    scripts = os.path.join(os.path.dirname(HERE), "scripts")
    if scripts not in sys.path:
        sys.path.append(scripts)
    import ls_config as LC
    return LC.resolve_path()
sys.path.insert(0, HERE)
# Appended, not inserted: the app's own modules keep priority, and this is only
# here so `ls_paths` can be reached. That module is a table and os.path -
# nothing in it pulls numpy, PIL or a stage in, which is why the naming rule
# can be shared with the app at all rather than copied into it.
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
if SCRIPTS not in sys.path:
    sys.path.append(SCRIPTS)

import state as ST                                          # noqa: E402
# Not lazy, unlike `ls_paths` in study_names() below: that one is deferred
# because importing it reads a config, and an app that will not start over
# a file nobody asked it to touch is worse than a late error. `ls_atlas`
# reads no config at import - `ls_config` is imported inside its main() -
# and pulls in nothing heavier than csv, hashlib and ls_io, so that reason
# does not apply here.
import ls_atlas as AT                                       # noqa: E402
# The store is filed per study, the way the curator page keeps its key: this
# study's records are read and replaced, every other study's carried through.
import ls_curation as CU                                    # noqa: E402
# The same timestamped backup 04q takes before rewriting its seed.
import ls_io as IO                                          # noqa: E402

ROI_KEY = "ls_roi_curator_v1"


SEC_GRID = 256


def study_names(cfg=None):
    """`ls_paths.Names` for the study these exports came from.

    Imported lazily so that merely importing this module does not read a
    config: the app imports it to have `rebuild` available, and a config error
    at that moment would be an app that will not start over a file it has not
    been asked to touch yet.
    """
    import ls_paths as LP
    if cfg is None:
        import ls_config
        cfg = ls_config.CONFIG
    return LP.for_config(cfg)


def marker_dir(marker, names=None):
    """The directory 04a wrote this marker's sections into. Not restated here.

    This function used to BE the rule, as `"sections_AF568" if marker ==
    "AF568" else "sections"` - the first study's answer written out as though it
    were everyone's, and one of eight copies of it. For any other study every
    marker resolved to `sections`, so the probe below missed the directory 04o
    had actually written, the frame fell back to 256 while the page had drawn
    at 768, and every landmark and background disc came back at a THIRD of the
    coordinate the operator clicked. Nothing raised; the store rebuilds and the
    discs are somewhere plausible.

    `including()` because `marker` is a cell in a CSV a browser wrote, and one
    row naming a marker this config does not declare must not lose the other
    four hundred.
    """
    n = names if names is not None else study_names()
    return n.including(marker).basename("sections", marker)


def frame_from_disk(reformat_dir, rgb=True, names=None):
    """uid -> the width of the image 04l would have put on screen for it.

    The same rule 04q_import_curation.k_from_disk applies: the 768 px composite
    where 04o built one, the 256 px greyscale otherwise. Returned as a callable
    so `rebuild()` stays pure and a test can pin the scale with no images.

    `names` is the study, resolved once by the caller. Left out, it is looked
    up per marker from whatever config `ls_config` finds - which is right for
    a command line and wrong inside a suite, so the suites pass one.
    """
    cache = {}

    def frame_of(uid, marker):
        # Keyed on the marker too: under multiplex a scene's uid is the same
        # for every marker, and each marker has its own composite.
        if (uid, marker) in cache:
            return cache[(uid, marker)]
        from PIL import Image
        base = marker_dir(marker, names)
        # 04o's directory for THIS marker, from ls_paths - not `base + "_rgb"`,
        # which under multiplex is one directory shared by every marker.
        n = names if names is not None else study_names()
        own = n.including(marker).basename("sections_rgb", marker)
        subs = ((own,) if rgb else ()) + (base,)
        frame = float(SEC_GRID)
        for sub in subs:
            path = os.path.join(reformat_dir, sub, uid + ".png")
            if os.path.exists(path):
                try:
                    frame = float(Image.open(path).size[0])
                except OSError:
                    frame = float(SEC_GRID)
                break
        cache[(uid, marker)] = frame
        return frame

    return frame_of


def _blank():
    # AT.BY_INDEX rather than the literal: one vocabulary, in one place. A
    # section that reaches this function came from a landmarks or regions row
    # with no plates row behind it, so it has named no plate at all - which is
    # exactly what by_index says.
    return {"plate": 0, "plate_id": "", "plate_fp": "", "plate_px": "",
            "verified": AT.BY_INDEX, "pairs": [], "assigned": False,
            "noroi": False, "fav": False, "hard": False, "rot": 0.0, "excl": False}


def rebuild(plates_csv, landmarks_csv=None, k=None, regions_csv=None, frame_of=None):
    """Turn the exports back into the curator's `S` map.

    THE SCALE IS PER SECTION, not per import. The export is always in the
    canonical 256 grid; the pixels the operator clicked in are the width of the
    image 04l put on screen, which is 768 where 04o built a composite and 256
    where it did not - and both kinds sit in one export. `k=3.0` used to be the
    default for the whole file, so every greyscale section came back with its
    landmarks three times too far out. Pass `frame_of(uid, marker)` - build one
    with `frame_from_disk()` - and each section is read in its own frame and has
    that frame recorded on it, which is what 04l itself now stores.

    `k` remains for a caller that knows every section shared one frame. With
    neither, nothing is scaled: the export's own 256 grid is assumed, which is
    the only safe guess when there is nothing on disk to ask.

    `regions_csv` is read for its BACKGROUND rows and nothing else. Background
    discs are not landmarks - they have no plate counterpart, so they are absent
    from `roi_landmarks.csv` entirely - and this function is the path that
    recovered the operator's work once already. Rebuilding without them would
    restore a session that looked complete and had quietly lost every background
    measurement in it. The region rows for real ROIs are deliberately NOT read
    back: those are derived from the landmarks, and reading both would duplicate
    every pair.
    """
    if frame_of is None:
        flat = float(SEC_GRID) * (float(k) if k is not None else 1.0)

        def frame_of(uid, marker, _f=flat):
            return _f

    S = {}
    frames = {}
    with open(plates_csv, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            uid = (r.get("scene_uid") or "").strip()
            if not uid:
                continue
            # A suggested plate is not restored as a choice - the same rule
            # 04q follows, through the same functions - and a row holding
            # nothing else is skipped, so it cannot replace stored work.
            if AT.suggestion_only(r):
                continue
            e = _blank()
            r = AT.without_suggestion(r)
            idx = (r.get("plate_index") or "").strip()
            # THE ID DECIDES WHICH PLATE, through the same ls_atlas rule
            # 04q_import_curation calls. This file and that one are mirrors,
            # and fixing one alone is how a 3x coordinate displacement lived in
            # the other for weeks; the rule is shared so that cannot recur.
            e.update(AT.restore_plate(r, int(float(idx)) if idx else 0))
            if idx or e["plate_id"]:
                # A recorded plate means the plate was a decision: the export
                # only writes one when the operator chose it.
                e["assigned"] = True
            e["fav"] = r.get("favorite") == "1"
            e["hard"] = r.get("difficult") == "1"
            # The operator's exclusion only. `not_carried` (the pipeline did not
            # carry the section when it was exported) is deliberately NOT read:
            # stored as `excl` it would outlive its reason. 04q does the same.
            e["excl"] = r.get("excluded") == "1"
            e["noroi"] = (r.get("status") or "") == "no_roi"
            # An interpolated plate drawn on keeps its flag, as in 04q.
            kept = AT.kept_suggestion(r)
            if kept is not None:
                e["interp"] = kept
            try:
                e["rot"] = float(r.get("view_rotation_deg") or 0) or 0.0
            except ValueError:
                e["rot"] = 0.0
            e["frame"] = frames.setdefault(
                uid, float(frame_of(uid, (r.get("marker") or "").strip())))
            S[uid] = e

    n_pairs = 0
    if landmarks_csv and os.path.exists(landmarks_csv):
        with open(landmarks_csv, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                uid = (r.get("scene_uid") or "").strip()
                if not uid:
                    continue
                e = S.setdefault(uid, _blank())
                # A landmarks row for a section the plates file did not
                # mention still needs a frame; ask for it once either way.
                kk = frames.setdefault(
                    uid, float(frame_of(uid, (r.get("marker") or "").strip()))
                ) / SEC_GRID
                e.setdefault("frame", frames[uid])
                try:
                    sx = float(r["sec_x"]) * kk
                    sy = float(r["sec_y"]) * kk
                    px = float(r["plate_x"])
                    py = float(r["plate_y"])
                except (KeyError, ValueError):
                    continue
                # sec_r and seed_n only exist in exports written after they were
                # added; older files simply have no radius and no seed to carry.
                seed = 0
                try:
                    seed = int(float(r.get("seed_n") or 0))
                except ValueError:
                    seed = 0
                rad = 0.0
                try:
                    rad = float(r.get("sec_r") or 0) * kk
                except ValueError:
                    rad = 0.0
                pair = [sx, sy, px, py, seed, rad] if (seed or rad) else [sx, sy, px, py]
                e["pairs"].append(pair)
                n_pairs += 1

    n_bg = 0
    if regions_csv and os.path.exists(regions_csv):
        with open(regions_csv, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                # roi_kind is absent from exports written before background
                # discs existed; those files carry region rows only, and this
                # loop should find nothing in them.
                if (r.get("roi_kind") or "") != "background":
                    continue
                uid = (r.get("scene_uid") or "").strip()
                if not uid:
                    continue
                kk = frames.setdefault(
                    uid, float(frame_of(uid, (r.get("marker") or "").strip()))
                ) / SEC_GRID
                try:
                    sx = float(r["sec_x"]) * kk
                    sy = float(r["sec_y"]) * kk
                    rad = float(r.get("sec_r") or 0) * kk
                except (KeyError, ValueError):
                    continue
                # Plate coords 0,0 and seed 0, exactly as the curator stores
                # them - the "bg" marker is what identifies it, and the fit
                # filters on that rather than on the coordinates.
                bge = S.setdefault(uid, _blank())
                bge.setdefault("frame", frames[uid])
                bge["pairs"].append([sx, sy, 0.0, 0.0, 0, rad, "bg"])
                n_bg += 1
    return S, n_pairs, n_bg


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    merge = "--merge" in sys.argv
    # Only needed to override the refusal below - replacing is still the
    # default, it just stops when it would drop another marker's work.
    replace = "--replace" in sys.argv
    if not args:
        print(__doc__)
        return 2
    src = args[0]

    if os.path.isdir(src):
        plates = os.path.join(src, "roi_plates.csv")
        marks = os.path.join(src, "roi_landmarks.csv")
        regions = os.path.join(src, "roi_regions.csv")
    else:
        # Given a plates file directly, look for the siblings that came with it -
        # same folder, same "(1)" suffix the browser added.
        plates = src
        marks = src.replace("roi_plates", "roi_landmarks")
        regions = src.replace("roi_plates", "roi_regions")
    if not os.path.exists(plates):
        print(f"no plates CSV at {plates}")
        return 1

    cfg_path = _active_config()
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    out_root = cfg["out_root"]
    # Resolved once, from the config that was just read, rather than per marker
    # from whatever ls_config would find: this file has already been opened, so
    # asking a second source the same question could only produce a
    # disagreement.
    names = study_names(cfg)

    # The frame is read off disk, per section, exactly as 04q does it:
    # a flat k here put every greyscale section's landmarks at 3x.
    frame_of = frame_from_disk(os.path.join(out_root, "reformatted"),
                               rgb="--no-rgb" not in sys.argv, names=names)
    S, n_pairs, n_bg = rebuild(plates, marks, regions_csv=regions,
                               frame_of=frame_of)
    # A half of a scene joined back since the export (ls_split): refused by name,
    # as 04q does, rather than brought back onto a section no stage knows.
    import ls_split as SPL
    gone = SPL.orphan_halves(S, SPL.load(out_root))
    for uid in gone:
        print(f"  REFUSED: {uid} is a half of {SPL.parent_of(uid)}, which is not cut "
              "any more (joined back) - not imported")
    S = {u: v for u, v in S.items() if u not in gone}
    # ...and the uncut original of a scene cut since: its halves are curated instead.
    for uid in SPL.cut_parents(S, SPL.load(out_root)):
        print(f"  REFUSED: {uid} has been cut in two - its halves are annotated instead "
              "- not imported")
        S.pop(uid, None)
    fresh = len(S)

    study, token = CU.study_id(out_root), CU.study_token(out_root)
    if merge:
        prior_raw = ST.CurationStore(out_root).read(ROI_KEY)
        prior = (CU.own(json.loads(prior_raw), study, token) or {}) if prior_raw else {}
        kept = {u: v for u, v in prior.items() if u not in S}
        S = {**kept, **S}
        print(f"merging: {fresh} from the export, {len(kept)} kept of "
              f"{len(prior)} already on file")
    dec = sum(1 for v in S.values()
              if v["assigned"] or v["fav"] or v.get("hard") or v["excl"] or v["noroi"] or v["rot"])
    print(f"rebuilt {len(S)} sections from {os.path.basename(plates)}")
    print(f"  {dec} carry a decision")
    print(f"  {sum(1 for v in S.values() if v['excl'])} excluded")
    print(f"  {sum(1 for v in S.values() if v['fav'])} favourite")
    print(f"  {sum(1 for v in S.values() if v.get('hard'))} hard to attribute")
    print(f"  {sum(1 for v in S.values() if v['assigned'])} with a plate")
    print(f"  {sum(1 for v in S.values() if v['rot'])} rotated")
    print(f"  {n_pairs} landmark pairs")
    # Reported separately, and reported even when zero: a silent 0 here is how
    # you find out too late that the regions CSV was not beside the plates one.
    print(f"  {n_bg} background discs"
          + ("" if os.path.exists(regions) else
             f"   (no {os.path.basename(regions)} found beside the plates file)"))

    store = ST.CurationStore(out_root)
    raw = store.read(ROI_KEY)
    try:
        stored = json.loads(raw) if raw else None
    except ValueError:
        stored = None
    existing = None if merge else raw
    moved = CU.carried_from(stored, study, token)
    if moved:
        print(f"  Annotation from {moved} was carried over (this study's folder moved)")
    if existing:
        # This study's records only: they are what a replace replaces.
        prior_all = CU.own(stored, study, token) if stored is not None else {}
        had = len(prior_all) if prior_all else "?"

        # REPLACING NOW DESTROYS THE OTHER MARKER'S CURATION.
        #
        # One store holds both markers - scene uids never collide, which is what
        # lets the curator page carry pERK and PCNA at once - so a PCNA-only
        # export replacing it wholesale drops every pERK placement, and the
        # reverse. Harmless while only one marker had ever been curated; the
        # store here already holds 180 pERK sections and 85 PCNA ones.
        #
        # Sections the export does not mention are the signal. A normal
        # re-import of the same marker mentions its own sections, so whatever is
        # left over belongs to another marker - or the wrong export was picked.
        # Either way it is not a default, and it is not reversible.
        orphans = sorted(u for u in (prior_all or {}) if u not in S)
        if orphans and not replace:
            print(f"\n  REFUSING: {ROI_KEY} holds {had} sections and this "
                  f"export mentions {len(S)}, so replacing it would DROP "
                  f"{len(orphans)} - e.g. {', '.join(orphans[:3])}.")
            print(f"  One store holds both markers. Annotating one cannot disturb "
                  f"the other, but REPLACING the store can.")
            print(f"  --merge keeps them; --replace drops them anyway.")
            return 1
        print(f"\n  NOTE: {ROI_KEY} already holds {had} sections and will be replaced.")

    if dry:
        print("\n--dry-run: nothing written")
        return 0

    text = json.dumps(CU.file_under(stored, study, S, token))
    if raw is not None and raw != text:
        # A merge still OVERWRITES the sections the export holds, and a replace
        # all of them: what they were is otherwise gone. The same timestamped
        # `<name>.<YYYYMMDD-HHMMSS>.backup` 04q takes (never an existing name),
        # beside the store's file - of the text as read, so a project-backed
        # store is covered too.
        bak = IO.backup_path(store.path(ROI_KEY))
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        with open(bak, "w", encoding="utf-8") as fh:
            fh.write(raw)
        print(f"\nbacked up {os.path.basename(store.path(ROI_KEY))} -> "
              f"{os.path.basename(bak)}")
    store.write(ROI_KEY, text)
    print(f"\nwrote {store.path(ROI_KEY)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
