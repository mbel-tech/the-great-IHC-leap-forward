"""The ROI area check's rule (scripts/ls_area_qc.py) against the shared case
table tests/area_qc_cases.json, which the curator's JS port is held to as well
(tests/area_qc.test.js). Every animal ID in the table is made up.

Run:  python tests/test_area_qc_rule.py
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import ls_area_qc as Q                                      # noqa: E402

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        failures.append(label)


def r3(x):
    return None if x is None else round(x, 3)


with open(os.path.join(HERE, "area_qc_cases.json"), encoding="utf-8") as fh:
    CASES = json.load(fh)

for case in CASES:
    s = Q.settings({"qc": {"roi_area": case["settings"]}})
    res = Q.judge(Q.units(case["rows"]), s)
    for key, want in case["expect"].items():
        got = res.get(tuple(key.split("|")))
        if got is None:
            chk(f"{case['name']} {key} present", False, True)
            continue
        for field, w in want.items():
            g = got[field]
            if field in ("ratio", "lr_ratio"):
                g = r3(g)
            chk(f"{case['name']} {key} {field}", g, w)

chk("base_region left", Q.base_region("Dl_left"), ("Dl", "left"))
chk("base_region right", Q.base_region("Dl_right"), ("Dl", "right"))
chk("base_region none", Q.base_region("Dl"), ("Dl", ""))
chk("settings default", Q.settings({}), Q.DEFAULTS)
chk("settings ignores unknown", Q.settings({"qc": {"roi_area": {"nope": 1}}}), Q.DEFAULTS)
chk("settings overlay", Q.settings({"qc": {"roi_area": {"z_cut": 3.0}}})["z_cut"], 3.0)
chk("reason names peers",
    "3 other animals" in Q.judge(Q.units(CASES[2]["rows"]),
                                 Q.DEFAULTS)[("F01_s01a_sc00", "M1", "A", "")]["reason"], True)

if failures:
    print(f"\n{len(failures)} FAILED")
    sys.exit(1)
print("\nall passed")
