"""The colour window every colour setting opens (app/colour_pick.py).

That it suggests the Okabe-Ito colours without choosing for the user: the
custom colour row holds them, a tip says why, the window opens on the
setting's own colour, and Cancel changes nothing. Also that all three colour
pickers go through it and that its citation reaches their (i).

Runs offscreen; skipped when PySide6 is not installed.

Run:  python tests/test_colour_pick.py
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))

try:
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication, QColorDialog, QDialog, QLabel
except ImportError:
    print("SKIP PySide6 is not installed - the stages do not need it")
    sys.exit(0)

app = QApplication.instance() or QApplication([])

import colour_pick as CP           # noqa: E402
import ls_citations as LCIT        # noqa: E402

FAILS = []


def check(what, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + f"{what:66s} {got!r}")
    if not ok:
        FAILS.append(what)


# Okabe & Ito 2008, as Wong 2011 (Fig. 2) lists them, black left out.
OKABE_ITO = ["#e69f00", "#56b4e9", "#009e73", "#f0e442", "#0072b2", "#d55e00", "#cc79a7"]

check("the palette is Okabe-Ito with white for black",
      list(CP.OKABE_ITO), OKABE_ITO + ["#ffffff"])
check("one name per colour", len(CP.NAMES), len(CP.OKABE_ITO))

QColorDialog.setCustomColor(9, QColor("#123456"))          # a colour of the user's own
CP.seed_custom_colours()
slots = [QColorDialog.customColor(i).name() for i in range(8)]
check("slots 0-7 hold the eight colours", sorted(slots), sorted(CP.OKABE_ITO))
check("the top row (even slots) is the first four, in order",
      [slots[i] for i in (0, 2, 4, 6)], list(CP.OKABE_ITO[:4]))
check("a slot past 7 stays the user's", QColorDialog.customColor(9).name(), "#123456")

dlg = CP.make_dialog("#ff00ff", None, "Positive nuclei")
check("Qt's dialog, so the suggestions show on macOS too",
      dlg.testOption(QColorDialog.DontUseNativeDialog))
check("it opens on the setting's own colour", dlg.currentColor().name(), "#ff00ff")
check("the title is the setting's", dlg.windowTitle(), "Positive nuclei")
tip = dlg.findChild(QLabel, "okabe_ito_tip")
check("a tip is shown", tip is not None)
check("the tip names Okabe-Ito and Wong", tip is not None
      and "Okabe" in tip.text() and "Wong 2011" in tip.text())
icon = dlg.findChild(QLabel, "okabe_ito_icon")
check("an eye icon sits beside the tip", icon is not None and not icon.pixmap().isNull())
img = icon.pixmap().toImage() if icon is not None else None
if img is not None:
    w, h = img.width(), img.height()
    left = img.pixelColor(int(w * 0.46), h // 2).alpha()
    right = img.pixelColor(int(w * 0.54), h // 2).alpha()
    check("its pupil is half filled: left solid, right open", (left > 200, right < 60), (True, True))
check("the picture tip warns blue is faint", tip is not None and "faint" in tip.text())
ch_dlg = CP.make_dialog("#00ff00", None, "Marker colour", channel=True)
ch = ch_dlg.findChild(QLabel, "okabe_ito_tip")
check("the channel tip says not red with green", ch is not None and "red together with green" in ch.text())

# Cancel gives an invalid colour, OK the selected one (exec stubbed: no window).
orig_exec = QColorDialog.exec
QColorDialog.exec = lambda self: QDialog.Rejected
check("Cancel returns an invalid colour", CP.get_colour("#ff00ff").isValid(), False)
QColorDialog.exec = lambda self: (self.setCurrentColor(QColor("#0072b2")),
                                  self.done(QDialog.Accepted), QDialog.Accepted)[-1]
got = CP.get_colour("#ff00ff")
check("OK returns the picked colour", got.name() if got.isValid() else None, "#0072b2")
QColorDialog.exec = orig_exec

print("--- every colour picker goes through it ---")
for f in ("app/config_dialog.py", "app/channel_editor.py"):
    text = open(os.path.join(REPO, f), encoding="utf-8").read()
    check(f"{f} never calls QColorDialog.getColor", "QColorDialog.getColor" not in text)
    check(f"{f} uses colour_pick.get_colour", "CP.get_colour(" in text)

print("--- the citation behind it ---")
keys = ["key:roi_pictures.region_colours", "key:roi_pictures.tissue", "key:display.colours",
        "key:display.nuclear_colour"] + [
    "key:cell_detection_renderings.style." + k for k in
    ("positive", "censored", "negative", "outside", "artifact", "off_tissue", "roi", "tissue")]
for k in keys:
    check(f"Wong 2011 on {k}",
          "wong_2011_colour_blindness" in [e["id"] for e in LCIT.for_target(k)])

print()
if FAILS:
    print(f"{len(FAILS)} FAILED")
    sys.exit(1)
print("ALL PASS")
