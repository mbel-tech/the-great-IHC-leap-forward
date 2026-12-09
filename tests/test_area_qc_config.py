"""The ROI area check's settings (qc.roi_area.*): declared with the same
defaults as ls_area_qc, offered in Set up, and a config without them is valid
and reads as the defaults.

Run:  python tests/test_area_qc_config.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))

from _fixture import use_temp_study                         # noqa: E402

STUDY = use_temp_study()
import ls_config as LC                                      # noqa: E402
import ls_area_qc as Q                                      # noqa: E402
import workflow as W                                        # noqa: E402

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label + ("" if ok else f": got {got!r}, want {want!r}"))
    if not ok:
        failures.append(label)


keys = {k.path: k for k in LC.SPEC if k.path.startswith("qc.roi_area.")}
chk("every rule setting is a key", sorted(keys), sorted("qc.roi_area." + n for n in Q.DEFAULTS))
for name, want in Q.DEFAULTS.items():
    k = keys.get("qc.roi_area." + name)
    chk(f"{name} default", k.default if k else None, want)
    chk(f"{name} not required", bool(k and k.required), False)

in_sections = {p for _id, _t, _d, ps in W.SETTING_SECTIONS for p in ps}
for p in keys:
    chk(f"{p} in a Set up card", p in in_sections, True)
chk("split_sides is basic", "qc.roi_area.split_sides" in W.BASIC, True)

cfg = dict(LC.CONFIG)
cfg.pop("qc", None)
chk("config without qc reads as defaults", Q.settings(cfg), Q.DEFAULTS)
errors, _warn = LC.validate(cfg, "<test>")
chk("config without qc validates", [e for e in errors if "qc." in e], [])
cfg["qc"] = {"roi_area": {"split_sides": True, "z_cut": 3.0}}
errors, _warn = LC.validate(cfg, "<test>")
chk("config with qc validates", [e for e in errors if "qc." in e], [])

if failures:
    print(f"\n{len(failures)} FAILED")
    sys.exit(1)
print("\nall passed")
