"""Every window fits the screen it opens on (app/window_fit.py).

The offscreen platform's screen is 800 x 800: smaller than the 1400 x 900 the
main window used to ask for and the 1000 x 680 of the sheet matcher, so a
window that still asked for a fixed size bigger than the screen would show it
here. Checked:

  * fit() never gives a window more than its screen, and gives what was asked
    when it fits; fill() takes a share of the screen, so it grows on a big one;
  * the safety net fit() puts on each window shrinks an oversized dialog, lowers a
    minimum the screen cannot hold, keeps it resizable, and leaves message
    boxes alone;
  * the dialogs that were too tall for a small laptop now scroll their form
    with the buttons kept in view;
  * no window in app/ sizes itself with a bare resize() any more.

Run:  python tests/test_window_fit.py
"""

import glob
import os
import re
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "app"))
sys.path.insert(0, os.path.join(REPO, "scripts"))

fails = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(70) + " " + repr(got)[:70])
    if not ok:
        print("     want " + repr(want)[:120])
        fails.append(label)


try:
    from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel,
                                   QMainWindow, QMessageBox, QScrollArea, QVBoxLayout)
except ImportError:
    print("SKIP PySide6 is not installed - the stages do not need it")
    sys.exit(0)

app = QApplication.instance() or QApplication([])
import window_fit as WF                                         # noqa: E402

avail = app.primaryScreen().availableGeometry()
room = WF.room(QDialog())
print(f"screen {avail.width()} x {avail.height()}, room {room}")


def inside(w):
    return avail.contains(w.frameGeometry())


print("--- fit and fill ---")
d = QDialog()
chk("a size that fits is given as asked", WF.fit(d, 500, 400), (500, 400))
chk("a size bigger than the screen is cut to the screen", WF.fit(d, 1400, 900), room)
m = QMainWindow()
w, h = WF.fill(m, 0.88)
chk("the main window takes most of the screen, whatever its size",
    (w, h), (min(int(avail.width() * 0.88), room[0]), min(int(avail.height() * 0.88), room[1])))

print("--- the safety net ---")
big = QDialog()
WF.fit(big, 600, 400)                   # fit() puts the net on the window...
big.resize(2000, 1500)                  # ...which still catches a later resize
big.setMinimumSize(1200, 1000)
big.show()
app.processEvents()
chk("an oversized dialog is shrunk to the screen",
    (big.width() <= room[0], big.height() <= room[1]), (True, True))
chk("...its impossible minimum lowered", big.minimumWidth() <= room[0]
    and big.minimumHeight() <= room[1], True)
chk("...still resizable", big.maximumWidth() > big.minimumWidth(), True)
chk("...and on the screen", inside(big), True)
big.close()
box = QMessageBox()
box.setText("hello")
box.show()
app.processEvents()
chk("a message box sizes itself and is left alone", bool(box.property("_ls_window_fitted")),
    False)
chk("the net is on each window, never on the whole application (that crashed the "
    "packaged app at exit)", getattr(app, "_ls_screen_fit", None), None)
box.close()

print("--- the dialogs that were too tall ---")
import new_study                                               # noqa: E402
import shotgun_dialog                                          # noqa: E402

for name, make in (("New study", lambda: new_study.NewStudyDialog()),
                   ("Shotgun groups",
                    lambda: shotgun_dialog.ShotgunDialog({"Diet": {"CD": 3, "CO": 4}}))):
    dlg = make()
    dlg.show()
    app.processEvents()
    chk(f"{name}: fits the screen", inside(dlg), True)
    chk(f"{name}: can be made smaller than a small laptop's screen",
        dlg.minimumSizeHint().height() < 500, True)
    areas = dlg.findChildren(QScrollArea)
    chk(f"{name}: its form scrolls", bool(areas), True)
    if dlg.findChildren(QDialogButtonBox):
        chk(f"{name}: the buttons stay outside the scrolling part",
            any(not areas[0].isAncestorOf(b) for b in dlg.findChildren(QDialogButtonBox)), True)
    else:
        chk(f"{name}: the answers stay outside the scrolling part",
            not areas[0].isAncestorOf(dlg.use_btn), True)
    dlg.done(0)

print("--- scroll_body keeps what it moves ---")
plain = QDialog()
lay = QVBoxLayout(plain)
labels = [QLabel(f"row {i}") for i in range(5)]
for lab in labels:
    lay.addWidget(lab)
sub = QVBoxLayout()
inner = QLabel("in a sub-layout")
sub.addWidget(inner)
lay.addLayout(sub)
ok = QDialogButtonBox(QDialogButtonBox.Ok)
lay.addWidget(ok)
area = WF.scroll_body(plain)
chk("every row moved into the scroll area",
    all(area.isAncestorOf(lab) for lab in labels) and area.isAncestorOf(inner), True)
chk("...and the last row (the buttons) did not", area.isAncestorOf(ok), False)

print("--- no window sizes itself in fixed pixels any more ---")
bare = []
for path in glob.glob(os.path.join(REPO, "app", "*.py")):
    if path.endswith("window_fit.py"):
        continue
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        if re.search(r"\bself(\._\w+)?\.resize\(\s*\d", line):
            bare.append(f"{os.path.basename(path)}:{n}")
chk("every window's size goes through window_fit", bare, [])

print("\n%s" % ("FAILED: %s" % fails if fails else "ALL PASS"))
sys.exit(1 if fails else 0)
