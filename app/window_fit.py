"""Every window fits the screen it opens on, from a small laptop to a large monitor.

Windows used to be sized in fixed pixels - the main window 1400 x 900, the sheet
matcher 1000 x 680, the channel editor 1280 wide - which is more than a 1366 x 768
laptop has once Windows scales it to 125 or 150 %, and well under what a large
monitor could show. A window bigger than the screen opens with its buttons below
the taskbar, where they cannot be reached.

Two parts:

  fit(win, w, h)   the size a window asks for, as a share of its screen. Called
                   in place of resize(w, h): `w` x `h` is what the window wants
                   on a screen big enough for it, and it gets no more than
                   MAX_SHARE of the screen it is on. MainWindow asks for most of
                   the screen, so it grows on a large monitor too.
  watch(win)       the safety net, which fit() and fill() put on the window: the
                   first time it is shown it is shrunk to the screen if it is
                   still too big (a layout can ask for more than fit() gave), its
                   minimum size is lowered to what the screen can hold, and it is
                   moved back onto the screen. The window stays resizable.

The net is on each window, not on the whole application: an application-wide
Python event filter sees every event of every object, QtWebEngine's included,
and crashed the app at exit (the packaged self-test died with a segmentation
fault).

Message boxes and progress dialogs size themselves and are left alone, as are
pop-ups, tool tips and anything maximised or full screen.
"""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QMainWindow, QMessageBox, QProgressDialog

#: The most of the screen's free area (less the taskbar) a window opens at.
MAX_SHARE = 0.92
#: Room left for the title bar, which availableGeometry does not count.
FRAME_PX = 40
#: Below this the window could not show its own buttons; never shrunk past it.
FLOOR = (360, 260)

_FITTED = "_ls_window_fitted"


def screen_of(win):
    """The screen `win` will open on: its parent's when it has one (before a
    window is shown its own screen can be the primary one on a two-monitor
    desk), else its own, else the primary."""
    parent = win.parentWidget() if hasattr(win, "parentWidget") else None
    for w in (parent.window() if parent is not None else None, win):
        if w is not None:
            s = w.screen()
            if s is not None:
                return s
    return QGuiApplication.primaryScreen()


def room(win):
    """(width, height) the window may take on its screen."""
    s = screen_of(win)
    if s is None:
        return None
    g = s.availableGeometry()
    return (max(FLOOR[0], int(g.width() * MAX_SHARE)),
            max(FLOOR[1], int(g.height() * MAX_SHARE) - FRAME_PX))


def fit(win, w, h):
    """resize(w, h), but never larger than the screen allows. Returns the size."""
    r = room(win)
    if r is not None:
        w, h = min(w, r[0]), min(h, r[1])
    win.resize(int(w), int(h))
    watch(win)
    return int(w), int(h)


def fill(win, share=0.85, cap=None):
    """Size a main window to `share` of its screen (at most `cap` = (w, h))."""
    s = screen_of(win)
    if s is None:
        return fit(win, *(cap or (1400, 900)))
    g = s.availableGeometry()
    w, h = int(g.width() * share), int(g.height() * share)
    if cap:
        w, h = min(w, cap[0]), min(h, cap[1])
    return fit(win, w, h)


def clamp(win):
    """Shrink `win` to its screen, lower an impossible minimum, keep it on screen."""
    r = room(win)
    if r is None:
        return False
    changed = False
    mw, mh = win.minimumWidth(), win.minimumHeight()
    if mw > r[0] or mh > r[1]:
        win.setMinimumSize(min(mw, r[0]), min(mh, r[1]))
        changed = True
    if win.width() > r[0] or win.height() > r[1]:
        win.resize(min(win.width(), r[0]), min(win.height(), r[1]))
        changed = True
    g = screen_of(win).availableGeometry()
    frame = win.frameGeometry()
    if not g.contains(frame):
        x = min(max(frame.x(), g.x()), g.x() + max(0, g.width() - frame.width()))
        y = min(max(frame.y(), g.y()), g.y() + max(0, g.height() - frame.height()))
        if (x, y) != (frame.x(), frame.y()):
            win.move(x, y)
            changed = True
    return changed


def wants_fit(obj):
    """True for the windows the safety net looks after."""
    if not isinstance(obj, (QDialog, QMainWindow)) or not obj.isWindow():
        return False
    if isinstance(obj, (QMessageBox, QProgressDialog)):
        return False
    if obj.isMaximized() or obj.isFullScreen():
        return False
    return not obj.property(_FITTED)


class ScreenFit(QObject):
    """On one window: clamp it the first time it shows, then step aside."""

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Show:
            return False
        try:
            if wants_fit(obj):
                obj.setProperty(_FITTED, True)
                clamp(obj)
            obj.removeEventFilter(self)
        except RuntimeError:            # a window torn down while showing
            pass
        return False


def watch(win):
    """Put the safety net on `win` (once). Returns the filter, or None."""
    if not isinstance(win, (QDialog, QMainWindow)) or getattr(win, "_ls_screen_fit", None):
        return None
    f = ScreenFit(win)                  # a child: it goes when the window goes
    win.installEventFilter(f)
    win._ls_screen_fit = f
    return f


def scrolling(content):
    """`content` (a QWidget) inside a frameless scroll area that resizes it, for
    a dialog whose form can be taller than a small screen."""
    from PySide6.QtWidgets import QFrame, QScrollArea
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(content)
    return area


def scroll_body(dialog, keep_last=1):
    """Put everything in `dialog`'s top-level box layout except its last
    `keep_last` rows (the buttons) into a scroll area, so a form taller than a
    small screen scrolls while its buttons stay in view. Call once, after the
    layout is built. Returns the scroll area."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    outer = dialog.layout()
    n = outer.count() - keep_last
    if n <= 0:
        return None
    stretches = [outer.stretch(i) for i in range(n)]
    items = [outer.takeAt(0) for _ in range(n)]
    body = QWidget()
    inner = QVBoxLayout(body)
    inner.setContentsMargins(0, 0, 0, 0)
    for item, stretch in zip(items, stretches):
        if item.widget() is not None:
            inner.addWidget(item.widget(), stretch)
        elif item.layout() is not None:
            sub = item.layout()
            sub.setParent(None)
            inner.addLayout(sub, stretch)
        else:
            inner.addItem(item)
    area = scrolling(body)
    outer.insertWidget(0, area, 1)
    dialog._ls_scroll_items = items          # the Python side keeps them alive
    return area


__all__ = ["fit", "fill", "clamp", "watch", "scrolling", "scroll_body", "room"]
