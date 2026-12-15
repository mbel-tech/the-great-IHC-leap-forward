"""Stage 4y - the Atlas curator: correct a study's atlas plates.

Builds `<out_root>/atlas/atlas_curator.html`, the page the app opens from
Set up > Atlas > Correct atlas…, for the study's own copy of its atlas
(ls_atlas.plate_dir). On it a person renames outlines, draws and names new
ones, reshapes or deletes them - or, on a dot atlas (the salmon one), renames,
places, moves or deletes dots. The app writes the edits through
`ls_atlas_edit.apply_edits` (backup first, every change logged to the set's
changes.csv): drawn ROIs follow a rename from the next Measure, and those on a
changed outline are marked for a look in the ROI curator.

    python scripts/04y_atlas_curator.py                 # build the page
    python scripts/04y_atlas_curator.py --apply E.json  # write edits saved as text

Never writes plate images.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from ls_config import CONFIG, CONFIG_PATH  # noqa: E402,F401
import ls_atlas as AT  # noqa: E402
import ls_atlas_edit as E  # noqa: E402
import ls_io as IO  # noqa: E402

PAGE = os.path.join(HERE, "atlas_curator_page.html")
PAGE_NAME = "atlas_curator.html"


def page_payload(plate_dir, cfg=None):
    """page_data plus what only the study's atlas entry says (mirror, sides, title)."""
    data = E.page_data(plate_dir)
    ent = None
    try:
        ent = AT.entry(cfg if cfg is not None else CONFIG)
    except Exception:  # noqa: BLE001 - a page without the mirror is still a page
        ent = None
    same = ent is not None and os.path.basename(os.path.normpath(getattr(ent, "set_dir", "") or "")) == data["set"]
    data["mirror"] = bool(same and getattr(ent, "micrograph_half", False))
    data["drawing_side"] = "right" if same and getattr(ent, "micrograph_side", "right") == "left" else "left"
    data["title"] = (getattr(ent, "label", "") if ent is not None else "") or data["set"]
    data["img_dir"] = data["set"] + "/"
    return data


def build(plate_dir, out=None, cfg=None):
    """Write the page; returns its path. Images are referenced, never copied."""
    out = out or os.path.join(os.path.dirname(os.path.normpath(plate_dir)), PAGE_NAME)
    data = page_payload(plate_dir, cfg)
    if out and os.path.dirname(os.path.abspath(out)) != os.path.dirname(os.path.normpath(os.path.abspath(plate_dir))):
        # A page written elsewhere (a test build) points at the set by absolute path.
        data["img_dir"] = os.path.abspath(plate_dir).replace("\\", "/") + "/"
    with open(PAGE, encoding="utf-8") as fh:
        page = IO.fill(fh.read(), {"__DATA__": data})
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(page)
    os.replace(tmp, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--plate-dir", help="plate set (default: the study's own copy of its atlas)")
    ap.add_argument("--out", help="where to write the page (default <out_root>/atlas/atlas_curator.html)")
    ap.add_argument("--apply", metavar="JSON", help="write edits the page showed as text (Save outside the app)")
    args = ap.parse_args(argv)
    plate_dir = args.plate_dir or AT.plate_dir(CONFIG)
    if not os.path.exists(os.path.join(plate_dir, "plates.csv")):
        print("no plate set at %s" % plate_dir)
        return 1
    if args.apply:
        with open(args.apply, encoding="utf-8") as fh:
            res = E.apply_edits(plate_dir, json.load(fh))
        print("%d changes saved (backup: %s)" % (res["changes"], res["backup"]))
        for pid, old, new in res["renamed"]:
            print("  %s: %s -> %s" % (pid, old, new))
        return 0
    print("atlas curator page -> %s" % build(plate_dir, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
