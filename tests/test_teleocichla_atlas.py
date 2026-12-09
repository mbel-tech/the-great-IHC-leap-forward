"""The shipped Teleocichla plate set (atlas/plates_teleocichla) is whole and self-consistent.

Pinned: the set passes the importer's own contract for an atlas with a micrograph
half; every plate's symmetry line is in range and its outlines lie on the drawing
(right) side of it; every outline's name is a label printed on its plate; the
outlines are exactly what 04v2 makes from the shipped images and
atlas/teleocichla2025/region_names.csv (so the decisions file and the set cannot
drift apart); and the ROI curator reads the set, mirrored onto the photo half.

Run:  python tests/test_teleocichla_atlas.py
"""

import csv
import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SCRIPTS = os.path.join(REPO, "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, SCRIPTS)

failures = []


def chk(label, got, want):
    ok = got == want
    shown = got if len(repr(got)) < 90 else "<%s, %d>" % (type(got).__name__, len(got))
    print(("ok   " if ok else "FAIL ") + label.ljust(66) + " " + repr(shown))
    if not ok:
        print("     want " + repr(want))
        failures.append(label)


import atlas_polygons as AP                                     # noqa: E402
import atlas_registry as REG                                    # noqa: E402
import ls_atlas_import as IMP                                   # noqa: E402

SET = os.path.join(REPO, "atlas", REG.TELEOCICHLA_SET)
SRC = os.path.join(REPO, "atlas", "teleocichla2025")

with open(os.path.join(SET, "plates.csv"), newline="", encoding="utf-8") as fh:
    plates = list(csv.DictReader(fh))
polys = AP.read_polygons(os.path.join(SET, "polygons.csv"))

rep = IMP.check(SET, "polygons", micrograph_half=True)
chk("the set passes the import contract (micrograph half)", rep.errors, [])
chk("27 plates, tplate_01 .. tplate_27", [p["plate_id"] for p in plates],
    ["tplate_%02d" % i for i in range(1, 28)])
chk("every plate has outlines", sorted(set(polys)) == [p["plate_id"] for p in plates], True)

bad_line, wrong_side, not_label = [], [], []
for p in plates:
    line = AP.midline(p)
    top, bottom = line if isinstance(line, tuple) else (line, line)
    if not (0.2 <= top <= 0.8 and 0.2 <= bottom <= 0.8):
        bad_line.append(p["plate_id"])
    labels = set(p["regions"].split("|"))
    for q in polys[p["plate_id"]]:
        left = sum(1 for x, y in q["v"] if x < top + (bottom - top) * y)
        if left > len(q["v"]) * 0.1:
            wrong_side.append((p["plate_id"], q["region"]))
        # The article spells the dorsal layers both DL- and Dl-; the set uses DL-.
        if q["region"] not in labels and q["region"].replace("DL-", "Dl-") not in labels:
            not_label.append((p["plate_id"], q["region"]))
chk("every symmetry line is between 0.2 and 0.8 at both ends", bad_line, [])
chk("outlines lie on the drawing side of the line", wrong_side, [])
chk("every outline's name is printed on its plate", not_label, [])

# The decisions file and the shipped outlines cannot drift apart.
try:
    import cv2                                                  # noqa: F401
except ImportError:
    cv2 = None
if cv2 is None:
    print("skip 04v2 reproduces polygons.csv (no opencv)")
else:
    spec = importlib.util.spec_from_file_location("t04v2", os.path.join(SCRIPTS, "04v2_teleocichla_plates.py"))
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    src_plates, names = T.read_source(SRC)
    drift = []
    for sp in src_plates:
        img = cv2.imread(os.path.join(SET, sp["plate_id"] + ".png"), cv2.IMREAD_COLOR)
        made = T.plate_polygons(img, sp, names.get(sp["plate_id"], {}))
        have = polys[sp["plate_id"]]
        key = lambda qs: [(q["roi_number"], q["region"], q["status"],
                           [(round(x, 5), round(y, 5)) for x, y in q["v"]]) for q in qs]
        if key(made) != key(have):
            drift.append(sp["plate_id"])
    chk("04v2 reproduces polygons.csv from the shipped images", drift, [])

# The curator reads it: outlines mirrored onto the photo half (left).
from _fixture import load_stage, use_temp_study                 # noqa: E402

study = use_temp_study(atlas_source="teleocichla2025", atlas_polygon_mirror=True)
tmp = tempfile.mkdtemp()
try:
    copy = os.path.join(tmp, REG.TELEOCICHLA_SET)
    shutil.copytree(SET, copy)
    C = load_stage("04l_roi_curator.py")
    rows = C.plate_rows(copy, polygon_statuses=("reviewed", "auto"), mirror=True)
    chk("the curator lists all 27 plates", len(rows), 27)
    chk("...each with a readable image", sum(r["missing"] for r in rows), 0)
    unmirrored = sum(len(polys[r["id"]]) for r in rows)
    chk("...every outline drawn twice: drawing and mirrored onto the photo",
        sum(len(r["hulls"]) for r in rows), 2 * unmirrored)
    on_photo = []
    for r, p in zip(rows, plates):
        line = AP.midline(p)
        top, bottom = line if isinstance(line, tuple) else (line, line)
        on_photo.append(sum(1 for s in r["seeds"] if s["xf"] < top + (bottom - top) * s["yf"]))
    chk("...half of each plate's regions sit on the photo (left) half",
        [2 * n for n in on_photo], [len(r["seeds"]) for r in rows])
    chk("...and by default only outlines whose names were checked",
        sum(len(r["hulls"]) for r in C.plate_rows(copy, mirror=True)),
        2 * sum(1 for qs in polys.values() for q in qs if q["status"] == "reviewed"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("FAILED: " + ", ".join(failures) if failures else "ALL PASS")
sys.exit(1 if failures else 0)
