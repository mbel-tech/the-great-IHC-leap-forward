"""05a refuses an ROI on a half of a cut scene that reaches into the other half.

05c reads every ROI box whole when it sets a section's brightness range, so an
ROI drawn across the cut line would pull the neighbour section's tissue into
the half's numbers. More than SPLIT_SPILL_MAX of the ROI's area over the line
and it is refused, named, like a polygon that crosses itself. A section that
was never cut is never checked.

Run:  python tests/test_split_roi_guard.py
"""

import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

STUDY = use_temp_study()
G = load_stage("05a_roi_geometry.py")
import ls_split as SP  # noqa: E402

fails = 0


def chk(label, got, want=True):
    global fails
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label:62} {'' if ok else f'{got!r} != {want!r}'}")
    if not ok:
        fails += 1


W, H = 240, 160
a = np.full((H, W), 10, np.uint8)
a[30:70, 30:210] = 200
a[90:130, 30:210] = 200
src = os.path.join(STUDY.root, "ov.png")
Image.fromarray(a).save(src)
rep = {}
G.RF.reformat(src, light_background=False, report=rep)

PARENT = "LS01_s01a_sc00"
REC = {"version": 1, "cuts": {PARENT: {
    "line_overview_px": [[0, 80], [240, 80]], "overview_size": [W, H],
    "halves": [PARENT + "-1", PARENT + "-2"]}}}

# The frame is the tissue's bounding box squared: the two sections sit above
# and below v = 128. Which half is "upper" in the frame depends on 04a's 180
# degree choice, so find it.
o2g_up = G.grid_to_overview(rep)(np.array([128.0]), np.array([60.0]))[1][0] < 80
upper = PARENT + ("-1" if o2g_up else "-2")
lower = PARENT + ("-2" if o2g_up else "-1")


def ring(cx, cy, r):
    t = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    return cx + r * np.cos(t), cy + r * np.sin(t)


U, V = ring(128, 60, 15)          # well inside the upper part of the frame
chk("an ROI inside its half spills nothing",
    G.spill_fraction(upper, rep, U, V, REC) < 0.01)
chk("...and is all spill on the other half",
    G.spill_fraction(lower, rep, U, V, REC) > 0.99)
U2, V2 = ring(128, 120, 30)       # straddles the middle of the frame
f = G.spill_fraction(upper, rep, U2, V2, REC)
chk("an ROI across the line is over the limit", f > G.SPLIT_SPILL_MAX)


class _Boom(dict):
    def get(self, *a, **k):
        raise AssertionError("looked at the cut record for an uncut section")


chk("an uncut section is never checked",
    G.spill_fraction(PARENT, rep, U, V, {"version": 1, "cuts": _Boom()}), None)

print()
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
