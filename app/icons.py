"""Button icons for the desktop app: Material Symbols, from the font the pages use.

`scripts/icons/` holds the cut-down Material Symbols Rounded font (Google,
Apache 2.0; see scripts/icons/NOTICE.txt) as two static TTFs: outline and
filled. They are registered once with QFontDatabase. `icon(name)` returns a
QIcon whose engine paints the glyph in a theme colour:

- plain button: TEXT; disabled: NOTUSED;
- checked (the icon's On state): the filled glyph in SELECTED_TEXT;
- primary and danger buttons (white text): white.

`decorate(button, name, only=False)` puts the icon on a button. With `only`
the label goes, but stays the accessible name and the tooltip, so a screen
reader still says what the button does. Names come from
scripts/icons/icons.json; tools/build_icons.py adds more.

If the fonts cannot be registered, `icon()` gives an empty QIcon and buttons
keep their words: nothing depends on an icon showing.
"""

import json
import os
import weakref

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QIcon,
                           QIconEngine, QPainter, QPixmap)

import theme as T

ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "scripts", "icons")
SIZE = 18                      # beside a label
SIZE_ONLY = 20                 # on its own

_state = {"families": None, "codes": None}


def codes():
    if _state["codes"] is None:
        with open(os.path.join(ICONS, "icons.json"), encoding="utf-8") as fh:
            _state["codes"] = {k: chr(int(v, 16)) for k, v in json.load(fh)["icons"].items()}
    return _state["codes"]


def _families():
    # Registering a font before the QApplication exists crashes Qt: report the
    # fonts as missing then, and try again once there is one.
    if QGuiApplication.instance() is None:
        return [None, None]
    if _state["families"] is None:
        fams = []
        for f in ("ls-symbols.ttf", "ls-symbols-filled.ttf"):
            fid = QFontDatabase.addApplicationFont(os.path.join(ICONS, f))
            got = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
            fams.append(got[0] if got else None)
        _state["families"] = fams
    return _state["families"]


def ready():
    """True when both fonts are registered."""
    return all(_families())


def _colour(kind, mode, state, widget=None):
    if mode == QIcon.Disabled:
        return QColor(T.NOTUSED)
    if kind in ("primary", "danger"):
        return QColor(T.ON_ACCENT)
    if widget is not None and widget.objectName() == "infoButton":
        # The (i) keeps the old italic i's colours: accent, white on its blue hover.
        return QColor(T.ON_ACCENT if widget.underMouse() else T.ACCENT)
    if state == QIcon.On:
        return QColor(T.SELECTED_TEXT)
    return QColor(T.TEXT)


class _Engine(QIconEngine):
    """Paints one glyph. With a `widget`, its `kind` is read at every paint, so
    a button that turns primary (or back) repaints its icon in the right colour."""

    def __init__(self, glyph, kind="", widget=None):
        super().__init__()
        self.glyph, self._kind = glyph, kind
        self._widget = weakref.ref(widget) if widget is not None else None

    @property
    def widget(self):
        w = self._widget() if self._widget else None
        try:
            if w is not None:
                w.objectName()
            return w
        except RuntimeError:                # the C++ widget is gone
            return None

    @property
    def kind(self):
        w = self._widget() if self._widget else None
        if w is not None:
            try:
                return w.property("kind") or ""
            except RuntimeError:            # the C++ widget is gone
                pass
        return self._kind

    def clone(self):
        e = _Engine(self.glyph, self._kind)
        e._widget = self._widget
        return e

    def paint(self, painter, rect, mode, state):
        out, filled = _families()
        fam = filled if (state == QIcon.On and filled) else out
        if not fam:
            return
        f = QFont(fam)
        f.setPixelSize(max(1, min(rect.width(), rect.height())))
        f.setStyleStrategy(QFont.PreferAntialias)
        painter.save()
        painter.setRenderHint(QPainter.TextAntialiasing)
        painter.setFont(f)
        painter.setPen(_colour(self.kind, mode, state, self.widget))
        painter.drawText(QRect(rect), Qt.AlignCenter, self.glyph)
        painter.restore()

    def pixmap(self, size, mode, state):
        pm = QPixmap(size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, size.width(), size.height()), mode, state)
        p.end()
        return pm


def glyph(name):
    """The character for `name` when the font is ready, else "" (draw nothing)."""
    if not name or not ready():
        return ""
    return codes().get(name, "")


def font(px, filled=False):
    """The icon font at `px` pixels, for widgets that paint glyphs themselves."""
    out, fill = _families()
    f = QFont((fill if filled else out) or "")
    f.setPixelSize(px)
    return f


def icon(name, kind="", widget=None):
    """The QIcon for a Material Symbols name in icons.json (KeyError otherwise).

    `widget`: paint for that widget's current `kind` property instead of `kind`.
    """
    glyph = codes()[name]
    if not ready():
        return QIcon()
    return QIcon(_Engine(glyph, kind or "", widget))


def decorate(button, name, only=False):
    """Put icon `name` on `button`, painted for its `kind` property as it is
    whenever the button paints.

    only=True shows the icon alone; the label stays as accessible name and,
    unless the button has its own, as tooltip.
    """
    button.setIcon(icon(name, widget=button))
    if only:
        label = button.text().replace("&", "")
        if label:
            if not button.accessibleName():
                button.setAccessibleName(label)
            if not button.toolTip():
                button.setToolTip(label)
            button.setText("")
        n = SIZE_ONLY
    else:
        n = SIZE
    button.setIconSize(QSize(n, n))
    button.setProperty("icon_name", name)
    return button
