"""05a measuring one side of a bilateral region as `<region>_left` / `_right`.

The ROI curator's export keeps the region's own name and writes `side` and
`split_sides` beside it (tests/sides.test.js). 05a is where the split happens,
so the results have a column per side; unticked, or from an export older than
the columns, nothing changes.

Run:  python tests/test_roi_sides.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from _fixture import use_temp_study, load_stage  # noqa: E402

use_temp_study()
A = load_stage("05a_roi_geometry.py")

fails = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(64) + " " + repr(got))
    if not ok:
        fails.append(label)


m = A.measured_region
chk("ticked, left side", m({"region": "Dl", "side": "left", "split_sides": "1"}), "Dl_left")
chk("ticked, right side", m({"region": "Dl", "side": "right", "split_sides": "1"}), "Dl_right")
chk("unticked: pooled", m({"region": "Dl", "side": "left", "split_sides": "0"}), "Dl")
chk("ticked, no side (midline or one lobe): pooled",
    m({"region": "POA", "side": "", "split_sides": "1"}), "POA")
chk("an export from before the columns: as always", m({"region": "Dl"}), "Dl")
chk("the background disc is never split",
    m({"region": "__background__", "side": "left", "split_sides": "1"}), "__background__")
chk("an unknown side word is not trusted",
    m({"region": "Dl", "side": "up", "split_sides": "1"}), "Dl")

print("\n%s" % ("FAILED: %s" % fails if fails else "ALL PASS"))
sys.exit(1 if fails else 0)
