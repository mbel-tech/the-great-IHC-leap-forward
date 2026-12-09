"""A plate's symmetry line may be tilted, and its micrograph may sit on either side.

Pinned: a plate without the two end columns takes exactly today's path (the
float midline, the same mirror formula, the same 04e crop), so studies already
started are unchanged; a tilted line mirrors in pixel space, so mirroring twice
is the identity on a non-square plate and a point on the line stays put; and the
registry and the importer accept the new fields.

Run:  python tests/test_tilted_midline.py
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
    print(("ok   " if ok else "FAIL ") + label.ljust(66) + " " + repr(got))
    if not ok:
        print("     want " + repr(want))
        failures.append(label)


def close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


import atlas_polygons as AP          # noqa: E402
import atlas_registry as REG         # noqa: E402

# ---- which line a plate has -------------------------------------------------
chk("only midline_frac -> the float, as before", AP.midline({"midline_frac": "0.5"}), 0.5)
chk("nothing -> None", AP.midline({"midline_frac": ""}), None)
chk("two different ends -> (top, bottom)",
    AP.midline({"midline_frac": "0.5", "midline_top_frac": "0.45", "midline_bottom_frac": "0.55"}),
    (0.45, 0.55))
chk("equal ends -> a vertical float",
    AP.midline({"midline_frac": "0.5", "midline_top_frac": "0.47", "midline_bottom_frac": "0.47"}),
    0.47)
chk("blank end columns are ignored",
    AP.midline({"midline_frac": "0.5", "midline_top_frac": "", "midline_bottom_frac": " "}), 0.5)
chk("only one end given -> the float midline",
    AP.midline({"midline_frac": "0.5", "midline_top_frac": "0.4", "midline_bottom_frac": ""}), 0.5)
chk("ends without midline_frac still work",
    AP.midline({"midline_top_frac": "0.4", "midline_bottom_frac": "0.6"}), (0.4, 0.6))

# ---- mirroring --------------------------------------------------------------
poly = [{"region": "Dm", "status": "reviewed", "v": [[0.1, 0.2], [0.3, 0.25], [0.2, 0.6]]}]
old = [[2 * 0.5 - x, y] for x, y in reversed(poly[0]["v"])]
chk("vertical float path is the old formula", AP.mirror(poly, 0.5)[0]["v"], old)

size = (600, 300)
line = (0.4, 0.6)
once = AP.mirror(poly, line, size=size)
twice = AP.mirror(once, line, size=size)
chk("tilted: mirror of the mirror is the original",
    all(close(a, b) for a, b in zip(twice[0]["v"], poly[0]["v"])), True)
on = [{"region": "x", "status": "reviewed", "v": [[0.4, 0.0], [0.5, 0.5], [0.6, 1.0]]}]
m = AP.mirror(on, line, size=size)[0]["v"]
chk("tilted: points on the line stay put",
    all(close(a, b) for a, b in zip(m, list(reversed(on[0]["v"])))), True)
# the reflection is perpendicular in PIXELS: (0.3, 0.5) is 0.2*600=120 px left of the
# line's middle along x; the line leans 0.2*600=120 px over 300 px.
p = AP.mirror([{"region": "x", "status": "reviewed", "v": [[0.3, 0.5]]}], line, size=size)[0]["v"][0]
px = (p[0] * 600, p[1] * 300)
# distance from the line in pixels is preserved and the side flips
import math                                                        # noqa: E402


def side(x, y):
    ax, ay, bx, by = 0.4 * 600, 0.0, 0.6 * 600, 300.0
    return ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / math.hypot(bx - ax, by - ay)


chk("tilted: same distance, other side",
    abs(side(*px) + side(0.3 * 600, 0.5 * 300)) < 1e-6, True)
try:
    AP.mirror(poly, line)
    chk("tilted mirror without size raises", False, True)
except ValueError:
    chk("tilted mirror without size raises", True, True)

seeds, hulls = AP.plate_view(poly, line, size=size)
chk("plate_view with a tilted line adds the mirrored copy", len(hulls), 2)
reg = AP.registration_seeds(poly, line, size=size)
chk("registration seed lands on the other side of the line",
    side(reg[0]["xf"] * 600, reg[0]["yf"] * 300) * side(*[c * s for c, s in zip(AP.interior_point(poly[0]["v"]), size)]) < 0,
    True)

# ---- registry -----------------------------------------------------------------
chk("built-ins: micrograph on the right",
    (REG.BUILTIN["salmon"].micrograph_side, REG.BUILTIN["wullimann1996"].micrograph_side),
    ("right", "right"))
custom = {"atlases": {"fishy": {"set_dir": "plates_fishy", "region_kind": "polygons",
                                "micrograph_half": True, "micrograph_side": "left"}}}
chk("custom atlas may put the micrograph on the left",
    REG.get(custom, "fishy").micrograph_side, "left")
chk("custom default is right",
    REG.get({"atlases": {"fishy": {"set_dir": "plates_fishy", "region_kind": "polygons"}}},
            "fishy").micrograph_side, "right")
try:
    REG.get({"atlases": {"fishy": {"set_dir": "plates_fishy", "region_kind": "polygons",
                                   "micrograph_half": True, "micrograph_side": "up"}}}, "fishy")
    chk("bad micrograph_side raises", False, True)
except ValueError:
    chk("bad micrograph_side raises", True, True)

# ---- 04e: which part of the plate registration reads --------------------------
tmp = tempfile.mkdtemp()
try:
    from _fixture import write_study
    import json
    cfg = write_study(tmp, atlas_source="wullimann1996")
    os.environ["LS_CONFIG"] = cfg
    spec = importlib.util.spec_from_file_location("r04e", os.path.join(SCRIPTS, "04e_register_elastix.py"))
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    import numpy as np
    plate = {"px_w": "600", "px_h": "300", "midline_frac": "0.5"}
    chk("vertical, right: today's x0", R.micrograph_window(plate, "right"), (300, 600, None))
    chk("micrograph_x0 unchanged", R.micrograph_x0(plate), 300)
    chk("vertical, left: the left part", R.micrograph_window(plate, "left"), (0, 300, None))
    chk("whole plate", R.micrograph_window(plate, "right", whole_plate=True), (0, 600, None))
    tilt = dict(plate, midline_top_frac="0.4", midline_bottom_frac="0.6")
    x0, x1, keep = R.micrograph_window(tilt, "right")
    chk("tilted right: columns from the leftmost end", (x0, x1, keep.shape), (240, 600, (300, 360)))
    chk("tilted right: top row keeps from x=240", (bool(keep[0, 0]), bool(keep[0, 10])), (False, True))
    chk("tilted right: bottom row keeps from x=360", (bool(keep[-1, 100]), bool(keep[-1, 125])), (False, True))
    x0, x1, keep = R.micrograph_window(tilt, "left")
    chk("tilted left: columns up to the rightmost end", (x0, x1, keep.shape), (0, 360, (300, 360)))
    chk("tilted left: top row keeps up to x=240", (bool(keep[0, 235]), bool(keep[0, 245])), (True, False))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---- importer -----------------------------------------------------------------
import ls_atlas_import as IMP          # noqa: E402
from PIL import Image                   # noqa: E402

src = tempfile.mkdtemp()
try:
    Image.new("RGB", (60, 30), "white").save(os.path.join(src, "t_001.png"))

    def write(row):
        keys = ["plate_id", "image_file", "px_w", "px_h"] + sorted(k for k in row if k not in
                                                               ("plate_id", "image_file", "px_w", "px_h"))
        with open(os.path.join(src, "plates.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, keys)
            w.writeheader()
            w.writerow(dict({"plate_id": "t_001", "image_file": "t_001.png", "px_w": 60, "px_h": 30}, **row))
        with open(os.path.join(src, "polygons.csv"), "w", newline="", encoding="utf-8") as fh:
            fh.write("plate_id,roi_number,region,status,label_conf,vertices\n"
                     "t_001,1,Dm,reviewed,1,0.1 0.1;0.3 0.1;0.2 0.3\n")
        return IMP.check(src, "polygons", True)

    r = write({"midline_top_frac": "0.45", "midline_bottom_frac": "0.55"})
    chk("importer: two ends stand in for midline_frac", r.errors, [])
    r = write({"midline_frac": "0.5", "midline_top_frac": "0.45"})
    chk("importer: only one end is an error", any("both" in e for e in r.errors), True)
    r = write({"midline_frac": "0.5"})
    chk("importer: midline_frac alone still fine", r.errors, [])
finally:
    shutil.rmtree(src, ignore_errors=True)

print()
print("FAILED: %d" % len(failures) if failures else "all passed")
sys.exit(1 if failures else 0)
