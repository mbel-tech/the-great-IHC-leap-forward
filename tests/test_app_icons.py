"""The desktop app's icons: Material Symbols drawn from the font part 1 ships.

What it checks:
- app/icons.py registers the two static fonts and hands out an icon for a name
  in scripts/icons/icons.json, painted in the theme's colours, filled when a
  checkable button is checked.
- decorate() on an icon-only button keeps the old label as accessible name and
  tooltip, so screen readers (and tests that find buttons) still have it.
- Every icon name app/*.py asks for is in the set.

Run: QT_QPA_PLATFORM=offscreen python tests/test_app_icons.py
"""

import json
import os
import re
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(REPO, "app"), os.path.join(REPO, "scripts")]

failures = []


def chk(label, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + label.ljust(62) + " " + repr(got)[:120])
    if not ok:
        print("     want " + repr(want)[:200])
        failures.append(label)


def _ink(pm):
    img = pm.toImage()
    return sum(1 for y in range(img.height()) for x in range(img.width())
               if img.pixelColor(x, y).alpha() > 0)


def main():
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QPushButton
    app = QApplication.instance() or QApplication([])
    import icons as IC

    chk("the fonts register", IC.ready(), True)
    ic = IC.icon("star")
    chk("an icon for a known name", ic.isNull(), False)
    off = ic.pixmap(QSize(20, 20), QIcon.Normal, QIcon.Off)
    on = ic.pixmap(QSize(20, 20), QIcon.Normal, QIcon.On)
    chk("it paints something", _ink(off) > 10, True)
    chk("checked draws the filled glyph", _ink(on) > _ink(off), True)
    try:
        IC.icon("no_such_icon")
        chk("an unknown name is refused", "no error", "KeyError")
    except KeyError:
        chk("an unknown name is refused", "KeyError", "KeyError")

    b = QPushButton("Delete")
    IC.decorate(b, "delete", only=True)
    chk("icon-only: no text", b.text(), "")
    chk("icon-only: accessible name keeps the label", b.accessibleName(), "Delete")
    chk("icon-only: tooltip keeps the label", b.toolTip(), "Delete")
    chk("icon-only: has the icon", b.icon().isNull(), False)
    b2 = QPushButton("Show log")
    b2.setToolTip("Shows the log")
    IC.decorate(b2, "receipt_long")
    chk("icon + label keeps the text", b2.text(), "Show log")
    chk("...and its own tooltip", b2.toolTip(), "Shows the log")

    p = QPushButton("Run")
    p.setProperty("kind", "primary")
    IC.decorate(p, "play_arrow")
    img = p.icon().pixmap(QSize(20, 20)).toImage()
    light = [img.pixelColor(x, y) for y in range(20) for x in range(20)
             if img.pixelColor(x, y).alpha() > 200]
    chk("a primary button's icon is white", bool(light) and all(c.lightness() > 230 for c in light), True)
    p.setProperty("kind", "")
    img = p.icon().pixmap(QSize(20, 20)).toImage()
    dark = [img.pixelColor(x, y) for y in range(20) for x in range(20)
            if img.pixelColor(x, y).alpha() > 200]
    chk("...and dark again when it stops being primary",
        bool(dark) and all(c.lightness() < 100 for c in dark), True)

    # The (i): accent at rest like the old italic i, white on its blue hover.
    import widgets as WG
    info = WG.InfoButton("Pixel size", "x")
    info.show()
    app.processEvents()
    def ink(btn):
        img = btn.icon().pixmap(QSize(18, 18)).toImage()
        return [img.pixelColor(x, y) for y in range(18) for x in range(18)
                if img.pixelColor(x, y).alpha() > 200]
    info.underMouse = lambda: False     # offscreen, the pointer can sit on it
    rest = ink(info)
    chk("(i) glyph is the accent colour at rest",
        bool(rest) and all(c.blue() > 150 and c.red() < 80 for c in rest), True)
    info.underMouse = lambda: True
    hover = ink(info)
    chk("(i) glyph is white on hover", bool(hover) and all(c.lightness() > 230 for c in hover), True)

    # The reset buttons beside each setting are icon-only: they need a name.
    import config_dialog as CD
    sys.path.insert(0, HERE)
    from _fixture import use_temp_study
    study = use_temp_study()
    bare = []
    form = CD.SettingsForm(REPO, path=study.path)
    if form is not None:
        from PySide6.QtWidgets import QToolButton
        for tb in form.findChildren(QToolButton):
            if tb.property("icon_name") == "reset_settings" and not tb.accessibleName():
                bare.append(tb.toolTip())
        chk("every reset button has an accessible name", bare[:3], [])

    names = set(json.load(open(os.path.join(REPO, "scripts", "icons", "icons.json"),
                               encoding="utf-8"))["icons"])
    used = set()
    for f in sorted(os.listdir(os.path.join(REPO, "app"))):
        if f.endswith(".py"):
            src = open(os.path.join(REPO, "app", f), encoding="utf-8").read()
            used |= set(re.findall(r'(?:decorate\([^,]+,|icon\()\s*"([a-z0-9_]+)"', src))
    chk("the app uses icons", len(used) > 20, True)
    chk("every icon the app names is in the set", sorted(used - names), [])
    app.processEvents()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                                         # noqa: BLE001
        import traceback
        traceback.print_exc()
        chk("ran", f"{type(e).__name__}: {e}", "no error")
    print()
    print("ALL PASS" if not failures else f"{len(failures)} FAILED")
    sys.exit(1 if failures else 0)
