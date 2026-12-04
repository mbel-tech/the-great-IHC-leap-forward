"""Set up offers "Group tuberal nuclei as TN" for the salmon atlas only.

The four tuberal nuclei are the salmon atlas's names, so the switch is greyed
out for any other atlas, and choosing another atlas in the list clears it.
Opening the form leaves the study's value alone.

Runs offscreen; skipped when PySide6 is not installed.

Run:  python tests/test_region_groups_setup.py
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))

try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    print("SKIP PySide6 is not installed - the stages do not need it")
    sys.exit(0)

from _fixture import use_temp_study                         # noqa: E402

STUDY = use_temp_study(atlas_source="salmon",
                       atlas_region_groups={"tuberal": True})

import config_dialog as CD                                  # noqa: E402

app = QApplication([])
failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(60) + " " + repr(got))
    if not ok:
        print("     want " + repr(want))
        failures.append(label)


KEY = "atlas_region_groups.tuberal"
form = CD.SettingsForm(REPO, path=STUDY.path, keys=["atlas_source", KEY], advanced=False)
box = form.widgets[KEY]
chk("opening the form keeps the study's value", box.isChecked(), True)
chk("...and it can be changed on the salmon atlas", box.isEnabled(), True)

form.atlas_combo.setCurrentText("wullimann1996")
chk("Wullimann clears it", box.isChecked(), False)
chk("...and greys it out", box.isEnabled(), False)

form.atlas_combo.setCurrentText("salmon")
chk("back on salmon it can be ticked", box.isEnabled(), True)
chk("...but is not ticked for you", box.isChecked(), False)
box.setChecked(True)
values = {path: get() for path, (_k, get) in form.rows.items()}
chk("what the form hands back", values[KEY], True)

print()
print("FAILED: " + ", ".join(failures) if failures else "all passed")
sys.exit(1 if failures else 0)
